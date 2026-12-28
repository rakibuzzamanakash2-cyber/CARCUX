"""python -m carcux_fusion.j24sim --out DIR [--stages c2,c3,c4,c1,joint] [--workers N] [--quick]

Every finished dataset is saved at once in DIR/rows.jsonl. A stopped run continues where it
stopped when the same command is given again. The tables go to DIR/summary.txt.
"""

from __future__ import annotations

import os

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402
from multiprocessing import get_context  # noqa: E402
from pathlib import Path  # noqa: E402

from .stages import SIZES, run, tasks  # noqa: E402
from .summary import summary  # noqa: E402


def load(path: Path) -> list[dict]:
    rows = []
    if path.exists():
        for line in path.read_text("utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:  # a line cut off when the run was stopped
                continue
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="CARCUX Paper 1 simulations (made-up data)")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--stages", default="c3,c2,c1,c4,joint")
    ap.add_argument("--workers", type=int, default=max((os.cpu_count() or 2) - 2, 1))
    ap.add_argument("--quick", action="store_true", help="2 datasets each: a check that it runs")
    args = ap.parse_args(argv)
    out = args.out / "quick" if args.quick else args.out
    out.mkdir(parents=True, exist_ok=True)
    path = out / "rows.jsonl"
    rows = load(path)
    done = {(r["stage"], r["scenario"], r["seed"]) for r in rows}
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
    for stage in args.stages.split(","):
        todo = [t for t in tasks(stage, 2 if args.quick else SIZES[stage]) if t not in done]
        print(f"{stage}: {len(todo)} datasets to do", flush=True)
        if not todo:
            continue
        t0 = last = time.time()
        with (
            get_context("spawn").Pool(args.workers) as pool,
            path.open("a", encoding="utf-8") as fh,
        ):
            for i, row in enumerate(pool.imap_unordered(run, todo), 1):
                rows.append(row)
                fh.write(json.dumps(row) + "\n")
                fh.flush()
                if time.time() - last > 30 or i == len(todo):
                    last = time.time()
                    left = (last - t0) / i * (len(todo) - i) / 60
                    print(f"  {i}/{len(todo)}, about {left:.0f} min left", flush=True)
        (out / "summary.txt").write_text(summary(rows), "utf-8")
    text = summary(rows)
    (out / "summary.txt").write_text(text, "utf-8")
    print("\n" + text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
