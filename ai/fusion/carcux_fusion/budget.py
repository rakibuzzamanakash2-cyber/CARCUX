"""One budget of checks for many claims: which claim, and which article of it, comes next?

For every article `gains` works out how much its true stance is expected to tell about the
verdict, in nats. That plan is only as good as the verdict curve behind it: on real claims it
valued first checks too low and later ones too high. So the value of a check is learned. On
training claims, held out from the curve, checks are made and the real drop in log loss is set
against the plan and against the doubt that is left in the verdict (`Planner.weights`). The next
check goes to the article with the highest learned value in any claim. Where the plan is right the
weights follow it, where a claim is settled by a few checks they follow the doubt.

If the values along each claim never rise, giving each check to the largest one is the best way
to spend the budget under that value: every way of spending B checks collects the first values
of some claims, at most the B largest in total, and this way collects exactly those.

The rivals are the two ideas in the literature, moved to this task:

    claim doubt   the claim with the most uncertain verdict (Nguyen et al. 2015, 2019),
                  then an article on which the readers differ
    AI error      the article where a reader is most likely wrong, or drawn with a chance that
                  grows with the root of that error (Gligoric et al. 2024)

    python -m carcux_fusion.budget --bench Factcheck-GPT --out DIR
"""

from __future__ import annotations

import argparse
import csv
import json
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from scipy.optimize import minimize, nnls

from carcux_fusion import arastance as ar
from carcux_fusion import shared_source as ss
from carcux_fusion.arastance import SEED, Article, Claim, _sig
from carcux_fusion.choose_check import Chooser, stories
from carcux_fusion.claim_lean import alike, boot, load_covid
from carcux_fusion.reader_test import items, read

K = 5
RATES = (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)  # checks per claim, on average
OURS, PLAN = "ours", "plan only"
WAYS = (OURS, PLAN, "claim doubt", "claim doubt, our article", "AI error", "AI error, drawn",
        "equal, ours", "equal, differ", "equal, random", "random")  # fmt: skip


class State:
    """What is known about one claim: counts of sides in readings and answers."""

    def __init__(self, c):
        self.c, self.known, self.story = c, np.full(len(c.z), -1), stories(c)
        self.up, self.down = (c.rd == 0).sum(1), (c.rd == 2).sum(1)
        self.row = np.array([self.up.sum(), self.down.sum(), 0, 0, 0, 0, 0], float)

    def after(self, a, z):
        """The counts if articles a turn out to have stances z (arrays that fit together)."""
        add = [np.zeros(1), np.zeros(1), z == 0, z == 2, self.up[a], self.down[a], np.ones(1)]
        return self.row + np.stack(np.broadcast_arrays(*add), -1)

    def put(self, a, z):
        self.known[a] = z
        self.row = self.after(a, np.array(z)).reshape(7)


class Curve:
    """P(claim is true) from the shares in all readings, in the answers and in the readings of
    the checked articles. The readings may count differently once something is checked."""

    @staticmethod
    def x(rows):
        up, down, yes, no, u, d, n = np.moveaxis(np.asarray(rows, float), -1, 0)

        def odds(a, b):
            return np.log((a + 0.5) / (b + 0.5))

        ai, some = odds(up, down), (n > 0).astype(float)
        return np.stack([np.ones_like(ai), ai, odds(yes, no), odds(u, d), some, some * ai], -1)

    def fit(self, rows, y):
        x, t = self.x(rows), 2 * np.asarray(y) - 1
        self.v = minimize(
            lambda v: np.logaddexp(0, -t * (x @ v)).sum() + (v @ v) / 8, np.zeros(6)
        ).x
        return self

    def prob(self, rows):
        return _sig(self.x(rows) @ self.v)


