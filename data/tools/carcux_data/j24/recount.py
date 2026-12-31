"""The counts Paper 1's plan rests on, recomputed from the files on disk.

It reads claims, candidate articles and text copies. It never reads a stance label, and it
prints counts only: no claim text, no article text, no names. The plan's expected numbers
are shown beside the found ones, so a difference is seen before anything is built on them.

It also draws C3's 40 pilot claim groups (training groups only, seed 2024). They are left
out of C3's main test.
"""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

from carcux_data.j24.fusion import SEED, split, truth_labels
from carcux_data.j24.stats import _jsonl

PILOT = 40
EXPECTED = {
    "claim_rows_in_scope": 397,
    "claim_groups": 323,
    "candidate_pairs": 3230,
    "groups_with_truth": 311,
    "pairs_in_groups_with_truth": 3110,
    "true": 89,
    "false": 222,
    "training_groups": 218,
    "training_true": 62,
    "training_false": 156,
    "holdout_groups": 93,
    "c3_main_test_groups": 178,
    "copies": 610,
}


def pilot_groups(truth: dict[str, int], k: int = PILOT) -> list[str]:
    """C3's pilot claim groups, drawn once from the training groups."""
    train = sorted(set(truth) - split(list(truth)))
    return sorted(random.Random(SEED).sample(train, min(k, len(train))))  # noqa: S311


def recount(out: Path, claims_path: Path, log: Callable[[str], None] = print) -> dict:
    claims = [r for r in _jsonl(claims_path) if r.get("in_scope") == "yes"]
    group = {r["claim_id"]: r.get("claim_group") or r["claim_id"] for r in claims}
    origin = defaultdict(set)
    for r in claims:
        origin[group[r["claim_id"]]].add("ohchr" if r["source"] == "ohchr" else "fact-check")
    truth = truth_labels(claims_path)
    test = split(list(truth))
    train = {g: t for g, t in truth.items() if g not in test}
    pairs = _jsonl(out / "matches" / "candidates.jsonl")
    per = Counter(p["claim_group"] for p in pairs)
    found = {
        "claim_rows_in_scope": len(claims),
        "claim_groups": len(set(group.values())),
        "candidate_pairs": len(pairs),
        "groups_with_truth": len(truth),
        "pairs_in_groups_with_truth": sum(p["claim_group"] in truth for p in pairs),
        "true": sum(truth.values()),
        "false": len(truth) - sum(truth.values()),
        "training_groups": len(train),
        "training_true": sum(train.values()),
        "training_false": len(train) - sum(train.values()),
        "holdout_groups": len(test),
    }
    more: dict = {
        "truth_by_origin": dict(
            Counter(
                f"{'+'.join(sorted(origin[g]))}: {'true' if t else 'false'}"
                for g, t in truth.items()
            )
        ),
        "groups_by_number_of_articles": {
            str(k): v for k, v in sorted(Counter(per.values()).items())
        },
        "outlets": len({p["outlet"] for p in pairs}),
        "pairs_by_language": dict(Counter(str(p.get("language") or "unknown") for p in pairs)),
    }
    pilot = pilot_groups(truth)
    found["c3_main_test_groups"] = len(train) - len(pilot)
    path = out / "matches" / "copies.jsonl"
    if path.exists():
        rows = _jsonl(path)
        copies = [r for r in rows if r["is_copy"]]
        in_group = Counter(r["claim_group"] for r in copies)
        main = set(train) - set(pilot)
        found["copies"] = len(copies)
        more["copies"] = {
            "in_training_groups": sum(r["claim_group"] in train for r in copies),
            "in_c3_main_test_groups": sum(r["claim_group"] in main for r in copies),
            "groups_with_a_copy": len(in_group),
            "groups_with_3_or_more": sum(v >= 3 for v in in_group.values()),
        }
    else:
        more["copies"] = "run j24-copies first"
    rep = {
        "checks": {
            k: {"expected": e, "found": found.get(k), "same": found.get(k) == e}
            for k, e in EXPECTED.items()
        },
        **more,
        "c3_pilot_groups": pilot,
    }
    folder = out / "fusion"
    folder.mkdir(exist_ok=True)
    (folder / "recount.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False), "utf-8")
    for k, c in rep["checks"].items():
        mark = "ok" if c["same"] else "DIFFERENT"
        log(f"{k:24s} expected {c['expected']:5d}  found {c['found']}  {mark}")
    log(json.dumps(more, indent=1, ensure_ascii=False))
    log(f"C3 pilot groups drawn: {len(pilot)} (saved in fusion/recount.json)")
    return rep
