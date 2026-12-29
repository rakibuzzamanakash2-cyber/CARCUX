"""C3: how often does the complete decision rule pass, not just one test in it?

An original, three stance-keeping versions and a matched unrelated article are read by four
models in two families. D = P(same wrong label on the version) - P(same wrong label on the
unrelated article), given the original was misread; E = P(version misread | original read
correctly). Claims, not articles, are the independent units, and no claim gives more than two
originals. W = P(version misread as a different wrong label | original misread) is descriptive.
"""

from __future__ import annotations

import numpy as np
from scipy.stats import norm

from .world import PULL, Params, new_params

K = 5
TYPES = ("paraphrase", "machine translation", "human-verified translation")
FAMILY = np.array([0, 0, 1, 1])
MAX_HALF, MARGIN, ALPHA_MIN = 0.08, 0.10, 0.667


def _alpha(a, b):
    """Krippendorff's alpha, nominal, two annotators, nothing missing."""
    v = np.bincount(np.r_[a, b], minlength=K)
    n = v.sum()
    expected = 1 - (v * (v - 1)).sum() / (n * (n - 1))
    return 1 - (a != b).mean() / expected


def _ratio(num, den, claim, claims):
    """A ratio of sums with a claim-clustered standard error."""
    if den.sum() == 0:
        return 0.0, np.inf
    r = num.sum() / den.sum()
    s = np.bincount(claim, num - r * den, claims)
    used = (np.bincount(claim, den, claims) > 0).sum()
    return r, np.sqrt((s**2).sum() * used / max(used - 1, 1)) / den.sum()


def _pick(rng, p, n):
    return (rng.random(n)[:, None] > np.cumsum(p, 1)[:, :-1]).sum(1)


def study(rng, tau, originals=300, claims=178, family=0.0, confusing=0.3, annotator=0.10,
          left=0.06):  # fmt: skip
    """One simulated study. tau is used for both traps; `left` is the label error that stays
    after a third person settles disagreements."""
    w: Params = new_params(rng, tau, tau, models=4, family=family)
    n, models = originals, 4
    # by design: every claim gives one original before any gives a second, and none a third
    cl = np.sort(np.concatenate([rng.permutation(claims) for _ in range(-(-n // claims))])[:n])
    hard, pull = rng.random(claims) < confusing, rng.choice(5, claims, p=PULL) + 1
    z = rng.choice(K, n, p=[0.35, 0.12, 0.13, 0.25, 0.15])

    def content():
        fresh = rng.choice(6, n, p=w.qc)
        return np.where(hard[cl] & (rng.random(n) < 0.5), pull[cl], fresh)

    def own():
        u = rng.choice(6, (n, models), p=w.qm)
        for m in (1, 3):
            same = rng.random(n) < w.family
            u[:, m] = np.where(same, u[:, m - 1], u[:, m])
        return u

    def read(c, u):
        r = np.empty((n, models), int)
        for m in range(models):
            plain = _pick(rng, w.psi[m, z], n)
            by_model = (u[:, m] > 0) & (rng.random(n) < w.lm)
            by_text = (c > 0) & (rng.random(n) < w.lc)
            r[:, m] = np.where(by_text, c - 1, np.where(by_model, u[:, m] - 1, plain))
        return r

    def label(rate):
        return np.where(rng.random(n) < rate, rng.integers(K, size=n), z)

    agree = _alpha(label(annotator), label(annotator))
    gold = label(left)
    c0, u0 = content(), own()
    first = read(c0, u0)
    wrong = first != gold[:, None]
    out = {"alpha": agree}
    p, d, half, fam_ok = [], [], [], []
    other_m, other_f = [1, 0, 3, 2], [2, 3, 0, 1]
    contrast = np.zeros(3)
    induced, switched = [], []
    for _ in TYPES:
        c1 = np.where(rng.random(n) < tau, c0, content())
        u1 = np.where(rng.random((n, models)) < tau, u0, own())
        ver, unrel = read(c1, u1), read(content(), own())
        same = (((ver == first) * 1.0) - (unrel == first)) * wrong
        e, se = _ratio(same.sum(1), wrong.sum(1), cl, claims)
        p.append(2 * norm.sf(abs(e) / se))
        d.append(e)
        half.append(1.96 * se)
        by = [same[:, FAMILY == f].sum() / max(wrong[:, FAMILY == f].sum(), 1) for f in (0, 1)]
        fam_ok.append(min(by) > 0)
        right = ~wrong
        induced.append(((ver != gold[:, None]) & right).sum() / right.sum())
        other = (ver != gold[:, None]) & (ver != first) & wrong
        switched.append(other.sum() / wrong.sum())
        for i, who in enumerate((None, other_m, other_f)):
            a, b = (ver, unrel) if who is None else (ver[:, who], unrel[:, who])
            contrast[i] += ((((a == first) * 1.0) - (b == first)) * wrong).sum() / wrong.sum() / 3
    ok, passed = True, np.zeros(3, bool)
    for i, j in enumerate(np.argsort(p)):
        ok = ok and p[j] <= 0.05 / (3 - i)
        passed[j] = ok and d[j] > 0
    measured = agree >= ALPHA_MIN and max(half) <= MAX_HALF
    out.update(
        d=float(np.mean(d)),
        half=float(np.mean(half)),
        induced=float(np.mean(induced)),
        switched=float(np.mean(switched)),
        one_type=float(passed.mean()),
        any_type=float(passed.any()),
        measured=float(measured),
        full=float(measured and any(a and b for a, b in zip(passed, fam_ok, strict=True))),
        all_types=float(measured and passed.all()),
        none=float(measured and all(x + h < MARGIN for x, h in zip(d, half, strict=True))),
        same_model=contrast[0],
        same_family=contrast[1],
        cross_family=contrast[2],
    )
    return out
