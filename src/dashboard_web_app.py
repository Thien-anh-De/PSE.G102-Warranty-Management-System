"""Standalone Web Command Center for Warranty Analytics connected to PostgreSQL Views."""

from __future__ import annotations

from datetime import datetime, timedelta
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import random
from urllib.parse import parse_qs, urlparse

from src.warranty_core.database import get_connection
from src.warranty_core.services.postgres_dashboard_service import (
    DashboardServiceError,
    PostgreSQLDashboardService,
)

DASHBOARD_SERVICE = PostgreSQLDashboardService()


def seed_postgresql_analytics_data(count: int = 36) -> int:
    """Populate realistic tickets, assessments, technicians & spare parts in PostgreSQL."""
    with get_connection() as conn:
        users_seed = [
            ("USR_ADMIN_01", "admin_hungthien", "Nguyễn Văn Quản Trị", "ADMIN"),
            ("USR_TECH_01", "tech_minh", "Trần Nhật Minh (KTV 01)", "TECHNICIAN"),
            ("USR_TECH_02", "tech_lan", "Phạm Thị Lan (KTV 02)", "TECHNICIAN"),
            ("USR_TECH_03", "tech_cuong", "Lê Hoàng Cường (KTV 03)", "TECHNICIAN"),
        ]
        for uid, uname, fname, role in users_seed:
            conn.execute(
                """
                INSERT INTO users (user_id, username, password_hash, full_name, role)
                VALUES (%s, %s, 'HASH_DEMO', %s, %s)
                ON CONFLICT (user_id) DO NOTHING
                """,
                (uid, uname, fname, role),
            )

        customers_seed = [
            ("CUST_001", "Nguyễn Minh Anh", "0912345001"),
            ("CUST_002", "Trần Quốc Bảo", "0912345002"),
            ("CUST_003", "Lê Thu Hà", "0912345003"),
            ("CUST_004", "Phạm Đức Huy", "0912345004"),
        ]
        for cid, cname, phone in customers_seed:
            conn.execute(
                """
                INSERT INTO customers (customer_id, full_name, phone_number)
                VALUES (%s, %s, %s)
                ON CONFLICT (customer_id) DO NOTHING
                """,
                (cid, cname, phone),
            )

        devices_seed = [
            ("DEV_001", "SN-DELL-9520", "Dell XPS 15 9520", "Dell"),
            ("DEV_002", "SN-ASUS-G15", "Asus ROG Strix G15", "Asus"),
            ("DEV_003", "SN-MAC-M3P", "MacBook Pro 14 M3", "Apple"),
            ("DEV_004", "SN-HP-PAV15", "HP Pavilion 15", "HP"),
            ("DEV_005", "SN-LEN-X1C", "ThinkPad X1 Carbon", "Lenovo"),
        ]
        for did, sn, model, brand in devices_seed:
            conn.execute(
                """
                INSERT INTO devices (device_id, serial_number, model_name, brand)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (device_id) DO NOTHING
                """,
                (did, sn, model, brand),
            )

        parts_seed = [
            ("PART_001", "SSD-512-NVME", "Ổ cứng SSD NVMe 512GB", "Cái", 2, 5),
            ("PART_002", "BAT-DELL-9520", "Pin Laptop Dell XPS 15", "Viên", 0, 3),
            ("PART_003", "LCD-156-FHD", "Màn hình 15.6 inch FHD IPS", "Tấm", 8, 4),
        ]
        for pid, pcode, pname, unit, qty, thresh in parts_seed:
            conn.execute(
                """
                INSERT INTO spare_parts (part_id, part_code, part_name, unit, stock_quantity, minimum_threshold)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (part_id) DO NOTHING
                """,
                (pid, pcode, pname, unit, qty, thresh),
            )

        statuses = [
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
        tech_ids = ["USR_TECH_01", "USR_TECH_02", "USR_TECH_03"]
        eligibilities = [
            ("MANUFACTURER", "ELIGIBLE", "FREE_REPAIR"),
            ("USER_DAMAGE", "INELIGIBLE", "PAID_REPAIR"),
            ("UNCLEAR", "INSUFFICIENT_INFO", "PENDING_DECISION"),
        ]

        now = datetime.now()
        inserted = 0
        for idx in range(count):
            created_dt = now - timedelta(days=random.randint(1, 25), hours=random.randint(1, 12))
            row_id = conn.execute(
                "SELECT fn_generate_ticket_id(%s) AS tid",
                (created_dt.date(),),
            ).fetchone()
            ticket_id = row_id["tid"]

            st = statuses[idx % len(statuses)]
            cust = customers_seed[idx % len(customers_seed)]
            dev = devices_seed[idx % len(devices_seed)]
            tech_id = None if st in ("RECEIVED", "PENDING_ASSIGNMENT") else tech_ids[idx % len(tech_ids)]
            promised_date = (created_dt + timedelta(days=random.choice([-4, -2, 2, 5, 7]))).date()
            final_confirmed = st == "RETURNED"
            secret_hash = hashlib.sha256(f"SEC-{ticket_id}".encode()).hexdigest()

            conn.execute(
                """
                INSERT INTO warranty_tickets (
                    ticket_id, customer_id, device_id, created_by_user_id,
                    contact_name, contact_phone, intake_type, promised_return_date,
                    reported_issue, initial_condition, accessories_included,
                    status, tracking_code_hash, current_technician_id,
                    customer_signature_confirmed, final_return_confirmed, created_at
                )
                VALUES (%s, %s, %s, 'USR_ADMIN_01', %s, %s, 'HOLD_FOR_REPAIR', %s,
                        'Loi phan cung / man hinh', 'Ngoai hinh binh thuong', 'Sac zin',
                        %s, %s, %s, TRUE, %s, %s)
                """,
                (
                    ticket_id, cust[0], dev[0], cust[1], cust[2],
                    promised_date, st, secret_hash, tech_id, final_confirmed, created_dt,
                ),
            )

            origin, elig, res = eligibilities[idx % len(eligibilities)]
            conn.execute(
                """
                INSERT INTO warranty_assessments (
                    assessment_id, ticket_id, purchase_date, incident_date,
                    is_warranty_valid, defect_origin, eligibility, resolution,
                    customer_agreed, assessed_by_user_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, TRUE, 'USR_ADMIN_01')
                """,
                (
                    f"ASM_{ticket_id}",
                    ticket_id,
                    (created_dt - timedelta(days=120)).date(),
                    created_dt.date(),
                    elig == "ELIGIBLE",
                    origin,
                    elig,
                    res,
                ),
            )
            inserted += 1

    return inserted


HTML_PAGE = """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>PSE.G102 — Dashboard Thống Kê Bảo Hành (PostgreSQL)</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
  <style>
    :root {
      --bg: #f1f5f9;
      --card: #ffffff;
      --primary: #1e3a8a;
      --accent: #0284c7;
      --success: #16a34a;
      --warning: #d97706;
      --danger: #dc2626;
      --text: #0f172a;
      --muted: #64748b;
      --border: #e2e8f0;
    }
    * { box-sizing: border-box; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; }
    body { margin: 0; background: var(--bg); color: var(--text); }
    .topbar {
      background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%);
      color: #fff; padding: 16px 28px; display: flex; justify-content: space-between; align-items: center;
      box-shadow: 0 2px 8px rgba(15,23,42,0.18);
    }
    .topbar h1 { margin: 0; font-size: 20px; }
    .badge-pg {
      background: #065f46; color: #a7f3d0; border: 1px solid #10b981;
      padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600;
    }
    .container { max-width: 1360px; margin: 20px auto; padding: 0 20px; }
    .toolbar {
      background: var(--card); border: 1px solid var(--border); border-radius: 12px;
      padding: 16px; margin-bottom: 18px; display: grid;
      grid-template-columns: repeat(6, minmax(130px, 1fr)); gap: 12px; align-items: end;
    }
    .field label { display: block; font-size: 12px; font-weight: 600; color: var(--muted); margin-bottom: 4px; }
    .field input, .field select {
      width: 100%; padding: 8px 10px; border: 1px solid #cbd5e1; border-radius: 8px; font-size: 13px;
    }
    .btn {
      padding: 9px 14px; border: none; border-radius: 8px; font-size: 13px; font-weight: 600;
      cursor: pointer; transition: 0.15s;
    }
    .btn-primary { background: var(--primary); color: #fff; }
    .btn-primary:hover { background: #1d4ed8; }
    .btn-success { background: var(--success); color: #fff; }
    .btn-danger { background: var(--danger); color: #fff; }
    .btn-outline { background: #fff; border: 1px solid #cbd5e1; color: var(--text); }
    .actions-row {
      display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap;
      gap: 10px; margin-bottom: 16px;
    }
    .kpi-grid {
      display: grid; grid-template-columns: repeat(6, 1fr); gap: 14px; margin-bottom: 20px;
    }
    .kpi-card {
      background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px;
      box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }
    .kpi-title { font-size: 12px; font-weight: 700; color: var(--muted); text-transform: uppercase; }
    .kpi-val { font-size: 28px; font-weight: 800; margin: 6px 0; }
    .kpi-sub { font-size: 12px; color: var(--muted); }
    .charts-grid {
      display: grid; grid-template-columns: 1.5fr 1fr; gap: 16px; margin-bottom: 20px;
    }
    .panel {
      background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 18px;
      margin-bottom: 18px;
    }
    .panel h3 { margin: 0 0 12px 0; font-size: 16px; color: var(--primary); }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th, td { padding: 10px 12px; border-bottom: 1px solid var(--border); text-align: left; }
    th { background: #f8fafc; font-weight: 700; color: var(--muted); font-size: 12px; }
    .pill {
      display: inline-block; padding: 3px 8px; border-radius: 999px; font-size: 11px; font-weight: 700;
    }
    .pill-red { background: #fee2e2; color: #b91c1c; }
    .pill-amber { background: #fef3c7; color: #b45309; }
    .alert-err {
      background: #fef2f2; border: 1px solid #fecaca; color: #991b1b; padding: 12px 16px;
      border-radius: 10px; margin-bottom: 16px; display: none; font-weight: 600;
    }
  </style>
</head>
<body>
  <div class="topbar">
    <div>
      <h1>Dashboard Thống Kê & Báo Cáo Hoạt Động Bảo Hành (INC3 - DASH)</h1>
      <div style="font-size:12px;color:#cbd5e1;margin-top:4px;">Trung tâm Hỗ trợ Kỹ thuật Hưng Thiện • Đồng bộ trực tiếp với phân hệ Tiếp nhận, Sửa chữa & Kho</div>
    </div>
    <div style="display:flex;align-items:center;gap:12px;">
      <span class="badge-pg" id="sourceBadge">Nguồn dữ liệu: PostgreSQL</span>
      <span style="font-size:12px;color:#e2e8f0;" id="snapTime">Đang tải...</span>
    </div>
  </div>

  <div class="container">
    <div id="errorBox" class="alert-err"></div>

    <div class="actions-row">
      <div style="display:flex;gap:10px;align-items:center;">
        <label style="font-size:13px;font-weight:700;">Tài khoản thao tác (RBAC T06):</label>
        <select id="actorSelect" style="padding:7px 10px;border-radius:8px;border:1px solid #cbd5e1;" onchange="loadDashboard()">
          <option value="USR_ADMIN_01">USR_ADMIN_01 (Admin - Toàn quyền)</option>
          <option value="USR_TECH_01">USR_TECH_01 (Technician - Bị chặn)</option>
        </select>
        <button class="btn btn-outline" onclick="seedData()">+ Nạp 36 phiếu mẫu vào PostgreSQL</button>
      </div>
      <div style="display:flex;gap:10px;">
        <button class="btn btn-success" onclick="exportFile('csv')">Xuất Excel (.csv)</button>
        <button class="btn btn-danger" onclick="exportFile('pdf')">Xuất PDF (Khổ A4)</button>
      </div>
    </div>

    <div class="toolbar">
      <div class="field">
        <label>Từ ngày tiếp nhận</label>
        <input type="date" id="fStart" />
      </div>
      <div class="field">
        <label>Đến ngày tiếp nhận</label>
        <input type="date" id="fEnd" />
      </div>
      <div class="field">
        <label>Kỹ thuật viên hiện hành</label>
        <select id="fTech"><option value="ALL">-- Tất cả KTV --</option></select>
      </div>
      <div class="field">
        <label>Trạng thái vòng đời (FSM)</label>
        <select id="fStatus"><option value="ALL">-- Tất cả 9 trạng thái --</option></select>
      </div>
      <div class="field">
        <label>Dòng thiết bị (Model)</label>
        <select id="fModel"><option value="ALL">-- Tất cả dòng máy --</option></select>
      </div>
      <div style="display:flex;gap:8px;">
        <button class="btn btn-primary" style="flex:1;" onclick="loadDashboard()">Áp dụng</button>
        <button class="btn btn-outline" onclick="resetFilters()">Xóa lọc</button>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-title">Tổng phiếu lọc</div>
        <div class="kpi-val" id="kTotal">0</div>
        <div class="kpi-sub">Từ vw_ticket_overview</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-title">Đang xử lý</div>
        <div class="kpi-val" style="color:#2563eb;" id="kInProg">0</div>
        <div class="kpi-sub">Kiểm tra, sửa & chờ trả</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-title">Chờ linh kiện</div>
        <div class="kpi-val" style="color:#d97706;" id="kParts">0</div>
        <div class="kpi-sub">WAITING_FOR_PARTS</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-title">Đã trả máy</div>
        <div class="kpi-val" style="color:#16a34a;" id="kDone">0</div>
        <div class="kpi-sub" id="kAvgTime">TB: 0 giờ</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-title">Quá hạn trả</div>
        <div class="kpi-val" style="color:#dc2626;" id="kOverdue">0</div>
        <div class="kpi-sub">Trễ hẹn cam kết SLA</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-title">Đúng hạn SLA</div>
        <div class="kpi-val" style="color:#0284c7;" id="kOnTime">0%</div>
        <div class="kpi-sub" id="kRepeat">Tái BH: 0%</div>
      </div>
    </div>

    <div class="charts-grid">
      <div class="panel">
        <h3>Phân Bố Phiếu Theo 9 Trạng Thái Vòng Đời (FSM)</h3>
        <canvas id="statusChart" height="120"></canvas>
      </div>
      <div class="panel">
        <h3>Kết Luận Thẩm Định Bảo Hành (warranty_assessments)</h3>
        <canvas id="eligChart" height="175"></canvas>
      </div>
    </div>

    <div class="panel">
      <h3>Bảng Tổng Hợp Hiệu Suất Kỹ Thuật Viên (Dữ liệu trực tiếp PostgreSQL)</h3>
      <table>
        <thead>
          <tr>
            <th>Mã KTV</th>
            <th>Họ và tên kỹ thuật viên</th>
            <th>Tổng phiếu giao</th>
            <th>Đang xử lý</th>
            <th>Đã hoàn thành</th>
            <th>Đang quá hạn</th>
            <th>Tỷ lệ hoàn tất</th>
          </tr>
        </thead>
        <tbody id="techTableBody"></tbody>
      </table>
    </div>

    <div class="panel">
      <h3>Danh Sách Phiếu Quá Hạn Trả Cần Ưu Tiên Xử Lý</h3>
      <table>
        <thead>
          <tr>
            <th>Mã phiếu</th>
            <th>Dòng máy & Serial</th>
            <th>Trạng thái hiện tại</th>
            <th>KTV phụ trách</th>
            <th>Ngày hẹn trả</th>
            <th>Mức độ trễ</th>
          </tr>
        </thead>
        <tbody id="overdueTableBody"></tbody>
      </table>
    </div>

    <div class="panel">
      <h3>Cảnh Báo Linh Kiện Tồn Kho Thấp / Hết Hàng (vw_stock_overview)</h3>
      <table>
        <thead>
          <tr>
            <th>Mã linh kiện</th>
            <th>Tên linh kiện</th>
            <th>Đơn vị</th>
            <th>Tồn kho hiện tại</th>
            <th>Ngưỡng tối thiểu</th>
            <th>Trạng thái kho</th>
          </tr>
        </thead>
        <tbody id="stockTableBody"></tbody>
      </table>
    </div>
  </div>

  <script>
    let statusChartObj = null;
    let eligChartObj = null;

    function buildQueryParams() {
      const p = new URLSearchParams();
      p.set('actor_user_id', document.getElementById('actorSelect').value);
      const s = document.getElementById('fStart').value;
      const e = document.getElementById('fEnd').value;
      const t = document.getElementById('fTech').value;
      const st = document.getElementById('fStatus').value;
      const m = document.getElementById('fModel').value;
      if (s) p.set('start_date', s);
      if (e) p.set('end_date', e);
      if (t && t !== 'ALL') p.set('technician_id', t);
      if (st && st !== 'ALL') p.set('status', st);
      if (m && m !== 'ALL') p.set('model_name', m);
      return p.toString();
    }

    async function loadFilterOptions() {
      const actor = document.getElementById('actorSelect').value;
      const res = await fetch('/api/options?actor_user_id=' + encodeURIComponent(actor));
      if (!res.ok) return;
      const data = await res.json();

      const techSel = document.getElementById('fTech');
      techSel.innerHTML = '<option value="ALL">-- Tất cả KTV --</option>';
      data.technicians.forEach(t => {
        techSel.innerHTML += `<option value="${t.user_id}">${t.full_name} (${t.user_id})</option>`;
      });

      const stSel = document.getElementById('fStatus');
      stSel.innerHTML = '<option value="ALL">-- Tất cả 9 trạng thái --</option>';
      data.statuses.forEach(s => {
        stSel.innerHTML += `<option value="${s}">${s}</option>`;
      });

      const mSel = document.getElementById('fModel');
      mSel.innerHTML = '<option value="ALL">-- Tất cả dòng máy --</option>';
      data.models.forEach(m => {
        mSel.innerHTML += `<option value="${m}">${m}</option>`;
      });
    }

    async function loadDashboard() {
      const errBox = document.getElementById('errorBox');
      errBox.style.display = 'none';

      const res = await fetch('/api/summary?' + buildQueryParams());
      const data = await res.json();
      if (!res.ok) {
        errBox.textContent = data.error || 'Lỗi truy vấn PostgreSQL';
        errBox.style.display = 'block';
        return;
      }

      document.getElementById('sourceBadge').textContent = 'Nguồn: ' + data.data_source;
      document.getElementById('snapTime').textContent = 'Chốt dữ liệu: ' + data.snapshot_at;

      const k = data.kpis;
      document.getElementById('kTotal').textContent = k.total_tickets;
      document.getElementById('kInProg').textContent = k.in_progress_tickets;
      document.getElementById('kParts').textContent = k.waiting_for_parts_tickets;
      document.getElementById('kDone').textContent = k.completed_tickets;
      document.getElementById('kAvgTime').textContent = `TB xử lý: ${k.avg_resolution_hours} giờ`;
      document.getElementById('kOverdue').textContent = k.overdue_tickets;
      document.getElementById('kOnTime').textContent = k.on_time_rate_pct + '%';
      document.getElementById('kRepeat').textContent = `Tái BH: ${k.repeat_warranty_rate_pct}%`;

      const stLabels = Object.keys(data.status_distribution);
      const stVals = Object.values(data.status_distribution);
      if (statusChartObj) statusChartObj.destroy();
      statusChartObj = new Chart(document.getElementById('statusChart'), {
        type: 'bar',
        data: {
          labels: stLabels,
          datasets: [{
            label: 'Số lượng phiếu',
            data: stVals,
            backgroundColor: ['#64748b','#0ea5e9','#3b82f6','#1d4ed8','#f59e0b','#8b5cf6','#10b981','#16a34a','#ef4444'],
            borderRadius: 6
          }]
        },
        options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } }
      });

      const elMap = {
        ELIGIBLE: 'Đủ điều kiện BH',
        INELIGIBLE: 'Ngoài bảo hành',
        INSUFFICIENT_INFO: 'Chưa đủ thông tin'
      };
      const elLabels = Object.keys(data.eligibility_distribution).map(k => elMap[k] || k);
      const elVals = Object.values(data.eligibility_distribution);
      if (eligChartObj) eligChartObj.destroy();
      eligChartObj = new Chart(document.getElementById('eligChart'), {
        type: 'doughnut',
        data: {
          labels: elLabels,
          datasets: [{
            data: elVals,
            backgroundColor: ['#16a34a', '#ef4444', '#f59e0b']
          }]
        }
      });

      const techBody = document.getElementById('techTableBody');
      if (!data.technician_performance.length) {
        techBody.innerHTML = '<tr><td colspan="7" style="text-align:center;color:#64748b;">Chưa có dữ liệu phân công kỹ thuật viên</td></tr>';
      } else {
        techBody.innerHTML = data.technician_performance.map(t => `
          <tr>
            <td><strong>${t.technician_id}</strong></td>
            <td>${t.technician_name}</td>
            <td>${t.total_assigned}</td>
            <td style="color:#2563eb;font-weight:700;">${t.in_progress}</td>
            <td style="color:#16a34a;font-weight:700;">${t.completed}</td>
            <td style="color:#dc2626;font-weight:700;">${t.overdue}</td>
            <td>${t.completion_rate_pct}%</td>
          </tr>
        `).join('');
      }

      const ovBody = document.getElementById('overdueTableBody');
      if (!data.overdue_tickets_list.length) {
        ovBody.innerHTML = '<tr><td colspan="6" style="text-align:center;color:#64748b;">Không có phiếu quá hạn trong bộ lọc hiện tại</td></tr>';
      } else {
        ovBody.innerHTML = data.overdue_tickets_list.map(o => `
          <tr>
            <td><strong style="color:#1e3a8a;">${o.ticket_id}</strong></td>
            <td>${o.model_name}<br><small style="color:#64748b;">${o.serial_number}</small></td>
            <td><span class="pill pill-amber">${o.status}</span></td>
            <td>${o.technician_name}</td>
            <td>${o.promised_return_date}</td>
            <td><span class="pill pill-red">+${o.days_overdue} ngày</span></td>
          </tr>
        `).join('');
      }

      const stockBody = document.getElementById('stockTableBody');
      if (!data.low_stock_parts || !data.low_stock_parts.length) {
        stockBody.innerHTML = '<tr><td colspan="6" style="text-align:center;color:#64748b;">Tất cả linh kiện trong kho đều đạt ngưỡng an toàn</td></tr>';
      } else {
        stockBody.innerHTML = data.low_stock_parts.map(p => `
          <tr>
            <td><strong>${p.part_code}</strong></td>
            <td>${p.part_name}</td>
            <td>${p.unit}</td>
            <td style="font-weight:700;">${p.stock_quantity}</td>
            <td>${p.minimum_threshold}</td>
            <td><span class="pill ${p.stock_status === 'OUT_OF_STOCK' ? 'pill-red' : 'pill-amber'}">${p.stock_status}</span></td>
          </tr>
        `).join('');
      }
    }

    async function seedData() {
      const res = await fetch('/api/seed', { method: 'POST' });
      const data = await res.json();
      alert(data.message || data.error || 'Đã nạp dữ liệu vào PostgreSQL');
      await loadFilterOptions();
      await loadDashboard();
    }

    function resetFilters() {
      document.getElementById('fStart').value = '';
      document.getElementById('fEnd').value = '';
      document.getElementById('fTech').value = 'ALL';
      document.getElementById('fStatus').value = 'ALL';
      document.getElementById('fModel').value = 'ALL';
      loadDashboard();
    }

    function exportFile(fmt) {
      window.location.href = `/api/export?format=${fmt}&` + buildQueryParams();
    }

    (async () => {
      await loadFilterOptions();
      await loadDashboard();
    })();
  </script>
</body>
</html>
"""


class DashboardRequestHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: dict, status_code: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _param(self, qs: dict, key: str, default: str | None = None) -> str | None:
        vals = qs.get(key)
        return vals[0] if vals else default

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/seed":
            try:
                inserted = seed_postgresql_analytics_data(36)
                self._send_json(
                    {"message": f"Đã nạp thành công {inserted} phiếu bảo hành mới vào PostgreSQL!"},
                    200,
                )
            except Exception as exc:
                self._send_json({"error": str(exc)}, 500)
        else:
            self._send_json({"error": "Endpoint không tồn tại"}, 404)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)

        if parsed.path in ("/", "/dashboard"):
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        try:
            actor = self._param(qs, "actor_user_id", "USR_ADMIN_01") or "USR_ADMIN_01"

            if parsed.path == "/api/options":
                opts = DASHBOARD_SERVICE.get_filter_options(actor_user_id=actor)
                self._send_json(opts, 200)
                return

            kwargs = dict(
                actor_user_id=actor,
                start_date=self._param(qs, "start_date"),
                end_date=self._param(qs, "end_date"),
                technician_id=self._param(qs, "technician_id"),
                status=self._param(qs, "status"),
                model_name=self._param(qs, "model_name"),
            )

            if parsed.path == "/api/summary":
                summary = DASHBOARD_SERVICE.get_dashboard_summary(**kwargs)
                self._send_json(summary, 200)
                return

            if parsed.path == "/api/export":
                fmt = (self._param(qs, "format", "csv") or "csv").lower()
                if fmt == "pdf":
                    stream = DASHBOARD_SERVICE.export_report_pdf(**kwargs)
                    ctype = "application/pdf"
                    fname = "BaoCao_ThongKe_BaoHanh_A4.pdf"
                else:
                    stream = DASHBOARD_SERVICE.export_report_excel(**kwargs)
                    ctype = "text/csv; charset=utf-8"
                    fname = "BaoCao_ThongKe_BaoHanh.csv"

                content = stream.read()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
                return

            self._send_json({"error": "Endpoint không tồn tại"}, 404)

        except DashboardServiceError as exc:
            self._send_json({"error": str(exc)}, 403)
        except Exception as exc:
            self._send_json({"error": f"Lỗi kết nối/truy vấn PostgreSQL: {exc}"}, 500)


if __name__ == "__main__":
    server = HTTPServer(("127.0.0.1", 8080), DashboardRequestHandler)
    print("Warranty Analytics Command Center (PostgreSQL) đang chạy tại: http://127.0.0.1:8080/dashboard")
    server.serve_forever()