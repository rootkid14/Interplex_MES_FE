from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional
import json
from pydantic import BaseModel
from sqlalchemy import text, bindparam
from app.db.session import SessionLocal
from app.models.legacy.modelconfigs import DBModelConfig
from app.schemas.modelconfigs import ModelResponse, ModelCreate, ModelUpdate
from app.services.ecn_workflow import affected_dict, finish_one, InvalidEcnState

router = APIRouter()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- Helper Function ---
def format_response(db_item: DBModelConfig):
    result = {
        "id": db_item.id,
        "modelNo": db_item.model_no,
        "type": db_item.type,
        "jsonData": json.loads(db_item.json_data) if db_item.json_data else {},
        "routingData": json.loads(db_item.routing_data) if getattr(db_item, 'routing_data', None) else {}
    }
    print(result)
    return result

# MES2 RAW UOM: validate persisted scan-rule Units against immutable BOM row IDs.
# Do not trust the FE-supplied UOM; the BOM is authoritative at save time.
def validate_raw_uom_rules(json_data: dict, routing_data: dict, db: Session) -> None:
    if not isinstance(json_data, dict) or not isinstance(routing_data, dict):
        raise HTTPException(status_code=422, detail="Invalid model configuration structure")
    raw_rules = json_data.get("rawMaterials") or []
    if not isinstance(raw_rules, list):
        raise HTTPException(status_code=422, detail="rawMaterials must be an array")
    if not raw_rules:
        return
    compact = routing_data.get("compactRules") or {}
    if not isinstance(compact, dict):
        raise HTTPException(status_code=422, detail="Missing compactRules for RAW rules")
    seen = set()
    for item in raw_rules:
        if not isinstance(item, dict):
            raise HTTPException(status_code=422, detail="Invalid RAW rule entry")
        pn = str(item.get("partNumber") or "").strip()
        expected = str(item.get("expected_uom") or "").strip().upper()
        if not pn or pn in seen:
            raise HTTPException(status_code=422, detail=f"Duplicate/empty RAW Part Number: {pn}")
        seen.add(pn)
        if not expected:
            raise HTTPException(status_code=422, detail=f"{pn}: expected_uom missing; regenerate config from BOM")
        saved_rule = compact.get(pn)
        if not isinstance(saved_rule, dict) or saved_rule.get("scanType") != "RAW_QTY":
            raise HTTPException(status_code=422, detail=f"{pn}: RAW rule not present in compactRules")
        row_id = saved_rule.get("IDBOM")
        try:
            row_id = int(row_id)
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail=f"{pn}: missing BOM row ID")
        if row_id <= 0 or str(item.get("bom_id") or "") != str(row_id):
            raise HTTPException(status_code=422, detail=f"{pn}: BOM row ID mismatch")
        record = db.execute(text("""
            SELECT [Component], [Unit] FROM [dbo].[IPTH_BOM_LIST] WHERE [IDBOM] = :bom_id
        """), {"bom_id": row_id}).fetchone()
        if record is None or str(record[0] or "").strip().upper() != pn.upper():
            raise HTTPException(status_code=422, detail=f"{pn}: BOM row missing or Part Number changed")
        bom_uom = str(record[1] or "").strip().upper()
        if not bom_uom or expected != bom_uom:
            raise HTTPException(status_code=422, detail=f"{pn}: BOM UOM mismatch (expected={bom_uom or 'EMPTY'}, config={expected})")
        compact_unit = str(saved_rule.get("expected_uom") or "").strip().upper()
        if compact_unit != bom_uom:
            raise HTTPException(status_code=422, detail=f"{pn}: compact rule UOM does not match BOM")

# --- CÁC ENDPOINT ---
@router.get("/", response_model=List[ModelResponse])
def get_all_models(db: Session = Depends(get_db)):
    db_models = db.query(DBModelConfig).all()
    return [format_response(m) for m in db_models]

@router.get("/{modelNo}", response_model=ModelResponse)
def get_model_by_no(modelNo: str, db: Session = Depends(get_db)):
    db_model = db.query(DBModelConfig).filter(DBModelConfig.model_no == modelNo).first()
    
    # NẾU KHÔNG TÌM THẤY TRONG DB:
    if not db_model:
        # Thay vì văng HTTPException 404 làm chặn luồng Axios Interceptor của Frontend
        # Ta trả về một "vỏ bọc rỗng". 
        # Frontend sẽ dựa vào việc routingData rỗng để quyết định kéo BOM mới.
        return {
            "id": 0,
            "modelNo": modelNo,
            "type": "Unconfigured",
            "jsonData": {},
            "routingData": {}
        }
        
    return format_response(db_model)

