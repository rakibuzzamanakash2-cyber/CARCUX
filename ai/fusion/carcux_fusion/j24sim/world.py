"""Made-up claims with known truth, ancestry, stances, traps and readings."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

K = 5
RHO = 0.284  # share of true claims, near J24's 89 of 311
STANCE = np.array([[0.45, 0.20, 0.35], [0.80, 0.12, 0.08]])  # repeats, questions, corrects
PULL = np.array([0.3, 0.1, 0.1, 0.4, 0.1])  # which label a trap pulls toward
PHI = (0.92, 0.80)  # stance kept by a derived version, and under a shared origin
COPY = {"j24": (0.12, 0.10), "heavy": (0.35, 0.25)}  # chance of a parent / a shared origin
LINKS = {  # missed, false
    "high": (0.05, 0.01),
    "moderate": (0.30, 0.05),
    "poor": (0.60, 0.10),
    "missing": (0.60, 0.01),
}


def profile(repeats, silent=(0.25, 0.30)):
    """Stance probabilities from a (repeats, questions, corrects) mix plus mentions and
    unrelated."""
    talk = (1 - silent[0]) * (1 - silent[1])
    return np.r_[np.asarray(repeats) * talk, silent[0], (1 - silent[0]) * silent[1]]


@dataclass
class Params:
    """One simulated world: outlets, models and traps."""

    tc: float
    tm: float
    psi: np.ndarray  # models x 5 x 5
    outlets: np.ndarray  # outlets x 2 x 5
    popular: np.ndarray
    qc: np.ndarray
    qm: np.ndarray
    lc: float = 0.75
    lm: float = 0.75
    family: float = 0.0  # chance that a model's fresh trap copies its family partner's
    shared: tuple = field(default=(0.10, 0.20))  # silent shares used for hidden origins


def new_params(rng, tc, tm, models=2, family=0.0, ec=0.25, em=0.20,
               one_label=False) -> Params:  # fmt: skip
    psi = np.empty((models, K, K))
    for m in range(models):
        acc = rng.uniform(0.82, 0.92)
        for z in range(K):
            rest = rng.dirichlet(np.full(K - 1, 3.0)) * (1 - acc)
            psi[m, z] = np.insert(rest, z, acc)
    out = np.array([[profile(rng.dirichlet(STANCE[y] * 12)) for y in (0, 1)] for _ in range(35)])
    pull = rng.dirichlet(PULL * 40)
    if one_label:  # both traps nearly always pull toward the same wrong reading
        pull = np.array([0.025, 0.025, 0.025, 0.90, 0.025])
    return Params(tc, tm, psi, out, rng.dirichlet(np.full(35, 1.2)),
                  np.r_[1 - ec, ec * pull], np.r_[1 - em, em * pull], family=family)  # fmt: skip


# ------------------------------------------------------------------ forests


def build(links, n=10, conf=1.0):
    """Forest from links (child, other, kind): kind 1 = derives from, 2 = shares an origin.
    Nodes n and above are hidden origins. Returns parents, relation kinds
    (0 = root) and how sure each link is."""
    par, kind, sure = [-1] * n, [0] * n, [1.0] * n

    def root(i):
        while par[i] >= 0:
            i = par[i]
        return i

    for j, i, k in sorted(links):
        if k == 1:
            if par[j] < 0 and root(i) != j:
                par[j], kind[j], sure[j] = i, 1, conf
            continue
        a, b = root(i), root(j)
        if a == b:
            continue
        if a < n and b < n:
            par += [-1]
            kind += [0]
            sure += [1.0]
            new = len(par) - 1
            par[a], kind[a], par[b], kind[b], sure[b] = new, 2, new, 2, conf
        else:
            top, low = (a, b) if a >= n else (b, a)
            par[low], kind[low], sure[low] = top, 2, conf
    return np.array(par), np.array(kind), np.array(sure)


def draw_links(rng, copying, n=10):
    pc, ph = COPY[copying]
    links = []
    for j in range(1, n):
        u = rng.random()
        if u < pc + ph:
            links.append((j, int(rng.integers(j)), 1 if u < pc else 2))
    return links


def noisy(rng, links, miss, false, n=10):
    """The links someone finds: some missed, some false."""
    kept = [x for x in links if rng.random() >= miss]
    have = {x[0] for x in kept}
    for j in range(1, n):
        if j not in have and rng.random() < false:
            kept.append((j, int(rng.integers(j)), 1 if rng.random() < 0.5 else 2))
    return kept


def precision(miss, false, copying):
    """The share of found links that are real."""
    hit = sum(COPY[copying]) * (1 - miss)
    return hit / (hit + (1 - hit) * false + 1e-12)


def plausible(rng, found, miss, false, copying, n=10):
    """One draw of the ancestry behind the links that were found."""
    rate, real = sum(COPY[copying]), precision(miss, false, copying)
    kept = [x for x in found if rng.random() < real]
    have = {x[0] for x in kept}
    add = rate * miss / (1 - rate * (1 - miss))
    for j in range(1, n):
        if j not in have and rng.random() < add:
            kept.append((j, int(rng.integers(j)), 1 if rng.random() < 0.55 else 2))
    return kept


def order_of(par):
    kids = [[] for _ in par]
    for i, p in enumerate(par):
        if p >= 0:
            kids[p].append(i)
    todo, out = [i for i, p in enumerate(par) if p < 0], []
    while todo:
        a = todo.pop()
        out.append(a)
        todo += kids[a]
    return np.array(out)


@dataclass
class Forest:
    par: np.ndarray
    phi: np.ndarray  # n x 2: stance kept, link sure
    order: np.ndarray

    @property
    def n(self):
        return len(self.par)


def forest(links, phi=PHI, conf=1.0) -> Forest:
    par, kind, sure = build(links, conf=conf)
    keep = np.array([0.0 if k == 0 else phi[k - 1] for k in kind])
    return Forest(par, np.c_[keep, sure], order_of(par))


# ------------------------------------------------------------------ claims


@dataclass
class Claim:
    y: int
    links: list
    outlet: np.ndarray
    z: np.ndarray
    rd: np.ndarray  # 10 x models


def hidden_profile(y):
    return profile(STANCE[y], (0.10, 0.20))


def draw_claims(rng, w: Params, n, copying="j24") -> list[Claim]:
    ys = (np.arange(n) < round(n * RHO)).astype(int)
    rng.shuffle(ys)
    models, claims = len(w.psi), []
    for y in ys:
        links = draw_links(rng, copying)
        f = forest(links)
        out = rng.choice(len(w.popular), 10, p=w.popular)
        z, c, u = np.zeros(f.n, int), np.zeros(f.n, int), np.zeros((f.n, models), int)
        for a in f.order:
            p = f.par[a]
            th = w.outlets[out[a], y] if a < 10 else hidden_profile(y)
            z[a] = z[p] if p >= 0 and rng.random() < f.phi[a, 0] else rng.choice(K, p=th)
            c[a] = c[p] if p >= 0 and rng.random() < w.tc else rng.choice(6, p=w.qc)
            for m in range(models):
                if p >= 0 and rng.random() < w.tm:
                    u[a, m] = u[p, m]
                elif m % 2 and rng.random() < w.family:
                    u[a, m] = u[a, m - 1]
                else:
                    u[a, m] = rng.choice(6, p=w.qm)
        rd = np.empty((10, models), int)
        for a in range(10):
            for m in range(models):
                if c[a] and rng.random() < w.lc:
                    rd[a, m] = c[a] - 1
                elif u[a, m] and rng.random() < w.lm:
                    rd[a, m] = u[a, m] - 1
                else:
                    rd[a, m] = rng.choice(K, p=w.psi[m, z[a]])
        claims.append(Claim(int(y), links, out, z[:10], rd))
    return claims
