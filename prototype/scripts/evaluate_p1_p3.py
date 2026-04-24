"""
Evaluate methodology metrics P1 (detection), P2 (MTTD, time-to-triage), P3 (MTTR).
Supply labeled incident JSONL: each line {t_start, t_detect, t_triage, t_recover, tp, ...}
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from statistics import fmean


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("jsonl", type=Path, help="Path to JSONL with incident labels")
    args = p.parse_args()
    rows = []
    for line in args.jsonl.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    if not rows:
        print("no data", file=sys.stderr)
        sys.exit(1)
    prec = fmean(r.get("precision", 0.0) for r in rows)
    rec = fmean(r.get("recall", 0.0) for r in rows)
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    mttd = fmean(r.get("mttd_sec", 0.0) for r in rows)
    ttt = fmean(r.get("time_to_triage_sec", 0.0) for r in rows)
    mttr = fmean(r.get("mttr_sec", 0.0) for r in rows)
    out = {
        "P1_semantic_safety": {"precision": prec, "recall": rec, "f1": f1},
        "P2_operational": {"MTTD_sec": mttd, "time_to_triage_sec": ttt},
        "P3_reaction": {"MTTR_sec": mttr},
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
