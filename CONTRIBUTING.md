# Contributing

Thanks for taking a look. Sleuth is meant to stay small and readable, so contributions
that keep it that way are the most welcome.

## Ground rules

- No third-party runtime dependencies. The standard library only. This is the whole point
  of the project — if something seems to need a package, open an issue first and let's talk
  about whether it belongs.
- Keep the code plain. Clear names over clever tricks.
- Add or update a test for anything you change. The suite must run offline.

## Getting set up

```bash
git clone https://github.com/DebasishMaji/sleuth
cd sleuth
pip install -e ".[dev]"
pytest -q
```

## Before you open a PR

```bash
python -m compileall sleuth
pytest -q
ruff check .
python -m examples.evaluate_research
```

## Where things live

- `sleuth/config.py` — providers, env loading, settings
- `sleuth/llm.py` — the OpenAI-compatible chat client and JSON extraction
- `sleuth/search.py` — search backends (DuckDuckGo, Tavily, Serper)
- `sleuth/fetch.py` — URL fetching and HTML-to-text
- `sleuth/agent.py` — the research loop
- `sleuth/evidence.py` — bounded passage selection and source-anchored quotation matching
- `sleuth/report.py` — the report structure and Markdown rendering
- `sleuth/cli.py` — the command line
- `examples/evaluate_research.py` — reproducible scripted offline evidence contracts

Evidence and citation checks must remain inspectable and must not be presented as
semantic entailment, factuality, source credibility, or external benchmark scores.
Keep the semantic negative control in the offline evaluator: it deliberately
demonstrates that a valid source ID and exact quotation can accompany a false answer.
See [the methodology](docs/evidence-first-research.md) for the output and budget contracts.

Small, focused PRs are easier to review than large ones. If you're planning something big,
open an issue first so we can agree on the shape of it.
