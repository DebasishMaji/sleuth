# Sleuth

Sleuth is a small autonomous research agent. You give it a question; it plans a set of
searches, reads the pages it finds, takes notes, chases down the gaps, and hands back a
Markdown report with numbered citations.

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
   search -> fetch pages -> extract only the relevant notes
   |
   v
 reflect --------> what's still missing? -> new queries
   |               (repeat up to --depth rounds)
   v
 synthesize -----> one cited Markdown report
```

Every note keeps its source, and the final report is told to cite with `[n]` and never
invent a reference. Pages that turn out to be irrelevant are dropped before they reach the
writer.

## Options

```
sleuth [question] [options]

  --depth N          rounds of search and reflection (default 2)
  --breadth N        queries per round (default 4)
  --max-sources N    cap on cited sources (default 8)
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
for what the output looks like, sources and all.

## Use it as a library

```python
from sleuth import ResearchAgent, load_settings
from sleuth.llm import LLM

settings = load_settings(provider="groq")
agent = ResearchAgent(LLM(settings), settings, depth=2, breadth=4)
report = agent.run("what is speculative decoding?")
print(report.to_markdown())
```

## Roadmap

- PDF and plain-text source support
- A `--follow` mode that keeps a running research journal across questions
- Optional local caching of fetched pages
- Pluggable extractors for paywalled or JS-heavy sites

Ideas and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. Built by [Debasish Maji](https://thrivewithai.live).
