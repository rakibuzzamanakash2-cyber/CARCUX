"""The shared-source model on SYNTHETIC claims."""

import itertools

import numpy as np
import pytest

from carcux_fusion import arastance as ar
from carcux_fusion import shared_source as ss


def test_likelihood_matches_enumeration():
    rng = np.random.default_rng(0)
    c = ss.world(rng, 25, 0.8, 0.6, outlets=4)
    m = ss.SharedSource().fit(c)
    m.x = m.x + rng.normal(0, 0.4, len(m.x))
    rate, dev = m.x[:2], m.x[2:-2].reshape(-1, 2)
    phi, psi = ar._sig(m.x[-2]), ar._sig(m.x[-1])
    e = ar.NOISE

    def seen(s, side):
        return 1 - e if s == side else e

    for y in (0, 1):
        got = m._ll(m.x, m._rows(c, [y] * len(c)))
        for i, claim in enumerate(c):
            p, total = ar._sig(rate[y]), 0.0
            for source in (0, 1):
                part = p if source else 1 - p
                by = itertools.groupby(claim.articles, key=lambda a: a.story)
                for _, arts in by:
                    arts = [(ar.FIRM[a.stance], ar._sig(rate[y] + dev[m.outlets[a.outlet], y]))
                            for a in arts]  # fmt: skip
                    own = [e + (1 - 2 * e) * (q if s else 1 - q) for s, q in arts]
                    if len(arts) == 1:
                        part *= psi * seen(arts[0][0], source) + (1 - psi) * own[0]
                        continue
                    story = 0.0
                    for origin in (0, 1):
                        w = psi * (origin == source) + (1 - psi) * (p if origin else 1 - p)
                        for (s, _), t in zip(arts, own, strict=True):
                            w *= phi * seen(s, origin) + (1 - phi) * t
                        story += w
                    part *= story
                total += part
            assert abs(got[i] - np.log(total)) < 1e-9


@pytest.mark.parametrize("stories,source", [(True, True), (False, True), (True, False)])
def test_gradient_matches_differences(stories, source):
    rng = np.random.default_rng(1)
    c = ss.world(rng, 40, 0.8, 0.5, outlets=5)
    m = ss.SharedSource(stories, source).fit(c)
    rows, x = m._rows(c, [k.y for k in c]), m.x + rng.normal(0, 0.3, len(m.x))
    g = m._ll(x, rows, grad=True)[1]
    for i in range(len(x)):
        d = np.eye(len(x))[i] * 1e-5
        assert abs((m._ll(x + d, rows).sum() - m._ll(x - d, rows).sum()) / 2e-5 - g[i]) < 1e-4


def test_without_the_source_it_is_the_forest_of_v13():
    c = ss.world(np.random.default_rng(2), 150, 0.9, 0.5)
    m, f = ss.SharedSource(True, False).fit(c), ar.Forest().fit(c)
    x = np.r_[f.x, ss.OFF]  # the same parameters, source switched off
    assert np.abs(m._ll(x, m._rows(c, [k.y for k in c])).sum()
                  - f._ll(f.x, f._rows(c, [k.y for k in c])).sum()) < 1e-6  # fmt: skip


def test_it_finds_a_shared_source_and_its_absence():
    for psi in (0.0, 0.8):
        m = ss.SharedSource().fit(ss.world(np.random.default_rng(3), 1500, 0.9, psi))
        assert abs(m.phi - 0.9) < 0.1 and abs(m.psi - psi) < 0.15


def test_loading_emergent(tmp_path):
    head = "claimId,claimHeadline,claimTruthiness,articleId,articleUrl,articleVersion,"
    head += "articleHeadline,articleStance,articleHeadlineStance,articleBody"
    text = "the same words in both articles " * 5
    rows = [f"c1,C,true,a1,http://www.x.com/1,1,H1,observing,for,{text}",
            f"c1,C,true,a1,http://www.x.com/1,2,H1,for,against,{text}",
            f"c1,C,true,a2,http://y.com/1,1,H2,against,for,{text}",
            "c1,C,true,a3,http://z.com/1,1,Else,,,other",
            "c2,D,unknown,a4,http://z.com/1,1,H,for,for,other"]  # fmt: skip
    (tmp_path / "e.csv").write_text("\n".join([head, *rows]), "utf-8")
    (c,) = ss.load_emergent(tmp_path / "e.csv")
    assert c.y == 1 and [a.stance for a in c.articles] == ["Agree", "Disagree", "Unrelated"]
    assert [a.outlet for a in c.articles] == ["x.com", "y.com", "z.com"]
    assert c.articles[0].story == c.articles[1].story != c.articles[2].story
    (f,) = ss.load_emergent(tmp_path / "e.csv", version="first", column="articleHeadlineStance")
    assert [a.stance for a in f.articles[:2]] == ["Agree", "Agree"]


def test_the_tempered_rival_softens_overconfident_claims():
    rng = np.random.default_rng(5)
    train, test = ss.world(rng, 300, 0.9, 0.8), ss.world(rng, 800, 0.9, 0.8)
    y = np.array([c.y for c in test])
    plain = ss.logloss(y, ss.MODELS["independent"]().fit(train).predict(test)).mean()
    m = ss.Tempered().fit(train)
    assert m.v[0] < 1 and ss.logloss(y, m.predict(test)).mean() < plain
