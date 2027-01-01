"""The checked-lean model on made-up claims that lean, with links that are only partly found.

python -m carcux_fusion.checked_sim --out DIR
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from carcux_fusion import shared_source as ss
from carcux_fusion.arastance import SEED
from carcux_fusion.checked_lean import Checked, Curve, check, tilt
from carcux_fusion.j24sim.world import (
    LINKS,
    RHO,
    Claim,
    K,
    draw_links,
    forest,
    hidden_profile,
    new_params,
    noisy,
    precision,
)
from carcux_fusion.reader_test import WAYS

WORLDS = {  # copying, content trap kept, model trap kept, lean
    "no lean, no traps kept": ("j24", 0.0, 0.0, 0.0),
    "no lean, traps kept": ("j24", 0.5, 0.3, 0.0),
    "lean, no traps kept": ("j24", 0.0, 0.0, 2.0),
    "lean, traps kept": ("j24", 0.5, 0.3, 2.0),
    "lean, traps kept, heavy copying": ("heavy", 0.5, 0.3, 2.0),
}
FOUND = LINKS["moderate"]


def draw(rng, w, n, copying, lean):
    ys = (np.arange(n) < round(n * RHO)).astype(int)
    rng.shuffle(ys)
    out = []
    for y in ys:
        links, b = draw_links(rng, copying), rng.normal(0, lean)
        f, o = forest(links), rng.choice(len(w.popular), 10, p=w.popular)
        z, c, u = np.zeros(f.n, int), np.zeros(f.n, int), np.zeros((f.n, 2), int)
        for a in f.order:
            p = f.par[a]
            th = tilt(w.outlets[o[a], y] if a < 10 else hidden_profile(y), b)
            z[a] = z[p] if p >= 0 and rng.random() < f.phi[a, 0] else rng.choice(K, p=th)
            c[a] = c[p] if p >= 0 and rng.random() < w.tc else rng.choice(6, p=w.qc)
            for m in (0, 1):
                u[a, m] = u[p, m] if p >= 0 and rng.random() < w.tm else rng.choice(6, p=w.qm)
        rd = np.empty((10, 2), int)
        for a in range(10):
            for m in (0, 1):
                if c[a] and rng.random() < w.lc:
                    rd[a, m] = c[a] - 1
                elif u[a, m] and rng.random() < w.lm:
                    rd[a, m] = u[a, m] - 1
                else:
                    rd[a, m] = rng.choice(K, p=w.psi[m, z[a]])
        out.append(Claim(int(y), links, o, z[:10], rd))
    return out


def one(job):
    i, name, s, train, test, budget = job
    copying, tc, tm, lean = WORLDS[name]
    rng = np.random.default_rng([SEED, 10, i, s])
    w = new_params(rng, tc, tm)
    a, b = draw(rng, w, train, copying, lean), draw(rng, w, test, copying, lean)
    fa, fb = ([noisy(rng, c.links, *FOUND) for c in x] for x in (a, b))
    y, m = np.array([c.y for c in b]), Checked(conf=precision(*FOUND, copying)).fit(a, fa)
    out = {}
    for how in WAYS:
        ka, kb = check(m, a, fa, budget, how, rng), check(m, b, fb, budget, how, rng)
        for n in range(budget + 1):
            p = {
                "model": np.array(
                    [m.prob(x, c.rd, k) for c, x, k in zip(b, fb, kb[n], strict=True)]
                )
            }
            for r, c in (("curve", False), ("rich curve", True)):
                p[r] = Curve(c).fit(a, ka[n]).predict(b, kb[n])
            for r, v in p.items():
                out[f"{r}|{how}|{n}"] = float(ss.logloss(y, v).mean())
    return name, out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Checked lean on made-up claims")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--sets", type=int, default=12)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    jobs = [(i, n, s, 218, 300, 3) for i, n in enumerate(WORLDS) for s in range(a.sets)]
    rows: dict[str, list] = {n: [] for n in WORLDS}
    with Pool(a.workers) as pool:
        for name, r in pool.imap_unordered(one, jobs):
            rows[name].append(r)
    for name, rs in rows.items():
        print(f"{name}: log loss after 0, 1, 2, 3 checks ({len(rs)} sets)")
        for m in ("model", "curve", "rich curve"):
            for how in WAYS:
                v = [np.mean([r[f"{m}|{how}|{n}"] for r in rs]) for n in range(4)]
                print(f"  {m:10s} {how:9s}" + "".join(f"  {x:.4f}" for x in v))
        for t, x, z in (("model, ours - curve, differ", "model|ours|2", "curve|disagree|2"),
                        ("model, ours - model, random", "model|ours|2", "model|random|2"),
                        ("model, ours - model, differ", "model|ours|2", "model|disagree|2"),
                        ("no checks: model - curve", "model|ours|0", "curve|ours|0")):  # fmt: skip
            d = np.array([r[x] - r[z] for r in rs])
            e = 1.96 * d.std(ddof=1) / len(d) ** 0.5
            print(f"  {t}: {d.mean():+.4f} [{d.mean() - e:+.4f}, {d.mean() + e:+.4f}]")
    (a.out / "checked_sim.json").write_text(json.dumps(rows), "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
