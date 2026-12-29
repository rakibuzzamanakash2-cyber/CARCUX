"""What the method believes about the world, and how it learns that from readings."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import minimize

from .engine import S, factors, group_ll, times_reading, upward
from .world import PHI, RHO, STANCE, Forest, K, Params, forest, hidden_profile, profile

FIT_PHI = (0.85, 0.85)  # the fitted model does not know the true values


@dataclass
class Belief:
    tc: float
    tm: float
    psi: np.ndarray
    qc: np.ndarray
    qm: np.ndarray
    lc: float
    lm: float
    stance: np.ndarray | None = None  # 2 x 5 pooled profile; None = use the outlets'
    outlets: np.ndarray | None = None
    phi: tuple = PHI
    conf: float = 1.0  # how often a link that was found is real

    def th(self, n, outlet):
        t = np.empty((2, n, K))
        for y in (0, 1):
            t[y] = hidden_profile(y)
            t[y, :10] = self.stance[y] if self.outlets is None else self.outlets[outlet, y]
        return t

    def table(self):
        return factors(self.psi, self.lc, self.lm)

    def forest(self, links) -> Forest:
        return forest(links, self.phi, self.conf)


def truth(w: Params) -> Belief:
    return Belief(w.tc, w.tm, w.psi, w.qc, w.qm, w.lc, w.lm, outlets=w.outlets)


def fold_model(b: Belief) -> Belief:
    """Content dependence only: the model trap becomes part of the confusion table."""
    pull = b.qm[1:]
    psi = (1 - b.lm * pull.sum()) * b.psi + b.lm * pull[None, None]
    return replace(b, tm=0.0, lm=0.0, psi=psi)


def fold_all(b: Belief) -> Belief:
    """Copies only: every reading error is treated as independent."""
    c = fold_model(b)
    pull = b.qc[1:]
    psi = (1 - b.lc * pull.sum()) * c.psi + b.lc * pull[None, None]
    return replace(c, tc=0.0, lc=0.0, psi=psi)


def prob_true(b: Belief, table, f: Forest, outlet, rd=None, stance=None) -> float:
    """P(claim is true) from two models' readings, or from known stances."""
    th, ll = b.th(f.n, outlet), np.empty(2)
    for y in (0, 1):
        e, act = np.ones((f.n, S)), np.zeros(f.n, bool)
        act[:10] = True
        for a in range(10):
            if stance is not None:
                e[a] = 0.0
                e[a, stance[a] * 216 : (stance[a] + 1) * 216] = 1.0
            else:
                for m in (0, 1):
                    times_reading(e[a], table, m, int(rd[a, m]))
        ll[y] = upward(f.n, f.par, f.phi, f.order, th[y], b.tc, b.tm, b.qc, b.qm, e, act)
    return 1 / (1 + (1 - RHO) / RHO * np.exp(np.clip(ll[0] - ll[1], -50, 50)))


# ------------------------------------------------------------------ fitting


def _sig(x):
    return 1 / (1 + np.exp(-np.clip(x, -30, 30)))


def _soft(x):
    e = np.exp(np.r_[0.0, x] - max(0.0, x.max()))
    return e / e.sum()


NAMES = ("tc", "tm", "ec", "em", "lc", "lm")
TAUS = 2  # the first two are on their own scale, 0 to 0.98, with a flat prior
CENTRE = np.array([0.3, 0.3, -1.4, -1.4, 0.9, 0.9])
SPREAD = np.array([np.inf, np.inf, 1.0, 1.0, 1.0, 1.0])


def unpack(x, models, fixed) -> Belief:
    v = {n: float(x[i]) if i < TAUS else _sig(x[i]) for i, n in enumerate(NAMES)}
    v.update(fixed)
    acc = _sig(x[6 : 6 + models])
    psi = np.array([np.full((K, K), (1 - a) / 4) + np.eye(K) * (a - (1 - a) / 4) for a in acc])
    i = 6 + models
    pull = _soft(x[i : i + 4])
    st = np.array([_soft(x[i + 4 : i + 8]), _soft(x[i + 8 : i + 12])])
    return Belief(v["tc"], v["tm"], psi, np.r_[1 - v["ec"], v["ec"] * pull],
                  np.r_[1 - v["em"], v["em"] * pull], v["lc"], v["lm"], stance=st,
                  phi=FIT_PHI)  # fmt: skip


