import asyncio
import json
from fastapi import APIRouter, Request, Depends
from sqlalchemy import text, bindparam
from fastapi.responses import StreamingResponse
from app.db.session import SessionLocal

from pydantic import BaseModel
from app.models.legacy.masterWOlog import DBMasterWOLog
from app.schemas.masterWOlog import WorkOrderResponse
from app.models.legacy.DashboardMessage import DBMasterWOMessage
from app.schemas.DashboardMessage import MessageResponse, ClearMessageRequest
from sqlalchemy.orm import Session
from app.schemas.WoValidationResponse import StandardResponse

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ==========================================
# 1. QUẢN LÝ CLIENT CONNECTIONS
# ==========================================
connected_wo_clients = set()      
connected_message_clients = set() 
connected_ecn_clients = set() 
connected_config_clients = set()

# ==========================================
# 2. CÁC LUỒNG TRUY VẤN DB CHẠY NGẦM CŨ
# ==========================================
async def global_wo_poller():
    while True:
        if not connected_wo_clients:
            await asyncio.sleep(3)
            continue
        db = SessionLocal()
        try:
            active_wos = db.query(DBMasterWOLog).filter(DBMasterWOLog.Status.in_([0, 1])).all()
            parsed_wos = [WorkOrderResponse.model_validate(wo).model_dump() for wo in active_wos]
            # MES2 RW SUMMARY: one batched read for live dashboard cards (no N+1).
            # Failure to read optional RW metadata must NOT stop normal WO SSE updates.
            if parsed_wos:
                try:
                    wo_ids = [int(job['WO']) for job in parsed_wos]
                    summaries = {}
                    query_rw = text('''
                        SELECT r.WO, r.RW_Type, r.RW_Status, r.CompletedQty,
                               COALESCE(SUM(i.InputQty), 0) AS InputQty,
                               COUNT(i.BatchID) AS InputBatchCount
                        FROM dbo.MES_ReworkJobs r
                        LEFT JOIN dbo.MES_ReworkInputs i ON i.RW_ID = r.RW_ID
                        WHERE r.WO IN :wo_ids
                        GROUP BY r.WO, r.RW_Type, r.RW_Status, r.CompletedQty
                    ''').bindparams(bindparam('wo_ids', expanding=True))
                    # Keep SQL Server parameter count bounded with large live dashboards.
                    for start in range(0, len(wo_ids), 500):
                        for row in db.execute(query_rw, {'wo_ids': wo_ids[start:start + 500]}).mappings():
                            summaries[int(row['WO'])] = row
                    for job in parsed_wos:
                        rw = summaries.get(int(job['WO']))
                        if rw is not None:
                            job.update({
                                'RW_Type': rw['RW_Type'],
                                'RW_Status': rw['RW_Status'],
                                'RW_InputQty': int(rw['InputQty'] or 0),
                                'RW_CompletedQty': int(rw['CompletedQty'] or 0),
                                'RW_InputBatchCount': int(rw['InputBatchCount'] or 0),
                            })
                except Exception as rw_error:
                    # The base WO list remains available even when RW schema is unavailable.
                    print(f'[WO Poller] Failed loading RW summaries: {rw_error}')
                    for job in parsed_wos:
                        job['RW_SummaryError'] = True
            message = f"data: {json.dumps(parsed_wos)}\n\n"
            for client_queue in list(connected_wo_clients):
                await client_queue.put(message)
        except Exception as e:
            print(f"Lỗi WO Poller: {e}")
        finally:
            db.close()
        await asyncio.sleep(3)

async def global_message_poller():
    while True:
        if not connected_message_clients:
            await asyncio.sleep(3)
            continue
        db = SessionLocal()
        try:
            messages = db.query(DBMasterWOMessage).all()
            parsed_msgs = [MessageResponse.model_validate(m).model_dump() for m in messages]
            payload = f"data: {json.dumps(parsed_msgs)}\n\n"
            for client_queue in list(connected_message_clients):
                await client_queue.put(payload)
        except Exception as e:
            print(f"Lỗi Message Poller: {e}")
        finally:
            db.close()
        await asyncio.sleep(3)

