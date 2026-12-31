"""A preview of Paper 1's models on real news, while J24 is being labelled.

AraStance (Alhindi et al., NLP4IF 2021) has Arabic claims labelled true or false, the news
articles found for each, and a human stance per article. It is not J24: its results are a
preview, are reported apart, and tune nothing. Rules: research/j24/PROTOCOL.md.

    python -m carcux_fusion.arastance fuse --data DIR --out DIR
    python -m carcux_fusion.arastance read --data DIR --out DIR --model TAG   (needs Ollama)
    python -m carcux_fusion.arastance recur --data DIR --out DIR

DIR holds the data set's train.jsonl, dev.jsonl and test.jsonl. No licence was found for it,
so no article text is written to the outputs.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import re
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
from scipy.optimize import minimize

SEED = 2024
CUT, SAME = 2000, 0.6  # J24's copy rule: first characters compared, cosine needed
TITLE = 0.6  # or this share of title words in common
NOISE = 0.05  # chance that a human stance label is wrong
SPREAD = 1.0  # prior spread of an outlet's log-odds around the pooled rate
FIRM = {"Agree": 1, "Disagree": 0}
LABELS = ("Agree", "Disagree", "Discuss", "Unrelated")
# The sites the claims come from: their own articles would give the verdict away.
ORIGINS = ("dabegad.com", "araanews.ae", "norumors.net", "reuters.com")


def site(url: str) -> str:
    host = urlparse(url if "//" in url else "//" + url).netloc.lower().split(":")[0]
    return re.sub(r"^(www\d?|m|ar|arabic|ara)\.", "", host)


@dataclass
class Article:
    outlet: str
    stance: str
    title: str
    text: str
    story: int = 0
    idx: int = 0  # place in the data set's own list


@dataclass
class Claim:
    key: str
    text: str
    y: int
    articles: list[Article] = field(default_factory=list)


def _grams(t: str) -> Counter:
    t = re.sub(r"\s+", " ", t).strip().lower()[:CUT]
    return Counter(t[i : i + 4] for i in range(len(t) - 3))


def cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    return dot / math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values()))


def _same_title(a: str, b: str) -> bool:
    x, y = set(re.findall(r"\w+", a.lower())), set(re.findall(r"\w+", b.lower()))
    return bool(x and y) and len(x & y) / len(x | y) >= TITLE


def mark_stories(arts: list[Article]) -> None:
    ids, grams = list(range(len(arts))), [_grams(f"{a.title} {a.text}") for a in arts]

    def root(i):
        while ids[i] != i:
            i = ids[i]
        return i

    for i, j in itertools.combinations(range(len(arts)), 2):
        if cosine(grams[i], grams[j]) >= SAME or _same_title(arts[i].title, arts[j].title):
            ids[root(j)] = root(i)
    for i, a in enumerate(arts):
        a.story = root(i)


def load(folder: Path, drop_origins: bool = True) -> list[Claim]:
    out = []
    for part in ("train", "dev", "test"):
        for n, line in enumerate((folder / f"{part}.jsonl").read_text("utf-8").splitlines()):
            if not line.strip():
                continue
            d = json.loads(line)
            true = "reuters.com" in site(d["claim_url"])  # the paper: every true claim, only those
            c = Claim(f"{part}{n}", d["claim"], int(true))
            for i, (u, s, t, x) in enumerate(
                zip(d["article_url"], d["stance"], d["article_title"], d["article"], strict=True)
            ):
                o = site(str(u))
                if drop_origins and any(o == k or o.endswith("." + k) for k in ORIGINS):
                    continue
                body = " ".join(x) if isinstance(x, list) else str(x or "")
                c.articles.append(Article(o, s, str(t or ""), body, idx=i))
            mark_stories(c.articles)
            out.append(c)
    return out


# ------------------------------------------------------------------ the fusion model


def _sig(x):
    return 1 / (1 + np.exp(-np.clip(x, -30, 30)))


class Forest:
    """v1.3's F5 for human stances. Only articles that take a side carry evidence. Articles of
    one story share a hidden origin with its own stance; each keeps that stance with
    probability phi, or takes its own from its outlet's rate. copies=False gives the same
    model with every article independent."""

    def __init__(self, copies=True):
        self.copies = copies

    def _rows(self, claims, ys):
        s, o, g, y, n = [], [], [], [], 0
        for c, t in zip(claims, ys, strict=True):
            by = defaultdict(list)
            for k, a in enumerate(c.articles):
                if a.stance in FIRM:
                    by[a.story if self.copies else k].append(a)
            for arts in by.values():
                for a in arts:
                    s.append(FIRM[a.stance])
                    o.append(self.outlets.get(a.outlet, -1))
                    g.append(n)
                    y.append(t)
                n += 1
        return np.array(s, int), np.array(o, int), np.array(g, int), np.array(y, int), n

    def _ll(self, x, rows, grad=False):
        """Log-likelihood per story, and its gradient."""
        s, o, g, y, n = rows
        m, dev, phi = x[:2], x[2:-1].reshape(-1, 2), _sig(x[-1])
        k = 1 - 2 * NOISE
        eta = m[y] + np.where(o >= 0, dev[np.maximum(o, 0), y], 0.0) if len(dev) else m[y]
        p1 = _sig(eta)
        t = NOISE + k * np.where(s == 1, p1, 1 - p1)
        size = np.bincount(g, minlength=n)
        solo = size[g] == 1
        ys = np.zeros(n, int)
        ys[g] = y
        prior = np.stack([1 - _sig(m[ys]), _sig(m[ys])], 1)  # the hidden origin's own stance
        keep = np.stack([np.where(s == h, 1 - NOISE, NOISE) for h in (0, 1)], 1)
        f = phi * keep + (1 - phi) * t[:, None]
        lf = np.zeros((n, 2))
        np.add.at(lf, g, np.where(solo[:, None], 0.0, np.log(f)))
        lone = np.zeros(n)
        np.add.at(lone, g, np.where(solo, np.log(t), 0.0))
        j = np.log(prior) + lf
        top = j.max(1, keepdims=True)
        ll = (top[:, 0] + np.log(np.exp(j - top).sum(1))) * (size > 1) + lone
        if not grad:
            return ll
        post = np.exp(j - top)
        post /= post.sum(1, keepdims=True)
        d_t = np.where(solo, 1 / t, ((1 - phi) * post[g] / f).sum(1))
        d_eta = d_t * k * np.where(s == 1, 1, -1) * p1 * (1 - p1)
        out = np.zeros_like(x)
        np.add.at(out, y, d_eta)
        d = np.zeros_like(dev)
        ok = o >= 0
        np.add.at(d, (o[ok], y[ok]), d_eta[ok])
        out[2:-1] = d.ravel()
        q = _sig(m[ys])
        np.add.at(out, ys, np.where(size > 1, post[:, 1] * (1 - q) - post[:, 0] * q, 0.0))
        out[-1] = (
            np.where(solo, 0, (post[g] * (keep - t[:, None]) / f).sum(1)).sum() * phi * (1 - phi)
        )
        return ll, out

    def fit(self, claims):
        ys = [c.y for c in claims]
        names = sorted({a.outlet for c in claims for a in c.articles if a.stance in FIRM})
        self.outlets = {n: i for i, n in enumerate(names)}
        self.base = (sum(ys) + 1) / (len(ys) + 2)
        rows = self._rows(claims, ys)
        w = np.r_[0.25, 0.25, np.full(2 * len(names), 1 / SPREAD**2), 0.25]  # weak priors
        at = np.r_[0.0, 0.0, np.zeros(2 * len(names)), 1.0]

        def f(x):
            ll, g = self._ll(x, rows, grad=True)
            return -ll.sum() + 0.5 * (w * (x - at) ** 2).sum(), -g + w * (x - at)

        self.x = minimize(f, at, jac=True, method="L-BFGS-B", options={"maxiter": 500}).x
        self.phi = float(_sig(self.x[-1]))
        return self

    def predict(self, claims):
        out = np.full(len(claims), math.log(self.base / (1 - self.base)))
        for i, c in enumerate(claims):
            r = [self._rows([c], [y]) for y in (0, 1)]
            if r[0][4]:
                out[i] += self._ll(self.x, r[1]).sum() - self._ll(self.x, r[0]).sum()
        return _sig(out)


# ------------------------------------------------------------------ simpler methods


def _counts(c, one_per_story):
    by = defaultdict(list)
    for k, a in enumerate(c.articles):
        if a.stance in FIRM:
            by[a.story if one_per_story else k].append(FIRM[a.stance])
    v = [np.mean(x) for x in by.values()]
    return float(sum(v)), float(len(v) - sum(v))


def _logistic(z, y, znew, l2=1.0):
    mu, sd = z.mean(0), z.std(0) + 1e-9
    a, b = np.c_[np.ones(len(z)), (z - mu) / sd], np.c_[np.ones(len(znew)), (znew - mu) / sd]

    def f(w):
        p = _sig(a @ w)
        return (-np.sum(y * np.log(p + 1e-12) + (1 - y) * np.log(1 - p + 1e-12))
                + l2 / 2 * (w[1:] ** 2).sum(), a.T @ (p - y) + l2 * np.r_[0, w[1:]])  # fmt: skip

    return _sig(b @ minimize(f, np.zeros(a.shape[1]), jac=True, method="L-BFGS-B").x)


def _share(train, test, one_per_story=False):
    """The share of supporting articles, calibrated on the training claims."""
    z = [np.array([np.log((_counts(c, one_per_story)[0] + 1) / (_counts(c, one_per_story)[1] + 1))
                   for c in cs])[:, None] for cs in (train, test)]  # fmt: skip
    return _logistic(z[0], np.array([c.y for c in train]), z[1])


def _numbers_only(train, test):
    """No stance at all: how many articles were found. It shows what the way the claims were
    collected gives away."""
    z = [np.array([[len(c.articles), sum(a.stance != "Unrelated" for a in c.articles),
                    len({a.story for a in c.articles})] for c in cs], float)
         for cs in (train, test)]  # fmt: skip
    return _logistic(z[0], np.array([c.y for c in train]), z[1])


def _shuffled(claims, rng):
    """Negative control: the same story sizes, given to the wrong articles of the claim."""
    out = []
    for c in claims:
        ids = [a.story for a in c.articles]
        rng.shuffle(ids)
        out.append(Claim(c.key, c.text, c.y, [
            Article(a.outlet, a.stance, "", "", s) for a, s in zip(c.articles, ids, strict=True)
        ]))  # fmt: skip
    return out


METHODS = {
    "base rate": lambda a, b: np.full(len(b), np.mean([c.y for c in a])),
    "numbers only, no stance": _numbers_only,
    "share of support": _share,
    "share of support, one vote per story": lambda a, b: _share(a, b, True),
    "forest, articles independent": lambda a, b: Forest(False).fit(a).predict(b),
    "forest": lambda a, b: Forest().fit(a).predict(b),
}


def _one_source(claims):
    """Every article of a claim treated as one story: the strongest shared source."""
    return [Claim(c.key, c.text, c.y, [Article(a.outlet, a.stance, "", "") for a in c.articles])
            for c in claims]  # fmt: skip


def explore(claims, repeats=10, folds=5, log=print):
    """Added after the registered results were seen: is the dependence wider than copying?"""
    use = [c for c in claims if any(a.stance in FIRM for a in c.articles)]
    y, rng = np.array([c.y for c in use]), np.random.default_rng(SEED)
    sets = {
        "independent": (use, False),
        "stories": (use, True),
        "whole claim": (_one_source(use), True),
    }
    pred = {k: np.zeros(len(use)) for k in sets}
    for _ in range(repeats):
        fold = np.empty(len(use), int)
        for v in (0, 1):
            i = rng.permutation(np.flatnonzero(y == v))
            fold[i] = np.arange(len(i)) % folds
        for k in range(folds):
            for name, (cs, on) in sets.items():
                m = Forest(on).fit([cs[i] for i in np.flatnonzero(fold != k)])
                te = np.flatnonzero(fold == k)
                pred[name][te] += m.predict([cs[i] for i in te]) / repeats
    rng, rep = np.random.default_rng(SEED), {}
    log("  EXPLORATORY, chosen after the results above:")
    for k, p in pred.items():
        sq, lg = (p - y) ** 2, -np.log(np.where(y == 1, p, 1 - p) + 1e-12)
        if k == "independent":
            sq0, lg0 = sq, lg
        rep[k] = {"brier": float(sq.mean()), "logloss": float(lg.mean()), "ece": ece(y, p),
                  "brier_minus_independent": boot(sq - sq0, rng),
                  "logloss_minus_independent": boot(lg - lg0, rng)}  # fmt: skip
        d = ["{:+.4f} [{:+.4f}, {:+.4f}]".format(*rep[k][f"{n}_minus_independent"])
             for n in ("brier", "logloss")]  # fmt: skip
        log(f"  {k:12s} Brier {sq.mean():.4f}  log loss {lg.mean():.3f}  ECE {ece(y, p):.3f}   "
            f"minus independent: Brier {d[0]}, log loss {d[1]}")  # fmt: skip
    mixed = Counter()
    for c in use:
        v = {a.stance for a in c.articles if a.stance in FIRM}
        if sum(a.stance in FIRM for a in c.articles) > 1:
            mixed[f"{'true' if c.y else 'false'}, {'both sides' if len(v) > 1 else v.pop()}"] += 1
    rep["claims_with_two_or_more_sides_taken"] = dict(mixed)
    log(f"  claims with two or more side-taking articles: {dict(mixed)}")
    return rep


def auc(y, p):
    pos, neg = p[y == 1], p[y == 0]
    return float(((pos[:, None] > neg).mean() + (pos[:, None] >= neg).mean()) / 2)


def ece(y, p, bins=10):
    b = np.minimum((p * bins).astype(int), bins - 1)
    return float(sum(abs(p[b == k].mean() - y[b == k].mean()) * (b == k).mean() for k in set(b)))


def boot(v, rng, n=2000):
    m = np.array([v[rng.integers(len(v), size=len(v))].mean() for _ in range(n)])
    return [float(v.mean()), *map(float, np.percentile(m, [2.5, 97.5]))]


def repeats_of_error(claims, rng, n=2000):
    """In real news: when an article sides against the verdict, how often does another
    article of the same story do so too, and how often an article of another story?"""
    t = np.zeros((len(claims), 4))
    for i, c in enumerate(claims):
        firm = [a for a in c.articles if a.stance in FIRM]
        for a, b in itertools.permutations(firm, 2):
            if FIRM[a.stance] != c.y:
                k = 0 if a.story == b.story else 2
                t[i, k] += FIRM[b.stance] != c.y
                t[i, k + 1] += 1
    t = t[t.sum(1) > 0]

    def d(x):
        s = x.sum(0)
        return s[0] / max(s[1], 1) - s[2] / max(s[3], 1)

    m = [d(t[rng.integers(len(t), size=len(t))]) for _ in range(n)]
    s = t.sum(0)
    return {"same_story": s[0] / max(s[1], 1), "other_story": s[2] / max(s[3], 1),
            "pairs": [int(s[1]), int(s[3])], "difference": [d(t), *np.percentile(m, [2.5, 97.5])],
            "claims": len(t)}  # fmt: skip


def evaluate(claims, repeats=10, folds=5, log=print):
    use = [c for c in claims if any(a.stance in FIRM for a in c.articles)]
    y = np.array([c.y for c in use])
    rng = np.random.default_rng(SEED)
    shuffled = _shuffled(use, np.random.default_rng(SEED + 1))
    pred = {k: np.zeros(len(use)) for k in [*METHODS, "forest, links shuffled"]}
    for _ in range(repeats):
        fold = np.empty(len(use), int)
        for v in (0, 1):  # both verdicts in every fold
            i = rng.permutation(np.flatnonzero(y == v))
            fold[i] = np.arange(len(i)) % folds
        for k in range(folds):
            tr, te = np.flatnonzero(fold != k), np.flatnonzero(fold == k)
            for name, f in METHODS.items():
                pred[name][te] += f([use[i] for i in tr], [use[i] for i in te]) / repeats
            m = Forest().fit([shuffled[i] for i in tr])
            pred["forest, links shuffled"][te] += m.predict([shuffled[i] for i in te]) / repeats

    def firm_copies(c):
        s = Counter(a.story for a in c.articles if a.stance in FIRM)
        return sum(v - 1 for v in s.values())

    cp = np.array([firm_copies(c) for c in use])
    err = {k: (p - y) ** 2 for k, p in pred.items()}
    rng = np.random.default_rng(SEED)
    rep = {
        "claims": len(use), "true": int(y.sum()), "claims_with_a_copy": int((cp > 0).sum()),
        "firm_articles": sum(a.stance in FIRM for c in use for a in c.articles),
        "firm_copies": int(cp.sum()), "phi": Forest().fit(use).phi,
        "methods": {k: {"brier": float(err[k].mean()), "auc": auc(y, p), "ece": ece(y, p),
                        "logloss": float(-np.mean(np.log(np.where(y == 1, p, 1 - p) + 1e-12)))}
                    for k, p in pred.items()},
        "forest_minus": {k: {"all": boot(err["forest"] - err[k], rng),
                             "with_copies": boot((err["forest"] - err[k])[cp > 0], rng)}
                         for k in pred if k != "forest"},
        "error_repeats": repeats_of_error(use, rng),
    }  # fmt: skip
    log(f"claims {rep['claims']} ({rep['true']} true), with a copy {rep['claims_with_a_copy']}, "
        f"side-taking articles {rep['firm_articles']}, copies {rep['firm_copies']}, "
        f"phi {rep['phi']:.2f}")  # fmt: skip
    for k, m in rep["methods"].items():
        log(f"  {k:38s} Brier {m['brier']:.4f}  AUC {m['auc']:.3f}  ECE {m['ece']:.3f}")
    log("  Brier, forest minus (negative = the forest is better):")
    for k, d in rep["forest_minus"].items():
        a, b = ("{:+.4f} [{:+.4f}, {:+.4f}]".format(*d[x]) for x in ("all", "with_copies"))
        log(f"  {k:38s} {a}   claims with copies {b}")
    e = rep["error_repeats"]
    log(f"  sides against the verdict again: same story {e['same_story']:.2f}, other story "
        f"{e['other_story']:.2f}, difference "
        + "{:+.2f} [{:+.2f}, {:+.2f}]".format(*e["difference"])
        + f" ({e['pairs'][0]} and {e['pairs'][1]} pairs)")  # fmt: skip
    return rep


# ------------------------------------------------------------------ language models read

PROMPT = """Claim: {claim}

