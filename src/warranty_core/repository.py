from typing import Dict, List, Optional
from datetime import date
from .domain_models import (
    User,
    Customer,
    Device,
    WarrantyTicket,
    WarrantyAssessment,
    SparePart,
    PartAllocation,
    PartTransaction,
    HandoverSession
)

class InMemoryRepository:
    def __init__(self):
        self.users: Dict[str, User] = {}
        self.customers: Dict[str, Customer] = {}
        self.devices: Dict[str, Device] = {}
        self.tickets: Dict[str, WarrantyTicket] = {}
        self.assessments: Dict[str, WarrantyAssessment] = {}
        self.parts: Dict[str, SparePart] = {}
        self.allocations: Dict[str, PartAllocation] = {}
        self.transactions: List[PartTransaction] = []
        self.handovers: Dict[str, HandoverSession] = {}
        self.part_usage_logs: List[dict] = []
        self.return_checks: List[dict] = []
        self.cancellations: List[dict] = []
        self.sla_email_logs: List[dict] = []
        self._daily_ticket_counters: Dict[date, int] = {}

    def get_next_daily_ticket_number(self, target_date: date) -> int:
        current = self._daily_ticket_counters.get(target_date, 0)
        nxt = current + 1
        self._daily_ticket_counters[target_date] = nxt
        return nxt

    def find_user_by_username(self, username: str) -> Optional[User]:
        for user in self.users.values():
            if user.username == username:
                return user
        return None

    def find_ticket_by_id(self, ticket_id: str) -> Optional[WarrantyTicket]:
        return self.tickets.get(ticket_id)

    def find_tickets(
        self,
        ticket_id: Optional[str] = None,
        contact_query: Optional[str] = None,
        serial_number: Optional[str] = None,
    ) -> List[WarrantyTicket]:
        results = []
        for ticket in self.tickets.values():
            if ticket_id and ticket_id.lower() in ticket.ticket_id.lower():
                results.append(ticket)
                continue
            device = self.get_device(ticket.device_id) if serial_number else None
            if serial_number and device and serial_number.lower() in device.serial_number.lower():
                results.append(ticket)
                continue
            customer = self.get_customer(ticket.customer_id) if contact_query else None
            if contact_query and customer and (
                contact_query.lower() in customer.phone_number.lower()
                or contact_query.lower() in customer.full_name.lower()
            ):
                results.append(ticket)
                continue
            if not ticket_id and not contact_query and not serial_number:
                results.append(ticket)
        return results

    def save_new_ticket(self, ticket: WarrantyTicket, admin_user_id: str) -> None:
        self.tickets[ticket.ticket_id] = ticket

    def get_device(self, device_id: str) -> Optional[Device]:
        return self.devices.get(device_id)

    def find_device_by_serial(self, serial: str) -> Optional[Device]:
        for d in self.devices.values():
            if d.serial_number == serial:
                return d
        return None

    def find_part_by_code(self, code: str) -> Optional[SparePart]:
        for p in self.parts.values():
            if p.part_code == code:
                return p
        return None

    def get_allocations_for_ticket(
        self,
        ticket_id: str,
        for_update: bool = False,
    ) -> List[PartAllocation]:
        return [a for a in self.allocations.values() if a.ticket_id == ticket_id]

    def get_pending_handover_for_ticket(self, ticket_id: str) -> Optional[HandoverSession]:
        from .enums import HandoverStatus
        for h in self.handovers.values():
            if h.ticket_id == ticket_id and h.status == HandoverStatus.PENDING:
                return h
        return None

    def get_user(self, user_id: str):
        return self.users.get(user_id)

    def get_customer(self, customer_id: str):
        return self.customers.get(customer_id)

    def list_users(self):
        return list(self.users.values())

    def list_devices(self):
        return list(self.devices.values())

    def list_tickets(self):
        return list(self.tickets.values())

    def list_assessments(self):
        return list(self.assessments.values())

    def save_assessment(self, assessment, assessed_by_user_id: str) -> None:
        self.assessments[assessment.ticket_id] = assessment

    def save_ticket(self, ticket) -> None:
        self.tickets[ticket.ticket_id] = ticket

    def lock_ticket(self, ticket_id: str):
        return self.find_ticket_by_id(ticket_id)

    def get_part(self, part_id: str, for_update: bool = False):
        return self.parts.get(part_id)

    def list_parts(self):
        return list(self.parts.values())

    def save_part(self, part) -> None:
        self.parts[part.part_id] = part

    def save_transaction(self, transaction) -> None:
        self.transactions.append(transaction)

    def save_allocation(self, allocation) -> None:
        self.allocations[allocation.allocation_id] = allocation

    def get_handover(self, session_id: str, for_update: bool = False):
        return self.handovers.get(session_id)

    def save_handover(self, session) -> None:
        self.handovers[session.session_id] = session

    def save_part_usage_log(
        self,
        allocation_id: str,
        technician_id: str,
        used_quantity: int,
        notes: Optional[str] = None,
    ) -> None:
        self.part_usage_logs.append({
            "allocation_id": allocation_id,
            "technician_id": technician_id,
            "used_quantity": used_quantity,
            "notes": notes,
        })

    def save_return_check(self, **check) -> None:
        self.return_checks.append(check)

    def save_cancellation(self, **cancellation) -> None:
        self.cancellations.append(cancellation)

    def save_sla_email_log(
        self,
        *,
        report_date,
        recipient: str,
        subject: str,
        body_text: str,
        total_red_alert: int,
        total_attention: int,
        send_status: str,
        error_message: Optional[str],
        generated_at,
        sent_at,
        items: List[dict],
    ) -> None:
        attempt_number = 1 + sum(
            log["report_date"] == report_date and log["recipient"] == recipient
            for log in self.sla_email_logs
        )
        self.sla_email_logs.append({
            "report_date": report_date,
            "recipient": recipient,
            "subject": subject,
            "body_text": body_text,
            "total_red_alert": total_red_alert,
            "total_attention": total_attention,
            "send_status": send_status,
            "attempt_number": attempt_number,
            "error_message": error_message,
            "generated_at": generated_at,
            "sent_at": sent_at,
            "items": list(items),
        })