# ==========================================
# 3. DAEMON ECN - XỬ LÝ (THE PROCESSOR)
# ==========================================
async def ecn_processor_daemon():
    """Tiến trình tính toán: Lội ngược dòng BOM và quét ModelConfigs trực tiếp qua DB"""
    while True:
        db = SessionLocal()
        try:
            # ĐÃ FIX: Bao phủ toàn bộ các trường hợp NULL, rỗng '', và mảng rỗng '[]'
            raw_changes = db.execute(text("""
                SELECT LogID, IDBOM 
                FROM IPTH_BOM_Change_Queue 
                WHERE IsProcessed = 0 
                  AND (AffectedModels IS NULL OR AffectedModels = '' OR AffectedModels = '[]')
            """)).fetchall()

            for change in raw_changes:
                log_id = change.LogID
                target_id_bom = change.IDBOM

                query_bom = text("""
                    DECLARE @TargetBaseMaterial NCHAR(30) = (
                        SELECT BaseMaterial FROM IPTH_BOM_LIST WHERE IDBOM = :id_bom
                    );
                    SELECT IDBOM, BaseMaterial, Component, [Level]
                    FROM IPTH_BOM_LIST
                    WHERE BaseMaterial = @TargetBaseMaterial AND IDBOM <= :id_bom
                    ORDER BY IDBOM DESC;
                """)
                bom_result = db.execute(query_bom, {"id_bom": target_id_bom}).fetchall()

                if not bom_result:
                    db.execute(text("UPDATE IPTH_BOM_Change_Queue SET AffectedModels = '[]', IsProcessed = 1 WHERE LogID = :log_id"), {"log_id": log_id})
                    continue

                target_bom = bom_result[0]
                potential_models = set()
                
                if target_bom.BaseMaterial: potential_models.add(target_bom.BaseMaterial.strip())
                if target_bom.Component: potential_models.add(target_bom.Component.strip()) 

                current_search_level = target_bom.Level - 1
                
                for row in bom_result[1:]:
                    if current_search_level < 0: break
                    if row.Level == current_search_level:
                        if row.BaseMaterial: potential_models.add(row.BaseMaterial.strip())
                        if row.Component: potential_models.add(row.Component.strip())
                        current_search_level -= 1

                model_list = list(potential_models)

                # THAY THẾ KHỐI TÍNH TOÁN IMPACTED_MODELS CŨ BẰNG ĐOẠN NÀY:
                impacted_models_dict = {}
                if model_list:
                    query_models = text("SELECT ModelNO FROM ModelConfigs WHERE ModelNO IN :model_list").bindparams(bindparam("model_list", expanding=True))
                    config_result = db.execute(query_models, {"model_list": model_list}).fetchall()
                    # Chuyển list thành dict: {"ModelA": False, "ModelB": False}
                    for row in config_result:
                        impacted_models_dict[row.ModelNO.strip()] = False

                if impacted_models_dict:
                    db.execute(text("""
                        UPDATE IPTH_BOM_Change_Queue 
                        SET AffectedModels = :models, AcknowledgeStatus = 1
                        WHERE LogID = :log_id
                    """), {"models": json.dumps(impacted_models_dict), "log_id": log_id})
                else:
                    db.execute(text("""
                        UPDATE IPTH_BOM_Change_Queue 
                        SET AffectedModels = '{}', IsProcessed = 1, AcknowledgeStatus = 2
                        WHERE LogID = :log_id
                    """), {"log_id": log_id})

            if raw_changes:
                db.commit()

        except Exception as e:
            print(f"Lỗi ECN Processor Daemon: {e}")
            db.rollback()
        finally:
            db.close()
            
        await asyncio.sleep(5)

