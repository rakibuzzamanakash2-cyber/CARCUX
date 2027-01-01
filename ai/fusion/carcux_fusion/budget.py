"""One budget of checks for many claims: which claim, and which article of it, comes next?

`choose_check` gives the gain of a check in nats of the verdict, so gains of different claims
can be compared. The budget goes to the largest gain anywhere. If the gains along each claim
never rise, this is the best way to spend it under the planner, whatever the answers turn out
to be: every way of spending B checks collects the first gains of some claims, at most the B
largest in total, and taking the largest one left collects exactly those.

The rivals are the two ideas in the literature, moved to this task:

    claim doubt   the claim with the most uncertain verdict (Nguyen et al. 2015, 2019),
                  then an article on which the readers differ
    AI error      the article where a reader is most likely wrong, or drawn with a chance that
                  grows with the root of that error (Gligoric et al. 2024)

    python -m carcux_fusion.budget --climate JSONL --covid DIR --out DIR
"""

from __future__ import annotations

import argparse
import csv
import json
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from carcux_fusion import arastance as ar
from carcux_fusion import shared_source as ss
from carcux_fusion.arastance import SEED, Article, Claim
from carcux_fusion.choose_check import Chooser, Verdict, spend
from carcux_fusion.claim_lean import alike, boot, load_covid
from carcux_fusion.reader_test import items, read

RATES = (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)  # checks per claim, on average
OURS = "ours"
WAYS = (OURS, "claim doubt", "claim doubt, our article", "AI error", "AI error, drawn",
        "equal, ours", "equal, differ", "equal, random", "random")  # fmt: skip


class Planner(Chooser):
    """One verdict curve for any number of checks, so that gains compare across claims."""

    def fit(self, claims, rng, budget=5):
        super().fit(claims, rng, budget)
        steps = spend(self, claims, budget, "random", rng)
        self.curve = Verdict().fit(
            [c for _ in steps for c in claims], [k for s in steps for k in s]
        )
        return self

    def after_checks(self, n):
        return self.curve

    def doubt(self, c, known) -> float:
        p = np.clip(self.curve.prob(c, known), 1e-9, 1 - 1e-9)
        return float(-p * np.log(p) - (1 - p) * np.log(1 - p))

    def error(self, c, todo):
        """How often the two readings of these articles are wrong, on average."""
        return np.array([1 - self.table[c.rd[a, 0], c.rd[a, 1], c.rd[a]].mean() for a in todo])


def offer(how, plan, c, known, rng):
    """The next article of one claim and how much it is wanted."""
    todo = np.flatnonzero(known < 0)
    if not len(todo):
        return -np.inf, 0
    if how == "random":
        return rng.random(), int(rng.choice(todo))
    if how.startswith("AI error"):
        e = plan.error(c, todo)
        if how.endswith("drawn"):  # drawing without replacement, chance ~ root of the error
            e = np.log(np.sqrt(e) + 1e-12) - np.log(-np.log(rng.random(len(e))))
        else:
            e = e + 1e-9 * rng.random(len(e))
        return float(e.max()), int(todo[e.argmax()])
    if how in (OURS, "claim doubt, our article", "equal, ours"):
        g = plan.gains(c, known)
        a, want = int(g.argmax()), float(g.max())
    elif how == "equal, random":
        a = int(rng.choice(todo))
    else:
        d = todo[c.rd[todo, 0] != c.rd[todo, 1]]
        a = int(rng.choice(d if len(d) else todo))
    if how.startswith("claim doubt"):
        want = plan.doubt(c, known)
    elif how.startswith("equal"):  # the claims with the fewest checks first
        want = -float((known >= 0).sum()) + 0.5 * rng.random()
    return want, a


def share_out(how, plan, claims, rng, rates=RATES, wrong=0.0):
    """Spend one budget over all claims; the answers known at each rate. With chance `wrong`
    the person's answer is another stance, drawn at random."""
    known = [np.full(len(c.z), -1) for c in claims]
    best = [offer(how, plan, c, k, rng) for c, k in zip(claims, known, strict=True)]
    want, n, out = np.array([b[0] for b in best]), 0, []
    for r in rates:
        while n < min(round(r * len(claims)), sum(len(c.z) for c in claims)):
            i = int(want.argmax())
            a, z = best[i][1], int(claims[i].z[best[i][1]])
            if wrong and rng.random() < wrong:
                z = int(rng.choice([s for s in (0, 1, 2, 4) if s != z]))
            known[i][a] = z
            best[i] = offer(how, plan, claims[i], known[i], rng)
            want[i], n = best[i][0], n + 1
        out.append([k.copy() for k in known])
    return out


