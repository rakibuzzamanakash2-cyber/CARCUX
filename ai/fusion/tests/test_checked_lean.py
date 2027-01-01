import itertools

import numpy as np

from carcux_fusion import checked_lean as cl
from carcux_fusion import reader_test as rt
from carcux_fusion.j24sim.world import draw_claims, new_params


def _model(**kw):
    rng = np.random.default_rng(1)
    w = new_params(rng, 0.5, 0.3)
    claims = draw_claims(rng, w, 60)
    return cl.Checked(**kw).fit(claims, [c.links for c in claims]), claims


def test_the_verdict_averages_over_what_a_check_could_say():
    m, claims = _model()
    c = claims[0]
    a, lw = m._args(c.links, c.rd)
    none = cl.nothing(c)
    whole = np.exp(m._post(cl._joint(*a, none, lw)))
    parts = np.exp(m._post(cl._each(*a, none, lw)))
    assert np.allclose(parts.sum(1), whole[None], rtol=1e-8)
    g = m.gains(c.links, c.rd)
    assert (g >= -1e-12).all() and m.choose(c.links, c.rd) == g.argmax()


def test_the_gain_is_the_expected_drop_in_log_loss():
    m, claims = _model()
    c = claims[1]
    a, lw = m._args(c.links, c.rd)
    joint = np.exp(m._post(cl._each(*a, cl.nothing(c), lw)))[3]
    joint /= joint.sum()

    def h(p):
        return -(p * np.log(p)).sum()

    after = sum(joint[k].sum() * h(joint[k] / joint[k].sum()) for k in range(5))
    assert np.isclose(h(joint.sum(0)) - after, m.gains(c.links, c.rd)[3])


def test_stance_likelihood_sums_to_one():
    f = cl.forest([(1, 0, 1), (2, 0, 2)], 3, 0.8, 0.9)
    th = np.repeat(np.array([[0.4, 0.2, 0.2, 0.1, 0.1]]), f.n, 0)
    tot = 0.0
    for z in itertools.product(range(5), repeat=3):
        v = np.r_[z, np.full(f.n - 3, -1)]
        tot += np.exp(cl._stances(f.par, f.phi, f.order, th, v))
    assert np.isclose(tot, 1)


def test_checks_use_true_stances_and_stop_when_nothing_is_left():
    m, claims = _model()
    for how in rt.WAYS:
        c = claims[:2]
        steps = cl.check(m, c, [x.links for x in c], 11, how, np.random.default_rng(0))
        assert [(s[0] >= 0).sum() for s in steps] == [*range(11), 10]
        assert (steps[-1][0] == c[0].z).all()


def test_items_link_copies_to_the_first_of_their_story():
    arts = [rt.ar.Article("o", s, "t", "x", story=k)
            for s, k in (("Agree", 0), ("Disagree", 1), ("Agree", 0))]  # fmt: skip
    (it,), _ = rt.items([rt.ar.Claim("a", "a", 1, arts), rt.ar.Claim("b", "b", 1, arts[:2])])
    assert it.links == [(2, 0, 1)] and it.z.tolist() == [0, 2, 0]
