# Sleuth

Sleuth is a small autonomous research agent. You give it a question; it plans a set of
searches, reads the pages it finds, takes notes, chases down the gaps, and hands back a
Markdown report with numbered citations.

Its evidence-first pipeline retains source quotations and passage snapshots,
checks quotation spans and citation identifiers, attempts one bounded citation
repair, and exposes unresolved results instead of silently treating them as verified.
These checks do **not** prove that an answer is true or that a citation supports a claim.

It is written in pure Python with **no third-party dependencies** and works with any
OpenAI-compatible model — hosted or local. Web search runs on DuckDuckGo out of the box,
so there is nothing to sign up for and nothing to pay.

```
$ sleuth "how do vector databases handle metadata filtering?"

sleuth 0.1.0  •  groq:llama-3.3-70b-versatile  •  search:duckduckgo
    plan  Planning search queries
    ----  Round 1: 4 queries
  search  vector database metadata filtering
    read  Filtering | Pinecone Docs
    read  Metadata filtering in Weaviate
   think  Looking for gaps
  search  pre-filtering vs post-filtering ANN search
   write  Writing report

# how do vector databases handle metadata filtering?
...
```

## Why it exists

Most "research agent" projects drag in a dozen frameworks and still fall over when a
provider changes its API. Sleuth takes the opposite stance: one readable package, the
standard library, and a loop you can actually follow. Swap the model, swap the search
backend, or read the whole thing in an afternoon.

## Install

```bash
pip install sleuth-agent
```

Or from source:

```bash
git clone https://github.com/DebasishMaji/sleuth
cd sleuth
pip install -e .
```

Python 3.10 or newer. No other requirements.

## Quick start

Sleuth needs a model to think with. The fastest free option is a [Groq](https://console.groq.com)
key:

```bash
export SLEUTH_PROVIDER=groq
export SLEUTH_API_KEY=gsk_your_key
sleuth "what changed in the EU AI Act's final text?"
```

Prefer to stay fully local? Run [Ollama](https://ollama.com) and point Sleuth at it — no
key, no network calls to any provider:

```bash
ollama serve
ollama pull llama3.1
sleuth --provider ollama "explain consistent hashing with tradeoffs"
```

The model can run locally; web search and fetching source pages still use the network.

You can also copy `.env.example` to `.env` and Sleuth will read it automatically.

## Providers

Set `SLEUTH_PROVIDER` (or pass `--provider`). Each preset picks a sensible default model
that you can override with `--model` or `SLEUTH_MODEL`.

| Provider     | Default model                          | Notes                          |
|--------------|----------------------------------------|--------------------------------|
| `groq`       | `llama-3.3-70b-versatile`              | free key, very fast            |
| `openai`     | `gpt-4o-mini`                          | needs `SLEUTH_API_KEY`         |
| `openrouter` | `meta-llama/llama-3.3-70b-instruct`    | one key, many models           |
| `together`   | `meta-llama/Llama-3.3-70B-Instruct-Turbo` | hosted open models          |
| `ollama`     | `llama3.1`                             | fully local, no key            |

Anything that speaks the OpenAI `/chat/completions` format works — set `SLEUTH_BASE_URL`
directly if your endpoint is not listed.

## Search backends

DuckDuckGo is the default and needs no key. If you want higher-quality results, set one of
these and Sleuth switches to it automatically:

```bash
export TAVILY_API_KEY=tvly_...   # or
export SERPER_API_KEY=...
```

## How it works

```
question
   |
   v
 plan  ----------> a handful of focused search queries
   |
   v
 gather (per query)
   search -> fetch pages -> select passages -> notes + matched quotations
   |
   v
 reflect --------> what's still missing? -> new queries
   |               (repeat up to --depth rounds)
   v
 synthesize -----> citation audit -> at most one repair -> auditable report
```

Every accepted source has at least one quotation matched to a model-visible passage,
with original text offsets, retrieval time, and a retained-text digest. Sources without
usable quotations are dropped. Search failures do not discard other queries; repeated
queries and fragment-equivalent URLs are deduplicated.

The final report exposes unknown reference IDs, unsupported citation syntax, and uncited
prose paragraphs. Use `--strict-citations` to return exit status 3 when those checks
remain unresolved or no grounded sources were found. Output is still written for inspection.
See [the methodology, research foundations, and limitations](docs/evidence-first-research.md).

## Options

```
sleuth [question] [options]

  --depth N          rounds of search and reflection (default 2)
  --breadth N        queries per round (default 4)
  --max-sources N    cap on evidence sources (default 8)
  --strict-citations exit 3 for unresolved citation checks or no grounded sources
  --provider NAME    openai, groq, openrouter, together, ollama
  --model NAME       override the model
  -o, --output FILE  write the report to a file
  --json             emit JSON instead of Markdown
  -q, --quiet        hide progress output
  --version
```

Example — a deeper run saved to a file:

```bash
sleuth --depth 3 --breadth 6 -o rag.md \
  "compare RAG, fine-tuning, and long context for grounding an LLM"
```

## A sample report

See [`examples/retrieval-augmented-generation.md`](examples/retrieval-augmented-generation.md)
for an earlier-format example. Current runs also include quotation evidence and audit results.

## Offline evidence evaluation

From the source checkout, without API keys or network access:

```bash
python -m examples.evaluate_research
```

Eight deterministic contracts exercise grounded quotations, late-page evidence, invented
excerpt rejection, successful/failed citation repair, partial search failure, and multi-hop
follow-up. An intentionally false answer with a real quotation and valid source ID
demonstrates why mechanical citation checks are not a truth oracle. This is not a live-model,
ALCE, FRAMES, or state-of-the-art quality benchmark. CI also runs the offline test suite and lint.

## Use it as a library

```python
from sleuth import ResearchAgent, load_settings
from sleuth.llm import LLM

settings = load_settings(provider="groq")
agent = ResearchAgent(LLM(settings), settings, depth=2, breadth=4)
report = agent.run("what is speculative decoding?")
print(report.to_markdown())
print(report.to_dict()["citation_audit"])  # Mechanical checks, not semantic entailment.
```

## Roadmap

- PDF and plain-text source support
- A `--follow` mode that keeps a running research journal across questions
- Optional local caching of fetched pages
- Pluggable extractors for paywalled or JS-heavy sites

Ideas and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. Built by [Debasish Maji](https://thrivewithai.live).
