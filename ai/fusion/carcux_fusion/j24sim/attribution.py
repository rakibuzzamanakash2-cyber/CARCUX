"""C1's four worlds: predicted or human-verified stances, predicted or human-verified links."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
from numba import njit

from .audit import TARGETS
from .belief import Belief
from .engine import S, downward, times_reading, upward
from .world import RHO, K, noisy, plausible

HUMAN_STANCE_ERROR = 0.05
HUMAN_LINKS = (0.05, 0.01)  # missed, false


@njit(cache=True)
def _p(n, par, phi, order, th, tc, tm, qc, qm, f, rho, rd, stance):
    ll = np.empty(2)
    for y in range(2):
        b, act = np.ones((n, S)), np.zeros(n, np.bool_)
        act[:10] = True
        for a in range(10):
            if stance[0] >= 0:
                b[a, :] = 0.0
                b[a, stance[a] * 216 : (stance[a] + 1) * 216] = 1.0
            else:
                times_reading(b[a], f, 0, rd[a, 0])
                times_reading(b[a], f, 1, rd[a, 1])
        ll[y] = upward(n, par, phi, order, th[y], tc, tm, qc, qm, b, act)
    return 1 / (1 + (1 - rho) / rho * np.exp(min(max(ll[0] - ll[1], -50.0), 50.0)))


@njit(cache=True)
def _draw(n, par, phi, order, th, tc, tm, qc, qm, f, rd, seed):
    np.random.seed(seed)
    b, act, out = np.ones((n, S)), np.zeros(n, np.bool_), np.empty((n, 4), np.int64)
    act[:10] = True
    for a in range(10):
        times_reading(b[a], f, 0, rd[a, 0])
        times_reading(b[a], f, 1, rd[a, 1])
    upward(n, par, phi, order, th, tc, tm, qc, qm, b, act)
    downward(n, par, phi, order, th, tc, tm, qc, qm, b, act, out)
    return out[:10, 0].copy()


NONE = np.full(10, -1)


class Judge:
    """P(claim is true) for one claim under a given ancestry and stances."""

    def __init__(self, bel: Belief, table, claim):
        self.b, self.f, self.c = replace(bel, conf=1.0), table, claim  # each ancestry is given

    def _args(self, links):
        g = self.b.forest(links)
        return (g.n, g.par, g.phi, g.order), self.b.th(g.n, self.c.outlet)

    def p(self, links, stance=None):
        g, th = self._args(links)
        return _p(*g, th, float(self.b.tc), float(self.b.tm), self.b.qc, self.b.qm, self.f,
                  RHO, self.c.rd[:, :2], NONE if stance is None else stance)  # fmt: skip

    def stances(self, links, seed):
        g, th = self._args(links)
        return _draw(*g, th[self.c.y], float(self.b.tc), float(self.b.tm), self.b.qc,
                     self.b.qm, self.f, self.c.rd[:, :2], seed)  # fmt: skip


def attribution(rng, bel: Belief, claims, found, quality, copying="j24", unresolved=0.10,
                forests=4, draws=12):  # fmt: skip
    """Per claim: the four targets with human-verified inputs and with perfect inputs, the
    simulated means and variances, the belief, and best/worst cases for unclear ancestry."""
    g, table = len(claims), bel.table()
    human, perfect, mean = np.empty((g, 4)), np.empty((g, 4)), np.empty((g, 4))
    var, prob = np.empty((g, 4)), np.empty(g)
    low, high = np.empty(g), np.empty(g)
    for i, (c, x) in enumerate(zip(claims, found, strict=True)):
        j, y = Judge(bel, table, c), c.y
        some = [plausible(rng, x, *quality, copying) for _ in range(forests)]
        checked = noisy(rng, c.links, *HUMAN_LINKS)
        wrong = rng.random(10) < HUMAN_STANCE_ERROR
        zh = np.where(wrong, rng.integers(K, size=10), c.z)
        p0 = np.array([j.p(s) for s in some])
        l00 = (p0.mean() - y) ** 2

        def world(z, links, j=j, some=some, l00=l00, y=y):
            return np.array([l00, (np.mean([j.p(s, z) for s in some]) - y) ** 2,
                             (np.mean([j.p(s) for s in links]) - y) ** 2,
                             (np.mean([j.p(s, z) for s in links]) - y) ** 2])  # fmt: skip

        prob[i] = p0.mean()
        unclear = rng.random() < unresolved
        human[i] = world(zh, some if unclear else [checked])
        perfect[i] = world(c.z, [c.links])
        if unclear:
            link = [TARGETS[1] @ world(zh, [s]) for s in some]
            low[i], high[i] = min(link), max(link)
        else:
            low[i] = high[i] = TARGETS[1] @ human[i]
        sims = np.empty((draws, 4))
        for d in range(draws):
            s = plausible(rng, x, *quality, copying)
            sims[d] = TARGETS @ world(j.stances(s, int(rng.integers(2**31))), [s])
        mean[i], var[i] = sims.mean(0), sims.var(0)
    return {"human": TARGETS @ human.T, "perfect": TARGETS @ perfect.T, "mean": mean.T,
            "var": var.T, "prob": prob, "link_range": (low.mean(), high.mean())}  # fmt: skip