# ==========================================
# 4. DAEMON ECN - PHÁT SÓNG SSE (THE BROADCASTER)
# ==========================================
async def global_ecn_broadcaster():
    """Tiến trình đẩy ECN qua SSE"""
    while True:
        if not connected_ecn_clients:
            await asyncio.sleep(3)
            continue
        db = SessionLocal()
        try:
            query = text("""
                SELECT LogID, IDBOM, Component, ChangeType, OldData, NewData, AffectedModels 
                FROM IPTH_BOM_Change_Queue 
                WHERE IsProcessed = 0 
                  AND AffectedModels IS NOT NULL 
                  AND AffectedModels != '[]'
            """)
            result = db.execute(query).fetchall()
            
            parsed_ecns = []
            for row in result:
                parsed_ecns.append({
                    "LogID": row.LogID,
                    "IDBOM": row.IDBOM,
                    "Component": row.Component.strip() if row.Component else "",
                    "ChangeType": row.ChangeType,
                    "OldData": json.loads(row.OldData or "{}"),
                    "NewData": json.loads(row.NewData or "{}"),
                    "AffectedModels": json.loads(row.AffectedModels or "[]")
                })
            
            payload = f"data: {json.dumps(parsed_ecns)}\n\n"
            for client_queue in list(connected_ecn_clients):
                await client_queue.put(payload)
                
        except Exception as e:
            print(f"Lỗi ECN Broadcaster: {e}")
        finally:
            db.close()
        await asyncio.sleep(3)


# ==========================================
# 4.5. DAEMON CONFIG CHANGE - PHÁT SÓNG
# ==========================================
async def global_config_broadcaster():
    """Tiến trình đẩy Cảnh báo đổi Config qua SSE"""
    while True:
        if not connected_config_clients:
            await asyncio.sleep(3)
            continue
        db = SessionLocal()
        try:
            # Lấy các thay đổi chưa được ai "Acknowledge"
            query = text("""
                SELECT LogID, ModelNO, ChangedBy, ChangeTime, OldData, NewData 
                FROM Sys_Config_Change_Log 
                WHERE IsAcknowledged = 0
                ORDER BY ChangeTime DESC
            """)
            result = db.execute(query).fetchall()
            
            parsed_logs = []
            for row in result:
                parsed_logs.append({
                    "LogID": row.LogID,
                    "ModelNO": row.ModelNO,
                    "ChangedBy": row.ChangedBy,
                    "ChangeTime": row.ChangeTime.strftime("%Y-%m-%d %H:%M:%S") if row.ChangeTime else "",
                    "OldData": json.loads(row.OldData or "{}"),
                    "NewData": json.loads(row.NewData or "{}")
                })
            
            payload = f"data: {json.dumps(parsed_logs)}\n\n"
            for client_queue in list(connected_config_clients):
                await client_queue.put(payload)
                
        except Exception as e:
            print(f"Lỗi Config Broadcaster: {e}")
        finally:
            db.close()
        await asyncio.sleep(3)

# ==========================================
# 5. CÁC API ĐÓN KHÁCH (FRONTEND CALLS)
# ==========================================
@router.get("/stream")
async def stream_active_workorders(request: Request):
    client_queue = asyncio.Queue()
    connected_wo_clients.add(client_queue)
    async def client_generator():
        try:
            while True:
                if await request.is_disconnected(): break
                yield await client_queue.get()
        except asyncio.CancelledError: pass
        finally: connected_wo_clients.remove(client_queue)
    return StreamingResponse(client_generator(), media_type="text/event-stream")

@router.get("/messages/stream")
async def stream_system_messages(request: Request):
    client_queue = asyncio.Queue()
    connected_message_clients.add(client_queue)
    async def client_generator():
        try:
            while True:
                if await request.is_disconnected(): break
                yield await client_queue.get()
        except asyncio.CancelledError: pass
        finally: connected_message_clients.remove(client_queue)
    return StreamingResponse(client_generator(), media_type="text/event-stream")

@router.get("/ecn/stream")
async def stream_ecn_alerts(request: Request):
    client_queue = asyncio.Queue()
    connected_ecn_clients.add(client_queue)
    async def client_generator():
        try:
            while True:
                if await request.is_disconnected(): break
                yield await client_queue.get()
        except asyncio.CancelledError: pass
        finally: connected_ecn_clients.remove(client_queue)
    return StreamingResponse(client_generator(), media_type="text/event-stream")

@router.post("/clearMessage", response_model=StandardResponse)
async def clear_dashboard_message(request: ClearMessageRequest, db: Session = Depends(get_db)):
    try:
        delete_query = text("DELETE FROM Master_WO_Message WHERE ID = :msg_id")
        result = db.execute(delete_query, {"msg_id": request.MessageID})
        if result.rowcount == 0:
            return StandardResponse(success=False, message="Tin nhắn không tồn tại hoặc đã được xử lý!")
        db.commit()
        return StandardResponse(success=True, message="Đã xóa cảnh báo thành công.")
    except Exception as e:
        db.rollback()
        return StandardResponse(success=False, message=str(e))

