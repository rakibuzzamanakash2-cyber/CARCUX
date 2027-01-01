"""Which article should a person check, so that the verdict gains most?

The verdict comes from a curve on shares (Verdict): what two readers read, what a person
answered, and what the readers had said about the checked articles. The algorithm (Chooser)
spends a small budget of checks. For every article not checked yet it asks

    which answers are likely, given both readings and any checked copy of it, and
    where would each answer move the verdict?

and takes the article whose answer carries most information about the verdict: the
Jensen-Shannon divergence of the verdicts after each answer, weighted by how likely each is.
It is zero when no answer could move the verdict. A copy of a checked article is worth little.
All parts are learned from training claims; the planner learns from randomly checked ones.

    python -m carcux_fusion.choose_check --arastance DIR --emergent CSV --covid DIR --out DIR
"""

from __future__ import annotations

import argparse
import csv
import json
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from carcux_fusion import arastance as ar
from carcux_fusion import shared_source as ss
from carcux_fusion.arastance import SEED, _sig
from carcux_fusion.claim_lean import alike, boot, load_covid
from carcux_fusion.reader_test import items, read

K, BUDGET, REPEATS = 5, 5, 4  # stances: supports, discusses, denies, mentions, unrelated
WAYS = ("ours", "differ", "random")


def _odds(v):
    return np.log(((v == 0).sum() + 0.5) / ((v == 2).sum() + 0.5))


class Verdict:
    """P(claim is true); known holds a person's answers, -1 where there is none."""

    @staticmethod
    def x(c, known):
        done = known >= 0
        return np.array([1.0, _odds(c.rd), _odds(known[done]), _odds(c.rd[done])])

    def fit(self, claims, known):
        x = np.array([self.x(c, k) for c, k in zip(claims, known, strict=True)])
        t = np.array([2 * c.y - 1 for c in claims])
        self.v = minimize(
            lambda v: np.logaddexp(0, -t * (x @ v)).sum() + (v @ v) / 8, np.zeros(4)
        ).x
        return self

    def prob(self, c, known) -> float:
        return float(_sig(self.x(c, known) @ self.v))


def stories(c):
    s = np.arange(len(c.z))
    for j, i, _ in c.links:
        s[j] = s[i]
    return s


class Chooser:
    def learn_answers(self, claims):
        """How likely each stance is given both readings, and how often a copy keeps it."""
        n = np.zeros((K, K, K))
        for c in claims:
            np.add.at(n, (c.rd[:, 0], c.rd[:, 1], c.z), 1)
        pool = (n.sum((0, 1)) + 1) / (n.sum() + K)
        one = (n.sum(1) + 3 * pool) / (n.sum((1, 2))[:, None] + 3)
        two = (n.sum(0) + 3 * pool) / (n.sum((0, 2))[:, None] + 3)
        mid = np.sqrt(one[:, None] * two[None])
        mid /= mid.sum(-1, keepdims=True)
        self.table = (n + 5 * mid) / (n.sum(-1, keepdims=True) + 5)  # P(stance | both readings)
        same = [c.z[j] == c.z[i] for c in claims for j, i, _ in c.links]
        self.keep = (sum(same) + 2) / (len(same) + 4)
        return self

    def fit(self, claims, rng, budget=BUDGET):
        self.learn_answers(claims)
        known = spend(self, claims, budget, "random", rng)
        self.after = [Verdict().fit(claims, k) for k in known]
        return self

    def after_checks(self, n) -> Verdict:
        return self.after[n]

    def answers(self, c, a, known, story):
        p = self.table[c.rd[a, 0], c.rd[a, 1]]
        copy = np.flatnonzero((known >= 0) & (story == story[a]))
        if len(copy):
            p = (1 - self.keep) * p + self.keep * (np.arange(K) == known[copy[0]])
        return p

    def gains(self, c, known):
        """Information, in nats, that each article's answer would carry about the verdict."""
        v, story = self.after_checks(int((known >= 0).sum()) + 1), stories(c)
        out = np.full(len(c.z), -np.inf)
        for a in np.flatnonzero(known < 0):
            p, q = self.answers(c, a, known, story), np.empty(K)
            for z in range(K):
                new = known.copy()
                new[a] = z
                q[z] = np.clip(v.prob(c, new), 1e-6, 1 - 1e-6)
            m = p @ q
            out[a] = p @ (q * np.log(q / m) + (1 - q) * np.log((1 - q) / (1 - m)))
        return out


