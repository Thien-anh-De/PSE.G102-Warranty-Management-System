"""PostgreSQL Dashboard Analytics & Reporting Service using shared Views (INC3 - DASH)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO, StringIO
from typing import Any, Dict, List, Optional

from src.warranty_core.database import get_connection


class DashboardServiceError(Exception):
    """Raised when access control or dashboard query validation fails."""


@dataclass
class DashboardFilter:
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    technician_id: Optional[str] = None
    status: Optional[str] = None
    model_name: Optional[str] = None


ALL_FSM_STATUSES = [
    "RECEIVED",
    "PENDING_ASSIGNMENT",
    "UNDER_INSPECTION",
    "UNDER_REPAIR",
    "WAITING_FOR_PARTS",
    "WAITING_FOR_RESULT_CHECK",
    "WAITING_FOR_RETURN",
    "RETURNED",
    "CANCELLED",
]

ALL_ELIGIBILITIES = ["ELIGIBLE", "INELIGIBLE", "INSUFFICIENT_INFO"]


def _ascii_safe(text: str) -> str:
    """Convert Vietnamese characters to clean ASCII for standard Type1 PDF fonts."""
    replacements = {
        "à": "a", "á": "a", "ả": "a", "ã": "a", "ạ": "a",
        "ă": "a", "ằ": "a", "ắ": "a", "ẳ": "a", "ẵ": "a", "ặ": "a",
        "â": "a", "ầ": "a", "ấ": "a", "ẩ": "a", "ẫ": "a", "ậ": "a",
        "đ": "d",
        "è": "e", "é": "e", "ẻ": "e", "ẽ": "e", "ẹ": "e",
        "ê": "e", "ề": "e", "ế": "e", "ể": "e", "ễ": "e", "ệ": "e",
        "ì": "i", "í": "i", "ỉ": "i", "ĩ": "i", "ị": "i",
        "ò": "o", "ó": "o", "ỏ": "o", "õ": "o", "ọ": "o",
        "ô": "o", "ồ": "o", "ố": "o", "ổ": "o", "ỗ": "o", "ộ": "o",
        "ơ": "o", "ờ": "o", "ớ": "o", "ở": "o", "ỡ": "o", "ợ": "o",
        "ù": "u", "ú": "u", "ủ": "u", "ũ": "u", "ụ": "u",
        "ư": "u", "ừ": "u", "ứ": "u", "ử": "u", "ữ": "u", "ự": "u",
        "ỳ": "y", "ý": "y", "ỷ": "y", "ỹ": "y", "ỵ": "y",
    }
    out = []
    for ch in str(text):
        low = ch.lower()
        if low in replacements:
            mapped = replacements[low]
            out.append(mapped.upper() if ch.isupper() else mapped)
        else:
            out.append(ch if 32 <= ord(ch) <= 126 else "?")
    return "".join(out)


class PostgreSQLDashboardService:
    """Queries PostgreSQL shared views (vw_ticket_overview, vw_stock_overview) & tables."""

    def _assert_admin_access(self, conn: Any, actor_user_id: str) -> Dict[str, Any]:
        if not actor_user_id:
            raise DashboardServiceError("Thiếu định danh người dùng truy cập Dashboard.")

        user = conn.execute(
            """
            SELECT user_id, username, full_name, role, is_active
            FROM users
            WHERE user_id = %s
            """,
            (actor_user_id,),
        ).fetchone()

        if not user or not user["is_active"]:
            raise DashboardServiceError(
                f"Tài khoản '{actor_user_id}' không tồn tại hoặc đã bị vô hiệu hóa."
            )
        if user["role"] != "ADMIN":
            raise DashboardServiceError(
                f"Từ chối truy cập: Tài khoản '{actor_user_id}' (vai trò {user['role']}) không có quyền ADMIN."
            )
        return dict(user)

    def _build_where_clause(self, flt: DashboardFilter) -> tuple[str, List[Any]]:
        clauses = ["1=1"]
        params: List[Any] = []

        if flt.start_date:
            clauses.append("DATE(v.created_at AT TIME ZONE 'Asia/Ho_Chi_Minh') >= %s")
            params.append(flt.start_date)
        if flt.end_date:
            clauses.append("DATE(v.created_at AT TIME ZONE 'Asia/Ho_Chi_Minh') <= %s")
            params.append(flt.end_date)
        if flt.technician_id and flt.technician_id != "ALL":
            clauses.append("v.current_technician_id = %s")
            params.append(flt.technician_id)
        if flt.status and flt.status != "ALL":
            clauses.append("v.status = %s")
            params.append(flt.status)
        if flt.model_name and flt.model_name != "ALL":
            clauses.append("v.model_name = %s")
            params.append(flt.model_name)

        return " AND ".join(clauses), params

    def get_filter_options(self, actor_user_id: str) -> Dict[str, Any]:
        """Load filter options directly from PostgreSQL users and devices."""
        with get_connection() as conn:
            self._assert_admin_access(conn, actor_user_id)

            techs = conn.execute(
                """
                SELECT user_id, full_name
                FROM users
                WHERE role = 'TECHNICIAN' AND is_active = TRUE
                ORDER BY full_name ASC
                """
            ).fetchall()

            models = conn.execute(
                """
                SELECT DISTINCT model_name
                FROM devices
                WHERE model_name IS NOT NULL AND trim(model_name) <> ''
                ORDER BY model_name ASC
                """
            ).fetchall()

        return {
            "technicians": [dict(r) for r in techs],
            "models": [r["model_name"] for r in models],
            "statuses": ALL_FSM_STATUSES,
        }

    def get_dashboard_summary(
        self,
        actor_user_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        technician_id: Optional[str] = None,
        status: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Aggregate KPIs, charts, technician workload & overdue tickets from PostgreSQL views."""
        flt = DashboardFilter(
            start_date=start_date,
            end_date=end_date,
            technician_id=technician_id,
            status=status,
            model_name=model_name,
        )

        with get_connection() as conn:
            self._assert_admin_access(conn, actor_user_id)
            where_sql, params = self._build_where_clause(flt)

            # Query directly from vw_ticket_overview joined with warranty_assessments & return history
            rows = conn.execute(
                f"""
                SELECT
                    v.ticket_id,
                    v.customer_id,
                    v.customer_name,
                    v.phone_number,
                    v.device_id,
                    v.serial_number,
                    v.model_name,
                    v.brand,
                    v.intake_type,
                    v.reported_issue,
                    v.status,
                    v.current_technician_id,
                    v.technician_name,
                    v.created_at,
                    v.promised_return_date,
                    v.is_overdue,
                    (CURRENT_DATE - v.promised_return_date) AS days_overdue,
                    wa.eligibility,
                    wa.resolution,
                    ret.returned_at
                FROM vw_ticket_overview v
                LEFT JOIN warranty_assessments wa ON wa.ticket_id = v.ticket_id
                LEFT JOIN LATERAL (
                    SELECT MAX(changed_at) AS returned_at
                    FROM ticket_status_history tsh
                    WHERE tsh.ticket_id = v.ticket_id AND tsh.to_status = 'RETURNED'
                ) ret ON TRUE
                WHERE {where_sql}
                ORDER BY v.created_at DESC
                """,
                params,
            ).fetchall()

            # Query low/out-of-stock spare parts from vw_stock_overview
            low_stock_parts = conn.execute(
                """
                SELECT part_id, part_code, part_name, unit, stock_quantity, minimum_threshold, stock_status
                FROM vw_stock_overview
                WHERE stock_status IN ('OUT_OF_STOCK', 'LOW_STOCK')
                ORDER BY stock_quantity ASC, part_name ASC
                LIMIT 10
                """
            ).fetchall()

        total_tickets = len(rows)
        status_counts = {st: 0 for st in ALL_FSM_STATUSES}
        eligibility_counts = {el: 0 for el in ALL_ELIGIBILITIES}
        model_counts: Dict[str, int] = {}
        tech_stats: Dict[str, Dict[str, Any]] = {}
        overdue_list: List[Dict[str, Any]] = []

        in_progress_statuses = {
            "RECEIVED",
            "PENDING_ASSIGNMENT",
            "UNDER_INSPECTION",
            "UNDER_REPAIR",
            "WAITING_FOR_PARTS",
            "WAITING_FOR_RESULT_CHECK",
            "WAITING_FOR_RETURN",
        }

        completed_count = 0
        cancelled_count = 0
        in_progress_count = 0
        waiting_parts_count = 0
        overdue_count = 0
        on_time_completed = 0
        resolution_hours_list: List[float] = []

        device_ticket_counts: Dict[str, int] = {}
        for r in rows:
            did = r["device_id"]
            device_ticket_counts[did] = device_ticket_counts.get(did, 0) + 1

        for r in rows:
            st = r["status"]
            status_counts[st] = status_counts.get(st, 0) + 1

            el = r["eligibility"] or "INSUFFICIENT_INFO"
            eligibility_counts[el] = eligibility_counts.get(el, 0) + 1

            m_name = r["model_name"] or "Khác"
            model_counts[m_name] = model_counts.get(m_name, 0) + 1

            if st in in_progress_statuses:
                in_progress_count += 1
            if st == "WAITING_FOR_PARTS":
                waiting_parts_count += 1
            if st == "RETURNED":
                completed_count += 1
                ret_dt = r["returned_at"] or r["created_at"]
                if ret_dt.date() <= r["promised_return_date"]:
                    on_time_completed += 1
                diff_hours = max(0.0, (ret_dt - r["created_at"]).total_seconds() / 3600.0)
                resolution_hours_list.append(diff_hours)
            if st == "CANCELLED":
                cancelled_count += 1

            # Use is_overdue computed directly by PostgreSQL view vw_ticket_overview
            if r["is_overdue"]:
                overdue_count += 1
                overdue_list.append(
                    {
                        "ticket_id": r["ticket_id"],
                        "model_name": m_name,
                        "serial_number": r["serial_number"] or "N/A",
                        "status": st,
                        "technician_name": r["technician_name"] or "Chưa phân công",
                        "promised_return_date": r["promised_return_date"].isoformat(),
                        "days_overdue": max(1, int(r["days_overdue"] or 1)),
                    }
                )

            tid = r["current_technician_id"]
            if tid:
                if tid not in tech_stats:
                    tech_stats[tid] = {
                        "technician_id": tid,
                        "technician_name": r["technician_name"] or tid,
                        "total_assigned": 0,
                        "in_progress": 0,
                        "completed": 0,
                        "overdue": 0,
                    }
                tech_stats[tid]["total_assigned"] += 1
                if st in in_progress_statuses:
                    tech_stats[tid]["in_progress"] += 1
                    if r["is_overdue"]:
                        tech_stats[tid]["overdue"] += 1
                elif st == "RETURNED":
                    tech_stats[tid]["completed"] += 1

        overdue_list.sort(key=lambda x: x["days_overdue"], reverse=True)

        tech_performance = []
        for item in tech_stats.values():
            tot = item["total_assigned"]
            item["completion_rate_pct"] = round((item["completed"] / tot * 100.0), 2) if tot > 0 else 0.0
            tech_performance.append(item)
        tech_performance.sort(key=lambda x: (-x["overdue"], -x["total_assigned"]))

        on_time_rate = (
            round((on_time_completed / completed_count * 100.0), 2)
            if completed_count > 0
            else 0.0
        )
        avg_res_hours = (
            round(sum(resolution_hours_list) / len(resolution_hours_list), 2)
            if resolution_hours_list
            else 0.0
        )
        repeat_tickets = sum(cnt for cnt in device_ticket_counts.values() if cnt > 1)
        repeat_rate = (
            round((repeat_tickets / total_tickets * 100.0), 2)
            if total_tickets > 0
            else 0.0
        )

        return {
            "data_source": "PostgreSQL (vw_ticket_overview & vw_stock_overview)",
            "snapshot_at": datetime.now(timezone.utc).isoformat(),
            "filters": {
                "start_date": flt.start_date or "ALL",
                "end_date": flt.end_date or "ALL",
                "technician_id": flt.technician_id or "ALL",
                "status": flt.status or "ALL",
                "model_name": flt.model_name or "ALL",
            },
            "kpis": {
                "total_tickets": total_tickets,
                "in_progress_tickets": in_progress_count,
                "waiting_for_parts_tickets": waiting_parts_count,
                "completed_tickets": completed_count,
                "cancelled_tickets": cancelled_count,
                "overdue_tickets": overdue_count,
                "on_time_rate_pct": on_time_rate,
                "avg_resolution_hours": avg_res_hours,
                "repeat_warranty_rate_pct": repeat_rate,
            },
            "status_distribution": status_counts,
            "eligibility_distribution": eligibility_counts,
            "model_distribution": dict(
                sorted(model_counts.items(), key=lambda kv: kv[1], reverse=True)
            ),
            "technician_performance": tech_performance,
            "overdue_tickets_list": overdue_list,
            "low_stock_parts": [dict(p) for p in low_stock_parts],
        }

    def export_report_excel(self, actor_user_id: str, **filter_kwargs: Any) -> BytesIO:
        """Export filtered PostgreSQL analytics summary as UTF-8 BOM CSV for Excel."""
        summary = self.get_dashboard_summary(actor_user_id=actor_user_id, **filter_kwargs)
        kpis = summary["kpis"]

        buf = StringIO()
        writer = csv.writer(buf)
        writer.writerow(["BAO CAO THONG KE HOAT DONG BAO HANH (POSTGRESQL) - CONG TY MAY TINH HUNG THIEN"])
        writer.writerow(["Thoi diem chot du lieu", summary["snapshot_at"]])
        writer.writerow(["Dieu kien loc", str(summary["filters"])])
        writer.writerow([])

        writer.writerow(["I. TONG QUAN CHI SO KPI", "GIA TRI"])
        writer.writerow(["Tong so phieu tiep nhan", kpis["total_tickets"]])
        writer.writerow(["Dang xu ly ky thuat", kpis["in_progress_tickets"]])
        writer.writerow(["Dang cho linh kien", kpis["waiting_for_parts_tickets"]])
        writer.writerow(["Da tra may hoan tat", kpis["completed_tickets"]])
        writer.writerow(["Da huy phieu", kpis["cancelled_tickets"]])
        writer.writerow(["So phieu qua han tra", kpis["overdue_tickets"]])
        writer.writerow(["Ty le hoan thanh dung han SLA", f"{kpis['on_time_rate_pct']:.2f}%"])
        writer.writerow(["Thoi gian xu ly trung binh (gio)", kpis["avg_resolution_hours"]])
        writer.writerow(["Ty le tai bao hanh", f"{kpis['repeat_warranty_rate_pct']:.2f}%"])
        writer.writerow([])

        writer.writerow(["II. PHAN BO THEO 9 TRANG THAI VONG DOI (FSM)", "SO LUONG"])
        for st, cnt in summary["status_distribution"].items():
            writer.writerow([st, cnt])
        writer.writerow([])

        writer.writerow(["III. KET LUAN THAM DINH BAO HANH (BR03)", "SO LUONG"])
        for el, cnt in summary["eligibility_distribution"].items():
            writer.writerow([el, cnt])
        writer.writerow([])

        writer.writerow(["IV. HIEU SUAT KY THUAT VIEN", "Ho ten", "Tong giao", "Dang xu ly", "Hoan thanh", "Qua han", "Ty le hoan tat"])
        for t in summary["technician_performance"]:
            writer.writerow([
                t["technician_id"],
                t["technician_name"],
                t["total_assigned"],
                t["in_progress"],
                t["completed"],
                t["overdue"],
                f"{t['completion_rate_pct']:.2f}%",
            ])

        raw_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
        return BytesIO(raw_bytes)

    def export_report_pdf(self, actor_user_id: str, **filter_kwargs: Any) -> BytesIO:
        """Export A4 PDF report with ASCII-safe Vietnamese transliteration."""
        summary = self.get_dashboard_summary(actor_user_id=actor_user_id, **filter_kwargs)
        kpis = summary["kpis"]
        flt = summary["filters"]

        lines = [
            "BAO CAO THONG KE BAO HANH - TRUNG TAM KY THUAT HUNG THIEN (POSTGRESQL)",
            f"Thoi diem chot du lieu: {summary['snapshot_at']}",
            f"Bo loc: Tu={flt['start_date']} | Den={flt['end_date']} | KTV={flt['technician_id']} | TT={flt['status']} | May={flt['model_name']}",
            "=" * 76,
            f"TONG PHIEU: {kpis['total_tickets']} | DANG XU LY: {kpis['in_progress_tickets']} | HOAN THANH: {kpis['completed_tickets']} ({kpis['on_time_rate_pct']}%) | QUA HAN: {kpis['overdue_tickets']}",
            "=" * 76,
            "1. PHAN BO PHIEU THEO 9 TRANG THAI VONG DOI (FSM):",
        ]
        for st, cnt in summary["status_distribution"].items():
            lines.append(f"   - {st:<28}: {cnt} phieu")

        lines.append("")
        lines.append("2. PHAN BO KET LUAN THAM DINH BAO HANH:")
        for el, cnt in summary["eligibility_distribution"].items():
            lines.append(f"   - {el:<28}: {cnt} phieu")

        lines.append("")
        lines.append("3. PHAN BO CONG VIEC THEO KY THUAT VIEN:")
        if not summary["technician_performance"]:
            lines.append("   - Khong co du lieu phan cong ky thuat vien trong bo loc.")
        else:
            for t in summary["technician_performance"]:
                clean_name = _ascii_safe(t["technician_name"])
                lines.append(
                    f"   - {clean_name} ({t['technician_id']}): Giao={t['total_assigned']}, DangXuLy={t['in_progress']}, Xong={t['completed']}, QuaHan={t['overdue']}"
                )

        lines.append("")
        lines.append("Trang 1/1 - Kho giay chuan A4 (595x842 pt)")

        content_ops = ["BT", "/F1 9.5 Tf", "42 795 Td", "13.5 TL"]
        for idx, line in enumerate(lines):
            safe = _ascii_safe(line).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            if idx == 0:
                content_ops.append(f"({safe}) Tj")
            else:
                content_ops.append(f"T* ({safe}) Tj")
        content_ops.append("ET")
        stream_data = "\n".join(content_ops).encode("latin-1")

        objects = [
            b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
            b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
            f"4 0 obj << /Length {len(stream_data)} >> stream\n".encode("latin-1") + stream_data + b"\nendstream endobj\n",
            b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n",
        ]

        pdf = BytesIO()
        pdf.write(b"%PDF-1.4\n")
        offsets = [0]
        for obj in objects:
            offsets.append(pdf.tell())
            pdf.write(obj)
        xref_pos = pdf.tell()
        pdf.write(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
        pdf.write(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            pdf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
        pdf.write(
            f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
        )
        pdf.seek(0)
        return pdf