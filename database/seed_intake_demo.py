"""Nạp dữ liệu master tối thiểu để chạy module tiếp nhận ticket trên PostgreSQL."""

from src.warranty_core.database import get_connection


ADMIN_ID = "USR_ADMIN_01"
TECHNICIAN_IDS = ("USR_TECH_01", "USR_TECH_02")
DEMO_PART_ID = "PRT_DEMO_001"


MASTER_DATA_SQL = (
    """
    INSERT INTO users (user_id, username, password_hash, full_name, role, is_active)
    VALUES ('USR_ADMIN_01', 'admin1', 'demo_hash_admin1', 'System Administrator', 'ADMIN', TRUE)
    ON CONFLICT DO NOTHING
    """,
    """
    INSERT INTO users (user_id, username, password_hash, full_name, role, is_active)
    VALUES ('USR_TECH_01', 'tech1', 'demo_hash_tech1', 'Technician One', 'TECHNICIAN', TRUE)
    ON CONFLICT DO NOTHING
    """,
    """
    INSERT INTO users (user_id, username, password_hash, full_name, role, is_active)
    VALUES ('USR_TECH_02', 'tech2', 'demo_hash_tech2', 'Technician Two', 'TECHNICIAN', TRUE)
    ON CONFLICT DO NOTHING
    """,
    """
    INSERT INTO customers (customer_id, full_name, phone_number, email, address)
    VALUES ('CUST_001', 'Nguyen Van A', '0987654321', 'nguyenvana@example.com', '123 Nguyen Trai, Ha Noi')
    ON CONFLICT DO NOTHING
    """,
    """
    INSERT INTO devices (device_id, serial_number, model_name, brand, purchase_date)
    VALUES ('DEV_001', 'SN-DELL-889900', 'Dell XPS 15 9520', 'Dell', '2026-10-01')
    ON CONFLICT DO NOTHING
    """,
    """
    INSERT INTO spare_parts (
        part_id, part_code, part_name, unit, stock_quantity, minimum_threshold
    ) VALUES ('PRT_DEMO_001', 'DEMO-SSD-512', 'SSD NVMe 512GB (demo)', 'piece', 20, 5)
    ON CONFLICT DO NOTHING
    """,
    """
    INSERT INTO part_transactions (
        transaction_id, part_id, ticket_id, transaction_type, quantity,
        performed_by_user_id, reference_note
    ) VALUES (
        'TRX_DEMO_INIT_001', 'PRT_DEMO_001', NULL, 'IMPORT', 20,
        'USR_ADMIN_01', 'Initial fictional demo stock'
    ) ON CONFLICT DO NOTHING
    """,
)


def seed_intake_master_data() -> None:
    """Chạy nhiều lần vẫn an toàn."""
    with get_connection() as connection:
        for statement in MASTER_DATA_SQL:
            connection.execute(statement)


if __name__ == "__main__":
    seed_intake_master_data()
    print("SEED INTAKE MASTER DATA SUCCESSFUL")
    print(f"Admin demo: {ADMIN_ID}")
    print(f"Kỹ thuật viên demo: {TECHNICIAN_IDS[0]}, {TECHNICIAN_IDS[1]}")
    print(f"Linh kiện demo: {DEMO_PART_ID}")
