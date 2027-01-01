import itertools
import json

import numpy as np
from test_choose_check import made_up

from carcux_fusion import budget as bg


def test_largest_gain_first_is_best_when_gains_never_rise():
    rng = np.random.default_rng(0)
    for _ in range(50):
        gains = [np.sort(rng.random(3))[::-1] for _ in range(3)]
        for b in range(1, 7):
            best = max(sum(g[:n].sum() for g, n in zip(gains, ns, strict=True))
                       for ns in itertools.product(range(4), repeat=3) if sum(ns) == b)  # fmt: skip
            at, got = [0, 0, 0], 0.0
            for _ in range(b):
                i = max((i for i in range(3) if at[i] < 3), key=lambda i: gains[i][at[i]])
                got += gains[i][at[i]]
                at[i] += 1
            assert np.isclose(got, best)


def test_every_way_spends_the_same_budget_on_true_answers():
    claims = made_up(np.random.default_rng(1), 60)
    plan = bg.Planner().fit(claims, np.random.default_rng(2))
    for how in bg.WAYS:
        for r, known in zip(
            bg.RATES, bg.share_out(how, plan, claims, np.random.default_rng(3)), strict=True
        ):
            assert sum((k >= 0).sum() for k in known) == round(r * 60)
            assert all((k[k >= 0] == c.z[k >= 0]).all() for c, k in zip(claims, known, strict=True))
            if how.startswith("equal"):
                n = [(k >= 0).sum() for k in known]
                assert max(n) - min(n) <= 1


def test_our_way_beats_random_on_made_up_claims_and_wrong_answers_are_wrong():
    rng = np.random.default_rng(4)
    a, b = made_up(rng, 400), made_up(rng, 1200)
    plan, y, loss = bg.Planner().fit(a, rng), np.array([c.y for c in b]), {}
    for how in (bg.OURS, "random"):
        v = bg.Verdict().fit(a, bg.share_out(how, plan, a, rng, (1.0,))[0])
        k = bg.share_out(how, plan, b, rng, (1.0,))[0]
        loss[how] = bg.ss.logloss(y, np.array([v.prob(*x) for x in zip(b, k, strict=True)])).mean()
    assert loss[bg.OURS] < loss["random"]
    bad = bg.share_out("random", plan, b, rng, (1.0,), wrong=0.3)[0]
    share = np.concatenate([(k != c.z)[k >= 0] for c, k in zip(b, bad, strict=True)]).mean()
    assert 0.25 < share < 0.35


def test_loading_climate(tmp_path):
    ev = [{"article": "A", "evidence_label": s, "evidence": t}
          for s, t in (("SUPPORTS", "x"), ("REFUTES", "y"), ("NOT_ENOUGH_INFO", "x"))]  # fmt: skip
    rows = [{"claim_id": str(i), "claim": "c", "claim_label": s, "evidences": ev}
            for i, s in enumerate(("SUPPORTS", "REFUTES", "DISPUTED"))]  # fmt: skip
    (tmp_path / "c.jsonl").write_text("\n".join(map(json.dumps, rows)), "utf-8")
    a, b = bg.load_climate(tmp_path / "c.jsonl")
    assert (a.y, b.y) == (1, 0) and [x.stance for x in a.articles] == [
        "Agree", "Disagree", "Discuss"]  # fmt: skip
    assert [x.story for x in a.articles] == [0, 1, 0]
