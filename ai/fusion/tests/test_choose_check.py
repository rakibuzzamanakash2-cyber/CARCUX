import numpy as np

from carcux_fusion import choose_check as cc
from carcux_fusion.reader_test import Item


def made_up(rng, n=300):
    out = []
    for i in range(n):
        y = int(rng.random() < 0.5)
        z = np.where(rng.random(8) < (0.75 if y else 0.35), 0, 2)
        rd = np.where(rng.random((8, 2)) < 0.25, 2 - z[:, None], z[:, None])
        z[1], rd[1] = z[0], rd[0]  # the second article copies the first
        out.append(Item(str(i), "", y, z, [(1, 0, 1)], rd))
    return out


def test_gain_is_zero_without_effect_and_small_for_a_checked_copy():
    claims = made_up(np.random.default_rng(0))
    ch = cc.Chooser().fit(claims, np.random.default_rng(1), 3)
    c, known = claims[0], np.full(8, -1)
    assert (ch.gains(c, known) >= 0).all()
    known[0] = c.z[0]
    g, fresh = ch.gains(c, known), c.rd[:, 0] != c.rd[:, 1]
    assert g[0] == -np.inf
    if fresh.any():
        assert g[1] < g[fresh].max()
    ch.after[1].v = np.array([0.3, 0, 0, 0])
    assert np.allclose(ch.gains(c, np.full(8, -1)), 0)


def test_our_checks_beat_random_ones_on_made_up_claims():
    rng = np.random.default_rng(2)
    a, b = made_up(rng, 500), made_up(rng, 1500)
    ch, y, loss = cc.Chooser().fit(a, rng, 2), np.array([c.y for c in b]), {}
    for how in ("ours", "random"):
        ka, kb = cc.spend(ch, a, 2, how, rng), cc.spend(ch, b, 2, how, rng)
        v = cc.Verdict().fit(a, ka[2])
        p = np.array([v.prob(c, k) for c, k in zip(b, kb[2], strict=True)])
        loss[how] = cc.ss.logloss(y, p).mean()
    assert loss["ours"] < loss["random"]


def test_every_check_is_new_and_true():
    claims = made_up(np.random.default_rng(3), 40)
    ch = cc.Chooser().fit(claims, np.random.default_rng(1))
    for how in cc.WAYS:
        steps = cc.spend(ch, claims, 5, how, np.random.default_rng(2))
        for n, step in enumerate(steps):
            for c, k in zip(claims, step, strict=True):
                assert (k >= 0).sum() == n and (k[k >= 0] == c.z[k >= 0]).all()
