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
    assert plan.weights.shape == (4,) and (plan.weights >= 0).all()
    for how in bg.WAYS:
        rows, answers = bg.share_out(how, plan, claims, np.random.default_rng(3))
        for r, row, known in zip(bg.RATES, rows, answers, strict=True):
            assert sum((k >= 0).sum() for k in known) == row[:, -1].sum() == round(r * 60)
            assert all((k[k >= 0] == c.z[k >= 0]).all() for c, k in zip(claims, known, strict=True))
            if how.startswith("equal"):
                assert np.ptp(row[:, -1]) <= 1


def test_counts_and_gains_match_a_slow_calculation():
    claims = made_up(np.random.default_rng(5), 80)
    plan, c = bg.Planner().learn_curve(claims, np.random.default_rng(6)), claims[3]
    s = bg.State(c)
    s.put(0, c.z[0])
    done = s.known >= 0
    want = [(c.rd == 0).sum(), (c.rd == 2).sum(), (c.z[done] == 0).sum(), (c.z[done] == 2).sum(),
            (c.rd[done] == 0).sum(), (c.rd[done] == 2).sum(), 1]  # fmt: skip
    assert s.row.tolist() == want
    todo, g = plan.gains(s)
    for a, fast in zip(todo, g, strict=True):
        p, q = plan.answers(c, a, s.known, s.story), []
        for z in range(5):
            t = bg.State(c)
            t.put(0, c.z[0])
            t.put(a, z)
            q.append(float(plan.curve.prob(t.row)))
        q = np.clip(q, 1e-6, 1 - 1e-6)
        m = p @ q
        slow = p @ (q * np.log(q / m) + (1 - q) * np.log((1 - q) / (1 - m)))
        assert np.isclose(fast, slow)


def test_our_way_beats_random_on_made_up_claims_and_wrong_answers_are_wrong():
    rng = np.random.default_rng(4)
    a, b = made_up(rng, 400), made_up(rng, 1200)
    plan, y, loss = bg.Planner().fit(a, rng), np.array([c.y for c in b]), {}
    for how in (bg.OURS, "random"):
        v = bg.Curve().fit(bg.share_out(how, plan, a, rng, (1.0,))[0][0], [c.y for c in a])
        p = v.prob(bg.share_out(how, plan, b, rng, (1.0,))[0][0])
        loss[how] = bg.ss.logloss(y, p).mean()
    assert loss[bg.OURS] < loss["random"]
    bad = bg.share_out("random", plan, b, rng, (1.0,), wrong=0.3)[1][0]
    share = np.concatenate([(k != c.z)[k >= 0] for c, k in zip(b, bad, strict=True)]).mean()
    assert 0.25 < share < 0.35


def test_loading_bench_and_keeping_one_answer_together(tmp_path):
    (tmp_path / "subtasks").mkdir()

    def write(name, rows):
        (tmp_path / name).write_text("\n".join(map(json.dumps, rows)), "utf-8")

    write("factcheck-GPT-benchmark.jsonl", [{"s": {"x": ["A", "B"]}}, {"s": "C"}])
    write("subtasks/subtask3_claim_evidence_stance.jsonl",
          [{"claim": c, "evidence": f"{c}{i}", "stance": s} for c in "ABCD"
           for i, s in enumerate(("partially-support", "refute", "irrelevant"))])  # fmt: skip
    write("subtasks/subtask4_claim_factuality.jsonl",
          [{"claim": c, "label": s} for c, s in
           zip("ABCD", ("true", "false", "true", "not_enough_evidence"), strict=True)])  # fmt: skip
    claims, source = bg.load_bench(tmp_path)
    assert [c.y for c in claims] == [1, 0, 1] and source["A"] == source["B"] != source["C"]
    assert [a.stance for a in claims[0].articles] == ["Agree", "Disagree", "Unrelated"]
    assert bg.merge(np.array([0, 1, 2, 2]), ["x", "x", "y", "z"]).tolist() == [0, 0, 1, 1]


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