def pick(chooser, c, known, how, rng) -> int:
    todo = np.flatnonzero(known < 0)
    if how == "ours":
        g = chooser.gains(c, known)
        todo = np.flatnonzero(g >= g.max() - 1e-12)
    elif how == "differ":
        d = todo[c.rd[todo, 0] != c.rd[todo, 1]]
        todo = d if len(d) else todo
    return int(rng.choice(todo))


def spend(chooser, claims, budget, how, rng):
    """A person's answers after 0, 1, ... budget checks of every claim."""
    steps = [[np.full(len(c.z), -1) for c in claims]]
    for _ in range(budget):
        new = [k.copy() for k in steps[-1]]
        for c, k in zip(claims, new, strict=True):
            if (k < 0).any():
                a = pick(chooser, c, k, how, rng)
                k[a] = c.z[a]
        steps.append(new)
    return steps


# ------------------------------------------------------------------ the test


def _fold(job):
    its, group, rep, k = job
    fold = np.random.default_rng([SEED, 4, rep]).permutation(np.arange(group.max() + 1) % 5)[group]
    te, rng = np.flatnonzero(fold == k), np.random.default_rng([SEED, 5, rep, k])
    a, b = [its[i] for i in np.flatnonzero(fold != k)], [its[i] for i in te]
    ch, out = Chooser().fit(a, rng), {}
    for how in WAYS:
        ka, kb = spend(ch, a, BUDGET, how, rng), spend(ch, b, BUDGET, how, rng)
        for n in range(BUDGET + 1):
            v = Verdict().fit(a, ka[n])
            out[how, n] = np.array([v.prob(c, s) for c, s in zip(b, kb[n], strict=True)])
    return te, out


def compare(its, group, log=print, workers=2) -> dict:
    y, loss, sq = np.array([i.y for i in its]), {}, {}
    jobs = [(its, group, r, k) for r in range(REPEATS) for k in range(5)]
    with Pool(workers) as pool:
        for te, out in pool.imap_unordered(_fold, jobs):
            for key, p in out.items():
                loss.setdefault(key, np.zeros(len(y)))[te] += ss.logloss(y[te], p) / REPEATS
                sq.setdefault(key, np.zeros(len(y)))[te] += (p - y[te]) ** 2 / REPEATS
    rep = {}
    log("  log loss after 0 to 5 checks")
    for how in WAYS:
        rep[how] = [float(loss[how, n].mean()) for n in range(BUDGET + 1)]
        log(f"    {how:7s}" + "".join(f"  {v:.4f}" for v in rep[how]))
    for n in range(1, 4):
        for how in ("random", "differ"):
            d = boot(loss["ours", n] - loss[how, n], group)
            e = boot(sq["ours", n] - sq[how, n], group)
            rep[f"{n}: ours - {how}"] = {"logloss": d, "brier": e}
            log(f"  {n} checks, ours - {how:6s} {d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]  "
                f"Brier {e[0]:+.4f} [{e[1]:+.4f}, {e[2]:+.4f}]")  # fmt: skip
    return rep


ORDER = ("1: ours - random", "2: ours - random", "1: ours - differ", "2: ours - differ")


def passed(rep) -> list[str]:
    out = []
    for t in ORDER:
        if rep[t]["logloss"][2] >= 0:
            break
        out.append(t)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Which article should a person check?")
    ap.add_argument("--arastance", type=Path)
    ap.add_argument("--emergent", type=Path)
    ap.add_argument("--covid", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    csv.field_size_limit(10**9)
    sets = {}
    if a.arastance:
        sets["AraStance"] = lambda: ar.load(a.arastance)
    if a.emergent:
        sets["Emergent"] = lambda: ss.load_emergent(a.emergent)
    if a.covid:
        sets["COVID-19 news"] = lambda: load_covid(a.covid, every=True)
    rep = {}
    for name, load in sets.items():
        its, texts = items(load())
        group = alike(its)
        print(f"{name}: {len(its)} claims ({sum(i.y for i in its)} true), "
              f"{sum(len(i.z) for i in its)} articles, {sum(len(i.links) for i in its)} copies",
              flush=True)  # fmt: skip
        acc = read(its, texts, group)
        print(f"  readers: {acc}", flush=True)
        rep[name] = {**acc, **compare(its, group)}
        print(f"  passed, in order: {'; '.join(passed(rep[name])) or 'none'}", flush=True)
    (a.out / "choose_check.json").write_text(json.dumps(rep, indent=1), "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
