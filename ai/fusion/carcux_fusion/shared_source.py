"""Articles can be wrong together without copying each other: they rest on one source.

The forest of v1.3 joins articles only where their text shows a link. This model adds a level
above it. Each claim has one hidden source with its own side; every story (and every article
that is alone) follows that source with probability psi, else it has its own origin; every
article of a story keeps its origin's side with probability phi, else follows its outlet.

    psi = 0 is the forest of v1.3; psi = phi = 0 treats every article as independent.

Both are learned from the training claims, so a claim whose articles are really independent is
not discounted by assumption.

    python -m carcux_fusion.shared_source simulate --out DIR
    python -m carcux_fusion.shared_source power --data ARASTANCE_DIR --out DIR
    python -m carcux_fusion.shared_source fit --data ARASTANCE_DIR --out DIR
    python -m carcux_fusion.shared_source emergent --data url-versions-2015-06-14.csv --out DIR
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from carcux_fusion import arastance as ar
from carcux_fusion.arastance import FIRM, NOISE, SEED, SPREAD, Article, Claim, _sig

OFF = -30.0  # a log-odds that switches a level off


class SharedSource:
    spread = SPREAD  # how far an outlet's own rate may lie from the pooled one

    def __init__(self, stories=True, source=True, outlets=True):
        self.stories, self.source, self.use_outlets = stories, source, outlets

    def _rows(self, claims, ys):
        s, o, u, cu, y = [], [], [], [], []
        for i, (c, t) in enumerate(zip(claims, ys, strict=True)):
            by = defaultdict(list)
            for k, a in enumerate(c.articles):
                if a.stance in FIRM:
                    by[a.story if self.stories else k].append(a)
            for arts in by.values():
                for a in arts:
                    s.append(FIRM[a.stance])
                    o.append(self.outlets.get(a.outlet, -1))
                    u.append(len(cu))
                    y.append(t)
                cu.append(i)
        return tuple(np.array(v, int) for v in (s, o, u, cu, y, ys))

    def _ll(self, x, rows, grad=False):
        """Log-likelihood of every claim given its verdict, and its gradient."""
        s, o, u, cu, y, yc = rows
        m, dev = x[:2], x[2:-2].reshape(-1, 2)
        phi, psi = _sig(x[-2]), _sig(x[-1])
        k = 1 - 2 * NOISE
        eta = m[y] + (np.where(o >= 0, dev[np.maximum(o, 0), y], 0.0) if len(dev) else 0.0)
        p1 = _sig(eta)
        t = NOISE + k * np.where(s == 1, p1, 1 - p1)
        keep = np.stack([np.where(s == h, 1 - NOISE, NOISE) for h in (0, 1)], 1)
        nu, alone = len(cu), np.bincount(u, minlength=len(cu))[u] == 1
        lone = np.zeros(nu, bool)
        lone[u] = alone
        f = phi * keep + (1 - phi) * t[:, None]
        lg = np.zeros((nu, 2))
        np.add.at(lg, u, np.log(f))
        high = np.where(lone, 0.0, lg.max(1))  # a long story would underflow
        big = np.exp(lg - high[:, None])  # P(story | its origin's side), scaled
        p = _sig(m[yc[cu]])  # P(an own origin supports the claim)
        own = (1 - p) * big[:, 0] + p * big[:, 1]
        t1, k1 = np.ones(nu), np.ones((nu, 2))
        t1[u[alone]], k1[u[alone]] = t[alone], keep[alone]
        base = np.where(lone, t1, own)
        follow = np.where(lone[:, None], k1, big)
        lik = psi * follow + (1 - psi) * base[:, None]  # unit x side of the claim's source
        q = _sig(m[yc])
        j = np.log(np.stack([1 - q, q], 1))
        np.add.at(j, cu, np.log(lik) + high[:, None])
        top = j.max(1, keepdims=True)
        ll = top[:, 0] + np.log(np.exp(j - top).sum(1))
        if not grad:
            return ll
        post = np.exp(j - ll[:, None])
        w = post[cu] / lik  # d ll / d lik
        d_base = (1 - psi) * w.sum(1)
        g = np.zeros_like(x)
        g[-1] = (w * (follow - base[:, None])).sum() * psi * (1 - psi)
        # a lone article: through t; a story: through its two likelihoods and p
        d_big = np.where(lone[:, None], 0.0,
                         psi * w + d_base[:, None] * np.stack([1 - p, p], 1)) * big  # fmt: skip
        d_t = np.where(alone, d_base[u], ((1 - phi) * d_big[u] / f).sum(1))
        g[-2] = (d_big[u] * (keep - t[:, None]) / f).sum() * phi * (1 - phi)
        d_eta = d_t * k * np.where(s == 1, 1, -1) * p1 * (1 - p1)
        np.add.at(g, y, d_eta)
        if len(dev):
            d, ok = np.zeros_like(dev), o >= 0
            np.add.at(d, (o[ok], y[ok]), d_eta[ok])
            g[2:-2] = d.ravel()
        d_p = np.where(lone, 0.0, d_base * (big[:, 1] - big[:, 0])) * p * (1 - p)
        np.add.at(g, yc[cu], d_p)
        np.add.at(g, yc, post[:, 1] * (1 - q) - post[:, 0] * q)
        return ll, g

    def fit(self, claims):
        ys = [c.y for c in claims]
        names = sorted({a.outlet for c in claims for a in c.articles if a.stance in FIRM})
        self.outlets = {n: i for i, n in enumerate(names)} if self.use_outlets else {}
        self.base = (sum(ys) + 1) / (len(ys) + 2)
        rows, n = self._rows(claims, ys), 2 * len(self.outlets)
        at = np.r_[0.0, 0.0, np.zeros(n), 0.0 if self.stories else OFF,
                   0.0 if self.source else OFF]  # fmt: skip
        w = np.r_[0.25, 0.25, np.full(n, 1 / self.spread**2), 0.25, 0.25]
        free = np.r_[np.ones(2 + n, bool), self.stories, self.source]

        def f(v):
            x = at.copy()
            x[free] = v
            ll, g = self._ll(x, rows, grad=True)
            return -ll.sum() + 0.5 * (w * (x - at) ** 2).sum(), (w * (x - at) - g)[free]

        best = None
        for start in (-2.0, 2.0):  # psi is learned from both ends
            v = at.copy()
            v[-1] = start if self.source else OFF
            r = minimize(f, v[free], jac=True, method="L-BFGS-B", options={"maxiter": 500})
            if best is None or r.fun < best.fun:
                best = r
            if not self.source:
                break
        self.x = at.copy()
        self.x[free] = best.x
        self.phi, self.psi = float(_sig(self.x[-2])), float(_sig(self.x[-1]))
        return self

    def predict(self, claims):
        a, b = (self._ll(self.x, self._rows(claims, [y] * len(claims))) for y in (0, 1))
        return _sig(math.log(self.base / (1 - self.base)) + b - a)


MODELS = {
    "independent": lambda: SharedSource(False, False),
    "stories (v1.3)": lambda: SharedSource(True, False),
    "shared source": lambda: SharedSource(True, True),
    "shared source, no stories": lambda: SharedSource(False, True),
}


class Tempered:
    """The rival a reviewer would name: independent articles, then one slope and one shift on
    the log odds, learned inside the training claims."""

    def __init__(self, make=None):
        self.make = make or MODELS["independent"]

    def fit(self, claims):
        y, rng = np.array([c.y for c in claims]), np.random.default_rng(1)
        make, z, fo = self.make, np.zeros(len(claims)), folds(y, rng)
        for k in range(5):
            tr, te = [claims[i] for i in np.flatnonzero(fo != k)], np.flatnonzero(fo == k)
            z[te] = self._odds(make().fit(tr).predict([claims[i] for i in te]))
        self.v = minimize(
            lambda v: np.logaddexp(0, -(2 * y - 1) * (v[0] * z + v[1])).sum() + v[1] ** 2 / 8,
            [0.5, 0.0],
        ).x
        self.m = make().fit(claims)
        return self

    @staticmethod
    def _odds(p):
        p = np.clip(p, 1e-12, 1 - 1e-12)
        return np.log(p / (1 - p))

    def predict(self, claims):
        return _sig(self.v[0] * self._odds(self.m.predict(claims)) + self.v[1])


def logloss(y, p):
    return -np.log(np.where(y == 1, p, 1 - p) + 1e-12)


# ------------------------------------------------------------------ made-up claims


def world(rng, n, phi, psi, rates=(0.4, 0.9), outlets=30) -> list[Claim]:
    out, tilt = [], rng.normal(0, 0.5, (outlets, 2))
    logit = [math.log(r / (1 - r)) for r in rates]
    for i in range(n):
        y = int(rng.random() < 0.4)
        source, arts = rng.random() < rates[y], []
        for s in range(rng.integers(2, 6)):
            size = int(rng.choice([1, 2, 3], p=[0.7, 0.2, 0.1]))
            follows = rng.random() < psi
            origin = source if follows else rng.random() < rates[y]
            for _ in range(size):
                o = int(rng.integers(outlets))
                own = rng.random() < _sig(logit[y] + tilt[o, y])
                if size == 1:
                    side = source if follows else own
                else:
                    side = origin if rng.random() < phi else own
                side ^= rng.random() < NOISE
                arts.append(Article(f"o{o}", "Agree" if side else "Disagree", "", "", story=s))
        out.append(Claim(str(i), "", y, arts))
    return out


CASES = {
    "no dependence": (0.0, 0.0),
    "copying only": (0.9, 0.0),
    "shared source only": (0.0, 0.8),
    "both": (0.9, 0.8),
    "weak shared source": (0.9, 0.3),
}


def simulate(sets=40, train=440, test=4000, log=print) -> dict:
    rep = {}
    for name, (phi, psi) in CASES.items():
        loss, est = defaultdict(list), []
        for i in range(sets):
            rng = np.random.default_rng([SEED, list(CASES).index(name), i])
            a, b = world(rng, train, phi, psi), world(rng, test, phi, psi)
            y = np.array([c.y for c in b])
            for k, make in MODELS.items():
                m = make().fit(a)
                p = m.predict(b)
                loss[k].append([logloss(y, p).mean(), ((p - y) ** 2).mean(), ar.ece(y, p)])
                if k == "shared source":
                    est.append([m.phi, m.psi])
        v, est = {k: np.array(x) for k, x in loss.items()}, np.array(est)
        d = v["shared source"] - v["independent"]
        e = v["shared source"] - v["stories (v1.3)"]
        rep[name] = {"true": [phi, psi], "estimated": est.mean(0).tolist(),
                     "sd": est.std(0).tolist(),
                     "scores": {k: x.mean(0).tolist() for k, x in v.items()},
                     "minus_independent": d.mean(0).tolist(), "minus_v13": e.mean(0).tolist(),
                     "worse_than_independent": float((d[:, 0] > 0).mean())}  # fmt: skip
        log(f"{name:20s} phi {phi} -> {est[:, 0].mean():.2f} (sd {est[:, 0].std():.2f})  "
            f"psi {psi} -> {est[:, 1].mean():.2f} (sd {est[:, 1].std():.2f})")  # fmt: skip
        for k, x in v.items():
            s = x.mean(0)
            log(f"    {k:28s} log loss {s[0]:.4f}  Brier {s[1]:.4f}  ECE {s[2]:.3f}")
    return rep


# ------------------------------------------------------------------ real claims

SIDES = {"for": "Agree", "against": "Disagree", "observing": "Discuss"}


def load_emergent(path: Path, version="last", column="articleStance") -> list[Claim]:
    """Claims judged true or false, one row per article (its last version, or its first)."""
    csv.field_size_limit(10**9)
    best: dict[tuple, dict] = {}
    with path.open(encoding="utf-8", errors="replace", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["claimTruthiness"] not in ("true", "false"):
                continue
            k, v = (r["claimId"], r["articleId"]), int(float(r["articleVersion"] or 0))
            old = int(float(best[k]["articleVersion"] or 0)) if k in best else None
            if old is None or (v > old if version == "last" else v < old):
                best[k] = r
    out: dict[str, Claim] = {}
    for (claim, _), r in best.items():
        c = out.setdefault(
            claim, Claim(claim, r["claimHeadline"], int(r["claimTruthiness"] == "true"))
        )
        c.articles.append(
            Article(ar.site(r["articleUrl"]), SIDES.get(r[column], "Unrelated"),
                    r["articleHeadline"], r["articleBody"], idx=len(c.articles))
        )  # fmt: skip
    for c in out.values():
        ar.mark_stories(c.articles)
    return list(out.values())


def folds(y, rng, k=5):
    f = np.empty(len(y), int)
    for v in (0, 1):
        i = rng.permutation(np.flatnonzero(y == v))
        f[i] = np.arange(len(i)) % k
    return f


def crossval(claims, models=None, repeats=10) -> tuple[np.ndarray, dict]:
    models = models or MODELS
    use = [c for c in claims if any(a.stance in FIRM for a in c.articles)]
    y, rng = np.array([c.y for c in use]), np.random.default_rng(SEED)
    pred = {k: np.zeros(len(use)) for k in models}
    for _ in range(repeats):
        fo = folds(y, rng)
        for k in range(5):
            tr, te = [use[i] for i in np.flatnonzero(fo != k)], np.flatnonzero(fo == k)
            for n, make in models.items():
                pred[n][te] += make().fit(tr).predict([use[i] for i in te]) / repeats
    return y, pred


def compare(claims, log=print) -> dict:
    use = [c for c in claims if any(a.stance in FIRM for a in c.articles)]
    side = [a for c in use for a in c.articles if a.stance in FIRM]
    copies = len(side) - sum(len({a.story for a in c.articles if a.stance in FIRM}) for c in use)
    log(f"  {len(use)} claims ({sum(c.y for c in use)} true), {len(side)} articles that take a "
        f"side, {copies} of them copies")  # fmt: skip
    y, pred = crossval(claims)
    rng, rep = np.random.default_rng(SEED), {}
    for k, p in pred.items():
        rep[k] = {"logloss": float(logloss(y, p).mean()), "brier": float(((p - y) ** 2).mean()),
                  "ece": ar.ece(y, p), "auc": ar.auc(y, p)}  # fmt: skip
        log(f"  {k:28s} log loss {rep[k]['logloss']:.4f}  Brier {rep[k]['brier']:.4f}  "
            f"ECE {rep[k]['ece']:.3f}  AUC {rep[k]['auc']:.3f}")  # fmt: skip
    p = pred["shared source"]
    for k in pred:
        if k == "shared source":
            continue
        a = ar.boot(logloss(y, p) - logloss(y, pred[k]), rng)
        b = ar.boot((p - y) ** 2 - (pred[k] - y) ** 2, rng)
        rep[f"minus {k}"] = {"logloss": a, "brier": b}
        log(f"  shared source minus {k:26s} log loss {a[0]:+.4f} [{a[1]:+.4f}, {a[2]:+.4f}]  "
            f"Brier {b[0]:+.4f} [{b[1]:+.4f}, {b[2]:+.4f}]")  # fmt: skip
    m = SharedSource().fit(claims)
    rep["phi"], rep["psi"] = m.phi, m.psi
    log(f"  phi {m.phi:.2f}, psi {m.psi:.2f}")
    return rep


def limits(claims, log=print) -> dict:
    """Chosen after the result was seen: is it only calibration, and how few claims carry it?"""
    models = {k: MODELS[k] for k in ("independent", "stories (v1.3)", "shared source")}
    y, pred = crossval(claims, {**models, "tempered": Tempered})
    loss = {k: logloss(y, p) for k, p in pred.items()}
    rep = {k: float(v.mean()) for k, v in loss.items()}
    for a, b in (("shared source", "tempered"), ("tempered", "independent"),
                 ("stories (v1.3)", "independent")):  # fmt: skip
        d = ar.boot(loss[a] - loss[b], np.random.default_rng(SEED))
        rep[f"{a} minus {b}"] = d
        log(f"  {a} minus {b}: log loss {d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]")
    d = np.sort(loss["shared source"] - loss["independent"])
    rep["without the k most helped claims"] = {k: float(d[k:].mean()) for k in (1, 3, 5, 10)}
    log(f"  shared source minus independent: {rep['without the k most helped claims']}")
    return rep


def power(claims, sizes=(100, 150, 200, 250, 300), sets=60, log=print) -> dict:
    """If a second data set behaved like this one, how often would its interval exclude zero?"""
    use, rep = [c for c in claims if any(a.stance in FIRM for a in c.articles)], {}
    two = {k: MODELS[k] for k in ("independent", "shared source")}
    for n in sizes:
        hit = np.zeros((sets, 2))
        for i in range(sets):
            rng = np.random.default_rng([SEED, n, i])
            y, pr = crossval([use[k] for k in rng.choice(len(use), n, replace=False)], two, 1)
            a, b = pr["shared source"], pr["independent"]
            for j, d in enumerate((logloss(y, a) - logloss(y, b), (a - y) ** 2 - (b - y) ** 2)):
                hit[i, j] = ar.boot(d, rng, 500)[2] < 0
        rep[n] = hit.mean(0).tolist()
        log(f"  {n} claims: log loss {hit[:, 0].mean():.0%}, Brier {hit[:, 1].mean():.0%}")
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The shared-source model")
    ap.add_argument("command", choices=("simulate", "power", "fit", "emergent"))
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--data", type=Path)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    if a.command == "simulate":
        rep = simulate()
    elif a.command == "emergent":
        rep = {}
        views = {
            "REGISTERED: last version, stance of the whole article": {},
            "first version": {"version": "first"},
            "stance of the headline": {"column": "articleHeadlineStance"},
        }
        for name, kw in views.items():
            print(name)
            rep[name] = compare(load_emergent(a.data, **kw))
        print("limits (looked at after the result)")
        rep["limits"] = limits(load_emergent(a.data))
    else:
        claims = ar.load(a.data)
        rep = power(claims) if a.command == "power" else compare(claims)
    (a.out / f"shared_{a.command}.json").write_text(json.dumps(rep, indent=1), "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
