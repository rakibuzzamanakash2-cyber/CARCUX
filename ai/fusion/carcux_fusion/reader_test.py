"""The checked-lean model on real articles, real stances, real verdicts and real slips.

Two small readers that work differently learn the stance from the text; each claim is read by
readers that never saw it. Their mistakes are real ones, copies included, though smaller
models make them than the paper's. A person's stance from the data set answers a check.

    python -m carcux_fusion.reader_test --data ARASTANCE_DIR --emergent CSV --out DIR
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from carcux_fusion import arastance as ar
from carcux_fusion import shared_source as ss
from carcux_fusion.arastance import SEED
from carcux_fusion.checked_lean import Checked, Curve, check
from carcux_fusion.claim_lean import alike, boot

CODE = {"Agree": 0, "Discuss": 1, "Disagree": 2, "Unrelated": 4}
BUDGET, LEAST, MOST, COPY_SURE = 3, 3, 25, 0.95


@dataclass
class Item:
    key: str
    text: str
    y: int
    z: np.ndarray
    links: list
    rd: np.ndarray | None = None


def items(claims):
    """Claims with 3 to 25 articles; a copy derives from the first article of its story."""
    out, texts = [], []
    for c in claims:
        if not LEAST <= len(c.articles) <= MOST:
            continue
        first, links = {}, []
        for i, a in enumerate(c.articles):
            if first.setdefault(a.story, i) != i:
                links.append((i, first[a.story], 1))
        out.append(Item(c.key, c.text, c.y, np.array([CODE[a.stance] for a in c.articles]), links))
        texts.append([(c.text, a.title, a.text[:3000]) for a in c.articles])
    return out, texts


def readers(train, labels, test):
    """A linear model on words, and boosted trees on overlap and topics."""
    from sklearn.decomposition import TruncatedSVD
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression

    def cols(rows):
        return [" ".join(r[1:]) for r in rows], [r[0] for r in rows], [r[1] for r in rows]

    (a, c, t), (a2, c2, t2) = cols(train), cols(test)
    words = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=60000, sublinear_tf=True)
    x, x2 = words.fit_transform(a), words.transform(a2)
    one = LogisticRegression(C=10, max_iter=2000, class_weight="balanced").fit(x, labels)
    chars = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 4), min_df=2, max_features=60000)
    chars.fit(a + c)
    svd = TruncatedSVD(40, random_state=SEED).fit(chars.transform(a))

    def dense(a, c, t):
        va, vc, vt = (chars.transform(v) for v in (a, c, t))
        near = [np.asarray(vc.multiply(v).sum(1)).ravel() for v in (va, vt)]
        return np.c_[svd.transform(va), svd.transform(vt), *near, [len(s) for s in a]]

    two = HistGradientBoostingClassifier(max_iter=150, random_state=SEED)
    two.fit(dense(a, c, t), labels)
    return np.c_[one.predict(x2), two.predict(dense(a2, c2, t2))]


def read(its, texts, group, folds=10):
    """Fill in the two readings of every article, out of fold."""
    fold = np.random.default_rng([SEED, 1]).permutation(np.arange(group.max() + 1) % folds)[group]
    for k in range(folds):
        tr, te = np.flatnonzero(fold != k), np.flatnonzero(fold == k)
        labels = np.concatenate([its[i].z for i in tr])
        rd = readers([r for i in tr for r in texts[i]], labels, [r for i in te for r in texts[i]])
        at = 0
        for i in te:
            n = len(its[i].z)
            its[i].rd = rd[at : at + n].astype(np.int64)
            at += n
    z, r = np.concatenate([i.z for i in its]), np.concatenate([i.rd for i in its])
    both = (r[:, 0] != z) & (r[:, 1] != z)
    return {"accuracy": (r == z[:, None]).mean(0).tolist(), "both wrong": float(both.mean())}


WAYS = ("ours", "disagree", "random")


def compare(its, group, log=print, folds=5):
    y = np.array([i.y for i in its])
    fold = np.random.default_rng([SEED, 2]).permutation(np.arange(group.max() + 1) % folds)[group]
    p: dict[tuple, np.ndarray] = {}
    for k in range(folds):
        te = np.flatnonzero(fold == k)
        a, b = [its[i] for i in np.flatnonzero(fold != k)], [its[i] for i in te]
        la, lb = [i.links for i in a], [i.links for i in b]
        m = Checked(conf=COPY_SURE).fit(a, la)
        for w, how in enumerate(WAYS):
            rng = np.random.default_rng([SEED, 3, k, w])
            ka, kb = check(m, a, la, BUDGET, how, rng), check(m, b, lb, BUDGET, how, rng)
            for n in range(BUDGET + 1):
                new = {("model", how, n): [m.prob(i.links, i.rd, s)
                                           for i, s in zip(b, kb[n], strict=True)]}  # fmt: skip
                for name, rich in (("curve", False), ("rich curve", True)):
                    new[name, how, n] = Curve(rich).fit(a, ka[n]).predict(b, kb[n])
                for key, v in new.items():
                    p.setdefault(key, np.zeros(len(y)))[te] = v
        for name, opt in (("no traps", {"traps": False}), ("no links", {"links": False}),
                          ("no lean", {"lean": False})):  # fmt: skip
            q = Checked(conf=COPY_SURE, **opt).fit(a, la)
            p.setdefault((name, "none", 0), np.zeros(len(y)))[te] = [
                q.prob(i.links, i.rd) for i in b
            ]
        log(f"  fold {k + 1}: sigma {m.sigma:.2f}, keep {m.keep:.2f}, "
            f"tau content {m.b.tc:.2f}, model {m.b.tm:.2f}")  # fmt: skip
    return y, p


TESTS = {
    "1 whole system: model, our checks - curve, checks where readers differ":
        (("model", "ours", 2), ("curve", "disagree", 2)),
    "2 choice: model, our checks - model, random checks":
        (("model", "ours", 2), ("model", "random", 2)),
    "3 choice: model, our checks - model, checks where readers differ":
        (("model", "ours", 2), ("model", "disagree", 2)),
    "4 no checks: model - curve": (("model", "ours", 0), ("curve", "ours", 0)),
    "- our checks for both: model - curve": (("model", "ours", 2), ("curve", "ours", 2)),
    "- no checks: model - rich curve": (("model", "ours", 0), ("rich curve", "ours", 0)),
    "- no checks: model - without traps": (("model", "ours", 0), ("no traps", "none", 0)),
    "- no checks: model - without links": (("model", "ours", 0), ("no links", "none", 0)),
    "- no checks: model - without lean": (("model", "ours", 0), ("no lean", "none", 0)),
}  # fmt: skip


def report(y, p, group, log=print) -> dict:
    loss = {k: ss.logloss(y, v) for k, v in p.items()}
    sq, out = {k: (v - y) ** 2 for k, v in p.items()}, {}
    log("  log loss after 0, 1, 2, 3 checks")
    for name in ("model", "curve", "rich curve"):
        for how in WAYS:
            v = [float(loss[name, how, n].mean()) for n in range(BUDGET + 1)]
            out[f"{name}, {how}"] = v
            log(f"    {name:10s} {how:9s}" + "".join(f"  {x:.4f}" for x in v))
    for name, (a, b) in TESTS.items():
        d, e = boot(loss[a] - loss[b], group), boot(sq[a] - sq[b], group)
        out[name] = {"logloss": d, "brier": e}
        log(f"  {name}: {d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]  "
            f"Brier {e[0]:+.4f} [{e[1]:+.4f}, {e[2]:+.4f}]")  # fmt: skip
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Checked lean on real articles")
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--emergent", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    csv.field_size_limit(10**9)
    sets = {"AraStance": ar.load(a.data), "Emergent": ss.load_emergent(a.emergent)}
    rep, ys, ps, gs, top = {}, [], [], [], 0
    for name, claims in sets.items():
        its, texts = items(claims)
        group = alike(its)
        print(f"{name}: {len(its)} claims ({sum(i.y for i in its)} true), "
              f"{sum(len(i.z) for i in its)} articles, {sum(len(i.links) for i in its)} copies",
              flush=True)  # fmt: skip
        acc = read(its, texts, group)
        print(f"  readers: {acc}", flush=True)
        y, p = compare(its, group)
        rep[name] = {**acc, **report(y, p, group)}
        ys.append(y)
        ps.append(p)
        gs.append(group + top)
        top += group.max() + 1
    print("REGISTERED: both together")
    both = {k: np.concatenate([p[k] for p in ps]) for k in ps[0]}
    rep["both"] = report(np.concatenate(ys), both, np.concatenate(gs))
    passed = []
    for t in list(TESTS)[:4]:
        if rep["both"][t]["logloss"][2] >= 0:
            break
        passed.append(t[0])
    print(f"  passed, in the registered order: {', '.join(passed) or 'none'}")
    (a.out / "reader_test.json").write_text(json.dumps(rep, indent=1), "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
