"""Command line entry point."""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .agent import ResearchAgent
from .config import load_settings
from .console import Console
from .llm import LLM, LLMError

_NO_KEY_HINT = """No LLM endpoint is configured.

Sleuth talks to any OpenAI-compatible API. Pick one:

  Groq (free key, fast):   export SLEUTH_PROVIDER=groq  SLEUTH_API_KEY=gsk_...
  OpenAI:                  export SLEUTH_PROVIDER=openai SLEUTH_API_KEY=sk_...
  Ollama (fully local):    export SLEUTH_PROVIDER=ollama   # run `ollama serve` first

Or copy .env.example to .env and fill it in. See the README for details."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sleuth",
        description="Autonomous research agent that answers hard questions with cited reports.",
    )
    parser.add_argument("question", nargs="*", help="the research question")
    parser.add_argument("--depth", type=int, default=2, help="rounds of search and reflection (default 2)")
    parser.add_argument("--breadth", type=int, default=4, help="queries per round (default 4)")
    parser.add_argument("--max-sources", type=int, default=8, help="cap on cited sources (default 8)")
    parser.add_argument("--provider", help="openai, groq, openrouter, together, ollama")
    parser.add_argument("--model", help="override the model name")
    parser.add_argument("-o", "--output", help="write the report to this file instead of stdout")
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    parser.add_argument("-q", "--quiet", action="store_true", help="hide progress output")
    parser.add_argument("--version", action="version", version=f"sleuth {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    console = Console(quiet=args.quiet)

    question = " ".join(args.question).strip()
    if not question:
        question = _prompt_question()
    if not question:
        console.note("No question given. Try: sleuth \"what is retrieval-augmented generation?\"")
        return 2

    settings = load_settings(provider=args.provider, model=args.model)
    if not settings.api_key and settings.provider != "ollama":
        print(_NO_KEY_HINT, file=sys.stderr)
        return 1

    console.note(
        f"sleuth {__version__}  •  {settings.provider}:{settings.model}  •  search:{settings.search_backend}"
    )
    agent = ResearchAgent(
        LLM(settings),
        settings,
        depth=args.depth,
        breadth=args.breadth,
        max_sources=args.max_sources,
        on_event=console.event,
    )

    try:
        report = agent.run(question)
    except LLMError as exc:
        console.note(f"\nLLM error: {exc}")
        return 1
    except KeyboardInterrupt:
        console.note("\nInterrupted.")
        return 130

    if args.json:
        rendered = json.dumps(
            {
                "question": report.question,
                "report": report.body,
                "sources": [{"number": s.number, "title": s.title, "url": s.url} for s in report.sources],
                "generated_at": report.generated_at,
            },
            indent=2,
        )
    else:
        rendered = report.to_markdown()

    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(rendered + "\n")
        console.note(f"\nSaved report to {args.output} ({len(report.sources)} sources).")
    else:
        if not args.quiet:
            console.stream.write("\n")
        print(rendered)
    return 0


def _prompt_question() -> str:
    try:
        return input("Research question: ").strip()
    except (EOFError, KeyboardInterrupt):
        return ""


if __name__ == "__main__":
    raise SystemExit(main())
