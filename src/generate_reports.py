"""Generate data-quality report, insights summary, and interactive HTML dashboard."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def generate_dq_report(metrics: dict, quarantine_df: pd.DataFrame, out_path: Path) -> None:
    dq = metrics["data_quality"]
    q_counts = quarantine_df["dq_reason"].value_counts().to_dict() if len(quarantine_df) else {}

    lines = [
        "# Data Quality Report",
        "",
        "## 1. Pipeline Audit Summary",
        "",
        "| Metric | Count / Value |",
        "|---|---:|",
        f"| Raw Input Records | {dq['raw_rows']:,} |",
        f"| Clean Valid Records | {dq['clean_rows']:,} |",
        f"| Quarantined Records | {dq['quarantined_rows']:,} |",
        f"| Data Retention Rate | {dq['retention_rate_pct']}% |",
        f"| Missing Country Standardized to `UNK` | {dq['missing_country_standardized_to_UNK']:,} |",
        f"| Missing Children Imputed to `0` | {dq['missing_children_imputed_zero']:,} |",
        "",
        "## 2. Key Test Case & Quarantine Breakdown",
        "",
        "| DQ Rule / Test Case | Quarantined Rows | Handling Policy |",
        "|---|---:|---|",
        f"| Exact Duplicate Bookings (`DUPLICATE_BOOKING`) | {q_counts.get('DUPLICATE_BOOKING', 0):,} | First occurrence retained; duplicates moved to quarantine |",
        f"| Zero-Night Stays (`ZERO_NIGHT_STAY`) | {q_counts.get('ZERO_NIGHT_STAY', 0):,} | Quarantined where `stays_in_weekend_nights + stays_in_week_nights == 0` |",
        f"| Zero-Guest Bookings (`ZERO_GUEST_BOOKING`) | {q_counts.get('ZERO_GUEST_BOOKING', 0):,} | Quarantined where `adults + children + babies == 0` |",
        f"| Negative ADR (`NEGATIVE_ADR`) | {q_counts.get('NEGATIVE_ADR', 0):,} | Quarantined where `adr < 0` |",
        f"| Extreme ADR Outlier (`EXTREME_ADR_OUTLIER`) | {q_counts.get('EXTREME_ADR_OUTLIER', 0):,} | Quarantined where `adr > 1500` |",
        "",
        "## 3. Missing Country Treatment",
        "",
        f"- Raw records with `NULL`, empty, or `NaN` country codes (**{dq['missing_country_standardized_to_UNK']:,}** rows) were **preserved** rather than dropped, standardized to `'UNK'` (`is_missing_country = 1` in `DIM_COUNTRY`), so revenue and monthly cancellation totals remain unbiased.",
        "- All quarantined rows are persisted in `data/processed/dq_quarantine.csv` and Oracle table `DQ_BOOKING_QUARANTINE` for auditability.",
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")


def generate_insights_summary(metrics: dict, clean_df: pd.DataFrame, out_path: Path) -> None:
    k = metrics["kpis"]
    by_month = sorted(metrics["by_month"], key=lambda x: x["cancellation_rate_pct"], reverse=True)
    peak_m = by_month[0]
    low_m = by_month[-1]

    by_seg = sorted(metrics["by_segment"], key=lambda x: x["cancellation_rate_pct"], reverse=True)
    by_lead = metrics["by_lead_time"]
    by_hotel = {h["hotel"]: h for h in metrics["by_hotel"]}
    by_dep = {d["deposit_type"]: d for d in metrics["by_deposit"]}
    by_risk = {r["risk_tier"]: r for r in metrics["by_risk_tier"]}

    no_req_cancel = round(float(clean_df.loc[clean_df["total_of_special_requests"] == 0, "is_canceled"].mean() * 100), 2)
    with_req_cancel = round(float(clean_df.loc[clean_df["total_of_special_requests"] > 0, "is_canceled"].mean() * 100), 2)
    upgraded_cancel = round(float(clean_df.loc[clean_df["room_type_changed"] == 1, "is_canceled"].mean() * 100), 2)
    not_upgraded_cancel = round(float(clean_df.loc[clean_df["room_type_changed"] == 0, "is_canceled"].mean() * 100), 2)

    lines = [
        "# Executive Insights Summary",
        "",
        "## 1. Portfolio Overview",
        f"- Across **{k['total_bookings']:,}** valid bookings, **{k['canceled_bookings']:,}** were cancelled, yielding an overall cancellation rate of **{k['overall_cancellation_rate_pct']}%**.",
        f"- Total potential room revenue was **${k['potential_revenue']:,.2f}**, of which **${k['lost_revenue']:,.2f}** was lost to cancellations (**{k['revenue_realization_rate_pct']}%** revenue realization rate).",
        f"- Cancelled bookings averaged **{k['avg_lead_time_canceled']} days** of lead time compared to **{k['avg_lead_time_realized']} days** for realized stays.",
        "",
        "## 2. Seasonality & Property Comparison",
        f"- **Peak Cancellation Month:** **{peak_m['arrival_date_month']}** recorded the highest cancellation rate at **{peak_m['cancellation_rate_pct']}%** ({peak_m['canceled_bookings']:,} / {peak_m['total_bookings']:,} bookings, ${peak_m['lost_revenue']:,.2f} lost revenue).",
        f"- **Lowest Cancellation Month:** **{low_m['arrival_date_month']}** had the lowest rate at **{low_m['cancellation_rate_pct']}%**.",
        f"- **City Hotel vs. Resort Hotel:** City Hotel recorded a **{by_hotel['City Hotel']['cancellation_rate_pct']}%** cancellation rate (avg ADR ${by_hotel['City Hotel']['avg_adr']:.2f}) versus **{by_hotel['Resort Hotel']['cancellation_rate_pct']}%** at Resort Hotel (avg ADR ${by_hotel['Resort Hotel']['avg_adr']:.2f}).",
        "",
        "## 3. Lead-Time & Channel Dynamics",
        "| Lead-Time Bucket | Bookings | Cancellation Rate | Lost Revenue |",
        "|---|---:|---:|---:|",
    ]
    for row in by_lead:
        lines.append(
            f"| {row['lead_time_bucket']} | {row['total_bookings']:,} | {row['cancellation_rate_pct']}% | ${row['lost_revenue']:,.2f} |"
        )

    lines += [
        "",
        f"- **Highest-Risk Segments:** **{by_seg[0]['market_segment']}** ({by_seg[0]['cancellation_rate_pct']}%) and **{by_seg[1]['market_segment']}** ({by_seg[1]['cancellation_rate_pct']}%) account for the bulk of cancellations, whereas Direct ({next(s['cancellation_rate_pct'] for s in by_seg if s['market_segment']=='Direct')}%) and Corporate ({next(s['cancellation_rate_pct'] for s in by_seg if s['market_segment']=='Corporate')}%) remain highly sticky.",
        "",
        "## 4. High-Risk Booking Profile",
        "Bookings most likely to cancel exhibit a clear multi-factor signature:",
        f"1. **Long Booking Horizon (> 90 Days):** Cancellation probability climbs sharply from **{by_lead[0]['cancellation_rate_pct']}%** (`0-7 Days`) to **{by_lead[-1]['cancellation_rate_pct']}%** (`181+ Days`).",
        f"2. **Non-Refundable / Group Commitments:** `Non Refund` deposits show a **{by_dep.get('Non Refund', {}).get('cancellation_rate_pct', 0)}%** cancellation rate (heavily concentrated in long-lead `Groups` and `Offline TA/TO` blocks).",
        f"3. **Zero Special Requests:** Guests with 0 special requests cancelled at **{no_req_cancel}%**, compared to **{with_req_cancel}%** for guests with 1+ special requests.",
        f"4. **No Room Reassignment / Upgrade:** Bookings without room type reassignment cancelled at **{not_upgraded_cancel}%**, versus **{upgraded_cancel}%** when assigned a different room.",
        f"5. **Risk Tier Validation:** The `High` risk tier captured **{by_risk.get('High', {}).get('total_bookings', 0):,}** bookings with an actual cancellation rate of **{by_risk.get('High', {}).get('cancellation_rate_pct', 0)}%** (versus **{by_risk.get('Low', {}).get('cancellation_rate_pct', 0)}%** in `Low` risk).",
        "",
        "## 5. Actionable Recommendations",
        "1. **Lead-Time Tiered Reconfirmation:** Trigger automated SMS/email reconfirmation and partial-prepayment incentives at T-30 and T-14 days for `91+ Days` bookings with zero special requests.",
        "2. **Channel-Specific Overbooking Buffers:** Apply dynamic overbooking allowances in peak summer months (June–August) specifically for `Online TA` and `Groups` inventory.",
        "3. **Encourage Engagement Early:** Prompt guests for special requests (bedding, floor preference, airport transfer) shortly after booking—engagement strongly correlates with lower attrition.",
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")


def generate_html_dashboard(clean_df: pd.DataFrame, metrics: dict, out_path: Path) -> None:
    """Build a standalone interactive HTML/JS dashboard with live slicers."""
    # Pre-aggregate compact records by slice dimensions so the HTML runs fast offline
    agg = (
        clean_df.groupby(
            [
                "hotel",
                "arrival_date_year",
                "arrival_month_num",
                "arrival_date_month",
                "distribution_channel",
                "market_segment",
                "deposit_type",
                "lead_time_bucket",
                "risk_tier",
            ],
            as_index=False,
        )
        .agg(
            bookings=("booking_id", "count"),
            canceled=("is_canceled", "sum"),
            potential_rev=("expected_revenue", "sum"),
            lost_rev=("lost_revenue", "sum"),
            lead_sum=("lead_time", "sum"),
            adr_sum=("adr", "sum"),
        )
    )
    records_json = agg.to_json(orient="records")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Hotel Booking & Cancellation Analysis — Interactive Dashboard</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.3/dist/chart.umd.min.js"></script>
  <style>
    :root {{
      --bg: #0f172a;
      --card: #1e293b;
      --border: #334155;
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --danger: #f87171;
      --success: #34d399;
      --warn: #fbbf24;
    }}
    * {{ box-sizing: border-box; font-family: 'Segoe UI', system-ui, -apple-system, sans-serif; }}
    body {{ margin: 0; background: var(--bg); color: var(--text); padding: 24px; }}
    .header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 20px; }}
    .header h1 {{ margin: 0; font-size: 1.55rem; }}
    .header p {{ margin: 4px 0 0; color: var(--muted); font-size: 0.9rem; }}
    .filters {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; background: var(--card); border: 1px solid var(--border); padding: 14px; border-radius: 12px; margin-bottom: 20px; }}
    .filter-group label {{ display: block; font-size: 0.75rem; color: var(--muted); margin-bottom: 5px; text-transform: uppercase; letter-spacing: 0.04em; }}
    .filter-group select, .reset-btn {{ width: 100%; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--border); background: #0f172a; color: var(--text); font-size: 0.88rem; }}
    .reset-btn {{ background: #0284c7; border-color: #0284c7; font-weight: 600; cursor: pointer; margin-top: 19px; }}
    .reset-btn:hover {{ background: #0369a1; }}
    .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 14px; margin-bottom: 20px; }}
    .kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; }}
    .kpi .label {{ font-size: 0.78rem; color: var(--muted); text-transform: uppercase; }}
    .kpi .value {{ font-size: 1.65rem; font-weight: 700; margin-top: 6px; }}
    .kpi .sub {{ font-size: 0.8rem; color: var(--muted); margin-top: 4px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(440px, 1fr)); gap: 16px; }}
    .panel {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; }}
    .panel h3 {{ margin: 0 0 12px; font-size: 1rem; color: #e2e8f0; }}
    canvas {{ max-height: 290px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.86rem; }}
    th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }}
    th {{ color: var(--muted); font-weight: 600; }}
    .badge {{ padding: 2px 8px; border-radius: 999px; font-size: 0.75rem; font-weight: 600; }}
    .badge-high {{ background: rgba(248,113,113,0.2); color: #fca5a5; }}
    .badge-med {{ background: rgba(251,191,36,0.2); color: #fde68a; }}
    .badge-low {{ background: rgba(52,211,153,0.2); color: #6ee7b7; }}
  </style>
</head>
<body>
  <div class="header">
    <div>
      <h1>Hotel Booking &amp; Cancellation Analysis</h1>
      <p>Project #20 Companion Dashboard | Star-Schema Verified Metrics ({metrics['kpis']['total_bookings']:,} Valid Bookings)</p>
    </div>
  </div>

  <div class="filters">
    <div class="filter-group">
      <label for="fHotel">Hotel Property</label>
      <select id="fHotel"><option value="ALL">All Hotels</option></select>
    </div>
    <div class="filter-group">
      <label for="fYear">Arrival Year</label>
      <select id="fYear"><option value="ALL">All Years</option></select>
    </div>
    <div class="filter-group">
      <label for="fChannel">Distribution Channel</label>
      <select id="fChannel"><option value="ALL">All Channels</option></select>
    </div>
    <div class="filter-group">
      <label for="fDeposit">Deposit Type</label>
      <select id="fDeposit"><option value="ALL">All Deposit Types</option></select>
    </div>
    <div class="filter-group">
      <label for="fLead">Lead-Time Bucket</label>
      <select id="fLead"><option value="ALL">All Lead Times</option></select>
    </div>
    <div class="filter-group">
      <button class="reset-btn" id="resetBtn">Reset Filters</button>
    </div>
  </div>

  <div class="kpis">
    <div class="kpi"><div class="label">Total Bookings</div><div class="value" id="kTotal">-</div><div class="sub" id="kRealized">-</div></div>
    <div class="kpi"><div class="label">Cancellation Rate</div><div class="value" style="color:var(--danger)" id="kRate">-</div><div class="sub" id="kCanceled">-</div></div>
    <div class="kpi"><div class="label">Lost Revenue</div><div class="value" style="color:var(--warn)" id="kLost">-</div><div class="sub" id="kPotential">-</div></div>
    <div class="kpi"><div class="label">Avg Lead Time</div><div class="value" style="color:var(--accent)" id="kLead">-</div><div class="sub">Days before arrival</div></div>
    <div class="kpi"><div class="label">Average Daily Rate</div><div class="value" style="color:var(--success)" id="kAdr">-</div><div class="sub">Across filtered bookings</div></div>
  </div>

  <div class="grid">
    <div class="panel">
      <h3>Monthly Booking Volume &amp; Cancellation Rate (%)</h3>
      <canvas id="monthChart"></canvas>
    </div>
    <div class="panel">
      <h3>Cancellation Rate by Lead-Time Bucket (%)</h3>
      <canvas id="leadChart"></canvas>
    </div>
    <div class="panel">
      <h3>Cancellation Rate by Market Segment (%)</h3>
      <canvas id="segChart"></canvas>
    </div>
    <div class="panel">
      <h3>Risk Tier Breakdown (Drill-Down Summary)</h3>
      <table>
        <thead><tr><th>Risk Tier</th><th>Bookings</th><th>Cancelled</th><th>Cancel Rate</th><th>Lost Revenue</th></tr></thead>
        <tbody id="riskTable"></tbody>
      </table>
    </div>
  </div>

  <script>
    const RAW_DATA = {records_json};
    const LEAD_ORDER = ["0-7 Days", "8-30 Days", "31-90 Days", "91-180 Days", "181+ Days"];
    const MONTHS = ["January","February","March","April","May","June","July","August","September","October","November","December"];

    const fHotel = document.getElementById("fHotel");
    const fYear = document.getElementById("fYear");
    const fChannel = document.getElementById("fChannel");
    const fDeposit = document.getElementById("fDeposit");
    const fLead = document.getElementById("fLead");

    function populate(select, values) {{
      values.forEach(v => {{
        const opt = document.createElement("option");
        opt.value = String(v);
        opt.textContent = String(v);
        select.appendChild(opt);
      }});
    }}

    populate(fHotel, [...new Set(RAW_DATA.map(d => d.hotel))].sort());
    populate(fYear, [...new Set(RAW_DATA.map(d => d.arrival_date_year))].sort());
    populate(fChannel, [...new Set(RAW_DATA.map(d => d.distribution_channel))].sort());
    populate(fDeposit, [...new Set(RAW_DATA.map(d => d.deposit_type))].sort());
    populate(fLead, LEAD_ORDER);

    let monthChart, leadChart, segChart;

    function fmtMoney(v) {{
      return "$" + Number(v).toLocaleString(undefined, {{ maximumFractionDigits: 0 }});
    }}

    function render() {{
      const rows = RAW_DATA.filter(d =>
        (fHotel.value === "ALL" || d.hotel === fHotel.value) &&
        (fYear.value === "ALL" || String(d.arrival_date_year) === fYear.value) &&
        (fChannel.value === "ALL" || d.distribution_channel === fChannel.value) &&
        (fDeposit.value === "ALL" || d.deposit_type === fDeposit.value) &&
        (fLead.value === "ALL" || d.lead_time_bucket === fLead.value)
      );

      const tot = rows.reduce((a, r) => a + r.bookings, 0);
      const canc = rows.reduce((a, r) => a + r.canceled, 0);
      const pot = rows.reduce((a, r) => a + r.potential_rev, 0);
      const lost = rows.reduce((a, r) => a + r.lost_rev, 0);
      const leadSum = rows.reduce((a, r) => a + r.lead_sum, 0);
      const adrSum = rows.reduce((a, r) => a + r.adr_sum, 0);

      document.getElementById("kTotal").textContent = tot.toLocaleString();
      document.getElementById("kRealized").textContent = `${{(tot - canc).toLocaleString()}} realized stays`;
      document.getElementById("kRate").textContent = tot ? `${{((canc / tot) * 100).toFixed(2)}}%` : "0.00%";
      document.getElementById("kCanceled").textContent = `${{canc.toLocaleString()}} cancelled`;
      document.getElementById("kLost").textContent = fmtMoney(lost);
      document.getElementById("kPotential").textContent = `of ${{fmtMoney(pot)}} potential`;
      document.getElementById("kLead").textContent = tot ? `${{(leadSum / tot).toFixed(1)}} d` : "0.0 d";
      document.getElementById("kAdr").textContent = tot ? `$${{(adrSum / tot).toFixed(2)}}` : "$0.00";

      // Monthly
      const mTotals = Array(12).fill(0), mCanc = Array(12).fill(0);
      rows.forEach(r => {{ mTotals[r.arrival_month_num - 1] += r.bookings; mCanc[r.arrival_month_num - 1] += r.canceled; }});
      const mRates = mTotals.map((t, i) => t ? Number(((mCanc[i] / t) * 100).toFixed(2)) : 0);

      if (monthChart) monthChart.destroy();
      monthChart = new Chart(document.getElementById("monthChart"), {{
        data: {{
          labels: MONTHS.map(m => m.slice(0, 3)),
          datasets: [
            {{ type: "bar", label: "Bookings", data: mTotals, backgroundColor: "rgba(56,189,248,0.45)", yAxisID: "y" }},
            {{ type: "line", label: "Cancel Rate %", data: mRates, borderColor: "#f87171", backgroundColor: "#f87171", tension: 0.25, yAxisID: "y1" }}
          ]
        }},
        options: {{
          responsive: true,
          scales: {{
            y: {{ position: "left", ticks: {{ color: "#94a3b8" }}, grid: {{ color: "#334155" }} }},
            y1: {{ position: "right", min: 0, max: 60, ticks: {{ color: "#fca5a5" }}, grid: {{ drawOnChartArea: false }} }},
            x: {{ ticks: {{ color: "#cbd5e1" }}, grid: {{ display: false }} }}
          }},
          plugins: {{ legend: {{ labels: {{ color: "#e2e8f0" }} }} }}
        }}
      }});

      // Lead-Time Bucket
      const lMap = Object.fromEntries(LEAD_ORDER.map(b => [b, {{ t: 0, c: 0 }}]));
      rows.forEach(r => {{ lMap[r.lead_time_bucket].t += r.bookings; lMap[r.lead_time_bucket].c += r.canceled; }});
      const lRates = LEAD_ORDER.map(b => lMap[b].t ? Number(((lMap[b].c / lMap[b].t) * 100).toFixed(2)) : 0);

      if (leadChart) leadChart.destroy();
      leadChart = new Chart(document.getElementById("leadChart"), {{
        type: "bar",
        data: {{
          labels: LEAD_ORDER,
          datasets: [{{ label: "Cancellation Rate %", data: lRates, backgroundColor: "#f87171", borderRadius: 6 }}]
        }},
        options: {{
          scales: {{
            y: {{ min: 0, max: 80, ticks: {{ color: "#94a3b8" }}, grid: {{ color: "#334155" }} }},
            x: {{ ticks: {{ color: "#cbd5e1" }}, grid: {{ display: false }} }}
          }},
          plugins: {{ legend: {{ display: false }} }}
        }}
      }});

      // Segment
      const segMap = {{}};
      rows.forEach(r => {{
        if (!segMap[r.market_segment]) segMap[r.market_segment] = {{ t: 0, c: 0 }};
        segMap[r.market_segment].t += r.bookings;
        segMap[r.market_segment].c += r.canceled;
      }});
      const segEntries = Object.entries(segMap)
        .map(([k, v]) => [k, v.t ? Number(((v.c / v.t) * 100).toFixed(2)) : 0])
        .sort((a, b) => b[1] - a[1]);

      if (segChart) segChart.destroy();
      segChart = new Chart(document.getElementById("segChart"), {{
        type: "bar",
        data: {{
          labels: segEntries.map(e => e[0]),
          datasets: [{{ label: "Cancellation Rate %", data: segEntries.map(e => e[1]), backgroundColor: "#38bdf8", borderRadius: 6 }}]
        }},
        options: {{
          indexAxis: "y",
          scales: {{
            x: {{ min: 0, max: 80, ticks: {{ color: "#94a3b8" }}, grid: {{ color: "#334155" }} }},
            y: {{ ticks: {{ color: "#cbd5e1" }}, grid: {{ display: false }} }}
          }},
          plugins: {{ legend: {{ display: false }} }}
        }}
      }});

      // Risk tier table
      const rMap = {{ High: {{ t: 0, c: 0, l: 0 }}, Medium: {{ t: 0, c: 0, l: 0 }}, Low: {{ t: 0, c: 0, l: 0 }} }};
      rows.forEach(r => {{
        rMap[r.risk_tier].t += r.bookings;
        rMap[r.risk_tier].c += r.canceled;
        rMap[r.risk_tier].l += r.lost_rev;
      }});
      const tbody = document.getElementById("riskTable");
      tbody.innerHTML = ["High", "Medium", "Low"].map(tier => {{
        const d = rMap[tier];
        const rate = d.t ? ((d.c / d.t) * 100).toFixed(2) : "0.00";
        const cls = tier === "High" ? "badge-high" : (tier === "Medium" ? "badge-med" : "badge-low");
        return `<tr>
          <td><span class="badge ${{cls}}">${{tier}}</span></td>
          <td>${{d.t.toLocaleString()}}</td>
          <td>${{d.c.toLocaleString()}}</td>
          <td>${{rate}}%</td>
          <td>${{fmtMoney(d.l)}}</td>
        </tr>`;
      }}).join("");
    }}

    [fHotel, fYear, fChannel, fDeposit, fLead].forEach(el => el.addEventListener("change", render));
    document.getElementById("resetBtn").addEventListener("click", () => {{
      [fHotel, fYear, fChannel, fDeposit, fLead].forEach(el => el.value = "ALL");
      render();
    }});
    render();
  </script>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")


def main() -> None:
    root = Path(".")
    with open(root / "reports" / "metrics_summary.json", encoding="utf-8") as f:
        metrics = json.load(f)
    clean_df = pd.read_csv(root / "data" / "processed" / "hotel_bookings_clean.csv")
    quarantine_df = pd.read_csv(root / "data" / "processed" / "dq_quarantine.csv")

    generate_dq_report(metrics, quarantine_df, root / "reports" / "data_quality_report.md")
    generate_insights_summary(metrics, clean_df, root / "reports" / "insights_summary.md")
    generate_html_dashboard(clean_df, metrics, root / "dashboard" / "index.html")
    print("Generated data_quality_report.md, insights_summary.md, and dashboard/index.html")


if __name__ == "__main__":
    main()
