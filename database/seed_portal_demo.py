"""Opt-in fictional PostgreSQL records for trying the customer lookup portal."""

from datetime import datetime, timedelta
import hashlib

from src.warranty_core import IntakeType, SignedPartItem
from src.warranty_core.database import get_connection
from src.warranty_core.services.postgresql_ticket_service import PostgreSQLTicketService, VIETNAM_TZ


ADMIN_ID = "USR_PORTAL_DEMO"
CUSTOMER_ID = "CUST_PORTAL_DEMO"
DEVICE_ID = "DEV_PORTAL_DEMO"
SECRET_CODE = "HT-SQL-DEMO-001"
TECHNICIAN_IDS = ("USR_PORTAL_TECH_01", "USR_PORTAL_TECH_02")
PART_ID = "PRT_PORTAL_DEMO_01"


def seed_demo_ticket():
    """Add fictional prerequisites and reuse the ticket when run again."""
    with get_connection() as connection:
        connection.execute(
            """INSERT INTO users (user_id, username, password_hash, full_name, role)
               VALUES (%s, %s, %s, %s, 'ADMIN') ON CONFLICT (user_id) DO NOTHING""",
            (ADMIN_ID, "portal_demo_admin", "DEMO_ONLY_NO_LOGIN", "Quản trị viên minh họa"),
        )
        for index, technician_id in enumerate(TECHNICIAN_IDS, start=1):
            connection.execute(
                """INSERT INTO users (user_id, username, password_hash, full_name, role, is_active)
                   VALUES (%s, %s, %s, %s, 'TECHNICIAN', TRUE)
                   ON CONFLICT (user_id) DO NOTHING""",
                (
                    technician_id,
                    f"portal_demo_tech{index}",
                    "DEMO_ONLY_NO_LOGIN",
                    f"Kỹ thuật viên minh họa {index}",
                ),
            )
        connection.execute(
            """INSERT INTO customers (customer_id, full_name, phone_number)
               VALUES (%s, %s, %s) ON CONFLICT (customer_id) DO NOTHING""",
            (CUSTOMER_ID, "Khách hàng minh họa", "0900000000"),
        )
        connection.execute(
            """INSERT INTO devices (device_id, serial_number, model_name, brand)
               VALUES (%s, %s, %s, %s) ON CONFLICT (device_id) DO NOTHING""",
            (DEVICE_ID, "SN-SQL-DEMO-9900", "Dell XPS 15 9520", "Dell"),
        )
        connection.execute(
            """INSERT INTO spare_parts (
                   part_id, part_code, part_name, unit, stock_quantity, minimum_threshold
               ) VALUES (%s, %s, %s, %s, %s, %s)
               ON CONFLICT (part_id) DO NOTHING""",
            (PART_ID, "PORTAL-DEMO-SSD", "SSD minh họa", "cái", 20, 5),
        )
        connection.execute(
            """INSERT INTO part_transactions (
                   transaction_id, part_id, ticket_id, transaction_type, quantity,
                   performed_by_user_id, reference_note
               ) VALUES ('TRX_PORTAL_DEMO_INIT', %s, NULL, 'IMPORT', 20, %s,
                         'Tồn kho dữ liệu minh họa')
               ON CONFLICT (transaction_id) DO NOTHING""",
            (PART_ID, ADMIN_ID),
        )
        existing = connection.execute(
            """SELECT ticket_id FROM warranty_tickets
               WHERE customer_id = %s AND device_id = %s AND tracking_code_hash = %s
               ORDER BY created_at DESC LIMIT 1""",
            (CUSTOMER_ID, DEVICE_ID, hashlib.sha256(SECRET_CODE.encode()).hexdigest()),
        ).fetchone()

    if existing:
        return existing["ticket_id"]

    ticket = PostgreSQLTicketService().create_ticket(
        admin_user_id=ADMIN_ID, customer_id=CUSTOMER_ID, device_id=DEVICE_ID,
        intake_type=IntakeType.HOLD_FOR_REPAIR,
        promised_return_date=datetime.now(VIETNAM_TZ).date() + timedelta(days=3),
        reported_issue="Sự cố minh họa cho bài tập lớn.",
        initial_condition="Thiết bị minh họa, không phải hồ sơ khách hàng thực tế.",
        accessories_included="Bộ sạc minh họa", plain_secret_code=SECRET_CODE,
        signed_parts=[SignedPartItem(part_name="RAM", signature_mark="PORTAL_DEMO_SIGNATURE")],
        customer_signature_confirmed=True,
    )
    return ticket.ticket_id


if __name__ == "__main__":
    ticket_id = seed_demo_ticket()
    print("DỮ LIỆU MINH HỌA ĐÃ LƯU TRONG POSTGRESQL")
    print(f"Mã phiếu: {ticket_id}")
    print(f"Mã tra cứu: {SECRET_CODE}")
    print(f"Admin demo: {ADMIN_ID}")
    print(f"Kỹ thuật viên demo: {TECHNICIAN_IDS[0]}, {TECHNICIAN_IDS[1]}")
    print(f"Linh kiện demo: {PART_ID}")
    print("Dùng lệnh uvicorn trong hướng dẫn để tra cứu từ PostgreSQL.")
