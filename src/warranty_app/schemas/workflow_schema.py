from datetime import date
from typing import Optional

from pydantic import BaseModel, Field

from src.warranty_core import DefectOrigin, TicketStatus


class WarrantyAssessmentRequest(BaseModel):
    admin_user_id: str
    ticket_id: str
    purchase_date: date
    incident_date: date
    is_warranty_valid: bool
    defect_origin: DefectOrigin
    customer_agreed: bool
    replacement_device_serial: Optional[str] = None


class TechnicianAssignmentRequest(BaseModel):
    admin_user_id: str
    ticket_id: str
    technician_user_id: str


class RepairStatusRequest(BaseModel):
    technician_user_id: str
    ticket_id: str
    new_status: TicketStatus
    reason: str = Field(min_length=1)
    diagnosis_findings: str = ""
    actions_performed: str = Field(min_length=1)
    pending_tasks: str = ""


class RepairWorkLogRequest(BaseModel):
    technician_user_id: str
    ticket_id: str
    diagnosis_findings: str = ""
    actions_performed: str = Field(min_length=1)
    pending_tasks: str = ""


class HandoverRequest(BaseModel):
    admin_user_id: str
    ticket_id: str
    target_technician_id: str
    reason: str = Field(min_length=1)
    is_previous_technician_absent: bool = False
    missing_info_notes: Optional[str] = None


class HandoverDecisionRequest(BaseModel):
    target_technician_id: str
    accept: bool
    rejection_reason: Optional[str] = None


class RegisterPartRequest(BaseModel):
    admin_user_id: str
    part_code: str = Field(min_length=1)
    part_name: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    initial_stock: int = Field(ge=0)
    minimum_threshold: int = Field(ge=0)


class ImportStockRequest(BaseModel):
    admin_user_id: str
    quantity: int = Field(gt=0)
    reference_doc: str = Field(min_length=1)


class AllocatePartRequest(BaseModel):
    admin_user_id: str
    ticket_id: str
    part_id: str
    quantity: int = Field(gt=0)
    note: str = ""


class RecordPartUsageRequest(BaseModel):
    technician_user_id: str
    ticket_id: str
    part_id: str
    used_quantity: int = Field(gt=0)


class SlaDispatchRequest(BaseModel):
    admin_user_id: str
    admin_recipient_email: str = Field(min_length=3)
