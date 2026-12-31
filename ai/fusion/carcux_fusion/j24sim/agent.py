"""C4: spend a budget on new articles (cost 1) or a second model's reading of an article
already held (cost `reader`), then call the claim true, false, or abstain.

The second reading is always by the other model, never the same model asked again. The
policy is a rollout: try each action, continue with a tuned fixed rule, keep the best.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numba import njit

from .belief import Belief
from .engine import S, downward, times_reading, upward
from .world import RHO

BASE, ARTICLES, BOTH, MYOPIC, ANY = 0, 1, 2, 3, 4  # ANY: as BOTH, but a random article is used
RULES = (1, 2, 3, 4)  # 1: one reading each. 2: both models each. 3, 4: 2 or 3 articles, then
#                       the second model on those, then new articles again
ETA = 0.002  # price of one article-equivalent, on the decision-loss scale


@njit(cache=True)
def _risk(p, abstain):
    return min(p, 1 - p, abstain)


@njit(cache=True)
def _post(n, par, phi, order, th, tc, tm, qc, qm, f, rd, rho, b, act):
    ll0 = ll1 = 0.0
    for y in range(2):
        for a in range(n):
            act[y, a] = False
            if a < 10 and (rd[a, 0] >= 0 or rd[a, 1] >= 0):
                b[y, a, :] = 1.0
                act[y, a] = True
                for m in range(2):
                    if rd[a, m] >= 0:
                        times_reading(b[y, a], f, m, rd[a, m])
        ll = upward(n, par, phi, order, th[y], tc, tm, qc, qm, b[y], act[y])
        if y:
            ll1 = ll
        else:
            ll0 = ll
    return 1 / (1 + (1 - rho) / rho * np.exp(min(max(ll0 - ll1, -50.0), 50.0)))


@njit(cache=True)
def _fixed(rd, seq, k, p, stop, bud, reader, abstain):
    """The fixed rule k (see RULES): stop when the risk is low enough. The second reading is
    by the family not yet used on that article, new articles go to the least-used family."""
    if _risk(p, abstain) <= stop:
        return -1
    held = 0
    for a in seq:
        held += rd[a, 0] >= 0 or rd[a, 1] >= 0
    if k > 1 and held >= k - 1 and bud >= reader - 1e-9:
        for a in seq:
            if (rd[a, 0] >= 0) != (rd[a, 1] >= 0):
                return a
    if bud >= 1 - 1e-9:
        for a in seq:
            if rd[a, 0] < 0 and rd[a, 1] < 0:
                return a
    return -1


@njit(cache=True)
def _model(rd, a):
    """Which model reads next: the other one for a held article, else the one used least."""
    if rd[a, 0] >= 0:
        return 1
    if rd[a, 1] >= 0:
        return 0
    c0 = c1 = 0
    for i in range(10):
        c0 += rd[i, 0] >= 0
        c1 += rd[i, 1] >= 0
    return 0 if c0 <= c1 else 1


@njit(cache=True)
def _run(n, par, phi, order, th, tc, tm, qc, qm, f, rho, true_rd, seq, mode, k, stop, budget,
         reader, eta, abstain, rolls, seed):  # fmt: skip
    np.random.seed(seed)
    b, act = np.empty((2, n, S)), np.zeros((2, n), np.bool_)
    b2, act2 = np.empty((2, n, S)), np.zeros((2, n), np.bool_)
    rd = np.full((10, 2), -1)
    draw, sim = np.empty((n, 4), np.int64), np.empty((10, 2), np.int64)
    p, bud, articles, extra = rho, budget, 0, 0
    val, cand, nc = np.empty(10), np.empty(10, np.int64), 0
    while True:
        go = -1
        if mode == 0:
            go = _fixed(rd, seq, k, p, stop, bud, reader, abstain)
        else:
            nc = 0
            for a in range(10):
                c = (rd[a, 0] >= 0) + (rd[a, 1] >= 0)
                if (c == 0 and bud >= 1 - 1e-9) or (c == 1 and mode >= 2 and bud >= reader - 1e-9):
                    cand[nc] = a
                    val[nc] = 0.0
                    nc += 1
            if nc:
                _post(n, par, phi, order, th, tc, tm, qc, qm, f, rd, rho, b, act)
                for _ in range(rolls):
                    y = 1 if np.random.random() < p else 0
                    downward(n, par, phi, order, th[y], tc, tm, qc, qm, b[y], act[y], draw)
                    for a in range(10):
                        for m in range(2):
                            u = np.random.random()
                            r = 0
                            while r < 4:
                                u -= f[m, r, draw[a, 0], draw[a, 1], draw[a, 2 + m]]
                                if u <= 0:
                                    break
                                r += 1
                            sim[a, m] = r
                    for j in range(nc):
                        rd2, left, q, a, cost = rd.copy(), bud, p, cand[j], 0.0
                        while a >= 0:
                            m = _model(rd2, a)
                            c = reader if rd2[a, 1 - m] >= 0 else 1.0
                            rd2[a, m] = sim[a, m]
                            left -= c
                            cost += c
                            q = _post(n, par, phi, order, th, tc, tm, qc, qm, f, rd2, rho, b2, act2)
                            if mode == 3:
                                break
                            a = _fixed(rd2, seq, k, q, stop, left, reader, abstain)
                        val[j] += _risk(p, abstain) - _risk(q, abstain) - eta * cost
                best = 0.0
                for j in range(nc):
                    if val[j] / rolls > best:
                        best, go = val[j] / rolls, cand[j]
        if go < 0:
            break
        if mode == 4:  # same kind of action, but which article is left to chance
            held = rd[go, 0] >= 0 or rd[go, 1] >= 0
            same = [a for a in cand[:nc] if (rd[a, 0] >= 0 or rd[a, 1] >= 0) == held]
            go = same[np.random.randint(len(same))]
        m = _model(rd, go)
        if rd[go, 1 - m] >= 0:
            extra += 1
            bud -= reader
        else:
            articles += 1
            bud -= 1.0
        rd[go, m] = true_rd[go, m]
        p = _post(n, par, phi, order, th, tc, tm, qc, qm, f, rd, rho, b, act)
    return p, budget - bud, articles, extra, rd


@njit(cache=True)
def _final(n, par, phi, order, th, tc, tm, qc, qm, f, rho, rd):
    b, act = np.empty((2, n, S)), np.zeros((2, n), np.bool_)
    return _post(n, par, phi, order, th, tc, tm, qc, qm, f, rd, rho, b, act)


@dataclass(frozen=True)
class Game:
    budget: float = 4.0
    reader: float = 0.25
    abstain: float = 0.2
    rolls: int = 64
    eta: float = ETA


def _args(bel: Belief, links, outlet):
    f = bel.forest(links)
    return (f.n, f.par, f.phi, f.order, bel.th(f.n, outlet), float(bel.tc), float(bel.tm),
            bel.qc, bel.qm, bel.table(), RHO)  # fmt: skip


def play(bel: Belief, links, claim, game: Game, mode, k, stop, seed):
    """Returns the final belief, cost in article units, articles, extra readings, readings."""
    seq = np.random.default_rng(seed).permutation(10)
    return _run(*_args(bel, links, claim.outlet), claim.rd[:, :2], seq, mode, k, float(stop),
                float(game.budget), float(game.reader), game.eta, float(game.abstain),
                game.rolls, seed % 2**31)  # fmt: skip


def judge(bel: Belief, links, claim, rd) -> float:
    """The same readings, judged by another belief."""
    return _final(*_args(bel, links, claim.outlet), rd)


def loss(p, y, game: Game, cost) -> float:
    """Decision loss plus cost. y is the verdict, or P(true) given everything read under the
    real parameters and links: the expected loss, which is far less noisy than one outcome."""
    if min(p, 1 - p) >= game.abstain:
        return game.abstain + game.eta * cost
    return float(1 - y if p > 0.5 else y) + game.eta * cost


STOPS = (0.0, 0.03, 0.06, 0.1, 0.15)


def tune(bel: Belief, claims, links, game: Game):
    """Best fixed rules on separate claims: (stop with one reading, rule, stop)."""
    t = np.zeros((len(RULES), len(STOPS)))
    for i, (c, x) in enumerate(zip(claims, links, strict=True)):
        for a, k in enumerate(RULES):
            for b, s in enumerate(STOPS):
                if s < game.abstain:
                    p, cost, *_ = play(bel, x, c, game, BASE, k, s, 7919 * i + 1)
                    t[a, b] += loss(p, c.y, game, cost)
                else:
                    t[a, b] = np.inf
    a, b = np.unravel_index(t.argmin(), t.shape)
    return STOPS[int(t[0].argmin())], RULES[int(a)], STOPS[int(b)]
