import argparse
import getpass
import logging
import re
import shutil
import subprocess
from pathlib import Path
from typing import List, Set

from parser import OutcarParser

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("simflow.scheduler")


class SlurmScheduler:
    """Slurm 集群并发控制与异常自愈调度器（兼容 Python 3.6+）"""

    def __init__(
        self,
        root_dir: Path,
        job_script: str = "run.slurm",
        max_concurrent: int = 5,
        max_retries: int = 2,
        dry_run: bool = False,
    ):
        self.root_dir = root_dir.resolve()
        self.job_script = job_script
        self.max_concurrent = max_concurrent
        self.max_retries = max_retries
        self.dry_run = dry_run
        self.user = getpass.getuser()

    def get_active_job_dirs(self) -> Set[Path]:
        """查询当前用户正在排队或运行的任务工作目录"""
        if self.dry_run:
            return set()

        cmd = ["squeue", "-u", self.user, "-h", "-o", "%Z"]
        try:
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
                check=True,
            )
            return {
                Path(line.strip()).resolve()
                for line in proc.stdout.splitlines()
                if line.strip()
            }
        except Exception as exc:
            logger.warning(f"无法查询 squeue（若在本地环境测试可忽略）: {exc}")
            return set()

    def is_converged(self, task_dir: Path) -> bool:
        """复用 OutcarParser 精准判断各类任务（RELAX / SCF / NSCF）是否收敛"""
        outcar = task_dir / "OUTCAR"
        if not outcar.exists():
            return False
        res = OutcarParser.parse_file(outcar, self.root_dir)
        return res.status == "CONVERGED"

    def get_retry_count(self, task_dir: Path) -> int:
        """统计当前目录已执行的自愈重试次数"""
        return len(list(task_dir.glob(".retry_backup_*")))

    def heal_and_prepare(self, task_dir: Path, retry_idx: int) -> None:
        """报错自愈：备份现场、继承 CONTCAR 断点续算、自适应下调电子混合参数"""
        backup_dir = task_dir / f".retry_backup_{retry_idx}"
        logger.info(f"[{task_dir.name}] 触发自愈策略 (第 {retry_idx} 次)，备份至 {backup_dir.name}")

        if self.dry_run:
            return

        backup_dir.mkdir(exist_ok=True)
        for fname in ["INCAR", "POSCAR", "CONTCAR", "OUTCAR", "OSZICAR"]:
            src = task_dir / fname
            if src.exists():
                shutil.copy2(src, backup_dir / fname)

        contcar = task_dir / "CONTCAR"
        if contcar.exists() and contcar.stat().st_size > 0:
            shutil.copy2(contcar, task_dir / "POSCAR")
            logger.info(f"[{task_dir.name}] 已继承 CONTCAR 继续弛豫。")

        incar = task_dir / "INCAR"
        if incar.exists():
            text = incar.read_text(encoding="utf-8", errors="ignore")
            if "AMIX" in text:
                text = re.sub(r"AMIX\s*=\s*[\d.]+", "AMIX = 0.1", text)
            else:
                text += "\n# Auto-tuned by simflow\nALGO = All\nAMIX = 0.1\nBMIX = 0.01\n"
            incar.write_text(text, encoding="utf-8")
            logger.info(f"[{task_dir.name}] 已自动下调 AMIX 混合参数以增强收敛稳定性。")

    def submit_job(self, task_dir: Path) -> bool:
        """提交 Slurm 任务"""
        script_path = task_dir / self.job_script
        if not script_path.exists():
            logger.warning(f"[{task_dir.name}] 缺少提交脚本 {self.job_script}，跳过。")
            return False

        if self.dry_run:
            logger.info(f"[DRY-RUN] 模拟执行: cd {task_dir} && sbatch {self.job_script}")
            return True

        try:
            proc = subprocess.run(
                ["sbatch", self.job_script],
                cwd=str(task_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
                check=True,
            )
            logger.info(f"[{task_dir.name}] 提交成功 -> {proc.stdout.strip()}")
            return True
        except subprocess.CalledProcessError as exc:
            logger.error(f"[{task_dir.name}] 提交失败: {exc.stderr.strip()}")
            return False

    def run_cycle(self) -> None:
        """执行一轮全目录扫描与动态调度"""
        task_dirs: List[Path] = sorted(
            [p.parent.resolve() for p in self.root_dir.rglob(self.job_script)]
        )
        if not task_dirs:
            logger.warning(f"未找到包含 {self.job_script} 的任务目录。")
            return

        active_dirs = self.get_active_job_dirs()
        running_count = len(active_dirs)
        logger.info(
            f"共发现 {len(task_dirs)} 个任务目录，当前队列运行/排队中: {running_count}/{self.max_concurrent}"
        )

        for tdir in task_dirs:
            if running_count >= self.max_concurrent:
                logger.info("已达到最大并发队列上限，本轮调度暂停。")
                break

            if tdir in active_dirs:
                logger.info(f"[{tdir.name}] 正在队列中运行，跳过。")
                continue

            if self.is_converged(tdir):
                logger.info(f"[{tdir.name}] 已收敛，无需处理。")
                continue

            outcar_exists = (tdir / "OUTCAR").exists()
            if not outcar_exists:
                if self.submit_job(tdir):
                    running_count += 1
            else:
                retries = self.get_retry_count(tdir)
                if retries >= self.max_retries:
                    logger.error(
                        f"[{tdir.name}] 已达最大重试上限 ({self.max_retries} 次)，标记为人工介入。"
                    )
                    continue
                self.heal_and_prepare(tdir, retries + 1)
                if self.submit_job(tdir):
                    running_count += 1


def main() -> None:
    cli = argparse.ArgumentParser(description="HPC Slurm 高通量调度与自愈守护工具")
    cli.add_argument("-d", "--dir", default=".", help="算例根目录 (默认当前目录)")
    cli.add_argument("-s", "--script", default="run.slurm", help="Slurm 提交脚本文件名")
    cli.add_argument("-m", "--max-jobs", type=int, default=5, help="最大并发任务数")
    cli.add_argument("-r", "--max-retries", type=int, default=2, help="不收敛最大自愈重试次数")
    cli.add_argument("--dry-run", action="store_true", help="仅演习调度逻辑，不实际执行 sbatch")
    args = cli.parse_args()

    scheduler = SlurmScheduler(
        root_dir=Path(args.dir),
        job_script=args.script,
        max_concurrent=args.max_jobs,
        max_retries=args.max_retries,
        dry_run=args.dry_run,
    )
    scheduler.run_cycle()


if __name__ == "__main__":
    main()