class Planner(Chooser):
    def learn_curve(self, claims, rng, budget=5):
        """One verdict curve for any number of checks, from randomly checked claims."""
        self.learn_answers(claims)
        rows, y = [], []
        for c in claims:
            s = State(c)
            for a in [None, *rng.permutation(len(c.z))[:budget]]:
                if a is not None:
                    s.put(a, c.z[a])
                rows.append(s.row)
                y.append(c.y)
        self.curve = Curve().fit(rows, y)
        return self

    def fit(self, claims, rng, budget=5):
        self.learn_curve(claims, rng, budget)
        part, seen, drop = rng.permutation(np.arange(len(claims)) % 3), [], []
        for k in range(3):
            plan = Planner().learn_curve([claims[i] for i in np.flatnonzero(part != k)], rng)
            for i in np.flatnonzero(part == k):
                s, c = State(claims[i]), claims[i]
                before = ss.logloss(c.y, plan.curve.prob(s.row))
                for _ in range(min(budget, len(c.z))):
                    todo, g = plan.gains(s)
                    a = int(g.argmax())
                    seen.append(plan.signals(s, g[a]))
                    s.put(todo[a], c.z[todo[a]])
                    now = ss.logloss(c.y, plan.curve.prob(s.row))
                    drop.append(float(before - now))
                    before = now
        self.weights = nnls(np.array(seen), np.array(drop))[0]
        return self

    def gains(self, s):
        """The open articles and the information each answer would carry about the verdict."""
        c, todo = s.c, np.flatnonzero(s.known < 0)
        p = self.table[c.rd[todo, 0], c.rd[todo, 1]].copy()
        for i, a in enumerate(todo):
            copy = np.flatnonzero((s.known >= 0) & (s.story == s.story[a]))
            if len(copy):
                p[i] = (1 - self.keep) * p[i] + self.keep * (np.arange(K) == s.known[copy[0]])
        q = np.clip(self.curve.prob(s.after(todo[:, None], np.arange(K))), 1e-6, 1 - 1e-6)
        m = (p * q).sum(1, keepdims=True)
        return todo, (p * (q * np.log(q / m) + (1 - q) * np.log((1 - q) / (1 - m)))).sum(1)

    def doubt(self, s) -> float:
        p = np.clip(float(self.curve.prob(s.row)), 1e-9, 1 - 1e-9)
        return float(-p * np.log(p) - (1 - p) * np.log(1 - p))

    def signals(self, s, gain):
        h, first = self.doubt(s), float(s.row[-1] == 0)
        return np.array([gain, h, first * gain, first * h])

    def error(self, c, todo):
        """How often the two readings of these articles are wrong, on average."""
        return np.array([1 - self.table[c.rd[a, 0], c.rd[a, 1], c.rd[a]].mean() for a in todo])


def offer(how, plan, s, rng):
    """The next article of one claim and how much it is wanted."""
    c, todo = s.c, np.flatnonzero(s.known < 0)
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
    want = -np.inf
    if how in (OURS, PLAN, "claim doubt, our article", "equal, ours"):
        todo, g = plan.gains(s)
        a = int(todo[g.argmax()])
        want = float(g.max() if how == PLAN else plan.signals(s, g.max()) @ plan.weights)
    elif how == "equal, random":
        a = int(rng.choice(todo))
    else:
        d = todo[c.rd[todo, 0] != c.rd[todo, 1]]
        a = int(rng.choice(d if len(d) else todo))
    if how.startswith("claim doubt"):
        want = plan.doubt(s)
    elif how.startswith("equal"):  # the claims with the fewest checks first
        want = -float(s.row[-1]) + 0.5 * rng.random()
    return want, a


def share_out(how, plan, claims, rng, rates=RATES, wrong=0.0):
    """Spend one budget over all claims; the counts and answers known at each rate. With chance
    `wrong` the person's answer is another stance, drawn at random."""
    states = [State(c) for c in claims]
    best = [offer(how, plan, s, rng) for s in states]
    want, n, rows, known = np.array([b[0] for b in best]), 0, [], []
    for r in rates:
        while n < min(round(r * len(claims)), sum(len(c.z) for c in claims)):
            i = int(want.argmax())
            a, z = best[i][1], int(claims[i].z[best[i][1]])
            if wrong and rng.random() < wrong:
                z = int(rng.choice([s for s in (0, 1, 2, 4) if s != z]))
            states[i].put(a, z)
            best[i] = offer(how, plan, states[i], rng)
            want[i], n = best[i][0], n + 1
        rows.append(np.array([s.row for s in states]))
        known.append([s.known.copy() for s in states])
    return rows, known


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


