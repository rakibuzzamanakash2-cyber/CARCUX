import numpy as np

from carcux_fusion import claim_lean as cl
from carcux_fusion import shared_source as ss


def test_gradient_and_the_model_without_a_lean():
    claims = ss.world(np.random.default_rng(0), 25, 0.9, 0.5)
    m, old = cl.ClaimLean(), ss.SharedSource(True, False)
    names = sorted({a.outlet for c in claims for a in c.articles})
    m.outlets = old.outlets = {n: i for i, n in enumerate(names)}
    rows = m._rows(claims, [c.y for c in claims])
    x = np.random.default_rng(1).normal(0, 0.5, 4 + 2 * len(names))
    _, g = m._ll(x, rows, grad=True)
    num = [(m._ll(x + e, rows).sum() - m._ll(x - e, rows).sum()) / 2e-5
           for e in np.eye(len(x)) * 1e-5]  # fmt: skip
    assert np.abs(g - num).max() < 1e-5
    x[-1] = ss.OFF  # no lean here, no shared source there
    assert np.allclose(m._ll(x, rows), old._ll(x, rows))


def test_a_very_long_story_does_not_underflow():
    arts = [cl.Article("x", "Agree", "", "", story=0) for _ in range(2000)]
    claims = [cl.Claim("a", "a", 1, arts), cl.Claim("b", "b", 0, arts[:3])]
    for m in (cl.ClaimLean(), ss.SharedSource()):
        m.outlets = {}
        ll, g = m._ll(np.array([-1.0, 1.0, -3.0, 1.0]), m._rows(claims, [1, 0]), grad=True)
        assert np.isfinite(ll).all() and np.isfinite(g).all()


def test_the_lean_is_learned_and_evidence_levels_off():
    rng = np.random.default_rng(3)
    none, lean = (cl.ClaimLean().fit(cl.leaning(rng, 400, s)) for s in (0, 2))
    assert none.sigma < 0.7 and 1.3 < lean.sigma < 2.8

    def odds(m, n):
        arts = [cl.Article("x", "Agree", "", "", story=i) for i in range(n)]
        p = m.predict([cl.Claim("a", "a", 0, arts)])[0]
        return np.log(p / (1 - p))

    assert odds(lean, 40) - odds(lean, 20) < 0.6 * (odds(none, 40) - odds(none, 20))


def test_loading_covid(tmp_path):
    news = tmp_path / "news"
    news.mkdir()
    (news / "news.csv").write_text("3,F,Claim one,3\n4,T,Claim two,3\n5,U,Claim three,3\n", "utf-8")
    (news / "rumor0003.csv").write_text(
        "dates,website,stance\n1,https://www.a.com/x/same-words-in-this-title,suppport\n"
        "1,https://b.org/same-words-in-this-title-1,deny\n1,https://www.snopes.com/z,deny\n"
        "1,https://c.com/fact-check/z,deny\n1,https://d.com/q,comment\n", "utf-8")  # fmt: skip
    (news / "rumor0004.csv").write_text("dates,website,\n1,https://e.com/a,support\n", "utf-8")
    (news / "rumor0005.csv").write_text("dates,website,\n1,https://e.com/a,support\n", "utf-8")
    a, b = cl.load_covid(tmp_path)
    assert (a.y, b.y) == (0, 1) and [x.stance for x in a.articles] == ["Agree", "Disagree"]
    assert a.articles[0].story == a.articles[1].story and a.articles[0].outlet == "a.com"
    assert len(cl.load_covid(tmp_path, checkers=True)[0].articles) == 4


def test_short_urls_are_read_but_show_no_copy(tmp_path):
    (tmp_path / "news").mkdir()
    (tmp_path / "news/news.csv").write_text("3,F,Claim one,3\n", "utf-8")
    (tmp_path / "news/rumor0003.csv").write_text(
        "dates,website,stance\n1,https://a.com/the-news,support\n"
        "1,https://b.org/the-news,comment\n", "utf-8")  # fmt: skip
    (c,) = cl.load_covid(tmp_path, every=True)
    assert [a.title for a in c.articles] == ["the news"] * 2
    assert c.articles[0].story != c.articles[1].story


def test_alike_claims_share_a_group():
    c = [cl.Claim(str(i), t, 0) for i, t in enumerate(("a b c d e", "x y z", "a b c d f"))]
    g = cl.alike(c)
    assert g[0] == g[2] != g[1]


def test_the_outlet_spread_is_learned():
    claims = cl.leaning(np.random.default_rng(4), 250, 2)  # all outlets alike here
    assert cl.Learned(cl.ClaimLean).fit(claims).spread < 1
