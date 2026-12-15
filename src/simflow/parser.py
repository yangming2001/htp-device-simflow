import csv
import json
import logging
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("simflow.parser")


class CalculationResult:
    """单次仿真任务的结构化结果模型（兼容 Python 3.6+）"""

    FIELDS = [
        "task_path",
        "calc_type",
        "status",
        "total_energy_ev",
        "e_fermi_ev",
        "max_force_ev_ang",
        "ionic_steps",
        "error_msg",
    ]

    def __init__(
        self,
        task_path: str,
        calc_type: str = "UNKNOWN",
        status: str = "ERROR",
        total_energy_ev: Optional[float] = None,
        e_fermi_ev: Optional[float] = None,
        max_force_ev_ang: Optional[float] = None,
        ionic_steps: int = 0,
        error_msg: str = "",
    ):
        self.task_path = task_path
        self.calc_type = calc_type
        self.status = status
        self.total_energy_ev = total_energy_ev
        self.e_fermi_ev = e_fermi_ev
        self.max_force_ev_ang = max_force_ev_ang
        self.ionic_steps = ionic_steps
        self.error_msg = error_msg

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_path": self.task_path,
            "calc_type": self.calc_type,
            "status": self.status,
            "total_energy_ev": self.total_energy_ev,
            "e_fermi_ev": self.e_fermi_ev,
            "max_force_ev_ang": self.max_force_ev_ang,
            "ionic_steps": self.ionic_steps,
            "error_msg": self.error_msg,
        }


class OutcarParser:
    """高鲁棒性流式输出解析器（自动识别弛豫 RELAX / 静态自洽 SCF / 非自洽 NSCF）"""

    TOTEN_PATTERN = re.compile(r"free\s+energy\s+TOTEN\s+=\s+([-\d.]+)")
    FERMI_PATTERN = re.compile(r"E-fermi\s*:\s*([-\d.]+)")
    NSW_PATTERN = re.compile(r"NSW\s*=\s*(\d+)")
    ICHARG_PATTERN = re.compile(r"ICHARG\s*=\s*(\d+)")
    NEW_IONIC_STEP_PATTERN = re.compile(r"Iteration\s+\d+\(\s*1\)")

    @classmethod
    def parse_file(cls, file_path: Path, base_path: Path) -> CalculationResult:
        rel_parent = file_path.parent.resolve().relative_to(base_path.resolve())
        task_path = str(rel_parent) if str(rel_parent) != "." else base_path.resolve().name

        if not file_path.exists():
            return CalculationResult(task_path=task_path, error_msg="Output file not found")

        last_energy: Optional[float] = None
        e_fermi: Optional[float] = None
        last_max_force: Optional[float] = None
        ionic_steps = 0
        nsw = 0
        icharg = 2
        ionic_converged = False
        elec_converged = False
        job_finished = False

        try:
            with file_path.open("r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if "NSW    =" in line:
                        m_nsw = cls.NSW_PATTERN.search(line)
                        if m_nsw:
                            nsw = int(m_nsw.group(1))

                    elif "ICHARG =" in line:
                        m_icharg = cls.ICHARG_PATTERN.search(line)
                        if m_icharg:
                            icharg = int(m_icharg.group(1))

                    elif "Iteration" in line and "(   1)" in line:
                        # 仅在每个新离子步的第 1 步电子迭代时重置电子步收敛标志
                        if cls.NEW_IONIC_STEP_PATTERN.search(line):
                            elec_converged = False

                    elif "aborting loop because EDIFF is reached" in line:
                        elec_converged = True

                    elif "E-fermi :" in line:
                        m_fermi = cls.FERMI_PATTERN.search(line)
                        if m_fermi:
                            e_fermi = float(m_fermi.group(1))

                    elif "free  energy   TOTEN" in line:
                        match = cls.TOTEN_PATTERN.search(line)
                        if match:
                            last_energy = float(match.group(1))
                            ionic_steps += 1

                    elif "TOTAL-FORCE (eV/Angst)" in line:
                        next(f, None)
                        step_forces = []
                        for force_line in f:
                            if "----" in force_line:
                                break
                            parts = force_line.split()
                            if len(parts) >= 6:
                                fx, fy, fz = map(float, parts[3:6])
                                step_forces.append(math.sqrt(fx ** 2 + fy ** 2 + fz ** 2))
                        if step_forces:
                            last_max_force = max(step_forces)

                    elif "reached required accuracy" in line:
                        ionic_converged = True

                    elif "General timing and accounting" in line:
                        job_finished = True

        except Exception as exc:
            logger.error(f"解析任务 [{task_path}] 异常: {exc}")
            return CalculationResult(task_path=task_path, error_msg=str(exc))

        if last_energy is None:
            return CalculationResult(task_path=task_path, error_msg="No valid energy found")

        # 依据参数判定计算模式与收敛状态
        if nsw > 0:
            calc_type = "RELAX"
            status = "CONVERGED" if ionic_converged else "UNCONVERGED"
        elif icharg == 11:
            calc_type = "NSCF"
            status = "CONVERGED" if job_finished else "UNCONVERGED"
        else:
            calc_type = "SCF"
            status = "CONVERGED" if (job_finished and elec_converged) else "UNCONVERGED"

        return CalculationResult(
            task_path=task_path,
            calc_type=calc_type,
            status=status,
            total_energy_ev=round(last_energy, 6),
            e_fermi_ev=round(e_fermi, 4) if e_fermi is not None else None,
            max_force_ev_ang=round(last_max_force, 5) if last_max_force is not None else None,
            ionic_steps=ionic_steps,
        )


def batch_parse(root_dir: str, output_prefix: str = "sim_summary") -> None:
    """批量扫描子目录并导出结构化数据集"""
    base_path = Path(root_dir)
    outcar_files = sorted(base_path.rglob("OUTCAR"))

    if not outcar_files:
        logger.warning(f"在目录 {base_path.resolve()} 下未找到任何计算输出文件。")
        return

    logger.info(f"扫描到 {len(outcar_files)} 个计算目录，开始流式解析...")
    results: List[CalculationResult] = [
        OutcarParser.parse_file(f, base_path) for f in outcar_files
    ]

    json_path = Path(f"{output_prefix}.json")
    with json_path.open("w", encoding="utf-8") as jf:
        json.dump([r.to_dict() for r in results], jf, indent=2, ensure_ascii=False)

    csv_path = Path(f"{output_prefix}.csv")
    with csv_path.open("w", newline="", encoding="utf-8") as cf:
        writer = csv.DictWriter(cf, fieldnames=CalculationResult.FIELDS)
        writer.writeheader()
        for r in results:
            writer.writerow(r.to_dict())

    logger.info(f"解析完成！已生成 {csv_path} 与 {json_path}")


if __name__ == "__main__":
    batch_parse(".")
