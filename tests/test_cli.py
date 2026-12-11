import json

import pytest
from conftest import FakeLLM, extraction, make_hit, make_page

from sleuth import cli
from sleuth.agent import ResearchAgent


@pytest.mark.parametrize("strict,draft,repair,expected", [
    (True, "Answer [1].", "", 0),
    (True, "Invented [999].", "Still invented [999].", 3),
    (False, "Invented [999].", "Still invented [999].", 0),
])
def test_cli_saves_auditable_json_and_strict_exit_status(
    settings, monkeypatch, tmp_path, strict, draft, repair, expected,
):
    model = FakeLLM([json.dumps(["q"]), extraction(quote="The source states this fact."), draft, repair])
    monkeypatch.setattr(cli, "load_settings", lambda **kwargs: settings)
    monkeypatch.setattr(cli, "LLM", lambda config: model)
    monkeypatch.setattr(
        cli, "ResearchAgent",
        lambda llm, config, **kwargs: ResearchAgent(
            llm, config, **kwargs,
            search_fn=lambda q, k, s: [make_hit()],
            fetch_fn=lambda url: make_page(url=url, text="The source states this fact."),
        ),
    )
    output = tmp_path / "report.json"
    args = ["q", "--depth", "1", "--json", "--quiet", "--output", str(output)]
    if strict:
        args.append("--strict-citations")
    assert cli.main(args) == expected
    report = json.loads(output.read_text())
    assert report["citation_audit"]["passed"] == (draft == "Answer [1].")
    assert report["sources"][0]["quotes"][0]["text"] == "The source states this fact."
    assert report["sources"][0]["content_sha256"]
    assert report["diagnostics"]["llm_calls"] == (3 if draft == "Answer [1]." else 4)
