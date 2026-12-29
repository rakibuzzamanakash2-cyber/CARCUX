"""Plain-text tables from the saved rows, with the pre-registered pass rules applied."""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from .agent import ETA
from .audit import NAMES
from .stages import C4, REQUIRED_C2, REQUIRED_C4, G, scenarios
from .world import RHO

ENOUGH = 30  # datasets per scenario before a pass rule is applied


def ci(v):
    v = np.asarray([x for x in v if x is not None and np.isfinite(x)], float)
    if len(v) < 2:
        return (float(v.mean()) if len(v) else np.nan, np.nan, np.nan)
    h = 1.96 * v.std(ddof=1) / len(v) ** 0.5
    return float(v.mean()), float(v.mean() - h), float(v.mean() + h)


def show(v, d=4):
    return "{:+.{d}f} [{:+.{d}f}, {:+.{d}f}]".format(*ci(v), d=d)


class Rows:
    def __init__(self, rows):
        self.by = defaultdict(list)
        for r in rows:
            self.by[r["scenario"]].append(r)

    def __call__(self, name, key):
        return np.array([r.get(key, np.nan) for r in self.by[name]], float)

    def enough(self, names):
        return min(len(self.by[n]) for n in names) >= ENOUGH

    def mean(self, name, key):
        return float(np.nanmean(self(name, key)))


def _c2(r: Rows, names):
    out, good = [], {}
    for n in names:
        tc, tm, *_ = scenarios("c2")[n]
        a, b, parts = r(n, "tc"), r(n, "tm"), []
        for k, v, t in (("tc", a, tc), ("tm", b, tm)):
            cover = r.mean(n, f"{k}_covers")
            good[n, k] = abs(v.mean() - t) <= 0.10 and cover >= 0.90
            parts.append(
                f"{k} true {t:.1f} mean {v.mean():.2f} sd {v.std():.2f} covers {cover:.0%}"
                f" bias {v.mean() - t:+.2f} rmse {((v - t) ** 2).mean() ** 0.5:.2f}"
            )
        out.append(f"  {n:27s}" + " | ".join(parts) + f" | corr {r.mean(n, 'corr'):+.2f}"
                   f"   (n = {len(a)})")  # fmt: skip
    need = REQUIRED_C2
    if set(need) <= set(names) and r.enough(need):
        ok = all(good[n, k] for n in need for k in ("tc", "tm"))
        only = all(good[n, "tc"] for n in need)
        if ok:
            verdict = "PASS. F6c (content and model traps) stays the C2 model."
        elif only:
            verdict = "FAIL. F6b (content only) becomes the C2 model; F6c is exploratory."
        else:
            verdict = "FAIL for both. Dependence is reported only on human-verified links."
        out.append(f"  RULE: {verdict}")
    return out


def _c3(r: Rows, names):
    out = ["  scenario                        one type  full rule  no-dep.   D     half   E      W"
           "     same model / family / other family"]  # fmt: skip
    for n in names:
        m = {k: r.mean(n, k) for k in ("one_type", "full", "none", "d", "half", "induced",
                                       "switched", "same_model", "same_family",
                                       "cross_family")}  # fmt: skip
        out.append(f"  {n:32s}{m['one_type']:7.1%}  {m['full']:8.1%}  {m['none']:7.1%}  "
                   f"{m['d']:.3f}  {m['half']:.3f}  {m['induced']:.3f}  {m['switched']:.3f}   "
                   f"{m['same_model']:.3f} / {m['same_family']:.3f} / "
                   f"{m['cross_family']:.3f}")  # fmt: skip
    if "tau 0.3" in names and r.enough(["tau 0.3"]):
        p = r.mean("tau 0.3", "full")
        need = "80% needed; if not, name the smallest tau with 80%"
        word = "PASS" if p >= 0.8 else "FAIL"
        out.append(f"  RULE: {word}. The full rule passes {p:.0%} of the time at tau 0.3 ({need}).")
    return out


def _policy(r: Rows, n, pre=""):
    def g(k):
        return r(n, pre + k)

    return {
        "policy, full belief": g("full/both/loss") - g("full/articles/loss"),
        "policy, copies belief, same judge": g("copies/both/same") - g("copies/articles/same"),
        "belief, both actions": g("full/both/loss") - g("copies/both/loss"),
        "agent - fixed rule": g("full/both/loss") - g("full/fixed/loss"),
    }


