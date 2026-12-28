"""Exact inference on one provenance forest with two kinds of reading trap.

Each article has a true stance z (5 values), a content trap w (0 = none, 1-5 = the label it
pulls toward) shared by all models, and one model trap u per model. A derived version keeps
its parent's stance with probability phi, its content trap with tc and each model trap with
tm; otherwise it draws afresh. A link may itself be wrong: with probability 1 - conf the
article is unrelated to its supposed parent. phi holds (kept stance, conf) per node.
Two models are handled at a time: 5 x 6 x 6 x 6 states.
"""

from __future__ import annotations

import numpy as np
from numba import njit

K, W, S = 5, 6, 5 * 6 * 6 * 6


@njit(cache=True)
def factors(psi, lc, lm):
    """P(reading r | z, w, u) for each model: one cause per reading, content trap first."""
    m = psi.shape[0]
    f = np.empty((m, K, K, W, W))
    for i in range(m):
        for r in range(K):
            for z in range(K):
                for w in range(W):
                    for u in range(W):
                        x = psi[i, z, r]
                        if u:
                            x = lm * (r == u - 1) + (1 - lm) * x
                        if w:
                            x = lc * (r == w - 1) + (1 - lc) * x
                        f[i, r, z, w, u] = x
    return f


@njit(cache=True)
def times_reading(b, f, model, r):
    """Multiply a node's evidence by one reading of one of the two models."""
    i = 0
    for z in range(K):
        for w in range(W):
            for u in range(W):
                for v in range(W):
                    b[i] *= f[model, r, z, w, v if model else u]
                    i += 1


@njit(cache=True)
def _axis(b, pre, n, post, keep, q):
    """b <- keep * b + (1 - keep) * sum_k q_k b_k along one axis."""
    for p in range(pre):
        for o in range(post):
            j = p * n * post + o
            s = 0.0
            for k in range(n):
                s += q[k] * b[j + k * post]
            s *= 1 - keep
            for k in range(n):
                b[j + k * post] = keep * b[j + k * post] + s


@njit(cache=True)
def _total(b, th, qc, qm):
    t, i = 0.0, 0
    for z in range(K):
        for w in range(W):
            for u in range(W):
                c = th[z] * qc[w] * qm[u]
                for v in range(W):
                    t += c * qm[v] * b[i]
                    i += 1
    return t


@njit(cache=True)
def upward(n, par, phi, order, th, tc, tm, qc, qm, b, active):
    """Log-likelihood of the evidence in b (n x S). On return b holds each node's evidence
    times its children's messages, scaled; active marks nodes with evidence below them."""
    ll = 0.0
    msg = np.empty(S)
    for t in range(n - 1, -1, -1):
        a = order[t]
        if not active[a]:
            continue
        p = par[a]
        if p < 0:
            ll += np.log(_total(b[a], th[a], qc, qm) + 1e-300)
            continue
        msg[:] = b[a]
        conf = phi[a, 1]
        alone = _total(msg, th[a], qc, qm) if conf < 1 else 0.0
        _axis(msg, 180, W, 1, tm, qm)
        _axis(msg, 30, W, 6, tm, qm)
        _axis(msg, 5, W, 36, tc, qc)
        _axis(msg, 1, K, 216, phi[a, 0], th[a])
        if conf < 1:
            for i in range(S):
                msg[i] = conf * msg[i] + (1 - conf) * alone
        top = msg.max()
        ll += np.log(top + 1e-300)
        if not active[p]:
            active[p] = True
            b[p, :] = 1.0
        for i in range(S):
            b[p, i] *= msg[i] / top
    return ll


@njit(cache=True)
def _pick(v, total):
    u = np.random.random() * total
    k = 0
    while k < len(v) - 1:
        u -= v[k]
        if u <= 0:
            break
        k += 1
    return k


@njit(cache=True)
def downward(n, par, phi, order, th, tc, tm, qc, qm, b, active, out):
    """One draw of (z, w, u, v) for every node from its posterior, after `upward`."""
    pr = np.empty(S)
    for t in range(n):
        a = order[t]
        p = par[a]
        if not active[a]:  # nothing observed below: draw from the model, axis by axis
            keep = p >= 0 and np.random.random() < phi[a, 1]
            for k in range(4):
                stay = phi[a, 0] if k == 0 else (tc if k == 1 else tm)
                if keep and np.random.random() < stay:
                    out[a, k] = out[p, k]
                elif k == 0:
                    out[a, k] = _pick(th[a], 1.0)
                else:
                    out[a, k] = _pick(qc if k == 1 else qm, 1.0)
            continue
        tot, i = 0.0, 0
        conf = phi[a, 1] if p >= 0 else 0.0
        for z in range(K):
            pz = z0 = th[a, z]
            if p >= 0:
                pz = phi[a, 0] * (z == out[p, 0]) + (1 - phi[a, 0]) * pz
            for w in range(W):
                pw = w0 = qc[w]
                if p >= 0:
                    pw = tc * (w == out[p, 1]) + (1 - tc) * pw
                for u in range(W):
                    pu = u0 = qm[u]
                    if p >= 0:
                        pu = tm * (u == out[p, 2]) + (1 - tm) * pu
                    for v in range(W):
                        pv = v0 = qm[v]
                        if p >= 0:
                            pv = tm * (v == out[p, 3]) + (1 - tm) * pv
                        both = conf * pz * pw * pu * pv + (1 - conf) * z0 * w0 * u0 * v0
                        pr[i] = both * b[a, i]
                        tot += pr[i]
                        i += 1
        i = _pick(pr, tot)
        out[a, 0], out[a, 1], out[a, 2], out[a, 3] = i // 216, i // 36 % 6, i // 6 % 6, i % 6


@njit(cache=True)
def group_ll(off, par, phi, order, th, rd, f, tc, tm, qc, qm):
    """Log-likelihood of every claim group under y = 0 and y = 1. th is 2 x N x 5; rd is
    N x 2 readings (-1 = none)."""
    g = len(off) - 1
    out = np.empty((g, 2))
    for i in range(g):
        s, e = off[i], off[i + 1]
        n = e - s
        for y in range(2):
            b = np.ones((n, S))
            act = np.zeros(n, np.bool_)
            for a in range(n):
                for m in range(2):
                    if rd[s + a, m] >= 0:
                        times_reading(b[a], f, m, rd[s + a, m])
                        act[a] = True
            out[i, y] = upward(
                n, par[s:e], phi[s:e], order[s:e], th[y, s:e], tc, tm, qc, qm, b, act
            )
    return out
