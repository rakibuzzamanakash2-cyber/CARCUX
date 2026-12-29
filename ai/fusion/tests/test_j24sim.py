"""The Paper 1 simulations: exact inference against full enumeration, the audit's sampling
design against full enumeration, and a tiny run that stops and resumes."""

import itertools
import json

import numpy as np
import pytest

pytest.importorskip("numba")

from carcux_fusion.j24sim import (  # noqa: E402
    agent,
    audit,
    belief,
    engine,
    recurrence,
    stages,
    world,
)
from carcux_fusion.j24sim.__main__ import main  # noqa: E402
from carcux_fusion.j24sim.summary import summary  # noqa: E402


def test_message_passing_matches_enumeration():
    rng = np.random.default_rng(3)
    w = world.new_params(rng, 0.0, 0.0)
    f = engine.factors(w.psi, 0.7, 0.6)
    states = np.array(list(itertools.product(range(5), range(6), range(6), range(6))))
    par, order = np.array([-1, 0, 1]), np.array([0, 1, 2])
    phi = np.array([[0.0, 1.0], [0.9, 0.7], [0.8, 1.0]])  # the second link may be wrong
    th, rd, tc, tm = rng.dirichlet(np.ones(5), 3), rng.integers(0, 5, (3, 2)), 0.35, 0.8
    b = np.ones((3, engine.S))
    for a in range(3):
        for m in (0, 1):
            engine.times_reading(b[a], f, m, rd[a, m])
    ev = b.copy()
    got = engine.upward(3, par, phi, order, th, tc, tm, w.qc, w.qm, b, np.ones(3, bool))

    def move(a):
        t = np.ones((engine.S, engine.S))
        for k, (keep, q) in enumerate(((phi[a, 0], th[a]), (tc, w.qc), (tm, w.qm), (tm, w.qm))):
            t *= keep * (states[:, None, k] == states[None, :, k]) + (1 - keep) * q[states[:, k]]
        return phi[a, 1] * t + (1 - phi[a, 1]) * fresh(a)[None]

    def fresh(a):
        return th[a][states[:, 0]] * w.qc[states[:, 1]] * w.qm[states[:, 2]] * w.qm[states[:, 3]]

    root = fresh(0)
    want = root @ (ev[0] * (move(1) @ (ev[1] * (move(2) @ ev[2]))))
    assert abs(got - np.log(want)) < 1e-9


def test_posterior_draws_match_the_posterior():
    rng = np.random.default_rng(5)
    w = world.new_params(rng, 0.6, 0.6)
    f = engine.factors(w.psi, w.lc, w.lm)
    par, phi, order = np.array([-1, 0]), np.array([[0.0, 1.0], [0.9, 0.8]]), np.array([0, 1])
    th = np.tile(world.hidden_profile(1), (2, 1))
    b, act = np.ones((2, engine.S)), np.array([False, True])  # only the copy is read
    engine.times_reading(b[1], f, 0, 2)
    engine.upward(2, par, phi, order, th, w.tc, w.tm, w.qc, w.qm, b, act)
    prior = np.einsum("a,b,c,d->abcd", th[0], w.qc, w.qm, w.qm).ravel()
    want = (prior * b[0] / (prior * b[0]).sum()).reshape(5, -1).sum(1)
    out, hits = np.empty((2, 4), int), np.zeros(5)
    for _ in range(20000):
        engine.downward(2, par, phi, order, th, w.tc, w.tm, w.qc, w.qm, b, act, out)
        hits[out[0, 0]] += 1
    assert np.abs(hits / 20000 - want).max() < 0.02


def test_folding_the_model_trap_changes_nothing_without_dependence():
    rng = np.random.default_rng(1)
    w = world.new_params(rng, 0.5, 0.0)
    full, content = belief.truth(w), belief.fold_model(belief.truth(w))
    for c in world.draw_claims(rng, w, 5, "heavy"):
        g = full.forest(c.links)
        a = belief.prob_true(full, full.table(), g, c.outlet, c.rd)
        assert abs(a - belief.prob_true(content, content.table(), g, c.outlet, c.rd)) < 1e-9


def test_forests_have_no_cycles():
    rng = np.random.default_rng(2)
    for _ in range(3000):
        links = world.noisy(rng, world.draw_links(rng, "heavy"), 0.3, 0.3)
        f = world.forest(links)
        assert sorted(f.order) == list(range(f.n))


