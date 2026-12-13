import runpy
from pathlib import Path


def test_offline_evaluation_exercises_contracts_and_discloses_semantic_blind_spot(monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("offline evaluation attempted a network request")

    monkeypatch.setattr("socket.create_connection", no_network)
    runner = runpy.run_path(str(Path(__file__).parents[1] / "examples" / "evaluate_research.py"))
    result = runner["run_evaluation"]()
    assert result["passed"] == result["total"] == 8
    control = next(case for case in result["cases"] if case["case"] == "semantic_negative_control")
    assert control["known_false_answer_negative_control"]
    assert control["citation_identifier_checks_passed"]
    assert control["quote_spans_match_snapshots"]
    ablated = runner["run_evaluation"](opening_only=True)
    assert ablated["passed"] == 7
    assert [case["case"] for case in ablated["cases"] if not case["contract_passed"]] == ["late_evidence"]