def load_climate(path: Path) -> list[Claim]:
    """Climate-FEVER: claims that are supported or refuted, five evidence texts for each."""
    side = {"SUPPORTS": "Agree", "REFUTES": "Disagree", "NOT_ENOUGH_INFO": "Discuss"}
    out = []
    for line in path.read_text("utf-8").splitlines():
        r = json.loads(line)
        if r["claim_label"] in ("SUPPORTS", "REFUTES"):
            arts = [Article(e["article"], side[e["evidence_label"]], e["article"], e["evidence"])
                    for e in r["evidences"]]  # fmt: skip
            for i, a in enumerate(arts):  # sentences of one page are not copies of each other
                a.story = next(j for j in range(i + 1) if arts[j].text == a.text)
            out.append(Claim(r["claim_id"], r["claim"], int(r["claim_label"] == "SUPPORTS"), arts))
    return out


# ------------------------------------------------------------------ the test


def _fold(job):
    its, group, rep, k, wrong = job
    fold = np.random.default_rng([SEED, 6, rep]).permutation(np.arange(group.max() + 1) % 5)[group]
    te, rng = np.flatnonzero(fold == k), np.random.default_rng([SEED, 7, rep, k])
    a, b = [its[i] for i in np.flatnonzero(fold != k)], [its[i] for i in te]
    plan, out = Planner().fit(a, rng), {}
    for how in WAYS:
        ka, kb = (share_out(how, plan, x, rng, wrong=wrong) for x in (a, b))
        for r, sa, sb in zip(RATES, ka, kb, strict=True):
            v = Verdict().fit(a, sa)
            out[how, r] = np.array([v.prob(c, s) for c, s in zip(b, sb, strict=True)])
    return te, out


def compare(its, group, wrong=0.0, repeats=4, log=print, workers=2) -> dict:
    y, loss, sq = np.array([i.y for i in its]), {}, {}
    jobs = [(its, group, r, k, wrong) for r in range(repeats) for k in range(5)]
    with Pool(workers) as pool:
        for te, out in pool.imap_unordered(_fold, jobs):
            for key, p in out.items():
                loss.setdefault(key, np.zeros(len(y)))[te] += ss.logloss(y[te], p) / repeats
                sq.setdefault(key, np.zeros(len(y)))[te] += (p - y[te]) ** 2 / repeats
    rep = {}
    log("  checks per claim          " + "".join(f"  {r:<6}" for r in RATES))
    for how in WAYS:
        rep[how] = [float(loss[how, r].mean()) for r in RATES]
        log(f"    {how:24s}" + "".join(f"  {v:.4f}" for v in rep[how]))
    for r in (0.5, 1.0, 2.0):
        for how in WAYS[1:]:
            d = boot(loss[OURS, r] - loss[how, r], group)
            e = boot(sq[OURS, r] - sq[how, r], group)
            rep[f"{r}: ours - {how}"] = {"logloss": d, "brier": e}
            log(f"  {r} ours - {how:24s} {d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]  "
                f"Brier {e[0]:+.4f} [{e[1]:+.4f}, {e[2]:+.4f}]")  # fmt: skip
    return rep


ORDER = ("random", "AI error, drawn", "claim doubt", "AI error", "equal, differ")


def passed(rep) -> list[str]:
    out = []
    for how in ORDER:
        if rep[f"1.0: ours - {how}"]["logloss"][2] >= 0:
            break
        out.append(how)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="One budget of checks over many claims")
    for name in ("climate", "covid", "arastance", "emergent"):
        ap.add_argument(f"--{name}", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    csv.field_size_limit(10**9)
    sets = {"climate": ("Climate-FEVER", load_climate),
            "covid": ("COVID-19 news", lambda p: load_covid(p, every=True)),
            "arastance": ("AraStance", ar.load),
            "emergent": ("Emergent", ss.load_emergent)}  # fmt: skip
    rep = {}
    for key, (name, load) in sets.items():
        if not getattr(a, key):
            continue
        its, texts = items(load(getattr(a, key)))
        group = alike(its)
        print(f"{name}: {len(its)} claims ({sum(i.y for i in its)} true), "
              f"{sum(len(i.z) for i in its)} articles, {sum(len(i.links) for i in its)} copies",
              flush=True)  # fmt: skip
        acc = read(its, texts, group)
        print(f"  readers: {acc}", flush=True)
        rep[name] = {**acc, **compare(its, group)}
        print(f"  passed, in order: {'; '.join(passed(rep[name])) or 'none'}", flush=True)
        print("  one answer in ten wrong", flush=True)
        rep[name + ", 10% wrong"] = compare(its, group, wrong=0.1, repeats=2)
        (a.out / f"budget_{key}.json").write_text(json.dumps(rep, indent=1), "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
