"""The recount on SYNTHETIC claims: counts, the frozen split, and C3's pilot groups."""

import json

from carcux_data.j24.__main__ import main
from carcux_data.j24.fusion import split, truth_labels
from carcux_data.j24.recount import pilot_groups


def w(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")


def test_recount(tmp_path, capsys):
    claims = tmp_path / "claims.jsonl"
    rows = [{"claim_id": f"o{i}", "claim_group": f"g{i:03d}", "in_scope": "yes", "source": "ohchr",
             "ohchr_finding": "found", "claim": "SYNTHETIC SECRET"} for i in range(30)]  # fmt: skip
    rows += [{"claim_id": f"f{i}", "claim_group": f"g{i:03d}", "in_scope": "yes",
              "source": "rumorscanner", "verdict": "false"} for i in range(30, 100)]  # fmt: skip
    rows += [{"claim_id": "x", "in_scope": "no", "source": "ohchr", "ohchr_finding": "found"}]
    w(claims, rows)
    pairs = [{"claim_group": f"g{i:03d}", "url": f"u{i}{j}", "outlet": f"p{j}", "language": "bn"}
             for i in range(100) for j in range(3)]  # fmt: skip
    w(tmp_path / "matches" / "candidates.jsonl", pairs)
    copies = [{"claim_group": p["claim_group"], "is_copy": p["outlet"] == "p2"} for p in pairs]
    w(tmp_path / "matches" / "copies.jsonl", copies)
    assert main(["j24-recount", "--out", str(tmp_path), "--claims", str(claims)]) == 0
    rep = json.loads((tmp_path / "fusion" / "recount.json").read_text("utf-8"))
    got = {k: v["found"] for k, v in rep["checks"].items()}
    assert got["groups_with_truth"] == 100 and got["true"] == 30 and got["holdout_groups"] == 30
    assert got["copies"] == 100 and rep["groups_by_number_of_articles"] == {"3": 100}
    assert not rep["checks"]["true"]["same"]  # expected 89
    truth = truth_labels(claims)
    pilot = pilot_groups(truth)
    assert rep["c3_pilot_groups"] == pilot and len(pilot) == 40
    assert not set(pilot) & split(list(truth))  # never a holdout group
    assert rep["copies"]["in_c3_main_test_groups"] == 30  # 70 training groups less the pilot
    printed = capsys.readouterr().out
    assert "DIFFERENT" in printed and "SECRET" not in printed