@router.post("/", response_model=ModelResponse, status_code=status.HTTP_201_CREATED)
def create_model(payload: ModelCreate, db: Session = Depends(get_db)):
    existing_model = db.query(DBModelConfig).filter(DBModelConfig.model_no == payload.modelNo).first()
    if existing_model:
        raise HTTPException(status_code=400, detail="ModelNO already exists")
    
    new_model = DBModelConfig(
        model_no=payload.modelNo,
        type=payload.type,
        json_data="{}",
        routing_data="{}" # Khởi tạo rỗng
    )
    db.add(new_model)
    db.commit()
    db.refresh(new_model)
    return format_response(new_model)
# Mở file modelconfigs.py và thay thế hàm update_model_json:

@router.put("/{modelNo}", response_model=ModelResponse)
def update_model_json(modelNo: str, payload: ModelUpdate, db: Session = Depends(get_db)):
    # 1. TÌM BẢN GHI CŨ & LẤY DỮ LIỆU ĐỂ SO SÁNH
    db_model = db.query(DBModelConfig).filter(DBModelConfig.model_no == modelNo).first()
    
    old_data_dict = {"jsonData": {}, "routingData": {}}
    if db_model:
        old_data_dict["jsonData"] = json.loads(db_model.json_data) if db_model.json_data else {}
        old_data_dict["routingData"] = json.loads(db_model.routing_data) if getattr(db_model, 'routing_data', None) else {}
    else:
        # Nếu chưa có, tạo mới
        db_model = DBModelConfig(model_no=modelNo, type="Auto-Generated", json_data="{}", routing_data="{}")
        db.add(db_model)
    
    # 2. CHUẨN BỊ DỮ LIỆU MỚI
    data_to_save_json = payload.jsonData if payload.jsonData is not None else {}
    data_to_save_routing = payload.routingData if payload.routingData is not None else {}
    validate_raw_uom_rules(data_to_save_json, data_to_save_routing, db)
    new_data_dict = {"jsonData": data_to_save_json, "routingData": data_to_save_routing}

    # 3. KIỂM TRA SỰ KHÁC BIỆT THỰC SỰ & GHI LOG
    # (Dùng tham số sort_keys=True để tránh việc sai khác do thứ tự key của JSON)
    if json.dumps(old_data_dict, sort_keys=True) != json.dumps(new_data_dict, sort_keys=True):
        # Lấy tên người thay đổi (Truyền từ FE lên, nếu không có mặc định là Admin)
        changed_by = getattr(payload, 'updatedBy', 'System/Admin')
        
        log_query = text("""
            INSERT INTO Sys_Config_Change_Log (ModelNO, ChangedBy, OldData, NewData, IsAcknowledged)
            VALUES (:model, :user, :old, :new, 0)
        """)
        db.execute(log_query, {
            "model": modelNo,
            "user": changed_by,
            "old": json.dumps(old_data_dict, ensure_ascii=False),
            "new": json.dumps(new_data_dict, ensure_ascii=False)
        })
    
    # 4. THỰC HIỆN LƯU DỮ LIỆU MỚI VÀO BẢNG CHÍNH
    db_model.type = payload.type
    db_model.json_data = json.dumps(data_to_save_json, ensure_ascii=False)
    db_model.routing_data = json.dumps(data_to_save_routing, ensure_ascii=False)
    
    db.commit()
    db.refresh(db_model)
    return format_response(db_model)


# MES BOM CHANGE REVIEW: dedicated atomic Save + model-level Finish.
# Never reuse ordinary PUT /models/{modelNo} for a BOM-Change acknowledgement.
class FinishBOMChangeRequest(BaseModel):
    logId: int
    configuration: ModelUpdate
    expectedConfig: Dict[str, Any]
    changeSnapshot: Dict[str, Any]
    expectedBomRows: List[Dict[str, Any]]


def _strict_json_object(raw: str, name: str) -> dict:
    try:
        value = json.loads(raw or '{}')
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=f'{name} is invalid JSON') from error
    if not isinstance(value, dict):
        raise HTTPException(status_code=409, detail=f'{name} must contain a JSON object')
    return value