class AckECNRequest(BaseModel):
    LogID: int

@router.post("/ecn/acknowledge", response_model=StandardResponse)
async def acknowledge_ecn(request: AckECNRequest, db: Session = Depends(get_db)):
    try:
        # db.execute(text("""
        #     UPDATE IPTH_BOM_Change_Queue 
        #     SET IsProcessed = 1, AcknowledgeStatus = 2 
        #     WHERE LogID = :log_id
        # """), {"log_id": request.LogID})
        db.execute(text("""DELETE FROM IPTH_BOM_Change_Queue WHERE LogID = :log_id"""), {"log_id": request.LogID})
        db.commit()
        return StandardResponse(success=True, message="Đã cập nhật cấu hình Model thành công.")
    except Exception as e:
        db.rollback()
        return StandardResponse(success=False, message=str(e))
    
# --- DÁN XUỐNG DƯỚI CÙNG CỦA FILE ---

class AckECNModelRequest(BaseModel):
    LogID: int
    ModelNO: str

@router.post("/ecn/acknowledge-model", response_model=StandardResponse)
async def acknowledge_ecn_single_model(request: AckECNModelRequest, db: Session = Depends(get_db)):
    """API xác nhận đã xử lý xong 1 model cụ thể trong ECN. Tự động đóng ECN nếu tất cả đều xong."""
    try:
        row = db.execute(text("SELECT AffectedModels FROM IPTH_BOM_Change_Queue WHERE LogID = :log_id"), {"log_id": request.LogID}).fetchone()
        if not row or not row.AffectedModels:
            return StandardResponse(success=False, message="Không tìm thấy ECN này.")
            
        affected_data = json.loads(row.AffectedModels)
        
        # Tương thích ngược: Nếu vô tình nó là list, ép nó thành dict
        if isinstance(affected_data, list):
            affected_data = {k: False for k in affected_data}
            
        # Đánh dấu model là True (Đã click)
        if request.ModelNO in affected_data:
            affected_data[request.ModelNO] = True
            
        # Kiểm tra xem tất cả các Model đã được xử lý chưa
        all_done = all(status == True for status in affected_data.values())
        
        if all_done:
            db.execute(text("""
                UPDATE IPTH_BOM_Change_Queue 
                SET AffectedModels = :models, IsProcessed = 1, AcknowledgeStatus = 2
                WHERE LogID = :log_id
            """), {"models": json.dumps(affected_data), "log_id": request.LogID})
        else:
            db.execute(text("""
                UPDATE IPTH_BOM_Change_Queue 
                SET AffectedModels = :models
                WHERE LogID = :log_id
            """), {"models": json.dumps(affected_data), "log_id": request.LogID})
            
        db.commit()
        return StandardResponse(success=True, message="Đã cập nhật trạng thái ECN cho Model.")
    except Exception as e:
        db.rollback()
        return StandardResponse(success=False, message=str(e))
    


@router.get("/config-changes/stream")
async def stream_config_alerts(request: Request):
    client_queue = asyncio.Queue()
    connected_config_clients.add(client_queue)
    async def client_generator():
        try:
            while True:
                if await request.is_disconnected(): break
                yield await client_queue.get()
        except asyncio.CancelledError: pass
        finally: connected_config_clients.remove(client_queue)
    return StreamingResponse(client_generator(), media_type="text/event-stream")

class AckConfigRequest(BaseModel):
    LogID: int

@router.post("/config-changes/acknowledge", response_model=StandardResponse)
async def acknowledge_config_change(request: AckConfigRequest, db: Session = Depends(get_db)):
    try:
        db.execute(text("UPDATE Sys_Config_Change_Log SET IsAcknowledged = 1 WHERE LogID = :log_id"), {"log_id": request.LogID})
        db.commit()
        return StandardResponse(success=True, message="Đã xác nhận xem thay đổi.")
    except Exception as e:
        db.rollback()
        return StandardResponse(success=False, message=str(e))