def test_joint_inclusion_matches_enumeration():
    w, n = np.array([0.3, 1.2, 0.7, 2.0, 0.5, 0.9]), 3
    sets = list(itertools.combinations(range(6), n))
    pr = np.array([np.prod(w[list(s)]) for s in sets])
    want = np.zeros((6, 6))
    for s, q in zip(sets, pr / pr.sum(), strict=True):
        want[np.ix_(s, s)] += q
    assert np.abs(audit.joint(w, n)[1] - want).max() < 1e-12


def test_the_audit_design_keeps_its_probabilities_and_size():
    rng = np.random.default_rng(4)
    pi = audit.allocate(rng.exponential(size=60), 15)
    assert abs(pi.sum() - 15) < 1e-6 and pi.min() > 0
    d = audit.Design(pi, 15)
    assert np.abs(d.p - pi).max() < 1e-6
    hits = np.zeros(60)
    for _ in range(4000):
        i = d.sample(rng)
        assert len(set(i)) == 15
        hits[i] += 1
    assert np.abs(hits / 4000 - pi).max() < 0.05


def test_the_agent_stays_in_budget_and_never_repeats_a_model():
    rng = np.random.default_rng(6)
    w = world.new_params(rng, 0.6, 0.6)
    game = agent.Game(budget=3.0, rolls=8)
    for i, c in enumerate(world.draw_claims(rng, w, 6)):
        for mode in (agent.BASE, agent.ARTICLES, agent.BOTH):
            p, cost, new, extra, rd = agent.play(belief.truth(w), c.links, c, game, mode, 2, 0, i)
            assert 0 <= p <= 1 and cost <= 3 + 1e-9
            assert (rd >= 0).sum() == new + extra and abs(new + 0.25 * extra - cost) < 1e-9
            assert np.all((rd == c.rd) | (rd == -1))
            assert mode != agent.ARTICLES or extra == 0


def test_a_run_saves_resumes_and_repeats(tmp_path, monkeypatch):
    monkeypatch.setitem(stages.C3, "tau 0.0", {"tau": 0.0, "originals": 60, "claims": 40})
    args = ["--out", str(tmp_path), "--stages", "c3", "--quick", "--workers", "1"]
    assert main(args) == 0
    path = tmp_path / "quick" / "rows.jsonl"
    first = path.read_text("utf-8").splitlines()
    assert len(first) == 2 * len(stages.C3)
    path.write_text("\n".join(first[:3]) + "\n" + first[3][:20], "utf-8")  # stopped mid-write
    assert main(args) == 0
    again = path.read_text("utf-8").splitlines()
    assert sorted(again) == sorted(first)
    assert json.loads(again[0])["stage"] == "c3"
    assert "Made-up data" in (tmp_path / "quick" / "summary.txt").read_text("utf-8")


def test_learning_finds_dependence_and_its_absence():
    rng = np.random.default_rng(8)
    for tau in (0.0, 0.8):
        w = world.new_params(rng, tau, tau)
        claims = world.draw_claims(rng, w, 218, "heavy")
        b = belief.fit(belief.Data(claims, [c.links for c in claims]))["belief"]
        assert abs(b.tc - tau) < 0.25 and abs(b.tm - tau) < 0.25


def test_a_rule_can_read_first_and_check_later():
    rng = np.random.default_rng(9)
    w = world.new_params(rng, 0.6, 0.6)
    game = agent.Game(budget=4.0, abstain=0.45)
    for i, c in enumerate(world.draw_claims(rng, w, 8)):
        # three articles, then the other model on those three; the 0.25 left buys nothing
        *_, new, extra, rd = agent.play(belief.truth(w), c.links, c, game, agent.BASE, 4, -1, i)
        assert (new, extra) == (3, 3) and ((rd >= 0).sum(1) == 2).sum() == 3


def test_no_claim_gives_more_than_two_originals():
    out = [recurrence.study(np.random.default_rng(i), 0.5) for i in range(5)]
    assert all(0 < x["switched"] < 1 and x["measured"] in (0.0, 1.0) for x in out)


def test_every_scenario_and_every_summary_line_runs():
    small = [t for t in stages.tasks("c1", 2) if t[1][0] in "GS"]
    small += [t for t in stages.tasks("c4", 2) if t[1] in ("base", "readers share errors")]
    text = summary([stages.run(t) for t in small])
    assert "smallest chance" in text and "any article" in text and "per unit" in text