News article:
{title}
{text}

What does the article do with the claim?
Agree: it reports the claim as true.
Disagree: it says the claim is false or contradicts it.
Discuss: it talks about the claim without taking a side.
Unrelated: it is about something else.
Answer with one word: Agree, Disagree, Discuss or Unrelated."""


def ask(url, model, prompt, timeout=300):
    options = {"temperature": 0, "seed": SEED, "num_predict": 8, "num_ctx": 4096}
    body = {"model": model, "stream": False, "think": False, "options": options,
            "messages": [{"role": "user", "content": prompt}]}  # fmt: skip
    for tries in (1, 2):
        req = urllib.request.Request(  # noqa: S310 - the user's own local server
            f"{url}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
                return json.loads(r.read())["message"]["content"]
        except urllib.error.HTTPError as e:
            if tries == 2 or e.code != 400 or "think" not in body:
                raise
            del body["think"]  # a model that cannot think refuses the switch
    return ""


def parse(answer: str) -> str | None:
    m = re.search(r"\b(disagree|agree|discuss|unrelated)", answer.lower())
    return m[1].capitalize() if m else None


def _file(out: Path, model: str) -> Path:
    return out / f"read_{re.sub(r'[^A-Za-z0-9.]+', '_', model)}.jsonl"


def read(claims, out: Path, model: str, url: str, log=print) -> int:
    """One reading per article of every claim with at least one related article. Saved line
    by line, so a stopped run continues."""
    path = _file(out, model)
    done = set()
    if path.exists():
        done = {(r["claim"], r["idx"]) for r in map(json.loads, path.open(encoding="utf-8"))}
    todo = [(c, a) for c in claims if any(a.stance != "Unrelated" for a in c.articles)
            for a in c.articles if (c.key, a.idx) not in done]  # fmt: skip
    log(f"{model}: {len(done)} done, {len(todo)} to read")
    with path.open("a", encoding="utf-8") as fh:
        for n, (c, a) in enumerate(todo, 1):
            ans = ask(url, model, PROMPT.format(claim=c.text, title=a.title, text=a.text[:3000]))
            row = {"claim": c.key, "idx": a.idx, "label": parse(ans), "raw": ans[:40]}
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            if n % 50 == 0 or n == len(todo):
                log(f"  {n}/{len(todo)}")
    return len(todo)


def recur(claims, out: Path, families: dict[str, str], log=print, n=2000) -> dict:
    """C3 on natural copies. For an article a model misread: how often is another article of
    the same story misread the same way, and how often an unrelated-story article of the same
    claim with the same human stance? Then the same with a different model reading the second."""
    got = {}
    for m in families:
        rows = map(json.loads, _file(out, m).open(encoding="utf-8"))
        got[m] = {(r["claim"], r["idx"]): r["label"] for r in rows}
    rep = {"accuracy": {}, "answered": {}}
    for m, g in got.items():
        v = [(g.get((c.key, a.idx)), a.stance) for c in claims for a in c.articles
             if (c.key, a.idx) in g]  # fmt: skip
        rep["answered"][m] = float(np.mean([x is not None for x, _ in v]))
        rep["accuracy"][m] = float(np.mean([x == s for x, s in v]))
    kinds = {"same model": lambda a, b: a == b,
             "same family": lambda a, b: a != b and families[a] == families[b],
             "other family": lambda a, b: families[a] != families[b]}  # fmt: skip
    rng = np.random.default_rng(SEED)
    for kind, ok in kinds.items():
        t = np.zeros((len(claims), 4))
        for i, c in enumerate(claims):
            for a, b in itertools.permutations(c.articles, 2):
                if a.stance != b.stance:
                    continue
                k = 0 if a.story == b.story else 2
                for m1, m2 in itertools.product(got, got):
                    if ok(m1, m2):
                        x, z = got[m1].get((c.key, a.idx)), got[m2].get((c.key, b.idx))
                        if x and z and x != a.stance:
                            t[i, k] += z == x
                            t[i, k + 1] += 1
        # claims that offer both comparisons, each weighted by its copies (matched design)
        t = t[(t[:, 1] > 0) & (t[:, 3] > 0)]
        if not len(t):
            continue

        def d(x):
            w = x[:, 1]
            return float((w * (x[:, 0] / x[:, 1] - x[:, 2] / x[:, 3])).sum() / w.sum())

        m = [d(t[rng.integers(len(t), size=len(t))]) for _ in range(n)]
        rep[kind] = {"D": [d(t), *map(float, np.percentile(m, [2.5, 97.5]))], "claims": len(t),
                     "copy_pairs": int(t[:, 1].sum())}  # fmt: skip
        log(f"{kind:13s} D " + "{:+.3f} [{:+.3f}, {:+.3f}]".format(*rep[kind]["D"])
            + f"  ({len(t)} claims, {rep[kind]['copy_pairs']} pairs)")  # fmt: skip
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Paper 1 preview on AraStance")
    ap.add_argument("command", choices=("fuse", "read", "recur"))
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--model", action="append", default=[], help="TAG, or TAG=FAMILY for recur")
    ap.add_argument("--url", default="http://localhost:11434")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    if a.command == "read":
        for m in a.model:
            read(load(a.data), a.out, m, a.url)
        return 0
    if a.command == "recur":
        rep = recur(load(a.data), a.out, dict(m.split("=", 1) for m in a.model))
    else:
        rep = {}
        for name, drop in (("main: without the claims' own sites", True), ("all articles", False)):
            print(f"\n{name}")
            claims = load(a.data, drop)
            rep[name] = {"registered": evaluate(claims), "exploratory": explore(claims)}
    (a.out / f"{a.command}.json").write_text(json.dumps(rep, indent=1, default=float), "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