def _bom_field(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _verify_live_bom_rows(db: Session, model_no: str, expected: List[Dict[str, Any]], compact: dict) -> None:
    '''Prevent finishing with deleted/changed BOM rows after the FE review loaded.

    For the dedicated finish operation, every active rule must have a current
    IDBOM. This is stricter than the legacy normal Config save path.
    '''
    if not expected or len(expected) > 5000:
        raise HTTPException(status_code=409, detail='Missing/oversized BOM snapshot. Reload BOM Change Review.')
    expected_by_id = {}
    fields = ('BaseMaterial', 'Component', 'MaterialType', 'Level', 'Unit',
              'Workcenter', 'DescComponent', 'Op')
    for item in expected:
        try:
            rid = int(item.get('IDBOM'))
        except (TypeError, ValueError) as error:
            raise HTTPException(status_code=409, detail='Invalid IDBOM in review snapshot') from error
        if rid <= 0 or rid in expected_by_id:
            raise HTTPException(status_code=409, detail='Duplicate/invalid BOM row in review snapshot')
        expected_by_id[rid] = item
    checked_rows = {}
    ids = list(expected_by_id)
    query = text('''
        SELECT IDBOM, BaseMaterial, Component, MaterialType, [Level], Unit,
               Workcenter, DescComponent, Op
        FROM dbo.IPTH_BOM_LIST
        WHERE IDBOM IN :ids
    ''').bindparams(bindparam('ids', expanding=True))
    for offset in range(0, len(ids), 500):
        for row in db.execute(query, {'ids': ids[offset:offset + 500]}).mappings():
            checked_rows[int(row['IDBOM'])] = row
    if len(checked_rows) != len(ids):
        raise HTTPException(status_code=409, detail='BOM rows were removed after review. Please reload.')
    for rid, item in expected_by_id.items():
        actual = checked_rows[rid]
        for field in fields:
            if _bom_field(actual[field]) != _bom_field(item.get(field)):
                raise HTTPException(status_code=409, detail=f'BOM row {rid} field {field} changed. Please reload.')
    # Walk the CURRENT reviewed BOM from the Model root. Orphan children under
    # removed HALB nodes cannot become operational merely because their IDBOM
    # still exists elsewhere in SQL Server.
    reachable_ids = set()
    parent_parts = {model_no.upper()}
    while True:
        next_parts = set(parent_parts)
        for rid, row in checked_rows.items():
            if _bom_field(row['BaseMaterial']).upper() in parent_parts:
                reachable_ids.add(rid)
                next_parts.add(_bom_field(row['Component']).upper())
        if next_parts == parent_parts:
            break
        parent_parts = next_parts
    if not isinstance(compact, dict):
        raise HTTPException(status_code=422, detail='compactRules must be an object')
    for pn, rule in compact.items():
        if not isinstance(rule, dict):
            raise HTTPException(status_code=422, detail=f'{pn}: compact rule is invalid')
        if rule.get('scanType') == 'IGNORE':
            continue
        try:
            rid = int(rule.get('IDBOM'))
        except (TypeError, ValueError) as error:
            raise HTTPException(status_code=409, detail=f'{pn}: missing IDBOM, cannot safely finish') from error
        current = checked_rows.get(rid)
        if current is None or rid not in reachable_ids or _bom_field(current['Component']).upper() != _bom_field(pn).upper():
            raise HTTPException(status_code=409, detail=f'{pn}: active rule is not in current BOM review tree')


@router.post('/{modelNo}/finish-bom-change')
def finish_bom_change(modelNo: str, payload: FinishBOMChangeRequest, db: Session = Depends(get_db)):
    '''Save ModelConfigs + change log + ECN model state in ONE SQL transaction.

    Locks the queue record before modifying AffectedModels to prevent a lost
    update when multiple engineers finish different models simultaneously.
    '''
    modelNo = modelNo.strip()
    try:
        # Strictly lock the event first. Other finish calls for this LogID queue.
        event = db.execute(text('''
            SELECT LogID, IDBOM, ChangeType, OldData, NewData, AffectedModels, IsProcessed
            FROM dbo.IPTH_BOM_Change_Queue WITH (UPDLOCK, HOLDLOCK)
            WHERE LogID = :id
        '''), {'id': payload.logId}).mappings().first()
        if not event or event['IsProcessed']:
            raise HTTPException(status_code=409, detail='ECN not pending; reload the notification.')
        try:
            models = affected_dict(event['AffectedModels'])
        except InvalidEcnState as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        if modelNo not in models or models[modelNo]:
            raise HTTPException(status_code=409, detail='Model not pending in this ECN.')
        change = payload.changeSnapshot
        if (int(change.get('LogID', -1)) != int(event['LogID']) or
            int(change.get('IDBOM', -1)) != int(event['IDBOM'] or -1) or
            str(change.get('ChangeType')) != str(event['ChangeType']) or
            change.get('OldData', {}) != _strict_json_object(event['OldData'], 'OldData') or
            change.get('NewData', {}) != _strict_json_object(event['NewData'], 'NewData')):
            raise HTTPException(status_code=409, detail='ECN was changed since review. Please reload.')

        # Fail closed if a newer pending event affects the same model.
        later = db.execute(text('''
            SELECT TOP (1001) LogID, AffectedModels
            FROM dbo.IPTH_BOM_Change_Queue
            WHERE LogID > :id AND IsProcessed = 0
              AND AffectedModels IS NOT NULL AND AffectedModels <> '[]'
            ORDER BY LogID DESC
        '''), {'id': payload.logId}).mappings().all()
        if len(later) > 1000:
            raise HTTPException(status_code=409, detail='Too many pending ECNs; reload for consistency.')
        for future in later:
            try:
                if modelNo in affected_dict(future['AffectedModels']):
                    raise HTTPException(status_code=409, detail='A newer ECN affects this model. Handle the newer change first.')
            except InvalidEcnState:
                raise HTTPException(status_code=409, detail='A newer ECN has invalid state. Reconcile it before finishing.')

        # Lock the ModelConfig to prevent a concurrent save from being overwritten.
        stored = db.execute(text('''
            SELECT [ID], [Type], [JsonData], [routingData]
            FROM dbo.ModelConfigs WITH (UPDLOCK, HOLDLOCK)
            WHERE ModelNO = :model
        '''), {'model': modelNo}).mappings().first()
        if not stored:
            raise HTTPException(status_code=409, detail='ModelConfig no longer exists.')
        old_json = _strict_json_object(stored['JsonData'], 'ModelConfigs.JsonData')
        old_routing = _strict_json_object(stored['routingData'], 'ModelConfigs.routingData')
        current = {'type': stored['Type'], 'jsonData': old_json, 'routingData': old_routing}
        if current != payload.expectedConfig:
            raise HTTPException(status_code=409, detail='ModelConfig changed after review. Reload to avoid overwriting.')
        update = payload.configuration
        if not isinstance(update.jsonData, dict) or not isinstance(update.routingData, dict):
            raise HTTPException(status_code=422, detail='Invalid configuration format')
        compact = update.routingData.get('compactRules', {})
        _verify_live_bom_rows(db, modelNo, payload.expectedBomRows, compact)
        validate_raw_uom_rules(update.jsonData, update.routingData, db)
        updated = {'type': update.type, 'jsonData': update.jsonData, 'routingData': update.routingData}
        if updated != current:
            db.execute(text('''
                INSERT INTO dbo.Sys_Config_Change_Log
                    (ModelNO, ChangedBy, OldData, NewData, IsAcknowledged)
                VALUES (:model, :user, :old, :new, 0)
            '''), {
                'model': modelNo,
                'user': getattr(update, 'updatedBy', None) or 'System/Admin',
                'old': json.dumps({'jsonData': old_json, 'routingData': old_routing}, ensure_ascii=False),
                'new': json.dumps({'jsonData': update.jsonData, 'routingData': update.routingData}, ensure_ascii=False),
            })
        db.execute(text('''
            UPDATE dbo.ModelConfigs
            SET [Type] = :kind, [JsonData] = :config, [routingData] = :routing
            WHERE [ID] = :id
        '''), {
            'kind': update.type, 'config': json.dumps(update.jsonData, ensure_ascii=False),
            'routing': json.dumps(update.routingData, ensure_ascii=False), 'id': stored['ID'],
        })
        try:
            final_models, all_done = finish_one(models, modelNo)
        except InvalidEcnState as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        db.execute(text('''
            UPDATE dbo.IPTH_BOM_Change_Queue
            SET AffectedModels = :models,
                IsProcessed = :processed,
                AcknowledgeStatus = :ack
            WHERE LogID = :id
        '''), {
            'models': json.dumps(final_models, ensure_ascii=False),
            'processed': 1 if all_done else 0,
            'ack': 2 if all_done else 1,
            'id': payload.logId,
        })
        db.commit()
        return {
            'success': True, 'modelNo': modelNo, 'logId': payload.logId,
            'completed': sum(final_models.values()), 'total': len(final_models),
            'allDone': all_done,
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        # Do not leak SQL / credentials to end users.
        raise HTTPException(status_code=500, detail='BOM Change finish failed. No updates committed.')


# --- KHÔI PHỤC LẠI ENDPOINT DELETE ---


# Manual BOM SYNC does not read or update IPTH_BOM_Change_Queue.
# Reuses the same strict BOM/Config optimistic checks as ECN Finish.
class ManualBOMSyncRequest(BaseModel):
    configuration: ModelUpdate
    expectedConfig: Dict[str, Any]
    expectedBomRows: List[Dict[str, Any]]


@router.post('/{modelNo}/manual-bom-sync')
def manual_bom_sync(modelNo: str, payload: ManualBOMSyncRequest, db: Session = Depends(get_db)):
    modelNo = modelNo.strip()
    try:
        stored = db.execute(text('''
            SELECT [ID], [Type], [JsonData], [routingData]
            FROM dbo.ModelConfigs WITH (UPDLOCK, HOLDLOCK)
            WHERE ModelNO = :model
        '''), {'model': modelNo}).mappings().first()
        if not stored:
            raise HTTPException(status_code=409, detail='ModelConfig no longer exists. Reload before SYNC.')
        old_json = _strict_json_object(stored['JsonData'], 'ModelConfigs.JsonData')
        old_routing = _strict_json_object(stored['routingData'], 'ModelConfigs.routingData')
        current = {'type': stored['Type'], 'jsonData': old_json, 'routingData': old_routing}
        if current != payload.expectedConfig:
            raise HTTPException(status_code=409, detail='ModelConfig changed since review. Reload to avoid overwriting.')
        update = payload.configuration
        if not isinstance(update.jsonData, dict) or not isinstance(update.routingData, dict):
            raise HTTPException(status_code=422, detail='Invalid configuration format')
        compact = update.routingData.get('compactRules', {})
        _verify_live_bom_rows(db, modelNo, payload.expectedBomRows, compact)
        validate_raw_uom_rules(update.jsonData, update.routingData, db)
        for required_field in ('outputMain', 'boxRule'):
            if old_json.get(required_field) and not update.jsonData.get(required_field):
                raise HTTPException(status_code=409, detail=f'Required {required_field} missing after BOM SYNC. Configure a replacement or recreate.')
        new = {'type': update.type, 'jsonData': update.jsonData, 'routingData': update.routingData}
        if new != current:
            db.execute(text('''
                INSERT INTO dbo.Sys_Config_Change_Log
                    (ModelNO, ChangedBy, OldData, NewData, IsAcknowledged)
                VALUES (:model, :user, :old, :new, 0)
            '''), {
                'model': modelNo,
                'user': getattr(update, 'updatedBy', None) or 'System/Admin',
                'old': json.dumps({'jsonData': old_json, 'routingData': old_routing}, ensure_ascii=False),
                'new': json.dumps({'jsonData': update.jsonData, 'routingData': update.routingData}, ensure_ascii=False),
            })
        db.execute(text('''
            UPDATE dbo.ModelConfigs
            SET [Type] = :kind, [JsonData] = :config, [routingData] = :routing
            WHERE [ID] = :id
        '''), {
            'kind': update.type,
            'config': json.dumps(update.jsonData, ensure_ascii=False),
            'routing': json.dumps(update.routingData, ensure_ascii=False),
            'id': stored['ID'],
        })
        db.commit()
        return {'success': True, 'modelNo': modelNo, 'changed': new != current}
    except HTTPException:
        db.rollback()
        raise
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=500, detail='Manual BOM SYNC failed') from error

@router.delete("/{modelNo}")
def delete_model_config(modelNo: str, db: Session = Depends(get_db)):
    try:
        db_model = db.query(DBModelConfig).filter(DBModelConfig.model_no == modelNo).first()
        if not db_model:
            raise HTTPException(status_code=404, detail="Không tìm thấy cấu hình của Model này để xóa!")
        
        # Never remove a model still required by an active WO.
        active_wo = db.execute(text('''
            SELECT TOP 1 WO FROM dbo.Master_WO_Log
            WHERE ModelNO = :model AND [Status] IN (0, 1)
        '''), {'model': modelNo}).first()
        if active_wo:
            raise HTTPException(status_code=409, detail='Cannot delete ModelConfig while active WO exists.')
        old_data = {
            'jsonData': _strict_json_object(db_model.json_data, 'ModelConfigs.JsonData'),
            'routingData': _strict_json_object(db_model.routing_data, 'ModelConfigs.routingData')
        }
        db.execute(text('''
            INSERT INTO dbo.Sys_Config_Change_Log
                (ModelNO, ChangedBy, OldData, NewData, IsAcknowledged)
            VALUES (:model, 'System/Delete', :old, '{}', 0)
        '''), {'model': modelNo, 'old': json.dumps(old_data, ensure_ascii=False)})
        
        db.delete(db_model)
        db.commit()
        
        return {"success": True, "message": f"Đã xóa thành công cấu hình của Model {modelNo}"}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Lỗi Server khi xóa: {str(e)}")