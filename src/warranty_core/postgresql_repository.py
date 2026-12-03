
from datetime import date

from .domain_models import (
    User,
    Customer,
    Device,
    WarrantyTicket,
    WarrantyAssessment,
    RepairWorkLog,
    HandoverSession,
    SparePart,
    PartAllocation,
    PartTransaction,
    SignedPartItem,
    StatusChangeLog
)

from .enums import (
    UserRole,
    TicketStatus,
    IntakeType,
    DefectOrigin,
    WarrantyEligibility,
    WarrantyResolution,
    HandoverStatus,
    TransactionType
)


class PostgreSQLRepository:

    def __init__(self, connection):
        self.conn = connection

    # =====================================
    # USER
    # =====================================

    def get_user(self, user_id):

        row = self.conn.execute("""
            SELECT
                user_id,
                username,
                password_hash,
                full_name,
                role,
                is_active
            FROM users
            WHERE user_id = %s
        """, (user_id,)).fetchone()

        if not row:
            return None

        return User(
            user_id=row["user_id"],
            username=row["username"],
            password_hash=row["password_hash"],
            full_name=row["full_name"],
            role=UserRole(row["role"]),
            is_active=row["is_active"],
        )

    # =====================================
    # CUSTOMER
    # =====================================

    def get_customer(self, customer_id):

        row = self.conn.execute("""
            SELECT
                customer_id,
                full_name,
                phone_number,
                email,
                address
            FROM customers
            WHERE customer_id = %s
        """, (customer_id,)).fetchone()

        return Customer(**row) if row else None

    # =====================================
    # DEVICE
    # =====================================

    def get_device(self, device_id):

        row = self.conn.execute("""
            SELECT
                device_id,
                serial_number,
                model_name,
                brand,
                purchase_date
            FROM devices
            WHERE device_id = %s
        """, (device_id,)).fetchone()

        return Device(**row) if row else None

    # =====================================
    # TICKET NUMBER
    # =====================================

    def get_next_daily_ticket_number(
        self,
        target_date: date
    ) -> int:

        row = self.conn.execute("""
            SELECT fn_generate_ticket_id(%s)
                AS ticket_id
        """, (target_date,)).fetchone()

        ticket_id = row["ticket_id"]

        return int(ticket_id.rsplit("_", 1)[1])

    # =====================================
    # CREATE WARRANTY TICKET
    # =====================================

    def save_new_ticket(
        self,
        ticket: WarrantyTicket,
        admin_user_id: str
    ):

        admin = self.get_user(admin_user_id)
        customer = self.get_customer(ticket.customer_id)

        if not admin or not admin.is_active:
            raise ValueError("Invalid or inactive user")

        if admin.role != UserRole.ADMIN:
            raise ValueError("Only Admin can create tickets")

        if not customer:
            raise ValueError("Customer does not exist")

        if ticket.status != TicketStatus.RECEIVED:
            raise ValueError("Invalid initial ticket status")

        if ticket.intake_type == IntakeType.HOLD_FOR_REPAIR:
            if not ticket.signed_parts:
                raise ValueError("Signed components required")

            if not ticket.customer_intake_signature_confirmed:
                raise ValueError("Customer signature required")

        self.conn.execute("""
            INSERT INTO warranty_tickets (
                ticket_id,
                customer_id,
                device_id,
                created_by_user_id,
                contact_name,
                contact_phone,
                intake_type,
                promised_return_date,
                reported_issue,
                initial_condition,
                accessories_included,
                status,
                tracking_code_hash,
                current_technician_id,
                customer_signature_confirmed,
                final_return_confirmed,
                return_notes,
                cancellation_reason,
                created_at
            )
            VALUES (
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s
            )
        """, (
            ticket.ticket_id,
            ticket.customer_id,
            ticket.device_id,
            admin_user_id,
            customer.full_name,
            customer.phone_number,
            ticket.intake_type.value,
            ticket.promised_return_date,
            ticket.reported_issue,
            ticket.initial_condition,
            ticket.accessories_included,
            ticket.status.value,
            ticket.tracking_code_hash,
            ticket.current_technician_id,
            ticket.customer_intake_signature_confirmed,
            ticket.final_return_confirmed,
            ticket.return_notes,
            ticket.cancellation_reason,
            ticket.created_at
        ))

        # Save signed components

        for part in ticket.signed_parts:

            self.conn.execute("""
                INSERT INTO signed_components (
                    ticket_id,
                    part_name,
                    signature_mark,
                    notes
                )
                VALUES (%s, %s, %s, %s)
            """, (
                ticket.ticket_id,
                part.part_name,
                part.signature_mark,
                part.notes
            ))

        # Save ticket status history

        for log in ticket.status_history:

            self.conn.execute("""
                INSERT INTO ticket_status_history (
                    log_id,
                    ticket_id,
                    from_status,
                    to_status,
                    changed_by_user_id,
                    changed_at,
                    reason
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (
                log.log_id,
                log.ticket_id,
                log.from_status.value
                    if log.from_status else None,
                log.to_status.value,
                log.changed_by_user_id,
                log.changed_at,
                log.reason
            ))

        return ticket

    # =====================================
    # FIND WARRANTY TICKET
    # =====================================

    def find_ticket_by_id(self, ticket_id):

        row = self.conn.execute("""
            SELECT
                ticket_id,
                customer_id,
                device_id,
                intake_type,
                promised_return_date,
                reported_issue,
                initial_condition,
                accessories_included,
                status,
                tracking_code_hash,
                created_at,
                current_technician_id,
                customer_signature_confirmed
                    AS customer_intake_signature_confirmed,
                final_return_confirmed,
                return_notes,
                cancellation_reason

            FROM warranty_tickets
            WHERE ticket_id = %s

        """, (ticket_id,)).fetchone()

        if not row:
            return None

        row["status"] = TicketStatus(row["status"])

        row["intake_type"] = IntakeType(
            row["intake_type"]
        )

        ticket = WarrantyTicket(**row)

        # Load signed components

        parts = self.conn.execute("""
            SELECT
                part_name,
                signature_mark,
                notes
            FROM signed_components
            WHERE ticket_id = %s
            ORDER BY component_id
        """, (ticket_id,)).fetchall()

        ticket.signed_parts = [
            SignedPartItem(**part)
            for part in parts
        ]

        # Load status history

        logs = self.conn.execute("""
            SELECT
                log_id,
                ticket_id,
                from_status,
                to_status,
                changed_by_user_id,
                changed_at,
                reason
            FROM ticket_status_history
            WHERE ticket_id = %s
            ORDER BY changed_at, log_id
        """, (ticket_id,)).fetchall()

        for log in logs:

            log["from_status"] = (
                TicketStatus(log["from_status"])
                if log["from_status"] else None
            )

            log["to_status"] = TicketStatus(
                log["to_status"]
            )

            ticket.status_history.append(
                StatusChangeLog(**log)
            )

        work_logs = self.conn.execute("""
            SELECT
                work_log_id AS log_id,
                ticket_id,
                technician_id,
                created_at,
                diagnosis_findings,
                actions_performed,
                pending_tasks,
                used_parts_summary
            FROM repair_work_logs
            WHERE ticket_id = %s
            ORDER BY created_at, work_log_id
        """, (ticket_id,)).fetchall()
        ticket.work_logs = [RepairWorkLog(**work_log) for work_log in work_logs]

        return ticket

    def find_tickets(
        self,
        ticket_id=None,
        contact_query=None,
        serial_number=None
    ):

        conditions = []
        params = []

        if ticket_id:
            conditions.append("""
                strpos(
                    lower(t.ticket_id),
                    lower(%s)
                ) > 0
            """)
            params.append(ticket_id)

        if contact_query:
            conditions.append("""
                (
                    strpos(lower(t.contact_name),
                           lower(%s)) > 0
                    OR
                    strpos(lower(t.contact_phone),
                           lower(%s)) > 0
                )
            """)
            params.extend([
                contact_query,
                contact_query
            ])

        if serial_number:
            conditions.append("""
                strpos(
                    lower(coalesce(d.serial_number, '')),
                    lower(%s)
                ) > 0
            """)
            params.append(serial_number)

        sql = """
            SELECT t.ticket_id
            FROM warranty_tickets t
            JOIN devices d
                ON t.device_id = d.device_id
        """

        if conditions:
            sql += " WHERE " + " OR ".join(conditions)

        sql += " ORDER BY t.created_at DESC, t.ticket_id"

        rows = self.conn.execute(
            sql,
            tuple(params)
        ).fetchall()

        return [
            self.find_ticket_by_id(row["ticket_id"])
            for row in rows
        ]

    def list_users(self):
        rows = self.conn.execute("""
            SELECT user_id, username, password_hash, full_name, role, is_active
            FROM users
            ORDER BY user_id
        """).fetchall()

        return [
            User(
                user_id=r["user_id"],
                username=r["username"],
                password_hash=r["password_hash"],
                full_name=r["full_name"],
                role=UserRole(r["role"]),
                is_active=r["is_active"],
            )
            for r in rows
        ]

    def list_devices(self):
        rows = self.conn.execute("""
            SELECT device_id, serial_number, model_name, brand, purchase_date
            FROM devices
            ORDER BY device_id
        """).fetchall()

        return [Device(**r) for r in rows]

    def list_tickets(self):
        rows = self.conn.execute("""
            SELECT
                ticket_id,
                customer_id,
                device_id,
                intake_type,
                promised_return_date,
                reported_issue,
                initial_condition,
                accessories_included,
                status,
                tracking_code_hash,
                created_at,
                current_technician_id,
                customer_signature_confirmed
                    AS customer_intake_signature_confirmed,
                final_return_confirmed,
                return_notes,
                cancellation_reason
            FROM warranty_tickets
            ORDER BY created_at, ticket_id
        """).fetchall()

        tickets = {}
        for row in rows:
            row["status"] = TicketStatus(row["status"])
            row["intake_type"] = IntakeType(row["intake_type"])
            ticket = WarrantyTicket(**row)
            tickets[ticket.ticket_id] = ticket

        if not tickets:
            return []

        ticket_ids = tuple(tickets)
        parts = self.conn.execute("""
            SELECT ticket_id, part_name, signature_mark, notes
            FROM signed_components
            WHERE ticket_id = ANY(%s)
            ORDER BY ticket_id, component_id
        """, (list(ticket_ids),)).fetchall()
        for part in parts:
            ticket_id = part.pop("ticket_id")
            tickets[ticket_id].signed_parts.append(SignedPartItem(**part))

        logs = self.conn.execute("""
            SELECT
                log_id, ticket_id, from_status, to_status,
                changed_by_user_id, changed_at, reason
            FROM ticket_status_history
            WHERE ticket_id = ANY(%s)
            ORDER BY ticket_id, changed_at, log_id
        """, (list(ticket_ids),)).fetchall()
        for log in logs:
            log["from_status"] = (
                TicketStatus(log["from_status"])
                if log["from_status"] else None
            )
            log["to_status"] = TicketStatus(log["to_status"])
            ticket_id = log["ticket_id"]
            tickets[ticket_id].status_history.append(StatusChangeLog(**log))

        work_logs = self.conn.execute("""
            SELECT
                work_log_id AS log_id,
                ticket_id,
                technician_id,
                created_at,
                diagnosis_findings,
                actions_performed,
                pending_tasks,
                used_parts_summary
            FROM repair_work_logs
            WHERE ticket_id = ANY(%s)
            ORDER BY ticket_id, created_at, work_log_id
        """, (list(ticket_ids),)).fetchall()
        for work_log in work_logs:
            ticket_id = work_log["ticket_id"]
            tickets[ticket_id].work_logs.append(RepairWorkLog(**work_log))

        return list(tickets.values())

    def list_assessments(self):
        rows = self.conn.execute("""
            SELECT
                assessment_id,
                ticket_id,
                purchase_date,
                incident_date,
                is_warranty_valid,
                defect_origin,
                eligibility,
                resolution,
                customer_agreed,
                original_device_serial,
                replacement_device_serial,
                created_at
            FROM warranty_assessments
            ORDER BY created_at, assessment_id
        """).fetchall()

        return [
            WarrantyAssessment(**{
                **r,
                "defect_origin": DefectOrigin(r["defect_origin"]),
                "eligibility": WarrantyEligibility(r["eligibility"]),
                "resolution": WarrantyResolution(r["resolution"]),
            })
            for r in rows
        ]

    def lock_ticket(self, ticket_id: str):
        row = self.conn.execute(
            "SELECT ticket_id FROM warranty_tickets WHERE ticket_id = %s FOR UPDATE",
            (ticket_id,),
        ).fetchone()
        return self.find_ticket_by_id(ticket_id) if row else None

    def save_ticket(self, ticket: WarrantyTicket) -> None:
        existing_work_logs = {
            row["work_log_id"]
            for row in self.conn.execute(
                "SELECT work_log_id FROM repair_work_logs WHERE ticket_id = %s",
                (ticket.ticket_id,),
            ).fetchall()
        }
        for work_log in ticket.work_logs:
            if work_log.log_id in existing_work_logs:
                continue
            self.conn.execute("""
                INSERT INTO repair_work_logs (
                    work_log_id, ticket_id, technician_id,
                    diagnosis_findings, actions_performed,
                    pending_tasks, used_parts_summary, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                work_log.log_id,
                work_log.ticket_id,
                work_log.technician_id,
                work_log.diagnosis_findings,
                work_log.actions_performed,
                work_log.pending_tasks,
                work_log.used_parts_summary,
                work_log.created_at,
            ))

        updated = self.conn.execute("""
            UPDATE warranty_tickets
            SET status = %s,
                current_technician_id = %s,
                final_return_confirmed = %s,
                return_notes = %s,
                cancellation_reason = %s,
                version = version + 1
            WHERE ticket_id = %s
        """, (
            ticket.status.value,
            ticket.current_technician_id,
            ticket.final_return_confirmed,
            ticket.return_notes,
            ticket.cancellation_reason,
            ticket.ticket_id,
        ))
        if updated.rowcount != 1:
            raise LookupError(f"Ticket {ticket.ticket_id} does not exist.")

        for log in ticket.status_history:
            self.conn.execute("""
                INSERT INTO ticket_status_history (
                    log_id, ticket_id, from_status, to_status,
                    changed_by_user_id, changed_at, reason
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (log_id) DO NOTHING
            """, (
                log.log_id,
                log.ticket_id,
                log.from_status.value if log.from_status else None,
                log.to_status.value,
                log.changed_by_user_id,
                log.changed_at,
                log.reason,
            ))

    def save_assessment(
        self,
        assessment: WarrantyAssessment,
        assessed_by_user_id: str,
    ) -> None:
        self.conn.execute("""
            INSERT INTO warranty_assessments (
                assessment_id, ticket_id, purchase_date, incident_date,
                is_warranty_valid, defect_origin, eligibility, resolution,
                customer_agreed, original_device_serial,
                replacement_device_serial, assessed_by_user_id, created_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            assessment.assessment_id,
            assessment.ticket_id,
            assessment.purchase_date,
            assessment.incident_date,
            assessment.is_warranty_valid,
            assessment.defect_origin.value,
            assessment.eligibility.value,
            assessment.resolution.value,
            assessment.customer_agreed,
            assessment.original_device_serial,
            assessment.replacement_device_serial,
            assessed_by_user_id,
            assessment.created_at,
        ))

    def save_return_check(self, **check) -> None:
        self.conn.execute("""
            INSERT INTO return_checks (
                ticket_id, components_signature_verified, seal_verified,
                test_run_passed, customer_accepted, evidence,
                discrepancy_notes, checked_by_user_id, checked_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            check["ticket_id"],
            check["components_signature_verified"],
            check["seal_verified"],
            check["test_run_passed"],
            check["customer_accepted"],
            check["evidence"],
            check["discrepancy_notes"],
            check["checked_by_user_id"],
            check["checked_at"],
        ))

    def save_cancellation(self, **cancellation) -> None:
        self.conn.execute("""
            INSERT INTO ticket_cancellations (
                ticket_id, device_returned_to_customer,
                return_evidence, cancelled_by_user_id, cancelled_at
            ) VALUES (%s, %s, %s, %s, %s)
        """, (
            cancellation["ticket_id"],
            cancellation["device_returned_to_customer"],
            cancellation["return_evidence"],
            cancellation["cancelled_by_user_id"],
            cancellation["cancelled_at"],
        ))

    def find_part_by_code(self, part_code: str):
        row = self.conn.execute(
            "SELECT part_id, part_code, part_name, unit, stock_quantity, minimum_threshold "
            "FROM spare_parts WHERE part_code = %s",
            (part_code,),
        ).fetchone()
        return SparePart(**row) if row else None

    def get_part(self, part_id: str, for_update: bool = False):
        sql = (
            "SELECT part_id, part_code, part_name, unit, stock_quantity, minimum_threshold "
            "FROM spare_parts WHERE part_id = %s"
        )
        if for_update:
            sql += " FOR UPDATE"
        row = self.conn.execute(sql, (part_id,)).fetchone()
        return SparePart(**row) if row else None

    def list_parts(self):
        rows = self.conn.execute("""
            SELECT part_id, part_code, part_name, unit, stock_quantity, minimum_threshold
            FROM spare_parts
            ORDER BY part_name, part_id
        """).fetchall()
        return [SparePart(**row) for row in rows]

    def save_part(self, part: SparePart) -> None:
        self.conn.execute("""
            INSERT INTO spare_parts (
                part_id, part_code, part_name, unit, stock_quantity, minimum_threshold
            ) VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (part_id) DO UPDATE SET
                part_code = EXCLUDED.part_code,
                part_name = EXCLUDED.part_name,
                unit = EXCLUDED.unit,
                stock_quantity = EXCLUDED.stock_quantity,
                minimum_threshold = EXCLUDED.minimum_threshold
        """, (
            part.part_id,
            part.part_code,
            part.part_name,
            part.unit,
            part.stock_quantity,
            part.minimum_threshold,
        ))

    def save_transaction(self, transaction: PartTransaction) -> None:
        self.conn.execute("""
            INSERT INTO part_transactions (
                transaction_id, part_id, ticket_id, transaction_type,
                quantity, performed_by_user_id, reference_note, timestamp
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            transaction.transaction_id,
            transaction.part_id,
            transaction.ticket_id,
            transaction.transaction_type.value,
            transaction.quantity,
            transaction.performed_by_user_id,
            transaction.reference_note,
            transaction.timestamp,
        ))

    def get_allocations_for_ticket(
        self,
        ticket_id: str,
        for_update: bool = False,
    ):
        sql = """
            SELECT allocation_id, ticket_id, part_id,
                   allocated_quantity, used_quantity, allocated_at
            FROM part_allocations
            WHERE ticket_id = %s
            ORDER BY allocated_at, allocation_id
        """
        if for_update:
            sql += " FOR UPDATE"
        rows = self.conn.execute(sql, (ticket_id,)).fetchall()
        return [PartAllocation(**row) for row in rows]

    def save_allocation(self, allocation: PartAllocation) -> None:
        self.conn.execute("""
            INSERT INTO part_allocations (
                allocation_id, ticket_id, part_id,
                allocated_quantity, used_quantity, allocated_at
            ) VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (allocation_id) DO UPDATE SET
                allocated_quantity = EXCLUDED.allocated_quantity,
                used_quantity = EXCLUDED.used_quantity
        """, (
            allocation.allocation_id,
            allocation.ticket_id,
            allocation.part_id,
            allocation.allocated_quantity,
            allocation.used_quantity,
            allocation.allocated_at,
        ))

    def get_handover(self, session_id: str, for_update: bool = False):
        sql = """
            SELECT session_id, ticket_id, initiated_by_admin_id,
                   previous_technician_id, target_technician_id,
                   status, created_at, decided_at, reason,
                   is_previous_technician_absent, missing_info_notes,
                   rejection_reason
            FROM handover_sessions
            WHERE session_id = %s
        """
        if for_update:
            sql += " FOR UPDATE"
        row = self.conn.execute(sql, (session_id,)).fetchone()
        if not row:
            return None
        row["status"] = HandoverStatus(row["status"])
        return HandoverSession(**row)

    def get_pending_handover_for_ticket(self, ticket_id: str):
        row = self.conn.execute("""
            SELECT session_id
            FROM handover_sessions
            WHERE ticket_id = %s AND status = 'PENDING'
        """, (ticket_id,)).fetchone()
        return self.get_handover(row["session_id"]) if row else None

    def save_handover(self, session: HandoverSession) -> None:
        self.conn.execute("""
            INSERT INTO handover_sessions (
                session_id, ticket_id, initiated_by_admin_id,
                previous_technician_id, target_technician_id, status,
                reason, is_previous_technician_absent, missing_info_notes,
                rejection_reason, created_at, decided_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (session_id) DO UPDATE SET
                status = EXCLUDED.status,
                rejection_reason = EXCLUDED.rejection_reason,
                decided_at = EXCLUDED.decided_at
        """, (
            session.session_id,
            session.ticket_id,
            session.initiated_by_admin_id,
            session.previous_technician_id,
            session.target_technician_id,
            session.status.value,
            session.reason,
            session.is_previous_technician_absent,
            session.missing_info_notes,
            session.rejection_reason,
            session.created_at,
            session.decided_at,
        ))

    def save_part_usage_log(
        self,
        allocation_id: str,
        technician_id: str,
        used_quantity: int,
        notes: str | None = None,
    ) -> None:
        self.conn.execute("""
            INSERT INTO part_usage_logs (
                allocation_id, technician_id, used_quantity, notes
            ) VALUES (%s, %s, %s, %s)
        """, (allocation_id, technician_id, used_quantity, notes))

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
        error_message: str | None,
        generated_at,
        sent_at,
        items: list[dict],
    ) -> None:
        # Serialize attempts for the same daily report and recipient so the
        # (report_date, recipient, attempt_number) unique key stays reliable.
        lock_key = f"{report_date.isoformat()}:{recipient.casefold()}"
        self.conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            (lock_key,),
        )
        attempt_number = self.conn.execute("""
            SELECT COALESCE(MAX(attempt_number), 0) + 1 AS next_attempt
            FROM sla_email_logs
            WHERE report_date = %s AND lower(recipient) = lower(%s)
        """, (report_date, recipient)).fetchone()["next_attempt"]
        row = self.conn.execute("""
            INSERT INTO sla_email_logs (
                report_date, recipient, subject, body_text,
                total_red_alert, total_attention, send_status,
                attempt_number, error_message, generated_at, sent_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING email_log_id
        """, (
            report_date,
            recipient,
            subject,
            body_text,
            total_red_alert,
            total_attention,
            send_status,
            attempt_number,
            error_message,
            generated_at,
            sent_at,
        )).fetchone()

        for item in items:
            self.conn.execute("""
                INSERT INTO sla_email_items (
                    email_log_id, ticket_id, sla_group, device_label,
                    technician_label, promised_return_date, ticket_status, reason
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                row["email_log_id"],
                item["ticket_id"],
                item["sla_group"],
                item["device_label"],
                item["technician_label"],
                item["promised_return_date"],
                item["ticket_status"],
                item["reason"],
            ))