class Data:
    """Claims with known verdicts, flattened for the engine."""

    def __init__(self, claims, links, conf=1.0, phi=FIT_PHI):
        self.conf = conf
        fs = [forest(x, phi, conf) for x in links]
        self.off = np.cumsum([0] + [f.n for f in fs])
        self.par = np.concatenate([f.par for f in fs])
        self.phi = np.concatenate([f.phi for f in fs])
        self.order = np.concatenate([f.order for f in fs])
        self.y = np.array([c.y for c in claims])
        self.models = claims[0].rd.shape[1]
        self.rd = np.full((self.off[-1], self.models), -1)
        self.real = np.zeros(self.off[-1], bool)
        for c, s in zip(claims, self.off[:-1], strict=True):
            self.rd[s : s + 10] = c.rd
            self.real[s : s + 10] = True
        self.pairs = [(i, j) for i in range(self.models) for j in range(i + 1, self.models)]

    def ll(self, b: Belief):
        """Per-claim log-likelihood given the verdict: the average over pairs of models."""
        th = np.empty((2, self.off[-1], K))
        for y in (0, 1):
            th[y] = np.where(self.real[:, None], b.stance[y], hidden_profile(y))
        f, tot = b.table(), 0.0
        for p in self.pairs:
            tot = tot + group_ll(self.off, self.par, self.phi, self.order, th, self.rd[:, p],
                                 f[list(p)], b.tc, b.tm, b.qc, b.qm, self.y)  # fmt: skip
        return tot / len(self.pairs)


def fit(d: Data, start=None, interval=False, **fixed):
    """Penalised maximum composite likelihood. Any of tc, tm, ec, em, lc, lm can be fixed."""
    m = d.models
    typical = [profile(STANCE[y]) for y in (0, 1)]
    centre = np.r_[CENTRE, np.full(m, 1.8), np.zeros(4), *[np.log(t[1:] / t[0]) for t in typical]]
    spread = np.r_[SPREAD, np.full(m + 12, 1.0)]
    free = np.array([i for i in range(len(centre)) if i >= 6 or NAMES[i] not in fixed])

    def full(v):
        x = centre.copy()
        x[free] = v
        return x

    def per(v):
        return d.ll(unpack(full(v), m, fixed))

    def pen(v):
        return 0.5 * (((v - centre[free]) / spread[free]) ** 2).sum()

    def fun(v):
        f0 = -per(v).sum() + pen(v)
        g = np.empty(len(v))
        for i in range(len(v)):
            u = v.copy()
            u[i] += 1e-4
            g[i] = (-per(u).sum() + pen(u) - f0) / 1e-4
        return f0, g

    x0 = centre[free] if start is None else start[free]
    box = [(0.0, 0.98) if i < TAUS else (None, None) for i in free]
    r = minimize(
        fun, x0, jac=True, method="L-BFGS-B", bounds=box, options={"maxiter": 60, "ftol": 1e-8}
    )
    v = r.x
    out = {"x": full(v), "belief": replace(unpack(full(v), m, fixed), conf=d.conf)}
    if interval:  # sandwich: the model is approximate and pairs of models overlap
        n, h = len(v), 1e-2
        v = np.where(free < TAUS, np.clip(v, 2 * h, 0.98 - h), v)  # room for the differences
        base = per(v)
        one = [per(v + h * np.eye(n)[i]) for i in range(n)]
        neg = [per(v - h * np.eye(n)[i]) for i in range(n)]
        sc = np.array([(a - b) / (2 * h) for a, b in zip(one, neg, strict=True)])
        hes = np.diag(1 / spread[free] ** 2)
        for i in range(n):
            hes[i, i] -= (one[i] + neg[i] - 2 * base).sum() / h**2
            for j in range(i):
                e = v.copy()
                e[i] += h
                e[j] += h
                c = (per(e) - one[i] - one[j] + base).sum() / h**2
                hes[i, j] -= c
                hes[j, i] -= c
        inv = np.linalg.pinv(hes)
        sc = sc - sc.mean(1, keepdims=True)
        cov = inv @ (sc @ sc.T) @ inv
        se = np.sqrt(np.maximum(np.diag(cov), 0))
        if {"tc", "tm"}.isdisjoint(fixed):  # how much one can stand in for the other
            out["corr"] = float(cov[0, 1] / (se[0] * se[1] + 1e-12))
        out["ci"] = {NAMES[i]: (float(max(r.x[k] - 1.96 * se[k], 0)),
                                float(min(r.x[k] + 1.96 * se[k], 1)))
                     for k, i in enumerate(free) if i < TAUS}  # fmt: skip
    return out
