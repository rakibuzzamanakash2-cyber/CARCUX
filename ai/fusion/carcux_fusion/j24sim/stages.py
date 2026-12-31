"""The five runs. Each task is one simulated dataset, so a run can stop and resume."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from . import agent as ag
from . import audit, belief, recurrence, world
from .attribution import attribution

# name: content dependence, model dependence, ancestry quality (the review's scenarios A-F)
JOINT = {
    "A none, high": (0.0, 0.0, "high"),
    "B content, high": (0.6, 0.0, "high"),
    "C model, high": (0.0, 0.6, "high"),
    "D both, high": (0.6, 0.6, "high"),
    "E both, moderate": (0.6, 0.6, "moderate"),
    "F both, poor": (0.6, 0.6, "poor"),
}
C2 = {  # the same, then the hard cases: options go to world.new_params
    **{k: (*v, {}) for k, v in JOINT.items()},
    "G both, family traps": (0.6, 0.6, "high", {"family": 0.6}),
    "H two models, two families": (0.6, 0.6, "high", {"models": 2}),
    "I two models, one family": (0.6, 0.6, "high", {"models": 2, "family": 0.6}),
    "J six models": (0.6, 0.6, "high", {"models": 6}),
    "K one wrong label": (0.6, 0.6, "high", {"one_label": True}),
    "L 60% of links missing": (0.6, 0.6, "missing", {}),
    "M rare traps": (0.6, 0.6, "high", {"ec": 0.10, "em": 0.10}),
    "N content only, one label": (0.6, 0.0, "high", {"one_label": True}),
    "O model only, one label": (0.0, 0.6, "high", {"one_label": True}),
}
REQUIRED_C2 = tuple(n for n in C2 if n[0] in "ABCDE")
C1 = {
    **{k: (*v, {}) for k, v in JOINT.items()},
    "G wrong model": (0.6, 0.6, "moderate", {"wrong": True}),
    "S stress: very unequal odds": (0.6, 0.6, "moderate", {"mix": 0.05}),
}
C3 = {
    **{f"tau {t}": {"tau": t} for t in (0.0, 0.1, 0.2, 0.3, 0.5, 0.8)},
    "tau 0.3, no label error left": {"tau": 0.3, "left": 0.0},
    "tau 0.3, label error 0.12 left": {"tau": 0.3, "left": 0.12},
    "tau 0.3, family traps": {"tau": 0.3, "family": 0.6},
}
G = ag.Game()
C4 = {
    "base": {},
    "abstain costs 0.1": {"game": replace(G, abstain=0.1)},
    "abstain costs 0.3": {"game": replace(G, abstain=0.3)},
    "reading costs 0.1": {"game": replace(G, reader=0.1)},
    "reading costs 0.5": {"game": replace(G, reader=0.5)},
    "budget 8": {"game": replace(G, budget=8.0)},
    "16 rollouts": {"game": replace(G, rolls=16)},
    "256 rollouts": {"game": replace(G, rolls=256)},
    "heavy copying": {"copying": "heavy"},
    "wrong belief": {"wrong": True},
    "readers share errors": {"family": 0.6},
}
SIZES = {"c2": 60, "c3": 1500, "c4": 100, "c1": 200, "joint": 60}
REQUIRED_C4 = ("base", "abstain costs 0.1", "abstain costs 0.3", "wrong belief")  # twice as many
SEEDS = {"c2": 1, "c3": 2, "c4": 3, "c1": 4, "joint": 5}


def scenarios(stage):
    return {"c1": C1, "c2": C2, "c3": C3, "c4": C4, "joint": JOINT}[stage]


def tasks(stage, size):
    """The scenarios a pass rule needs get twice as many datasets."""
    twice = {"c4": REQUIRED_C4, "c2": REQUIRED_C2}.get(stage, ()) if size > 2 else ()
    return [(stage, name, i) for i in range(2 * size) for name in scenarios(stage)
            if i < size or name in twice]  # fmt: skip


def _rng(stage, name, i):
    return np.random.default_rng([2024, SEEDS[stage], list(scenarios(stage)).index(name), i])


def _found(rng, claims, quality):
    return [world.noisy(rng, c.links, *world.LINKS[quality]) for c in claims]


def _tau_row(f, tc, tm):
    b, ci = f["belief"], f.get("ci", {})
    row = {"tc": float(b.tc), "tm": float(b.tm), "corr": f.get("corr", np.nan)}
    for n, true in (("tc", tc), ("tm", tm)):
        if n in ci:
            row[f"{n}_low"], row[f"{n}_high"] = ci[n]
            row[f"{n}_covers"] = float(ci[n][0] <= true <= ci[n][1])
    return row


def run_c2(name, i):
    tc, tm, quality, opt = C2[name]
    rng = _rng("c2", name, i)
    w = world.new_params(rng, tc, tm, **{"models": 4, **opt})
    claims = world.draw_claims(rng, w, 218)
    sure = world.precision(*world.LINKS[quality], "j24")
    d = belief.Data(claims, _found(rng, claims, quality), sure)
    return _tau_row(belief.fit(d, interval=True), tc, tm)


def run_c3(name, i):
    return recurrence.study(_rng("c3", name, i), **C3[name])


def _arms(beliefs, real, claims, links, game, rules, modes, seed):
    """Mean expected loss of each (belief, policy) arm, deciding by itself and by the full
    belief. `real` knows the true parameters and links and only scores the decisions."""
    out = {}
    for bname, b in beliefs.items():
        one, k, stop = rules[bname]
        for mname, mode in modes.items():
            r = np.zeros(6)
            for j, (c, x) in enumerate(zip(claims, links, strict=True)):
                kk, st = (1, one) if mode == ag.ARTICLES else (k, stop)
                p, cost, art, extra, rd = ag.play(b, x, c, game, mode, kk, st, seed + j)
                q = p if bname == "full" else ag.judge(beliefs["full"], x, c, rd)
                t = ag.judge(real, c.links, c, rd)
                r += [ag.loss(p, t, game, cost), ag.loss(q, t, game, cost),
                      t * (1 - q) ** 2 + (1 - t) * q**2, cost, art, extra]  # fmt: skip
            for key, v in zip(("loss", "same", "brier", "cost", "articles", "extra"),
                              r / len(claims), strict=True):  # fmt: skip
                out[f"{bname}/{mname}/{key}"] = float(v)
    return out


def _wrong(b):
    psi = 0.6 * b.psi + 0.4 * np.eye(5)
    pooled = np.array([world.profile(world.STANCE[y]) for y in (0, 1)])
    return replace(b, tc=b.tc / 2, tm=b.tm / 2, psi=psi, outlets=None, stance=pooled)


def run_c4(name, i):
    opt = C4[name]
    game, copying = opt.get("game", G), opt.get("copying", "j24")
    # the same worlds in every setting, so settings can be compared
    rng = np.random.default_rng([2024, SEEDS["c4"], 99, i])
    w = world.new_params(rng, 0.6, 0.6, family=opt.get("family", 0.0))
    claims = world.draw_claims(rng, w, 100, copying)
    links = _found(rng, claims, "poor" if opt.get("wrong") else "moderate")
    real = belief.truth(w)
    full = replace(real, conf=world.precision(*world.LINKS["moderate"], copying))
    if opt.get("wrong"):  # overconfident in models and links, half the dependence, pooled outlets
        full = _wrong(real)
    b = {"full": full, "copies": belief.fold_all(full)}
    rules = {k: ag.tune(v, claims[40:], links[40:], game) for k, v in b.items()}
    modes = {"both": ag.BOTH, "articles": ag.ARTICLES}
    out = _arms(b, real, claims[:40], links[:40], game, rules, modes, 1000 * i)
    more = {"fixed": ag.BASE, "one-step": ag.MYOPIC, "any article": ag.ANY}
    out.update(_arms({"full": full}, real, claims[:40], links[:40], game, rules, more, 1000 * i))
    return out


def _audit_rows(rng, r, budget=60, repeats=40, mix=0.25):
    row = {}
    for k, s in audit.scores(r["var"], r["prob"]).items():
        des = audit.Design(audit.allocate(s, budget, mix), budget)
        row[f"{k}/smallest odds"] = des.p.min()
        hit, half = np.zeros(4), np.zeros(4)
        target, err = r["human"].mean(1), np.zeros(4)
        for _ in range(repeats):
            est, h = audit.estimate(r["human"], r["mean"], r["var"], des, des.sample(rng))
            hit += abs(est - target) <= h + 1e-12
            half += h
            err += est - target
        for j, t in enumerate(audit.NAMES):
            row[f"{k}/{t}/cover"], row[f"{k}/{t}/half"] = hit[j] / repeats, half[j] / repeats
            row[f"{k}/{t}/bias"] = err[j] / repeats
    for j, t in enumerate(audit.NAMES):
        row[f"target/{t}"] = float(r["human"][j].mean())
        row[f"perfect/{t}"] = float(r["perfect"][j].mean())
    row["link_low"], row["link_high"] = map(float, r["link_range"])
    return {k: float(v) for k, v in row.items()}


def run_c1(name, i):
    tc, tm, quality, opt = C1[name]
    rng = _rng("c1", name, i)
    w = world.new_params(rng, tc, tm)
    claims = world.draw_claims(rng, w, 311)
    b = belief.truth(w)
    r = attribution(rng, _wrong(b) if opt.get("wrong") else b, claims, _found(rng, claims, quality),
                    world.LINKS[quality])  # fmt: skip
    return _audit_rows(rng, r, mix=opt.get("mix", 0.25))


def _predict(b, claims, links):
    f = b.table()
    p = np.array([belief.prob_true(b, f, b.forest(x), c.outlet, c.rd)
                  for c, x in zip(claims, links, strict=True)])  # fmt: skip
    return np.clip(p, 1e-6, 1 - 1e-6)


def run_joint(name, i):
    """Learn from 218 claims, then predict, audit and act on fresh ones. Nothing about the
    traps, the models or the outlets is given to the method."""
    tc, tm, quality = JOINT[name]
    rng = _rng("joint", name, i)
    w = world.new_params(rng, tc, tm)
    train = world.draw_claims(rng, w, 218)
    sure = world.precision(*world.LINKS[quality], "j24")
    d = belief.Data(train, _found(rng, train, quality), sure)
    f = belief.fit(d, interval=True)
    x, full = f["x"], f["belief"]
    row = _tau_row(f, tc, tm)
    v13 = belief.fit(d, start=x, tc=0.0, tm=0.0)["belief"]
    models = {
        "full": full,
        "content only": belief.fit(d, start=x, tm=0.0)["belief"],
        "v1.3": v13,
        "assumed 0.5": belief.fit(d, start=x, tc=0.5, tm=0.5)["belief"],
    }
    test = world.draw_claims(rng, w, 311)
    links = _found(rng, test, quality)
    y = np.array([c.y for c in test])
    many = np.array([len(c.links) >= 3 for c in test])
    preds = {k: _predict(b, test, links) for k, b in models.items()}
    preds["no links"] = _predict(v13, test, [[] for _ in test])
    for k, p in preds.items():
        row[f"brier/{k}"] = float(((p - y) ** 2).mean())
        row[f"logloss/{k}"] = float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())
        for part, m in (("many copies", many), ("few copies", ~many)):
            row[f"brier {part}/{k}"] = float(((p - y) ** 2)[m].mean()) if m.any() else np.nan
    r = attribution(rng, full, test, links, world.LINKS[quality])
    row.update({f"c1/{k}": v for k, v in _audit_rows(rng, r).items()})
    claims = world.draw_claims(rng, w, 100)
    links = _found(rng, claims, quality)
    b = {"full": full, "copies": belief.fold_all(full)}
    rules = {k: ag.tune(v, claims[40:], links[40:], G) for k, v in b.items()}
    modes = {"both": ag.BOTH, "articles": ag.ARTICLES}
    real, claims, links = belief.truth(w), claims[:40], links[:40]
    c4 = _arms(b, real, claims, links, G, rules, modes, 1000 * i)
    fixed = {"fixed": ag.BASE}
    c4.update(_arms({"full": full}, real, claims, links, G, rules, fixed, 1000 * i))
    row.update({f"c4/{k}": v for k, v in c4.items()})
    return row


RUN = {"c1": run_c1, "c2": run_c2, "c3": run_c3, "c4": run_c4, "joint": run_joint}


def run(task):
    stage, name, i = task
    return {"stage": stage, "scenario": name, "seed": i, **RUN[stage](name, i)}
