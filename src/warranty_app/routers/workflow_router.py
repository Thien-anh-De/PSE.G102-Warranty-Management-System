from fastapi import APIRouter, Depends, HTTPException

from src.warranty_app.dependencies import BusinessServices, get_business_services
from src.warranty_app.schemas.workflow_schema import (
    AllocatePartRequest,
    HandoverDecisionRequest,
    HandoverRequest,
    ImportStockRequest,
    RecordPartUsageRequest,
    RegisterPartRequest,
    RepairStatusRequest,
    RepairWorkLogRequest,
    SlaDispatchRequest,
    TechnicianAssignmentRequest,
    WarrantyAssessmentRequest,
)
from src.warranty_app.routers.ticket_router import to_ticket_response
from src.warranty_core import (
    InventoryServiceError,
    RepairServiceError,
    TicketServiceError,
    UserRole,
    WarrantyServiceError,
)


router = APIRouter(prefix="/workflow", tags=["Warranty Workflow"])


@router.post("/warranty/assessments")
def assess_warranty(
    payload: WarrantyAssessmentRequest,
    services: BusinessServices = Depends(get_business_services),
):
    try:
        return services.warranty.evaluate_and_record_policy(**payload.model_dump())
    except WarrantyServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/repair/assignments")
def assign_technician(
    payload: TechnicianAssignmentRequest,
    services: BusinessServices = Depends(get_business_services),
):
    try:
        ticket = services.repair.assign_technician(**payload.model_dump())
        return to_ticket_response(ticket)
    except RepairServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/repair/status")
def update_repair_status(
    payload: RepairStatusRequest,
    services: BusinessServices = Depends(get_business_services),
):
    try:
        ticket = services.repair.update_repair_status(**payload.model_dump())
        return to_ticket_response(ticket)
    except RepairServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/repair/work-logs")
def add_repair_work_log(
    payload: RepairWorkLogRequest,
    services: BusinessServices = Depends(get_business_services),
):
    try:
        return services.repair.add_work_log(**payload.model_dump())
    except RepairServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/repair/handovers")
def initiate_handover(
    payload: HandoverRequest,
    services: BusinessServices = Depends(get_business_services),
):
    try:
        return services.repair.initiate_handover(**payload.model_dump())
    except RepairServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/repair/handovers/{session_id}/responses")
def respond_to_handover(
    session_id: str,
    payload: HandoverDecisionRequest,
    services: BusinessServices = Depends(get_business_services),
):
    try:
        return services.repair.respond_to_handover(
            session_id=session_id,
            **payload.model_dump(),
        )
    except RepairServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/inventory/parts")
def register_part(
    payload: RegisterPartRequest,
    services: BusinessServices = Depends(get_business_services),
):
    try:
        return services.inventory.register_part(**payload.model_dump())
    except InventoryServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/inventory/parts/{part_id}/imports")
def import_stock(
    part_id: str,
    payload: ImportStockRequest,
    services: BusinessServices = Depends(get_business_services),
):
    try:
        return services.inventory.import_stock(
            part_id=part_id,
            **payload.model_dump(),
        )
    except InventoryServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/inventory/allocations")
def allocate_part(
    payload: AllocatePartRequest,
    services: BusinessServices = Depends(get_business_services),
):
    try:
        return services.inventory.allocate_part_to_ticket(**payload.model_dump())
    except InventoryServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/inventory/usages")
def record_part_usage(
    payload: RecordPartUsageRequest,
    services: BusinessServices = Depends(get_business_services),
):
    try:
        return services.inventory.record_part_usage(**payload.model_dump())
    except InventoryServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/inventory/parts/low-stock")
def list_low_stock_parts(
    services: BusinessServices = Depends(get_business_services),
):
    return services.inventory.get_low_stock_parts()


@router.get("/sla/report")
def get_sla_report(
    services: BusinessServices = Depends(get_business_services),
):
    return services.sla.build_daily_0800_sla_report()


@router.post("/sla/dispatch")
def dispatch_sla_report(
    payload: SlaDispatchRequest,
    services: BusinessServices = Depends(get_business_services),
):
    admin = services.repository.get_user(payload.admin_user_id)
    if not admin or not admin.is_active or admin.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Chỉ Admin được gửi báo cáo SLA.")
    sent = services.sla.dispatch_daily_0800_email(payload.admin_recipient_email)
    return {"sent": sent}
