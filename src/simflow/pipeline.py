from collections import Counter
import csv
import json
from pathlib import Path

try:
    from .parser import classify_vasp_logs
except ImportError:
    from parser import classify_vasp_logs


class CaseSummary:
    def __init__(
        self,
        case_name,
        status,
        converged,
        retries,
        elapsed_sec,
        ionic_steps,
        actions=None,
        reason="",
    ):
        self.case_name = case_name
        self.status = status
        self.converged = converged
        self.retries = retries
        self.elapsed_sec = elapsed_sec
        self.ionic_steps = ionic_steps
        self.actions = list(actions) if actions else []
        self.reason = reason

    def to_dict(self):
        return {
            "case_name": self.case_name,
            "status": self.status,
            "converged": self.converged,
            "retries": self.retries,
            "elapsed_sec": self.elapsed_sec,
            "ionic_steps": self.ionic_steps,
            "actions": list(self.actions),
            "reason": self.reason,
        }


def apply_incar_recovery(incar_path, status, retry_idx):
    incar = Path(incar_path)
    if not incar.exists():
        return "skip: missing INCAR"

    lines = incar.read_text(encoding="utf-8", errors="ignore").splitlines()
    kv = {}
    passthrough = []

    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            passthrough.append(raw)
            continue
        k, v = [x.strip() for x in stripped.split("=", 1)]
        kv[k.upper()] = v

    action = "no_op"
    if status == "SCF_OSCILLATION":
        kv["AMIX"] = "0.1" if retry_idx == 1 else "0.05"
        kv["BMIX"] = "0.0001"
        kv["ALGO"] = "Normal" if retry_idx == 1 else "All"
        action = "scf_damp(retry={},AMIX={},ALGO={})".format(
            retry_idx, kv["AMIX"], kv["ALGO"]
        )
    elif status == "IONIC_UNCONVERGED":
        kv["IBRION"] = "2"
        kv["POTIM"] = "0.15" if retry_idx == 1 else "0.1"
        action = "ionic_tune(retry={},IBRION={},POTIM={})".format(
            retry_idx, kv["IBRION"], kv["POTIM"]
        )
    elif status == "TRUNCATED_OR_ERROR":
        kv["LWAVE"] = ".TRUE."
        kv["LCHARG"] = ".TRUE."
        action = "checkpoint_safe(retry={})".format(retry_idx)

    rebuilt = passthrough + ["{} = {}".format(k, v) for k, v in kv.items()]
    incar.write_text("\n".join(rebuilt) + "\n", encoding="utf-8")
    return action


def run_batch_inspection(root_dir, max_retries=2, recover=True):
    root = Path(root_dir)
    case_dirs = (
        sorted([p for p in root.iterdir() if p.is_dir() and (p / "OUTCAR").exists()])
        if root.exists()
        else []
    )

    summaries = []
    status_counter = Counter()
    total_retries = 0
    total_elapsed = 0.0

    for cdir in case_dirs:
        retries = 0
        actions = []
        diag = classify_vasp_logs(cdir)

        while (not diag.converged) and recover and retries < max_retries:
            retries += 1
            total_retries += 1
            act = apply_incar_recovery(cdir / "INCAR", diag.status, retries)
            actions.append(act)
            diag = classify_vasp_logs(cdir)

        status_counter[diag.status] += 1
        total_elapsed += diag.elapsed_sec
        summaries.append(
            CaseSummary(
                case_name=diag.case_name,
                status=diag.status,
                converged=diag.converged,
                retries=retries,
                elapsed_sec=round(diag.elapsed_sec, 2),
                ionic_steps=diag.ionic_steps,
                actions=actions,
                reason=diag.reason,
            )
        )

    total_cases = len(summaries)
    converged_cases = sum(1 for s in summaries if s.converged)
    return {
        "total_cases": total_cases,
        "converged_cases": converged_cases,
        "convergence_rate": round((converged_cases / total_cases) * 100.0, 1) if total_cases else 0.0,
        "total_retries": total_retries,
        "total_elapsed_sec": round(total_elapsed, 2),
        "status_breakdown": dict(status_counter),
        "cases": [s.to_dict() for s in summaries],
    }


def export_reports(report, out_dir):
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "sim_summary.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    csv_path = target_dir / "sim_summary.csv"
    fieldnames = [
        "case_name",
        "status",
        "converged",
        "retries",
        "elapsed_sec",
        "ionic_steps",
        "actions",
        "reason",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in report["cases"]:
            item = dict(row)
            item["actions"] = " | ".join(item.get("actions", []))
            writer.writerow(item)


class ElectronicWorkflowPipeline:
    def __init__(self, work_dir, job_script="run.slurm", dry_run=True, max_retries=2, recover=True):
        self.work_dir = Path(work_dir)
        self.job_script = job_script
        self.dry_run = dry_run
        self.max_retries = max_retries
        self.recover = recover

    def run(self):
        report = run_batch_inspection(
            self.work_dir,
            max_retries=self.max_retries,
            recover=self.recover,
        )
        export_reports(report, self.work_dir)
        return report
