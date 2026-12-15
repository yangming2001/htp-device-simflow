import argparse
import logging
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional

# 直接复用已验证的 OutcarParser，实现模块间解耦
from parser import OutcarParser

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("simflow.pipeline")


class ElectronicWorkflowPipeline:
    """
    多步电子结构计算依赖流引擎 (RELAX -> SCF -> BAND / WF)
    自动校验上游收敛状态、传递结构/电荷密度文件并触发下游计算
    """

    def __init__(self, work_dir: Path, job_script: str = "run.slurm", dry_run: bool = True):
        self.work_dir = work_dir.resolve()
        self.job_script = job_script
        self.dry_run = dry_run

    def _is_task_converged(self, task_dir: Path) -> bool:
        outcar = task_dir / "OUTCAR"
        if not outcar.exists():
            return False
        res = OutcarParser.parse_file(outcar, self.work_dir)
        return res.status == "CONVERGED"

    def _copy_if_exists(self, src: Path, dst: Path) -> bool:
        if not src.exists():
            logger.warning(f"缺失上游文件: {src}")
            return False
        if not self.dry_run:
            shutil.copy2(src, dst)
        return True

    def _submit(self, target_dir: Path) -> None:
        script = target_dir / self.job_script
        if not script.exists():
            logger.warning(f"[{target_dir.name}] 未找到提交脚本 {self.job_script}，仅完成文件准备。")
            return
        if self.dry_run:
            logger.info(f"[DRY-RUN] 模拟提交: cd {target_dir} && sbatch {self.job_script}")
            return
        try:
            proc = subprocess.run(
                ["sbatch", self.job_script],
                cwd=str(target_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
                check=True,
            )
            logger.info(f"[{target_dir.name}] 下游任务已提交 -> {proc.stdout.strip()}")
        except subprocess.CalledProcessError as exc:
            logger.error(f"[{target_dir.name}] 提交失败: {exc.stderr.strip()}")

    def setup_downstream(
        self,
        upstream_dir: Path,
        downstream_dir: Path,
        inherit_files: List[str],
        template_dir: Optional[Path] = None,
        contcar_to_poscar: bool = False,
    ) -> bool:
        """通用依赖流转：验证上游收敛 -> 准备下游输入 -> 触发提交"""
        if not self._is_task_converged(upstream_dir):
            logger.info(f"上游 [{upstream_dir.name}] 尚未收敛，暂不触发 [{downstream_dir.name}]。")
            return False

        if self._is_task_converged(downstream_dir):
            logger.info(f"下游 [{downstream_dir.name}] 已计算收敛，跳过。")
            return True

        logger.info(f"检测到 [{upstream_dir.name}] 已收敛，开始构建下游 [{downstream_dir.name}]...")
        if not self.dry_run:
            downstream_dir.mkdir(parents=True, exist_ok=True)

        # 1. 若指定了输入模板目录，拷贝对应的 INCAR / KPOINTS / 提交脚本
        if template_dir and template_dir.exists():
            for tpl_file in ["INCAR", "KPOINTS", self.job_script]:
                self._copy_if_exists(template_dir / tpl_file, downstream_dir / tpl_file)

        # 2. 继承弛豫后结构或电荷密度文件
        if contcar_to_poscar:
            if not self._copy_if_exists(upstream_dir / "CONTCAR", downstream_dir / "POSCAR"):
                return False

        for fname in inherit_files:
            if not self._copy_if_exists(upstream_dir / fname, downstream_dir / fname):
                return False

        # 3. 提交任务
        self._submit(downstream_dir)
        return True

    def advance(self, templates_root: Optional[Path] = None) -> None:
        """推进当前体系的完整计算链：root(RELAX) -> scf -> band & wf"""
        relax_dir = self.work_dir
        scf_dir = self.work_dir / "scf"
        band_dir = scf_dir / "band"
        wf_dir = scf_dir / "wf"

        # 阶段 1: RELAX -> SCF
        self.setup_downstream(
            upstream_dir=relax_dir,
            downstream_dir=scf_dir,
            inherit_files=["POTCAR"],
            template_dir=(templates_root / "scf") if templates_root else None,
            contcar_to_poscar=True,
        )

        # 阶段 2A: SCF -> BAND (能带)
        self.setup_downstream(
            upstream_dir=scf_dir,
            downstream_dir=band_dir,
            inherit_files=["POSCAR", "POTCAR", "CHGCAR"],
            template_dir=(templates_root / "band") if templates_root else None,
        )

        # 阶段 2B: SCF -> WF (功函数/静电势)
        self.setup_downstream(
            upstream_dir=scf_dir,
            downstream_dir=wf_dir,
            inherit_files=["POSCAR", "POTCAR", "CHGCAR"],
            template_dir=(templates_root / "wf") if templates_root else None,
        )


def main() -> None:
    cli = argparse.ArgumentParser(description="多步计算依赖工作流控制器 (RELAX -> SCF -> BAND/WF)")
    cli.add_argument("-d", "--dir", default=".", help="体系根目录（包含初始结构弛豫）")
    cli.add_argument("-t", "--templates", default=None, help="输入模板根目录（可选，含 scf/band/wf 子目录）")
    cli.add_argument("-s", "--script", default="run.slurm", help="Slurm 提交脚本名")
    cli.add_argument("--execute", action="store_true", help="实际执行文件拷贝与 sbatch 提交（默认仅演习模式）")
    args = cli.parse_args()

    pipeline = ElectronicWorkflowPipeline(
        work_dir=Path(args.dir),
        job_script=args.script,
        dry_run=not args.execute,
    )
    pipeline.advance(Path(args.templates) if args.templates else None)


if __name__ == "__main__":
    main()
