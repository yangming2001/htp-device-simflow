import html
from pathlib import Path


def render_dashboard_html(report, output_path):
    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    breakdown = report.get("status_breakdown", {})
    statuses = [
        "CONVERGED",
        "SCF_OSCILLATION",
        "IONIC_UNCONVERGED",
        "TRUNCATED_OR_ERROR",
    ]
    max_val = max([breakdown.get(s, 0) for s in statuses] + [1])

    bars_svg = []
    bar_width = 90
    gap = 35
    base_y = 190
    for idx, st in enumerate(statuses):
        val = int(breakdown.get(st, 0))
        height = int((val / float(max_val)) * 130)
        x = 50 + idx * (bar_width + gap)
        y = base_y - height
        bars_svg.append(
            '<rect x="{}" y="{}" width="{}" height="{}" rx="4" fill="#2b6cb0" />'
            '<text x="{}" y="{}" font-size="12" text-anchor="middle" fill="#1a202c">{}</text>'
            '<text x="{}" y="{}" font-size="11" text-anchor="middle" fill="#4a5568">{}</text>'.format(
                x, y, bar_width, height,
                x + bar_width // 2, max(y - 6, 18), val,
                x + bar_width // 2, base_y + 18, st,
            )
        )

    rows_html = []
    for c in report.get("cases", []):
        actions_str = " | ".join(c.get("actions", []))
        rows_html.append(
            "<tr>"
            "<td>{}</td>"
            "<td>{}</td>"
            "<td>{}</td>"
            "<td>{}</td>"
            "<td>{}</td>"
            "<td>{}</td>"
            "<td>{}</td>"
            "<td>{}</td>"
            "</tr>".format(
                html.escape(str(c.get("case_name", ""))),
                html.escape(str(c.get("status", ""))),
                html.escape(str(c.get("converged", ""))),
                html.escape(str(c.get("retries", 0))),
                html.escape(str(c.get("elapsed_sec", 0.0))),
                html.escape(str(c.get("ionic_steps", 0))),
                html.escape(actions_str),
                html.escape(str(c.get("reason", ""))),
            )
        )

    content = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>HTP Device SimFlow Dashboard</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 24px; color: #1a202c; }}
    .kpi {{ display: flex; gap: 20px; margin-bottom: 20px; }}
    .card {{ border: 1px solid #cbd5e0; border-radius: 6px; padding: 12px 16px; }}
    table {{ border-collapse: collapse; width: 100%; margin-top: 16px; font-size: 13px; }}
    th, td {{ border: 1px solid #cbd5e0; padding: 8px; text-align: left; }}
    th {{ background: #edf2f7; }}
  </style>
</head>
<body>
  <h1>HTP Device SimFlow Batch Summary</h1>
  <div class="kpi">
    <div class="card"><strong>Total Cases:</strong> {total}</div>
    <div class="card"><strong>Converged:</strong> {conv} ({rate}%)</div>
    <div class="card"><strong>Total Retries:</strong> {retries}</div>
    <div class="card"><strong>Total Elapsed (s):</strong> {elapsed}</div>
  </div>
  <svg width="560" height="230" xmlns="http://www.w3.org/2000/svg">
    <line x1="30" y1="{base_y}" x2="530" y2="{base_y}" stroke="#718096" stroke-width="1.5" />
    {bars}
  </svg>
  <table>
    <thead>
      <tr>
        <th>Case</th><th>Status</th><th>Converged</th><th>Retries</th>
        <th>Elapsed (s)</th><th>Ionic Steps</th><th>Actions</th><th>Reason</th>
      </tr>
    </thead>
    <tbody>
      {rows}
    </tbody>
  </table>
</body>
</html>
""".format(
        total=report.get("total_cases", 0),
        conv=report.get("converged_cases", 0),
        rate=report.get("convergence_rate", 0.0),
        retries=report.get("total_retries", 0),
        elapsed=report.get("total_elapsed_sec", 0.0),
        base_y=base_y,
        bars="\n    ".join(bars_svg),
        rows="\n      ".join(rows_html),
    )

    out_file.write_text(content, encoding="utf-8")
    return out_file


class DashboardVisualizer:
    def __init__(self, output_path="sim_dashboard.html"):
        self.output_path = Path(output_path)

    def generate(self, report, output_path=None):
        target = Path(output_path) if output_path is not None else self.output_path
        return render_dashboard_html(report, target)