def _c4(r: Rows, names):
    out, ok = [], {}
    for n in names:
        d = _policy(r, n)
        d["agent - same action, any article"] = r(n, "full/both/loss") - r(
            n, "full/any article/loss"
        )
        d["rollout - one step"] = r(n, "full/both/loss") - r(n, "full/one-step/loss")
        own, extra = r.mean(n, "full/both/loss"), r.mean(n, "full/both/extra")
        out.append(f"  {n}: loss {own:.4f}, extra readings {extra:.2f}   (n = {len(r.by[n])})")
        out += [f"      {k:36s}{show(v)}" for k, v in d.items()]
        start = min(C4[n].get("game", G).abstain, RHO)
        for arm in ("both", "articles", "fixed"):
            cost = r(n, f"full/{arm}/cost")
            gain = start + ETA * cost.mean() - r.mean(n, f"full/{arm}/loss")
            out.append(f"      {arm:9s}risk removed {gain:.4f} for {cost.mean():.2f} units: "
                       f"{gain / cost.mean():.4f} per unit")  # fmt: skip
        ok[n] = ci(d["policy, full belief"])[2] < 0
    if {"base", "16 rollouts", "256 rollouts"} <= set(names):
        for a in ("16 rollouts", "256 rollouts"):
            k = min(len(r.by[a]), len(r.by["base"]))
            v = r(a, "full/both/loss")[:k] - r("base", "full/both/loss")[:k]
            out.append(f"  {a} - 64 rollouts: {show(v)}")
    need = REQUIRED_C4
    if set(need) <= set(names) and r.enough(need):
        bad = [n for n in need if not ok[n]]
        out.append("  RULE: " + ("PASS. The policy effect holds in every required setting."
                   if not bad else f"FAIL in: {', '.join(bad)}. The claim is limited to the "
                   "others."))  # fmt: skip
    return out


def _c1(r: Rows, names, pre="", rule=True):
    out, low = [], 1.0
    for n in names:
        out.append(f"  {n}   (n = {len(r.by[n])})")
        for t in NAMES:
            c = r.mean(n, f"{pre}targeted/{t}/cover")
            low = low if n.startswith("S ") else min(low, c)  # the stress case only informs
            h = [r.mean(n, f"{pre}{k}/{t}/half") for k in ("random", "uncertainty", "targeted")]
            bias = r.mean(n, f"{pre}targeted/{t}/bias")
            out.append(f"      {t:12s}cover {c:.1%}  half-width random {h[0]:.4f}, uncertainty "
                       f"{h[1]:.4f}, targeted {h[2]:.4f}  bias {bias:+.5f}"
                       f"  human-verified {r.mean(n, f'{pre}target/{t}'):+.4f}, perfect "
                       f"{r.mean(n, f'{pre}perfect/{t}'):+.4f}")  # fmt: skip
        lo, hi = r.mean(n, pre + "link_low"), r.mean(n, pre + "link_high")
        odds = r.mean(n, f"{pre}targeted/smallest odds")
        out.append(f"      smallest chance of being audited {odds:.3f}")
        out.append(f"      link share if unclear ancestry were best / worst: {lo:+.4f} / {hi:+.4f}")
    if rule and r.enough(names):
        out.append(f"  RULE: {'PASS' if low >= 0.93 else 'FAIL'}. Lowest coverage {low:.1%} "
                   "(93% needed).")  # fmt: skip
    return out


def _joint(r: Rows, names):
    out = ["  C2: learned dependence"]
    for n in names:
        tc, tm, _ = scenarios("joint")[n]
        out.append(f"    {n:20s} tc true {tc} mean {r.mean(n, 'tc'):.2f} covers "
                   f"{r.mean(n, 'tc_covers'):.0%} | tm true {tm} mean {r.mean(n, 'tm'):.2f} covers "
                   f"{r.mean(n, 'tm_covers'):.0%}   (n = {len(r.by[n])})")  # fmt: skip
    out.append("  Truth inference: Brier change when one part is removed (positive = it helped)")
    for n in names:
        full = r(n, "brier/full")
        out.append(f"    {n:20s} full {full.mean():.4f}")
        for k in ("content only", "v1.3", "assumed 0.5", "no links"):
            v = r(n, f"brier/{k}") - full
            m = r(n, f"brier many copies/{k}") - r(n, "brier many copies/full")
            out.append(f"        - {k:13s}{show(v)}   groups with 3+ copies {show(m)}")
    out += ["  C1: audit on the learned model"] + _c1(r, names, "c1/", rule=False)
    out.append("  C4: agent on the learned model (loss change, negative = better)")
    for n in names:
        out.append(f"    {n}")
        out += [f"        {k:36s}{show(v)}" for k, v in _policy(r, n, "c4/").items()]
    return out


TITLES = {
    "c2": "C2: can the two dependences be told apart with nothing known in advance?",
    "c3": "C3: the complete decision rule",
    "c4": "C4: is the policy gain stable?",
    "c1": "C1: audit coverage with human error and unclear ancestry",
    "joint": "All four contributions together",
}


def summary(rows) -> str:
    out = ["CARCUX Paper 1 simulations. Made-up data; these are not results on J24.", ""]
    for stage, title in TITLES.items():
        mine = [x for x in rows if x["stage"] == stage]
        if not mine:
            continue
        r = Rows(mine)
        names = [n for n in scenarios(stage) if r.by[n]]
        make = {"c1": _c1, "c2": _c2, "c3": _c3, "c4": _c4, "joint": _joint}[stage]
        out += [title, *make(r, names), ""]
    return "\n".join(out)
