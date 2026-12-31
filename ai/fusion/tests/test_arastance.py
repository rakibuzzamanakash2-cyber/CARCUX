"""The AraStance preview on SYNTHETIC claims."""

import json

import numpy as np

from carcux_fusion import arastance as ar


def world(rng, n=400, phi=0.9, copies=True):
    """Claims whose stories are copied; an outlet repeats what its story's origin said."""
    out = []
    for i in range(n):
        y, arts = int(rng.random() < 0.4), []
        rate = 0.85 if y else 0.35
        for s in range(3):
            size = int(rng.integers(1, 6)) if copies else 1
            origin = rng.random() < rate
            for _ in range(size):
                side = origin if size > 1 and rng.random() < phi else rng.random() < rate
                side ^= rng.random() < ar.NOISE  # human labels are not perfect
                arts.append(ar.Article(f"o{rng.integers(12)}", "Agree" if side else "Disagree",
                                       "", "", story=s))  # fmt: skip
        out.append(ar.Claim(str(i), "SYNTHETIC", y, arts))
    return out


def test_gradient_matches_differences():
    rng = np.random.default_rng(0)
    c = world(rng, 30)
    m = ar.Forest().fit(c)
    rows = m._rows(c, [x.y for x in c])
    x = m.x + rng.normal(0, 0.3, len(m.x))
    g = m._ll(x, rows, grad=True)[1]
    for i in range(len(x)):
        e = np.eye(len(x))[i] * 1e-5
        num = (m._ll(x + e, rows).sum() - m._ll(x - e, rows).sum()) / 2e-5
        assert abs(num - g[i]) < 1e-4


def test_copying_is_learned_and_helps_when_it_is_there():
    rng = np.random.default_rng(1)
    rep = ar.evaluate(world(rng, 1500), repeats=1, log=lambda *_: None)
    assert 0.8 < rep["phi"] < 0.98
    assert rep["forest_minus"]["forest, articles independent"]["all"][2] < 0
    assert rep["error_repeats"]["difference"][1] > 0


def test_without_copies_both_forests_agree():
    c = world(np.random.default_rng(2), 80, copies=False)
    a, b = ar.Forest().fit(c).predict(c), ar.Forest(False).fit(c).predict(c)
    assert np.abs(a - b).max() < 1e-3


def _folder(tmp_path):
    same = "one two three four five six seven eight nine ten " * 8
    row = {"claim": "SECRET", "claim_url": "http://ara.reuters.com/x",
           "article_url": ["https://www.a.com/1", "https://b.com/2", "http://ara.reuters.com/z",
                           "http://c.com/3"],
           "stance": ["Agree", "Agree", "Agree", "Disagree"],
           "article_title": ["t1", "u2", "v3", "w4"],
           "article": [[same], [same + "more"], ["x"], ["completely other words"]]}  # fmt: skip
    for p in ("train", "dev", "test"):
        (tmp_path / f"{p}.jsonl").write_text(json.dumps(row) + "\n", "utf-8")
    return tmp_path


def test_loading_drops_the_claims_own_sites_and_finds_copies(tmp_path):
    c = ar.load(_folder(tmp_path))[0]
    assert c.y == 1 and [a.outlet for a in c.articles] == ["a.com", "b.com", "c.com"]
    assert c.articles[0].story == c.articles[1].story != c.articles[2].story
    assert len(ar.load(tmp_path, drop_origins=False)[0].articles) == 4


def test_reading_saves_resumes_and_is_measured(tmp_path, monkeypatch):
    claims = ar.load(_folder(tmp_path))
    monkeypatch.setattr(ar, "ask", lambda *_: "Unrelated.")
    out = tmp_path / "out"
    out.mkdir()
    assert ar.read(claims, out, "m:1", "") == 9 and ar.read(claims, out, "m:1", "") == 0
    assert "SECRET" not in (out / "read_m_1.jsonl").read_text("utf-8")
    assert ar.parse("**Disagree**") == "Disagree" and ar.parse("no idea") is None
    rep = ar.recur(claims, out, {"m:1": "f"}, log=lambda *_: None)
    assert rep["accuracy"]["m:1"] == 0 and rep["answered"]["m:1"] == 1


def test_the_exploratory_view_runs():
    rep = ar.explore(world(np.random.default_rng(3), 60), repeats=1, log=lambda *_: None)
    assert rep["independent"]["brier_minus_independent"] == [0, 0, 0]
    assert sum(rep["claims_with_two_or_more_sides_taken"].values()) == 60
