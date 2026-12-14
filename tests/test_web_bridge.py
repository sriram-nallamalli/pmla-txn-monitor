"""The browser app calls web/bridge.py; check it gives the same results as the CLI."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "web"))
import bridge  # noqa: E402


def test_default_run_matches_readme():
    r = json.loads(bridge.run_synthetic(400, 42, "{}", "null"))
    assert len(r["alerts"]) == 77
    assert len(r["queue"]) == 54
    assert r["evaluation"]["recall"] == 1.0


def test_csv_round_trip_gives_identical_alerts():
    r1 = json.loads(bridge.run_synthetic(300, 7, "{}", "null"))
    texts = {n: bridge.export(n) for n in bridge.TABLES}
    r2 = json.loads(bridge.run_uploaded(json.dumps(texts), "{}", "null"))
    key = lambda r: [(a["client_id"], a["scenario"], a["severity"]) for a in r["alerts"]]
    assert key(r1) == key(r2)


def test_thresholds_and_scenario_switches_apply():
    json.loads(bridge.run_synthetic(400, 42, "{}", "null"))
    loose = json.loads(bridge.rerun(json.dumps({"income_ratio": 0.1}), "null"))
    assert len(loose["alerts"]) > 77
    only = json.loads(bridge.rerun("{}", json.dumps(["S02"])))
    assert {a["scenario"] for a in only["alerts"]} == {"S02"}


def test_case_file_has_flow_and_markdown():
    r = json.loads(bridge.run_synthetic(400, 42, "{}", "null"))
    c = json.loads(bridge.case(r["queue"][0]["client_id"]))
    assert c["flow"] and c["markdown"].startswith("# Case file")
