from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional
import json
from pydantic import BaseModel
from sqlalchemy import text
from app.db.session import SessionLocal
from app.models.legacy.modelconfigs import DBModelConfig
from app.schemas.modelconfigs import ModelResponse, ModelCreate, ModelUpdate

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


# --- KHÔI PHỤC LẠI ENDPOINT DELETE ---
@router.delete("/{modelNo}")
def delete_model_config(modelNo: str, db: Session = Depends(get_db)):
    try:
        db_model = db.query(DBModelConfig).filter(DBModelConfig.model_no == modelNo).first()
        if not db_model:
            raise HTTPException(status_code=404, detail="Không tìm thấy cấu hình của Model này để xóa!")
        
        # (Tùy chọn) Bạn có thể ghi thêm log Xóa vào Sys_Config_Change_Log ở đây nếu muốn
        log_query = text("INSERT INTO Sys_Config_Change_Log (ModelNO, ChangedBy, OldData, NewData, IsAcknowledged) VALUES (:model, 'System', :old, '{}', 0)")
        db.execute(log_query, {"model": modelNo, "old": db_model.json_data})
        
        db.delete(db_model)
        db.commit()
        
        return {"success": True, "message": f"Đã xóa thành công cấu hình của Model {modelNo}"}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Lỗi Server khi xóa: {str(e)}")