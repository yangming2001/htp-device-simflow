import argparse
import html
import json
import logging
from pathlib import Path
from typing import Any, Dict, List

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("simflow.visualizer")

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False


class SimulationVisualizer:
    """高通量仿真结果自动化图表生成器（支持 Matplotlib PNG 与纯标准库 SVG/HTML 双后端）"""

    def __init__(self, json_path: Path, output_prefix: str = "sim_dashboard", force_threshold: float = 0.02):
        self.json_path = json_path
        self.output_prefix = output_prefix
        self.force_threshold = force_threshold

    def load_data(self) -> List[Dict[str, Any]]:
        if not self.json_path.exists():
            raise FileNotFoundError(f"未找到结构化数据文件: {self.json_path}")
        with self.json_path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def render(self) -> None:
        records = self.load_data()
        valid_records = [r for r in records if r.get("total_energy_ev") is not None]
        if not valid_records:
            logger.warning("没有可用于绘图的有效能量数据。")
            return

        if HAS_MATPLOTLIB:
            self._render_png(valid_records)
        else:
            logger.info("未检测到 matplotlib，自动切换至零依赖矢量 HTML/SVG 看板渲染模式...")
            self._render_html_svg(valid_records)

    def _render_png(self, valid_records: List[Dict[str, Any]]) -> None:
        labels = [r["task_path"] for r in valid_records]
        energies = [r["total_energy_ev"] for r in valid_records]
        forces = [r.get("max_force_ev_ang") or 0.0 for r in valid_records]
        fermi_levels = [r.get("e_fermi_ev") or 0.0 for r in valid_records]
        colors = ["#2b8a3e" if r["status"] == "CONVERGED" else "#c92a2a" for r in valid_records]

        plt.rcParams["axes.unicode_minus"] = False
        fig, axes = plt.subplots(3, 1, figsize=(10, 9), dpi=200, sharex=True)
        fig.suptitle("HTP First-Principles Simulation Summary Dashboard", fontsize=13, fontweight="bold")

        min_e = min(energies)
        rel_energies_mev = [(e - min_e) * 1000.0 for e in energies]
        axes[0].bar(labels, rel_energies_mev, color=colors, alpha=0.85, width=0.55)
        axes[0].set_ylabel("Delta E (meV)")
        axes[0].set_title("Relative Total Energy (Green = Converged, Red = Unconverged)", fontsize=10)
        axes[0].grid(axis="y", linestyle="--", alpha=0.4)

        axes[1].bar(labels, forces, color="#1971c2", alpha=0.85, width=0.55)
        axes[1].axhline(
            self.force_threshold, color="#e03131", linestyle="--", linewidth=1.2,
            label=f"Threshold ({self.force_threshold} eV/A)"
        )
        axes[1].set_ylabel("Max Force (eV/A)")
        axes[1].set_title("Residual Atomic Force Check", fontsize=10)
        axes[1].legend(loc="upper right", fontsize=8)
        axes[1].grid(axis="y", linestyle="--", alpha=0.4)

        axes[2].plot(labels, fermi_levels, marker="o", color="#5f3dc4", linewidth=1.8, markersize=6)
        axes[2].set_ylabel("Fermi Level (eV)")
        axes[2].set_title("Fermi Energy Shift Across Calculation Stages", fontsize=10)
        axes[2].grid(True, linestyle="--", alpha=0.4)

        plt.xticks(rotation=30, ha="right", fontsize=9)
        plt.tight_layout(rect=[0, 0, 1, 0.96])
        out_file = Path(f"{self.output_prefix}.png")
        plt.savefig(str(out_file))
        plt.close(fig)
        logger.info(f"PNG 监控看板已生成: {out_file.resolve()}")

    def _build_svg_bar_chart(
        self, title: str, unit: str, labels: List[str], values: List[float],
        colors: List[str], threshold: float = -1.0
    ) -> str:
        width, height = 860, 240
        pad_l, pad_r, pad_t, pad_b = 65, 25, 35, 65
        plot_w = width - pad_l - pad_r
        plot_h = height - pad_t - pad_b

        max_val = max(max(values), threshold * 1.15 if threshold > 0 else 0.0, 1e-6)
        n = len(values)
        step_x = plot_w / max(n, 1)
        bar_w = min(42.0, step_x * 0.58)

        bars_svg = []
        for i, (lbl, val, col) in enumerate(zip(labels, values, colors)):
            bh = (val / max_val) * plot_h
            bx = pad_l + i * step_x + (step_x - bar_w) / 2.0
            by = pad_t + plot_h - bh
            safe_lbl = html.escape(lbl)
            bars_svg.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" '
                f'fill="{col}" rx="3"><title>{safe_lbl}: {val:.4f} {unit}</title></rect>'
            )
            lx = bx + bar_w / 2.0
            ly = pad_t + plot_h + 14
            bars_svg.append(
                f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="11" fill="#495057" '
                f'text-anchor="end" transform="rotate(-28 {lx:.1f},{ly:.1f})">{safe_lbl}</text>'
            )

        thresh_svg = ""
        if threshold > 0:
            ty = pad_t + plot_h - (threshold / max_val) * plot_h
            thresh_svg = (
                f'<line x1="{pad_l}" y1="{ty:.1f}" x2="{width - pad_r}" y2="{ty:.1f}" '
                f'stroke="#e03131" stroke-width="1.5" stroke-dasharray="5,4" />'
                f'<text x="{width - pad_r - 4}" y="{ty - 5:.1f}" font-size="11" '
                f'fill="#e03131" text-anchor="end">Threshold: {threshold} {unit}</text>'
            )

        return f"""
        <svg viewBox="0 0 {width} {height}" style="width:100%;max-width:{width}px;background:#fff;border:1px solid #dee2e6;border-radius:8px;margin-bottom:18px;">
            <text x="{pad_l}" y="22" font-size="14" font-weight="bold" fill="#212529">{html.escape(title)} ({html.escape(unit)})</text>
            <line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + plot_h}" stroke="#adb5bd" />
            <line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{width - pad_r}" y2="{pad_t + plot_h}" stroke="#adb5bd" />
            <text x="{pad_l - 8}" y="{pad_t + 8}" font-size="11" fill="#868e96" text-anchor="end">{max_val:.2f}</text>
            <text x="{pad_l - 8}" y="{pad_t + plot_h}" font-size="11" fill="#868e96" text-anchor="end">0</text>
            {''.join(bars_svg)}
            {thresh_svg}
        </svg>
        """

    def _render_html_svg(self, valid_records: List[Dict[str, Any]]) -> None:
        labels = [r["task_path"] for r in valid_records]
        energies = [r["total_energy_ev"] for r in valid_records]
        min_e = min(energies)
        rel_energies = [(e - min_e) * 1000.0 for e in energies]
        forces = [r.get("max_force_ev_ang") or 0.0 for r in valid_records]
        status_colors = ["#2b8a3e" if r["status"] == "CONVERGED" else "#c92a2a" for r in valid_records]
        force_colors = ["#1971c2"] * len(valid_records)

        svg_energy = self._build_svg_bar_chart(
            "Relative Total Energy (Green=Converged, Red=Unconverged)", "meV", labels, rel_energies, status_colors
        )
        svg_force = self._build_svg_bar_chart(
            "Residual Maximum Atomic Force", "eV/A", labels, forces, force_colors, threshold=self.force_threshold
        )

        rows_html = []
        for r in valid_records:
            badge_bg = "#d3f9d8" if r["status"] == "CONVERGED" else "#ffe3e3"
            badge_fg = "#2b8a3e" if r["status"] == "CONVERGED" else "#c92a2a"
            rows_html.append(
                f"<tr><td>{html.escape(r['task_path'])}</td><td>{r['calc_type']}</td>"
                f"<td><span style='background:{badge_bg};color:{badge_fg};padding:2px 8px;border-radius:4px;font-weight:bold;font-size:12px;'>{r['status']}</span></td>"
                f"<td>{r['total_energy_ev']:.6f}</td><td>{r.get('e_fermi_ev', '-')}</td>"
                f"<td>{r.get('max_force_ev_ang', '-')}</td></tr>"
            )

        html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>HTP Simulation Dashboard</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f8f9fa; color: #212529; padding: 24px; max-width: 900px; margin: auto; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #e9ecef; text-align: left; font-size: 13px; }}
  th {{ background: #f1f3f5; font-weight: 600; }}
</style></head><body>
  <h2>HTP First-Principles Simulation Dashboard</h2>
  {svg_energy}
  {svg_force}
  <table><thead><tr><th>Task Path</th><th>Type</th><th>Status</th><th>Total Energy (eV)</th><th>Fermi Level (eV)</th><th>Max Force (eV/A)</th></tr></thead>
  <tbody>{''.join(rows_html)}</tbody></table>
</body></html>"""

        out_file = Path(f"{self.output_prefix}.html")
        out_file.write_text(html_doc, encoding="utf-8")
        logger.info(f"零依赖矢量 HTML 监控看板已生成: {out_file.resolve()}")


def main() -> None:
    cli = argparse.ArgumentParser(description="仿真结构化结果自动化可视化工具")
    cli.add_argument("-i", "--input", default="sim_summary.json", help="parser 生成的 JSON 文件路径")
    cli.add_argument("-o", "--output", default="sim_dashboard", help="输出看板文件名前缀")
    cli.add_argument("-f", "--fmax", type=float, default=0.02, help="力收敛参考阈值 (eV/A)")
    args = cli.parse_args()

    viz = SimulationVisualizer(
        json_path=Path(args.input),
        output_prefix=args.output,
        force_threshold=args.fmax,
    )
    viz.render()


if __name__ == "__main__":
    main()