def load_bench(folder: Path) -> tuple[list[Claim], dict[str, int]]:
    """Factcheck-Bench: claims from answers of a chatbot, judged true or false by people, with
    the stance of five web texts each. Also the answer that every claim comes from."""
    side = {"completely-support": "Agree", "partially-support": "Agree", "refute": "Disagree"}

    def rows(name):
        return [json.loads(x) for x in (folder / name).read_text("utf-8").splitlines() if x]

    def strings(o):
        if isinstance(o, str):
            yield o
        else:
            for v in o.values() if isinstance(o, dict) else o if isinstance(o, list) else ():
                yield from strings(v)

    texts = {}
    for i, r in enumerate(rows("factcheck-GPT-benchmark.jsonl")):
        for t in strings(r):
            texts.setdefault(t, i)
    arts: dict[str, list] = {}
    for r in rows("subtasks/subtask3_claim_evidence_stance.jsonl"):
        arts.setdefault(r["claim"], []).append(
            Article("", side.get(r["stance"], "Unrelated"), "", r["evidence"])
        )
    out, source = {}, {}
    for r in rows("subtasks/subtask4_claim_factuality.jsonl"):
        c = r["claim"]
        if r["label"] in ("true", "false") and c not in out:
            ar.mark_stories(arts[c])
            out[c] = Claim(c, c, int(r["label"] == "true"), arts[c])
            source[c] = texts.get(c, -1 - len(source))
    return list(out.values()), source


def merge(group, other):
    """Groups that also keep together whatever shares a label in `other`."""
    group = group.copy()
    for o in set(other):
        g = group[[x == o for x in other]]
        group[np.isin(group, g)] = g[0]
    return np.unique(group, return_inverse=True)[1]


# ------------------------------------------------------------------ the test


def _fold(job):
    its, group, rep, k, wrong = job
    fold = np.random.default_rng([SEED, 6, rep]).permutation(np.arange(group.max() + 1) % 5)[group]
    te, rng = np.flatnonzero(fold == k), np.random.default_rng([SEED, 7, rep, k])
    a, b = [its[i] for i in np.flatnonzero(fold != k)], [its[i] for i in te]
    plan, out = Planner().fit(a, rng), {}
    for how in WAYS:
        ka, kb = (share_out(how, plan, x, rng, wrong=wrong)[0] for x in (a, b))
        for r, sa, sb in zip(RATES, ka, kb, strict=True):
            out[how, r] = Curve().fit(sa, [c.y for c in a]).prob(sb)
    return te, out, plan.weights


def compare(its, group, wrong=0.0, repeats=4, log=print, workers=2) -> dict:
    y, loss, sq, weights = np.array([i.y for i in its]), {}, {}, []
    jobs = [(its, group, r, k, wrong) for r in range(repeats) for k in range(5)]
    with Pool(workers) as pool:
        for te, out, w in pool.imap_unordered(_fold, jobs):
            weights.append(w)
            for key, p in out.items():
                loss.setdefault(key, np.zeros(len(y)))[te] += ss.logloss(y[te], p) / repeats
                sq.setdefault(key, np.zeros(len(y)))[te] += (p - y[te]) ** 2 / repeats
    rep = {"weights": np.mean(weights, 0).tolist()}
    log("  learned weights of plan, doubt, and both for a first check: "
        + " ".join(f"{w:.2f}" for w in rep["weights"]))  # fmt: skip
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
    for name in ("bench", "climate", "covid", "arastance", "emergent"):
        ap.add_argument(f"--{name}", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    csv.field_size_limit(10**9)
    sets = {"bench": ("Factcheck-Bench", load_bench), "climate": ("Climate-FEVER", load_climate),
            "covid": ("COVID-19 news", lambda p: load_covid(p, every=True)),
            "arastance": ("AraStance", ar.load),
            "emergent": ("Emergent", ss.load_emergent)}  # fmt: skip
    rep = {}
    for key, (name, load) in sets.items():
        if not getattr(a, key):
            continue
        claims, source = load(getattr(a, key)), None
        if key == "bench":
            claims, source = claims
        its, texts = items(claims)
        group = alike(its)
        if source:
            group = merge(group, [source[i.key] for i in its])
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
