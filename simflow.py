import argparse
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
SIMFLOW_DIR = SRC_DIR / "simflow"
for p in (str(SRC_DIR), str(SIMFLOW_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from pipeline import ElectronicWorkflowPipeline, export_reports, run_batch_inspection
from visualizer import DashboardVisualizer


def build_parser():
    parser = argparse.ArgumentParser(description="HTP Device SimFlow CLI")
    sub = parser.add_subparsers(dest="command")

    for cmd in ("inspect", "recover", "all"):
        sp = sub.add_parser(cmd, help="Run {} workflow".format(cmd))
        sp.add_argument("-d", "--dir", default="examples", help="Target cases directory")
        sp.add_argument("--max-retries", type=int, default=2, help="Max recovery retries")
        sp.add_argument("--no-recover", action="store_true", help="Disable INCAR recovery")
        sp.add_argument("--dashboard", default="sim_dashboard.html", help="Output HTML path")

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 1

    target_dir = Path(args.dir)
    recover = not args.no_recover

    if args.command == "inspect":
        report = run_batch_inspection(target_dir, max_retries=args.max_retries, recover=False)
        export_reports(report, ROOT_DIR)
        print("Inspected {} cases, converged={}".format(report["total_cases"], report["converged_cases"]))
        return 0

    if args.command == "recover":
        report = run_batch_inspection(target_dir, max_retries=args.max_retries, recover=recover)
        export_reports(report, ROOT_DIR)
        print("Recovered/checked {} cases, total_retries={}".format(report["total_cases"], report["total_retries"]))
        return 0

    pipe = ElectronicWorkflowPipeline(
        work_dir=target_dir,
        max_retries=args.max_retries,
        recover=recover,
    )
    report = pipe.run()
    export_reports(report, ROOT_DIR)
    DashboardVisualizer(ROOT_DIR / args.dashboard).generate(report)
    print(
        "Done: total={total}, converged={conv} ({rate}%), retries={retries}".format(
            total=report["total_cases"],
            conv=report["converged_cases"],
            rate=report["convergence_rate"],
            retries=report["total_retries"],
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
