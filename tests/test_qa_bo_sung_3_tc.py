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

def test_TKT_06_reject_without_return_confirmation_then_cancel(ticket_service, repo):
    ticket = _create_sample_ticket(ticket_service, "SEC_TKT_06", "Cancel pre-repair check")
    with pytest.raises((TicketServiceError, ValueError)):
        ticket_service.cancel_ticket_pre_repair(
            admin_user_id="USR_ADMIN_01",
            ticket_id=ticket.ticket_id,
            cancellation_reason="Customer changed mind",
            device_returned_to_customer=False,
        )
    assert repo.find_ticket_by_id(ticket.ticket_id).status == TicketStatus.RECEIVED

    cancelled = ticket_service.cancel_ticket_pre_repair(
        admin_user_id="USR_ADMIN_01",
        ticket_id=ticket.ticket_id,
        cancellation_reason="Customer changed mind",
        device_returned_to_customer=True,
    )
    assert cancelled.status == TicketStatus.CANCELLED
    assert cancelled.cancellation_reason is not None

def test_WAR_01_reject_exchange_without_replacement_serial_then_approve(ticket_service, warranty_service):
    ticket = _create_sample_ticket(ticket_service, "SEC_WAR_01", "Defect within 3 days")
    with pytest.raises((WarrantyServiceError, ValueError)):
        warranty_service.evaluate_and_record_policy(
            admin_user_id="USR_ADMIN_01",
            ticket_id=ticket.ticket_id,
            purchase_date=date(2026, 11, 22),
            incident_date=date(2026, 11, 24),
            is_warranty_valid=True,
            defect_origin=DefectOrigin.MANUFACTURER,
            customer_agreed=True,
            replacement_device_serial=None,
        )

    assessment = warranty_service.evaluate_and_record_policy(
        admin_user_id="USR_ADMIN_01",
        ticket_id=ticket.ticket_id,
        purchase_date=date(2026, 11, 22),
        incident_date=date(2026, 11, 24),
        is_warranty_valid=True,
        defect_origin=DefectOrigin.MANUFACTURER,
        customer_agreed=True,
        replacement_device_serial="SN-NEW-001",
    )
    assert assessment.eligibility == WarrantyEligibility.ELIGIBLE
    assert assessment.resolution == WarrantyResolution.ONE_TO_ONE_EXCHANGE

def test_WAR_03_reject_paid_repair_without_agreement_then_approve(ticket_service, warranty_service, repo):
    ticket = _create_sample_ticket(ticket_service, "SEC_WAR_03", "User damage paid repair")
    with pytest.raises((WarrantyServiceError, ValueError)):
        warranty_service.evaluate_and_record_policy(
            admin_user_id="USR_ADMIN_01",
            ticket_id=ticket.ticket_id,
            purchase_date=date(2025, 1, 1),
            incident_date=date(2026, 11, 24),
            is_warranty_valid=True,
            defect_origin=DefectOrigin.USER_DAMAGE,
            customer_agreed=False,
        )

    assessment = warranty_service.evaluate_and_record_policy(
        admin_user_id="USR_ADMIN_01",
        ticket_id=ticket.ticket_id,
        purchase_date=date(2025, 1, 1),
        incident_date=date(2026, 11, 24),
        is_warranty_valid=True,
        defect_origin=DefectOrigin.USER_DAMAGE,
        customer_agreed=True,
    )
    assert assessment.resolution == WarrantyResolution.PAID_REPAIR
    assert repo.find_ticket_by_id(ticket.ticket_id).status == TicketStatus.PENDING_ASSIGNMENT
