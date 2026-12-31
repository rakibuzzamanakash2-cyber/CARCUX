"""C1: which claims should people check, and what does the check say about the error split?

Fixed-size conditional Poisson sampling with exact joint inclusion probabilities, the
Sen-Yates-Grundy variance, and the small-sample rule of Amendment 1.
"""

from __future__ import annotations

import numpy as np
from numba import njit
from scipy.stats import t as student

# rows: stance share, link share, interaction, total; columns: worlds 00, 10, 01, 11
# (first digit: verified stances, second digit: verified links)
TARGETS = np.array([[0.5, -0.5, 0.5, -0.5], [0.5, 0.5, -0.5, -0.5], [1, -1, -1, 1], [1, 0, 0, -1]])
NAMES = ("stance", "link", "interaction", "total")


@njit(cache=True)
def _back(w, n):
    size = len(w)
    g, s = np.zeros((size + 1, n + 1)), np.zeros(size + 1)
    g[size, 0] = 1
    for i in range(size - 1, -1, -1):
        g[i, 0] = g[i + 1, 0]
        for k in range(1, n + 1):
            g[i, k] = g[i + 1, k] + w[i] * g[i + 1, k - 1]
        m = g[i].max()
        g[i] /= m
        s[i] = s[i + 1] + np.log(m)
    return g, s


@njit(cache=True)
def inclusion(w, n):
    """Inclusion probabilities of conditional Poisson sampling with odds w and size n."""
    size = len(w)
    g, s = _back(w, n)
    f, r, out = np.zeros(n + 1), 0.0, np.empty(size)
    f[0] = 1
    for i in range(size):
        t = 0.0
        for k in range(n):
            t += f[k] * g[i + 1, n - 1 - k]
        out[i] = w[i] * t / g[0, n] * np.exp(r + s[i + 1] - s[0])
        for k in range(n, 0, -1):
            f[k] += w[i] * f[k - 1]
        m = f.max()
        f /= m
        r += np.log(m)
    return out


@njit(cache=True)
def odds_for(pi, n):
    """Odds whose conditional Poisson design has inclusion probabilities pi."""
    w = pi / (1 - pi)
    for _ in range(300):
        p = inclusion(w, n)
        if np.abs(p - pi).max() < 1e-9:
            break
        w *= pi / p * (1 - p) / (1 - pi)
    return w


@njit(cache=True)
def joint(w, n):
    size = len(w)
    p, j = inclusion(w, n), np.zeros((size, size))
    for i in range(size):
        q = inclusion(np.concatenate((w[:i], w[i + 1 :])), n - 1)
        j[i, :i], j[i, i + 1 :], j[i, i] = p[i] * q[:i], p[i] * q[i:], p[i]
    return p, (j + j.T) / 2


@njit(cache=True)
def _sample(w, g, s, n, u):
    out, k = np.zeros(n, np.int64), n
    for i in range(len(w)):
        if k == 0:
            break
        if u[i] < w[i] * g[i + 1, k - 1] / g[i, k] * np.exp(s[i + 1] - s[i]):
            out[n - k] = i
            k -= 1
    return out


def allocate(score, n, mix=0.25, cap=0.98):
    """Inclusion probabilities proportional to score, mixed with equal ones, summing to n."""
    size = len(score)
    s = (score + 1e-12) / (score + 1e-12).mean()

    def f(c):
        return np.minimum(cap, (1 - mix) * c * s * n / size + mix * n / size)

    lo, hi = 0.0, 1e9
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid).sum() < n else (lo, mid)
    return f(hi)


class Design:
    def __init__(self, pi, n):
        self.n, self.w = n, odds_for(pi, n)
        self.p, j = joint(self.w, n)
        self.y = (np.outer(self.p, self.p) - j) / j
        np.fill_diagonal(self.y, 0)
        self.g, self.s = _back(self.w, n)

    def sample(self, rng):
        return _sample(self.w, self.g, self.s, self.n, rng.random(len(self.p)))


def estimate(d: np.ndarray, m: np.ndarray, v: np.ndarray, des: Design, i: np.ndarray):
    """Estimates and 95% half-widths for each target. d (targets x claims) is read only at
    the audited claims i; m and v are the simulated means and variances."""
    size, p = m.shape[1], des.p[i]
    e = (d[:, i] - m[:, i]) / p
    est = m.mean(1) + e.sum(1) / size
    diff = e[:, :, None] - e[:, None, :]
    var = 0.5 * (des.y[np.ix_(i, i)][None] * diff**2).sum((1, 2)) / size**2
    floor = ((1 / des.p - 1) * v).sum(1) / size**2
    c = (1 - p) * (e - e.mean(1, keepdims=True)) ** 2
    df = np.clip(2 * c.sum(1) ** 2 / (len(i) * c.var(1) + 1e-30), 1, 200)
    return est, student.ppf(0.975, df) * np.sqrt(np.maximum(var, floor))


def scores(v, p_true):
    """Allocation scores: equal, by claim uncertainty, and trace-optimal over the targets."""
    scale = v.mean(1, keepdims=True) + 1e-12
    return {"random": np.ones(v.shape[1]), "uncertainty": np.sqrt(p_true * (1 - p_true)),
            "targeted": np.sqrt((v / scale).sum(0))}  # fmt: skip
