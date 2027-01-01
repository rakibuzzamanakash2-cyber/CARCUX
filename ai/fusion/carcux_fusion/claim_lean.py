"""The coverage of one claim leans one way, by an amount that is learned.

The shared source is all or nothing: a story follows it or not. Here each claim has its own
lean, drawn from a normal distribution with spread sigma, that moves the chance of support of
every article on that claim. Ten articles on one side can then mean ten findings or one
leaning claim, and the evidence they give levels off instead of growing without end.

How far an outlet's own rate may lie from the pooled one was fixed at 1 before, and that let
every model learn noise from outlets seen a few times. Here it is learned too (Learned), for
this model and for its rivals alike.

    sigma = 0 is the forest of v1.3; sigma = phi = 0 treats every article as independent.

Two plain rivals are judged beside it: the independent model with its confidence corrected
(shared_source.Tempered), and a two-number logistic curve on the share of support (Share).

    python -m carcux_fusion.claim_lean simulate --out DIR
    python -m carcux_fusion.claim_lean develop --data ARASTANCE_DIR --emergent CSV --out DIR
    python -m carcux_fusion.claim_lean covid --data COVID-19-rumor-dataset/Data --out DIR
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from carcux_fusion import arastance as ar
from carcux_fusion import shared_source as ss
from carcux_fusion.arastance import FIRM, NOISE, SEED, TITLE, Article, Claim, _sig

Z, _w = np.polynomial.hermite_e.hermegauss(21)
LOG_W = np.log(_w / _w.sum())


class ClaimLean(ss.SharedSource):
    def __init__(self, stories=True, outlets=True):
        super().__init__(stories, True, outlets)

    def _given(self, x, rows, b, w=None):
        """Log-likelihood of every claim if all leans are b; with claim weights w, the weighted
        gradient and its part for b."""
        s, o, u, cu, y, yc = rows
        m, dev, phi = x[:2], x[2:-2].reshape(-1, 2), _sig(x[-2])
        k, nu = 1 - 2 * NOISE, len(cu)
        p1 = _sig(m[y] + b + (np.where(o >= 0, dev[np.maximum(o, 0), y], 0.0) if len(dev) else 0))
        t = NOISE + k * np.where(s == 1, p1, 1 - p1)
        keep = np.stack([np.where(s == h, 1 - NOISE, NOISE) for h in (0, 1)], 1)
        alone = np.bincount(u, minlength=nu)[u] == 1
        lone = np.zeros(nu, bool)
        lone[u] = alone
        f = phi * keep + (1 - phi) * t[:, None]
        lg = np.zeros((nu, 2))
        np.add.at(lg, u, np.log(f))
        top = np.where(lone, 0.0, lg.max(1))  # a long story would underflow
        big = np.exp(lg - top[:, None])  # P(story | the side of its origin), scaled
        p = _sig(m[yc[cu]] + b)
        base = (1 - p) * big[:, 0] + p * big[:, 1]
        base[u[alone]] = t[alone]
        ll = np.bincount(cu, np.log(base) + top, len(yc))
        if w is None:
            return ll
        v = w[cu] / base
        d_big = np.where(lone[:, None], 0.0, v[:, None] * np.stack([1 - p, p], 1)) * big
        d_t = np.where(alone, v[u], ((1 - phi) * d_big[u] / f).sum(1))
        d_eta = d_t * k * np.where(s == 1, 1, -1) * p1 * (1 - p1)
        d_p = np.where(lone, 0.0, v * (big[:, 1] - big[:, 0])) * p * (1 - p)
        g = np.zeros(len(x))
        g[:2] = np.bincount(y, d_eta, 2) + np.bincount(yc[cu], d_p, 2)
        if len(dev):
            ok = o >= 0
            g[2:-2] = np.bincount(2 * o[ok] + y[ok], d_eta[ok], 2 * len(dev))
        g[-2] = (d_big[u] * (keep - t[:, None]) / f).sum() * phi * (1 - phi)
        return g, d_eta.sum() + d_p.sum()

    def _ll(self, x, rows, grad=False):
        lean = math.exp(x[-1]) * Z
        part = np.stack([self._given(x, rows, b) for b in lean], 1) + LOG_W
        top = part.max(1, keepdims=True)
        ll = top[:, 0] + np.log(np.exp(part - top).sum(1))
        if not grad:
            return ll
        post, g = np.exp(part - ll[:, None]), np.zeros(len(x))
        for q, b in enumerate(lean):
            a, d = self._given(x, rows, b, post[:, q])
            g += a
            g[-1] += d * b
        return ll, g

    def fit(self, claims):
        ys = [c.y for c in claims]
        names = sorted({a.outlet for c in claims for a in c.articles if a.stance in FIRM})
        self.outlets = {n: i for i, n in enumerate(names)} if self.use_outlets else {}
        self.base = (sum(ys) + 1) / (len(ys) + 2)
        rows, n = self._rows(claims, ys), 2 * len(self.outlets)
        at = np.r_[np.zeros(2 + n), 0.0 if self.stories else ss.OFF, 0.0]
        w = np.r_[0.25, 0.25, np.full(n, 1 / self.spread**2), 0.25, 0.25]
        free = np.r_[np.ones(2 + n, bool), self.stories, True]

        def f(v):
            x = at.copy()
            x[free] = v
            ll, g = self._ll(x, rows, grad=True)
            return -ll.sum() + 0.5 * (w * (x - at) ** 2).sum(), (w * (x - at) - g)[free]

        best = None
        for start in (-2.0, 0.7):  # sigma is learned from both ends
            v = at.copy()
            v[-1] = start
            r = minimize(f, v[free], jac=True, method="L-BFGS-B", options={"maxiter": 500})
            best = r if best is None or r.fun < best.fun else best
        self.x = at.copy()
        self.x[free] = best.x
        self.phi, self.sigma = float(_sig(self.x[-2])), math.exp(self.x[-1])
        return self


class Learned:
    """A model whose outlet spread is the one that predicts best inside the training claims."""

    GRID = (0.1, 0.3, 0.6, 1.0)

    def __init__(self, make):
        self.make = make

    def _fit(self, claims, spread):
        m = self.make()
        m.spread = spread
        return m.fit(claims)

    def fit(self, claims):
        y, loss = np.array([c.y for c in claims]), []
        fold = ss.folds(y, np.random.default_rng(1), 3)
        parts = [([claims[i] for i in np.flatnonzero(fold != k)], fold == k) for k in range(3)]
        for s in self.GRID:
            total = 0.0
            for tr, te in parts:
                p = self._fit(tr, s).predict([claims[i] for i in np.flatnonzero(te)])
                total += ss.logloss(y[te], p).sum()
            loss.append(total)
        self.spread = self.GRID[int(np.argmin(loss))]
        self.m = self._fit(claims, self.spread)
        self.phi, self.sigma = self.m.phi, getattr(self.m, "sigma", None)
        return self

    def predict(self, claims):
        return self.m.predict(claims)


class Share:
    """A logistic curve on the log odds of support among the articles that take a side."""

    @staticmethod
    def _x(claims):
        n = np.array([[sum(a.stance == s for a in c.articles) for s in FIRM] for c in claims])
        return np.stack([np.ones(len(n)), np.log((n[:, 0] + 0.5) / (n[:, 1] + 0.5))], 1)

    def fit(self, claims):
        x, t = self._x(claims), np.array([2 * c.y - 1 for c in claims])
        self.v = minimize(lambda v: np.logaddexp(0, -t * (x @ v)).sum() + (v @ v) / 8, [0.0, 0.0]).x
        return self

    def predict(self, claims):
        return _sig(self._x(claims) @ self.v)


LEAN = "claim lean"
MODELS = {
    "independent": lambda: Learned(ss.MODELS["independent"]),
    "stories (v1.3)": lambda: Learned(ss.MODELS["stories (v1.3)"]),
    "independent, tempered": lambda: ss.Tempered(MODELS["independent"]),
    "share of support": Share,
    "shared source": lambda: Learned(ss.MODELS["shared source"]),
    LEAN: lambda: Learned(ClaimLean),
    "claim lean, no stories": lambda: Learned(lambda: ClaimLean(stories=False)),
}
ORDER = list(MODELS)[:4]  # the rivals, in the order they are tested


# ------------------------------------------------------------------ data

CHECKERS = (
    "poynter.org politifact.com snopes.com factcheck.org boomlive.in leadstories.com fullfact.org "
    "altnews.in vishvasnews.com maldita.es newtral.es teyit.org checkyourfact.com factly.in "
    "truthorfiction.com hoax-slayer.net africacheck.org factcrescendo.com newsmeter.in "
    "logicallyai.com chequeado.com aosfatos.org correctiv.org verafiles.org factcheck.afp.com "
    "healthfeedback.org pesacheck.org stopfake.org colombiacheck.com"
).split()
CHECK_URL = re.compile(r"fact-?_?check|debunk|hoax|webqoof|fake-?_?news|myth-?_?bust", re.I)


def _side(s: str) -> str:
    s = s.strip().lower()
    if re.match(r"su+p", s):
        return "Agree"
    return "Disagree" if s.startswith("den") else "Discuss"


def _csv(path: Path) -> list[list[str]]:
    csv.field_size_limit(10**9)
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as fh:
        return [r for r in csv.reader(fh) if r]


def load_covid(folder: Path, part="news", checkers=False, every=False) -> list[Claim]:
    """Claims judged true or false, with the web pages (news) or replies (twitter) on each."""
    news, out = part == "news", []
    rows = _csv(folder / part / ("news.csv" if news else "Twitter.csv"))
    files = {}
    for p in sorted((folder / part).glob("*.csv")):
        key = p.stem.strip().removeprefix("rumor") if news else p.stem.strip()
        if key.isdigit():
            files.setdefault(int(key) if news else key, p)
    seen = set()
    for r in rows:
        key = (int(r[0]) if r[0].isdigit() else None) if news else r[3].strip()
        if r[1].strip() not in ("T", "F") or key not in files or key in seen:
            continue
        seen.add(key)
        head, *body = _csv(files[key]) or [[]]
        head = [h.strip().lower() for h in head]
        where = "website" if news else "comment"
        if where not in head:
            continue
        at = head.index(where)
        side = head.index("stance") if "stance" in head else at + 1 if news else len(head) - 1
        c = Claim(str(key), r[2], int(r[1].strip() == "T"))
        for b in body:
            if len(b) <= max(at, side):
                continue
            if news:
                url = b[at].strip()
                o = ar.site(url)
                known = any(o == k or o.endswith("." + k) for k in CHECKERS)
                if not checkers and (known or CHECK_URL.search(url)):
                    continue
                slug = max(re.split(r"[/?#]", url.split("//")[-1])[1:] or [""], key=len)
                words = re.findall(r"[a-z]{2,}", slug.lower())
                c.articles.append(
                    Article(
                        o, _side(b[side]), " ".join(words) if len(words) > 3 or every else "", ""
                    )
                )
            else:
                c.articles.append(Article("", _side(b[side]), "", b[at]))
        if not every:  # only the articles that take a side
            c.articles = [a for a in c.articles if a.stance in FIRM]
        if c.articles:
            titles = [a.title for a in c.articles]
            for a in c.articles:  # three words or fewer cannot show a copy
                a.title = a.title if a.title.count(" ") > 2 else ""
            ar.mark_stories(c.articles)
            for a, t in zip(c.articles, titles, strict=True):
                a.title = t
            out.append(c)
    return out


def alike(claims) -> np.ndarray:
    """Claims that share 60% of their words are one group: kept in one fold, drawn together."""
    words = [set(re.findall(r"\w+", c.text.lower())) for c in claims]
    ids, by = np.arange(len(claims)), {}
    for i, w in enumerate(words):
        near = {j for x in w for j in by.get(x, ())}
        for j in near:
            if len(w & words[j]) / len(w | words[j]) >= TITLE:
                ids[ids == ids[i]] = ids[j]
        for x in w:
            by.setdefault(x, []).append(i)
    return np.unique(ids, return_inverse=True)[1]


# ------------------------------------------------------------------ comparison


def crossval(claims, group, models=MODELS, repeats=3, k=5):
    y, rng = np.array([c.y for c in claims]), np.random.default_rng(SEED)
    pred = {n: np.zeros(len(y)) for n in models}
    for _ in range(repeats):
        fold = rng.permutation(np.arange(group.max() + 1) % k)[group]
        for j in range(k):
            tr, te = [claims[i] for i in np.flatnonzero(fold != j)], np.flatnonzero(fold == j)
            for n, make in models.items():
                pred[n][te] += make().fit(tr).predict([claims[i] for i in te]) / repeats
    return y, pred


def boot(d, group, draws=2000):
    """Mean difference with its 95% interval, drawing groups of alike claims."""
    rng, n = np.random.default_rng(SEED), group.max() + 1
    total, size = np.bincount(group, d, n), np.bincount(group, minlength=n)
    i = rng.integers(0, n, (draws, n))
    lo, hi = np.quantile(total[i].sum(1) / size[i].sum(1), [0.025, 0.975])
    return [float(d.mean()), float(lo), float(hi)]


def compare(claims, log=print, **kw) -> dict:
    claims = [c for c in claims if any(a.stance in FIRM for a in c.articles)]
    group = alike(claims)
    n = np.array([sum(a.stance in FIRM for a in c.articles) for c in claims])
    log(f"  {len(claims)} claims ({sum(c.y for c in claims)} true) in {group.max() + 1} groups, "
        f"{n.sum()} articles with a side, {(n > 1).sum()} claims with two or more")  # fmt: skip
    y, pred = crossval(claims, group, **kw)
    loss = {k: ss.logloss(y, p) for k, p in pred.items()}
    sq, rep = {k: (p - y) ** 2 for k, p in pred.items()}, {"claims": len(claims)}
    for k, p in pred.items():
        rep[k] = [float(loss[k].mean()), float(sq[k].mean()), ar.ece(y, p), ar.auc(y, p)]
        log("  {:26s} log loss {:.4f}  Brier {:.4f}  ECE {:.3f}  AUC {:.3f}".format(k, *rep[k]))
    for name, pick in (("all claims", n > 0), ("two or more articles", n > 1)):
        g = np.unique(group[pick], return_inverse=True)[1]
        log(f"  {name}: claim lean minus")
        for k in pred:
            if k == LEAN:
                continue
            a = boot((loss[LEAN] - loss[k])[pick], g)
            b = boot((sq[LEAN] - sq[k])[pick], g)
            rep[f"{name}: minus {k}"] = {"logloss": a, "brier": b}
            log(f"    {k:24s} log loss {a[0]:+.4f} [{a[1]:+.4f}, {a[2]:+.4f}]  "
                f"Brier {b[0]:+.4f} [{b[1]:+.4f}, {b[2]:+.4f}]")  # fmt: skip
    m = MODELS[LEAN]().fit(claims)
    rep["phi"], rep["sigma"], rep["spread"] = m.phi, m.sigma, m.spread
    log(f"  phi {m.phi:.2f}, sigma {m.sigma:.2f}, outlet spread {m.spread}")
    return rep


def verdict(rep) -> list[str]:
    """The rivals beaten, tested in order, stopping at the first that is not."""
    out = []
    for k in ORDER:
        if rep[f"all claims: minus {k}"]["logloss"][2] >= 0:
            break
        out.append(k)
    return out


def leaning(rng, n, sigma, rates=(0.4, 0.9)) -> list[Claim]:
    """Made-up claims with a lean and no copies."""
    out = []
    for i in range(n):
        y, b = int(rng.random() < 0.4), rng.normal(0, sigma)
        p = _sig(math.log(rates[y] / (1 - rates[y])) + b)
        arts = []
        for j in range(rng.integers(1, 12)):
            side = (rng.random() < p) ^ (rng.random() < NOISE)
            arts.append(Article(f"o{rng.integers(30)}", "Agree" if side else "Disagree", "", "", j))
        out.append(Claim(f"c{i}", f"c{i}", y, arts))
    return out


def simulate(sets=12, train=440, test=3000, log=print) -> dict:
    cases = {"independent": lambda r, n: leaning(r, n, 0), "lean 1": lambda r, n: leaning(r, n, 1),
             "lean 2": lambda r, n: leaning(r, n, 2),
             "copying only": lambda r, n: ss.world(r, n, 0.9, 0),
             "shared source": lambda r, n: ss.world(r, n, 0.9, 0.8)}  # fmt: skip
    rep = {}
    for c, (name, make) in enumerate(cases.items()):
        loss, est = [], []
        for i in range(sets):
            rng = np.random.default_rng([SEED, 9, c, i])
            a, b = make(rng, train), make(rng, test)
            y, fits = np.array([x.y for x in b]), {k: m().fit(a) for k, m in MODELS.items()}
            loss.append([ss.logloss(y, m.predict(b)).mean() for m in fits.values()])
            est.append(fits[LEAN].sigma)
        v = np.mean(loss, 0)
        rep[name] = {"sigma": float(np.mean(est)), **dict(zip(MODELS, v.tolist(), strict=True))}
        log(f"{name}: sigma {np.mean(est):.2f}  "
            + "  ".join(f"{k} {x:.4f}" for k, x in zip(MODELS, v, strict=True)))  # fmt: skip
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The claim-lean model")
    ap.add_argument("command", choices=("simulate", "develop", "covid"))
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--data", type=Path)
    ap.add_argument("--emergent", type=Path)
    ap.add_argument("--view", type=int, choices=(0, 1, 2), help="one COVID view only")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    if a.command == "simulate":
        rep = simulate()
    elif a.command == "develop":
        sets = {"AraStance": ar.load(a.data), "Emergent": ss.load_emergent(a.emergent)}
        rep = {}
        for name, claims in sets.items():
            print(name)
            rep[name] = compare(claims, repeats=2)
    else:
        rep = {}
        views = {
            "REGISTERED: news, fact-checkers removed": {},
            "news, all pages": {"checkers": True},
            "tweets and replies": {"part": "twitter"},
        }
        for name in list(views)[slice(None) if a.view is None else slice(a.view, a.view + 1)]:
            print(name, flush=True)
            rep[name] = compare(load_covid(a.data, **views[name]), repeats=1)
            beaten = verdict(rep[name])
            print(f"  beaten, in the registered order: {', '.join(beaten) or 'none'}", flush=True)
    (a.out / f"lean_{a.command}{'' if a.view is None else a.view}.json").write_text(
        json.dumps(rep, indent=1), "utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
