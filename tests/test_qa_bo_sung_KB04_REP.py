import pytest
from datetime import date
from src.warranty_core import (
    DefectOrigin,
    IntakeType,
    SignedPartItem,
    TicketStatus,
    TicketServiceError,
    WarrantyEligibility,
    WarrantyResolution,
    WarrantyServiceError,
)

def _create_sample_ticket(ticket_service, secret_code: str, issue: str):
    signed_parts = [
        SignedPartItem(part_name="RAM DDR5 16GB", signature_mark="SIG_1"),
    ]
    return ticket_service.create_ticket(
        admin_user_id="USR_ADMIN_01",
        customer_id="CUST_001",
        device_id="DEV_001",
        intake_type=IntakeType.HOLD_FOR_REPAIR,
        promised_return_date=date(2026, 11, 28),
        reported_issue=issue,
        initial_condition="Minor scratches on bottom chassis",
        accessories_included="Power adapter 130W",
        plain_secret_code=secret_code,
        signed_parts=signed_parts,
        customer_signature_confirmed=True,
    )

def _prepare_ticket_for_repair(ticket_service, warranty_service, secret_code: str, issue: str):
    ticket = _create_sample_ticket(ticket_service, secret_code, issue)
    warranty_service.evaluate_and_record_policy(
        admin_user_id="USR_ADMIN_01",
        ticket_id=ticket.ticket_id,
        purchase_date=date(2026, 6, 1),
        incident_date=date(2026, 11, 24),
        is_warranty_valid=True,
        defect_origin=DefectOrigin.MANUFACTURER,
        customer_agreed=True,
    )
    return ticket

def test_REP_01_assign_technician_reject_non_admin_then_assign(
    ticket_service, warranty_service, repair_service, repo
):
    ticket = _prepare_ticket_for_repair(
        ticket_service, warranty_service, "SEC_REP_01", "Assign technician check"
    )
    with pytest.raises(Exception):
        repair_service.assign_technician(
            admin_user_id="USR_TECH_01",
            ticket_id=ticket.ticket_id,
            technician_user_id="USR_TECH_01",
        )
    assigned = repair_service.assign_technician(
        admin_user_id="USR_ADMIN_01",
        ticket_id=ticket.ticket_id,
        technician_user_id="USR_TECH_01",
    )
    assert assigned.current_technician_id == "USR_TECH_01"
    assert repo.find_ticket_by_id(ticket.ticket_id).current_technician_id == "USR_TECH_01"

def test_REP_02_update_repair_status_reject_empty_reason_then_update(
    ticket_service, warranty_service, repair_service
):
    ticket = _prepare_ticket_for_repair(
        ticket_service, warranty_service, "SEC_REP_02", "Repair status transition check"
    )
    repair_service.assign_technician(
        admin_user_id="USR_ADMIN_01",
        ticket_id=ticket.ticket_id,
        technician_user_id="USR_TECH_01",
    )
    with pytest.raises(Exception):
        repair_service.update_repair_status(
            technician_user_id="USR_TECH_01",
            ticket_id=ticket.ticket_id,
            new_status=TicketStatus.UNDER_REPAIR,
            reason="",
            diagnosis_findings="",
            actions_performed="",
            pending_tasks="",
        )
    updated = repair_service.update_repair_status(
        technician_user_id="USR_TECH_01",
        ticket_id=ticket.ticket_id,
        new_status=TicketStatus.UNDER_REPAIR,
        reason="Confirmed hardware fault",
        diagnosis_findings="Cooling fan bearing worn",
        actions_performed="Started replacement preparation",
        pending_tasks="Verify temperature after replacement",
    )
    assert updated.status == TicketStatus.UNDER_REPAIR

def test_REP_03_initiate_handover_reject_duplicate_pending(
    ticket_service, warranty_service, repair_service
):
    ticket = _prepare_ticket_for_repair(
        ticket_service, warranty_service, "SEC_REP_03", "Handover creation check"
    )
    repair_service.assign_technician(
        admin_user_id="USR_ADMIN_01",
        ticket_id=ticket.ticket_id,
        technician_user_id="USR_TECH_01",
    )
    session = repair_service.initiate_handover(
        admin_user_id="USR_ADMIN_01",
        ticket_id=ticket.ticket_id,
        target_technician_id="USR_TECH_02",
        reason="Reassign to specialist technician",
    )
    assert session.session_id is not None
    with pytest.raises(Exception):
        repair_service.initiate_handover(
            admin_user_id="USR_ADMIN_01",
            ticket_id=ticket.ticket_id,
            target_technician_id="USR_TECH_02",
            reason="Duplicate pending handover",
        )

def test_REP_04_respond_handover_reject_missing_reason_then_reject_with_reason(
    ticket_service, warranty_service, repair_service
):
    ticket = _prepare_ticket_for_repair(
        ticket_service, warranty_service, "SEC_REP_04", "Handover response check"
    )
    repair_service.assign_technician(
        admin_user_id="USR_ADMIN_01",
        ticket_id=ticket.ticket_id,
        technician_user_id="USR_TECH_01",
    )
    session = repair_service.initiate_handover(
        admin_user_id="USR_ADMIN_01",
        ticket_id=ticket.ticket_id,
        target_technician_id="USR_TECH_02",
        reason="Handover for repair",
    )
    with pytest.raises(Exception):
        repair_service.respond_to_handover(
            target_technician_id="USR_TECH_02",
            session_id=session.session_id,
            accept=False,
            rejection_reason="",
        )
    responded = repair_service.respond_to_handover(
        target_technician_id="USR_TECH_02",
        session_id=session.session_id,
        accept=False,
        rejection_reason="Current workload is full",
    )
    assert responded.status is not None
