from pathlib import Path


class RunDiagnosis:
    def __init__(
        self,
        case_name,
        converged,
        status,
        scf_cycles=0,
        ionic_steps=0,
        elapsed_sec=0.0,
        reason="",
    ):
        self.case_name = case_name
        self.converged = converged
        self.status = status
        self.scf_cycles = scf_cycles
        self.ionic_steps = ionic_steps
        self.elapsed_sec = elapsed_sec
        self.reason = reason

    def to_dict(self):
        return {
            "case_name": self.case_name,
            "converged": self.converged,
            "status": self.status,
            "scf_cycles": self.scf_cycles,
            "ionic_steps": self.ionic_steps,
            "elapsed_sec": self.elapsed_sec,
            "reason": self.reason,
        }


def classify_vasp_logs(case_dir):
    case_path = Path(case_dir)
    outcar = case_path / "OUTCAR"
    oszicar = case_path / "OSZICAR"
    case_name = case_path.name

    if not outcar.exists():
        return RunDiagnosis(
            case_name=case_name,
            converged=False,
            status="TRUNCATED_OR_ERROR",
            reason="missing OUTCAR",
        )

    reached_required_accuracy = False
    has_electronic_loop = False
    scf_cycles = 0
    ionic_steps = 0
    elapsed_sec = 0.0
    oscillation_hits = 0

    with outcar.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if "DAV:" in line or "RMM:" in line:
                has_electronic_loop = True
            if "EDIFF is reached" in line:
                reached_required_accuracy = True
            if "Elapsed time (sec):" in line:
                parts = line.strip().split()
                try:
                    elapsed_sec = float(parts[-1])
                except (ValueError, IndexError):
                    pass

    if oszicar.exists():
        with oszicar.open("r", encoding="utf-8", errors="ignore") as f:
            prev_sign = 0
            sign_flips = 0
            for line in f:
                if "F=" in line:
                    ionic_steps += 1
                    prev_sign = 0
                    sign_flips = 0
                    continue
                tokens = line.split()
                if len(tokens) >= 4:
                    try:
                        scf_cycles += 1
                        de = float(tokens[2])
                        sign = 1 if de > 0 else (-1 if de < 0 else 0)
                        if sign != 0 and prev_sign != 0 and sign != prev_sign:
                            sign_flips += 1
                        if sign != 0:
                            prev_sign = sign
                    except ValueError:
                        continue
            if sign_flips >= 6:
                oscillation_hits = sign_flips

    if reached_required_accuracy:
        return RunDiagnosis(
            case_name=case_name,
            converged=True,
            status="CONVERGED",
            scf_cycles=scf_cycles,
            ionic_steps=ionic_steps,
            elapsed_sec=elapsed_sec,
            reason="EDIFF reached",
        )

    if oscillation_hits >= 6:
        return RunDiagnosis(
            case_name=case_name,
            converged=False,
            status="SCF_OSCILLATION",
            scf_cycles=scf_cycles,
            ionic_steps=ionic_steps,
            elapsed_sec=elapsed_sec,
            reason="dE sign flips={}".format(oscillation_hits),
        )

    if has_electronic_loop and ionic_steps > 0:
        return RunDiagnosis(
            case_name=case_name,
            converged=False,
            status="IONIC_UNCONVERGED",
            scf_cycles=scf_cycles,
            ionic_steps=ionic_steps,
            elapsed_sec=elapsed_sec,
            reason="ionic steps finished without full convergence",
        )

    return RunDiagnosis(
        case_name=case_name,
        converged=False,
        status="TRUNCATED_OR_ERROR",
        scf_cycles=scf_cycles,
        ionic_steps=ionic_steps,
        elapsed_sec=elapsed_sec,
        reason="incomplete OUTCAR/OSZICAR",
    )


def batch_parse(root_dir):
    root = Path(root_dir)
    if not root.exists():
        return []
    results = []
    for child in sorted(root.iterdir()):
        if child.is_dir() and (child / "OUTCAR").exists():
            results.append(classify_vasp_logs(child).to_dict())
    return results


class OutcarParser:
    def __init__(self, case_dir=None):
        self.case_dir = Path(case_dir) if case_dir is not None else None

    def parse_case(self, case_dir=None):
        target = Path(case_dir) if case_dir is not None else self.case_dir
        if target is None:
            raise ValueError("case_dir is required")
        return classify_vasp_logs(target).to_dict()

    def parse_batch(self, root_dir):
        return batch_parse(root_dir)
