import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src" / "simflow"))

from parser import batch_parse
from pipeline import ElectronicWorkflowPipeline
from scheduler import SlurmScheduler
from visualizer import SimulationVisualizer


def main() -> None:
    cli = argparse.ArgumentParser(
        prog="simflow",
        description="HTP-Device-SimFlow: 高通量第一性原理与器件仿真自动化工作流",
    )
    subparsers = cli.add_subparsers(dest="command")

    p_parse = subparsers.add_parser("parse", help="流式解析计算输出并导出 CSV/JSON")
    p_parse.add_argument("-d", "--dir", default=".", help="算例根目录")
    p_parse.add_argument("-o", "--output", default="sim_summary", help="输出文件前缀")

    p_pipe = subparsers.add_parser("pipeline", help="推进 RELAX -> SCF -> BAND/WF 依赖链")
    p_pipe.add_argument("-d", "--dir", default=".", help="体系根目录")
    p_pipe.add_argument("-s", "--script", default="run.slurm", help="Slurm 提交脚本名")
    p_pipe.add_argument("--execute", action="store_true", help="实际执行文件拷贝与提交")

    p_sched = subparsers.add_parser("schedule", help="Slurm 队列并发控制与异常自愈调度")
    p_sched.add_argument("-d", "--dir", default=".", help="算例根目录")
    p_sched.add_argument("-s", "--script", default="run.slurm", help="Slurm 提交脚本名")
    p_sched.add_argument("-m", "--max-jobs", type=int, default=5, help="最大并发任务数")
    p_sched.add_argument("--dry-run", action="store_true", help="演习模式")

    p_viz = subparsers.add_parser("visualize", help="生成 PNG 或零依赖矢量 HTML/SVG 监控看板")
    p_viz.add_argument("-i", "--input", default="sim_summary.json", help="JSON 结果路径")
    p_viz.add_argument("-o", "--output", default="sim_dashboard", help="输出看板前缀")

    p_all = subparsers.add_parser("all", help="一键执行解析、依赖检查、调度演习与可视化看板")
    p_all.add_argument("-d", "--dir", default=".", help="算例根目录")
    p_all.add_argument("-s", "--script", default="run.slurm", help="Slurm 提交脚本名")

    args = cli.parse_args()
    if not args.command:
        cli.print_help()
        return

    if args.command == "parse":
        batch_parse(args.dir, args.output)
    elif args.command == "pipeline":
        ElectronicWorkflowPipeline(Path(args.dir), args.script, dry_run=not args.execute).advance()
    elif args.command == "schedule":
        SlurmScheduler(Path(args.dir), args.script, args.max_jobs, dry_run=args.dry_run).run_cycle()
    elif args.command == "visualize":
        SimulationVisualizer(Path(args.input), args.output).render()
    elif args.command == "all":
        batch_parse(args.dir, "sim_summary")
        ElectronicWorkflowPipeline(Path(args.dir), args.script, dry_run=True).advance()
        SlurmScheduler(Path(args.dir), args.script, dry_run=True).run_cycle()
        SimulationVisualizer(Path("sim_summary.json"), "sim_dashboard").render()


if __name__ == "__main__":
    main()
