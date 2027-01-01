"""A verdict that knows its readers make mistakes, and asks for the check that matters most.

Three layers for one claim, all learned from training claims with a verdict, a person's stance
and the readings of two language models:

    lean      how far the coverage of the claim leans to one side (claim_lean)
    stances   what each article really says, kept by copies of it
    readings  what each model read, with traps that copies can inherit (j24sim.engine)

Given only the readings, `Checked.prob` sums over everything unseen. Given a budget of checks by
a person, `Checked.choose` names the article whose true stance is expected to lower the log
loss of the verdict most, which is its mutual information with the verdict. A check also tells
about the copies of that article, and about a lean. A curve on the share of support (Curve) is
the rival: it gets the same readings, the same checks and the same training claims.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numba import njit
from scipy.optimize import minimize

from carcux_fusion.arastance import _sig
from carcux_fusion.j24sim.belief import CENTRE, NAMES, TAUS, Belief, fold_all, unpack
from carcux_fusion.j24sim.belief import SPREAD as TRAP_SPREAD
from carcux_fusion.j24sim.engine import S, times_reading, upward
from carcux_fusion.j24sim.world import Forest, K, build, order_of

SIDE = np.array([0.5, 0.0, -0.5, 0.0, 0.0])  # repeats, questions, corrects, mentions, unrelated
Z, _w = np.polynomial.hermite_e.hermegauss(15)
LOG_W = np.log(_w / _w.sum())
BLOCK = S // K


def tilt(th, b):
    t = th * np.exp(b * SIDE)
    return t / t.sum(-1, keepdims=True)


def nothing(c):
    return np.full(len(c.rd), -1)


def forest(links, n, keep, conf) -> Forest:
    par, kind, sure = build(links, n, conf)
    return Forest(par, np.c_[np.where(kind > 0, keep, 0.0), sure], order_of(par))


# ------------------------------------------------------------------ likelihoods


@njit(cache=True)
def _stances(par, phi, order, th, z):
    """log P(stances z) on one forest; z = -1 is a hidden origin."""
    n, ll = len(par), 0.0
    e = np.ones((n, K))
    for a in range(n):
        if z[a] >= 0:
            e[a] = 0.0
            e[a, z[a]] = 1.0
    for t in range(n - 1, -1, -1):
        a = order[t]
        s = (th[a] * e[a]).sum()
        if par[a] < 0:
            ll += np.log(s + 1e-300)
        else:
            keep = phi[a, 0] * phi[a, 1]
            e[par[a]] *= keep * e[a] + (1 - keep) * s
    return ll


@njit(cache=True)
def _evidence(n, f, rd, known):
    e, act = np.ones((n, S)), np.zeros(n, np.bool_)
    act[: len(rd)] = True
    for a in range(len(rd)):
        for m in range(2):
            times_reading(e[a], f, m, rd[a, m])
        if known[a] >= 0:
            lo = known[a] * BLOCK
            e[a, :lo] = 0.0
            e[a, lo + BLOCK :] = 0.0
    return e, act


@njit(cache=True)
def _joint(par, phi, order, th, tc, tm, qc, qm, f, rd, known, lw):
    """log P(readings, known stances | verdict), th is 2 x nodes of the lean x n x K."""
    n, out = len(par), np.empty(2)
    for y in range(2):
        v = np.empty(len(lw))
        for q in range(len(lw)):
            e, act = _evidence(n, f, rd, known)
            v[q] = lw[q] + upward(n, par, phi, order, th[y, q], tc, tm, qc, qm, e, act)
        top = v.max()
        out[y] = top + np.log(np.exp(v - top).sum())
    return out


@njit(cache=True)
def _each(par, phi, order, th, tc, tm, qc, qm, f, rd, known, lw):
    """The joint for every possible stance of every article not checked yet."""
    out = np.full((len(rd), K, 2), -np.inf)
    for a in range(len(rd)):
        if known[a] >= 0:
            continue
        for k in range(K):
            one = known.copy()
            one[a] = k
            out[a, k] = _joint(par, phi, order, th, tc, tm, qc, qm, f, rd, one, lw)
    return out


# ------------------------------------------------------------------ the model


def _soft(x):
    x = np.r_[0.0, x]
    x = np.exp(x - x.max())
    return x / x.sum()


@dataclass
class Checked:
    """traps, links and lean can be switched off to see what each one adds."""

    conf: float = 1.0  # how often a link that was found is real
    traps: bool = True
    links: bool = True
    lean: bool = True

    def _forest(self, links, n, keep=None):
        keep = self.keep if keep is None else keep
        return forest(links if self.links else [], n, keep, self.conf)

    def _nodes(self, n, sigma, profile):
        z, lw = (Z, LOG_W) if self.lean else (np.zeros(1), np.zeros(1))
        th = np.array([[tilt(profile[y], sigma * b) for b in z] for y in (0, 1)])
        return np.repeat(th[:, :, None], n, 2), lw

    def fit(self, claims, found):
        """claims have y, z (a person's stances) and rd; found holds the links of each."""
        y = np.array([c.y for c in claims])
        self.rho = (y.sum() + 1) / (len(y) + 2)
        self._fit_stances(claims, found)
        self._fit_readings(claims, found)
        return self

    def _fit_stances(self, claims, found):
        kinds = [self._forest(x, len(c.z), 1.0) for c, x in zip(claims, found, strict=True)]
        zs = [np.r_[c.z, np.full(f.n - len(c.z), -1)] for c, f in zip(claims, kinds, strict=True)]
        freq = np.array([np.bincount(np.concatenate([c.z for c in claims if c.y == y]),
                                     minlength=K) + 1.0 for y in (0, 1)])  # fmt: skip
        start = np.log(freq[:, 1:] / freq[:, :1])

        def parts(v):
            return np.array([_soft(v[:4]), _soft(v[4:8])]), np.exp(v[8]), _sig(v[9])

        def loss(v):
            prof, sigma, keep = parts(v)
            th, lw = self._nodes(1, sigma, prof)
            tot = 0.0
            for c, f, z in zip(claims, kinds, zs, strict=True):
                phi = np.c_[f.phi[:, 0] * keep, f.phi[:, 1]]
                u = lw + np.array(
                    [_stances(f.par, phi, f.order, np.repeat(t, f.n, 0), z) for t in th[c.y]]
                )
                tot += np.logaddexp.reduce(u)
            return -tot + 0.5 * (((v - v0) / sd) ** 2).sum()

        v0 = np.r_[start.ravel(), 0.0, 1.7]
        sd = np.r_[np.full(8, 2.0), 1.0, 1.0]
        v = minimize(loss, v0, method="L-BFGS-B", options={"maxiter": 40, "ftol": 1e-7}).x
        self.profile, self.sigma, self.keep = parts(v)

    def _fit_readings(self, claims, found):
        """Traps, accuracies and confusions, with the stances known."""
        fs = [self._forest(x, len(c.z)) for c, x in zip(claims, found, strict=True)]
        count = np.array([[np.bincount([r for c in claims for r in c.rd[c.z == z, m]], minlength=K)
                           for z in range(K)] for m in (0, 1)])  # fmt: skip
        fixed = {} if self.traps else {"tc": 0.0, "tm": 0.0}
        centre = np.r_[CENTRE, np.full(2, 1.8), np.zeros(4)]
        sd = np.r_[TRAP_SPREAD, np.ones(6)]
        free = np.array([i for i in range(12) if i >= 6 or NAMES[i] not in fixed])

        def belief(v) -> Belief:
            x = centre.copy()
            x[free] = v
            b = unpack(np.r_[x, np.zeros(8)], 2, fixed)
            # the slips of each model follow its own errors, smoothed
            slip = count + 2.0
            acc = np.array([np.trace(t) for t in b.psi]) / K
            for m in (0, 1):
                s = slip[m] * (1 - np.eye(K))
                b.psi[m] = (1 - acc[m]) * s / s.sum(1, keepdims=True) + acc[m] * np.eye(K)
            return b if self.traps else fold_all(b)

        def loss(v):
            b, tot = belief(v), 0.0
            t = b.table()
            for c, f in zip(claims, fs, strict=True):
                th = np.repeat(self.profile[c.y][None, None], f.n, 1)
                e, act = _evidence(f.n, t, c.rd, c.z)
                tot += upward(f.n, f.par, f.phi, f.order, th[0], b.tc, b.tm, b.qc, b.qm, e, act)
            return -tot + 0.5 * (((v - centre[free]) / sd[free]) ** 2).sum()

        box = [(0.0, 0.98) if i < TAUS else (None, None) for i in free]
        v = minimize(loss, centre[free], method="L-BFGS-B", bounds=box,
                     options={"maxiter": 40, "ftol": 1e-7}).x  # fmt: skip
        self.b = belief(v)
        self.table = self.b.table()

    # -------------------------------------------------------------- use

    def _args(self, links, rd):
        f, b = self._forest(links, len(rd)), self.b
        th, lw = self._nodes(f.n, self.sigma, self.profile)
        return (f.par, f.phi, f.order, th, float(b.tc), float(b.tm), b.qc, b.qm, self.table,
                np.ascontiguousarray(rd)), lw  # fmt: skip

    def _post(self, ll):
        return ll + np.log([1 - self.rho, self.rho])

    def prob(self, links, rd, known=None) -> float:
        known = np.full(len(rd), -1) if known is None else known
        a, lw = self._args(links, rd)
        v = self._post(_joint(*a, known, lw))
        return float(_sig(v[1] - v[0]))

    def gains(self, links, rd, known=None):
        """Mutual information of each article's true stance with the verdict, in nats."""
        known = np.full(len(rd), -1) if known is None else known
        a, lw = self._args(links, rd)
        v = self._post(_each(*a, known, lw))  # article x stance x verdict
        out = np.full(len(rd), -np.inf)
        for i in np.flatnonzero(known < 0):
            p = np.exp(v[i] - v[i].max())
            p /= p.sum()
            q = p.sum(1, keepdims=True) * p.sum(0)
            out[i] = (p * np.log((p + 1e-300) / (q + 1e-300))).sum()
        return out

    def choose(self, links, rd, known=None) -> int:
        return int(np.argmax(self.gains(links, rd, known)))


class Curve:
    """A logistic curve on shares of support, counting a checked article by its true stance.
    `rich` adds the share where both models agree, how much was said and how often they agree."""

    def __init__(self, rich=False):
        self.rich = rich

    def _x(self, claims, known):
        out = []
        for c, k in zip(claims, known, strict=True):
            r = np.where(k[:, None] >= 0, k[:, None], c.rd)

            def odds(v):
                return np.log(((v == 0).sum() + 0.5) / ((v == 2).sum() + 0.5))

            same = r[:, 0] == r[:, 1]
            x = [1.0, odds(r)]
            if self.rich:
                x += [odds(r[same, 0]), np.isin(r, (0, 2)).mean(), same.mean()]
            out.append(x)
        return np.array(out)

    def fit(self, claims, known=None):
        known = [nothing(c) for c in claims] if known is None else known
        x, t = self._x(claims, known), np.array([2 * c.y - 1 for c in claims])
        self.v = minimize(
            lambda v: np.logaddexp(0, -t * (x @ v)).sum() + (v @ v) / 8, np.zeros(x.shape[1])
        ).x
        return self

    def predict(self, claims, known=None):
        known = [nothing(c) for c in claims] if known is None else known
        return _sig(self._x(claims, known) @ self.v)


def check(model: Checked, claims, found, budget, how, rng):
    """The stances a person gives for `budget` articles of each claim, step by step.
    how: "ours" (most informative), "disagree" (the two models differ), "random"."""
    steps = [[nothing(c) for c in claims]]
    for _ in range(budget):
        new = []
        for c, x, k in zip(claims, found, steps[-1], strict=True):
            k, todo = k.copy(), np.flatnonzero(k < 0)
            if not len(todo):
                new.append(k)
                continue
            if how == "ours":
                a = model.choose(x, c.rd, k)
            elif how == "disagree":
                differ = c.rd[todo, 0] != c.rd[todo, 1]
                a = int(rng.choice(todo[differ] if differ.any() else todo))
            else:
                a = int(rng.choice(todo))
            k[a] = c.z[a]
            new.append(k)
        steps.append(new)
    return steps


__all__ = ["Checked", "Curve", "check", "forest", "nothing"]
