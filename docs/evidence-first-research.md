# Evidence-first research

Sleuth separates three questions: **did the source text contain this quotation?**,
**does the citation point to a collected source?**, and **does that source actually
support a true answer?** The first two have bounded mechanical checks. The third
still requires judgment; a valid citation is not a factuality certificate.

## What happens during a run

1. The planner produces at most `breadth` queries. Only strings are accepted;
   whitespace/case-equivalent queries are attempted once across all rounds.
2. Each query inspects at most `breadth` search hits. Individual search or fetch
   exceptions are recorded, not allowed to discard other queries. URLs differing
   only by fragment, host case, or default port share an identity. Redirect targets
   are also deduplicated. Query parameters and path case are not rewritten.
3. The default HTML/text fetcher retains at most 60,000 extracted text characters
   after reading at most 2,000,000 response bytes. It records the final redirect
   URL. This is still a bounded, potentially incomplete view of the document.
4. Overlapping 3,000-character windows, with 300-character overlap, are ranked by
   distinct non-stop-word question/query-term overlap. At most three windows are
   sent for extraction, in original document order. This can find evidence beyond
   the old opening-6,000-character cutoff, but it is a lexical heuristic, not
   semantic retrieval, a guarantee of recall, or whole-document reasoning.
5. The model returns JSON containing notes and up to four quotations of at most
   800 characters each. At least one quotation must match a supplied passage.
   Matching tolerates whitespace differences but not case changes, paraphrases,
   or stitched excerpts. The retained quotation is the actual page-text span,
   with zero-based, end-exclusive Python character offsets, not HTML/byte offsets.
   Malformed/irrelevant extraction or entirely invented quotations reject the
   source. Invalid quotations are discarded; this does not verify every note.
6. Synthesis sees source-bound notes and matched quotations. A system instruction
   treats retrieved text and downstream notes as untrusted data. That is a prompt
   boundary, not a proof of prompt-injection immunity. Sleuth does not execute
   instructions found on pages.
7. Citation auditing checks known numeric identifiers and citation presence in
   prose paragraphs/list items. It ignores common fenced/inline code and headings,
   recognizes `[1]`, `[1][2]`, and comma groups, and flags numeric Markdown links,
   reference links, footnotes, and ranges as unsupported citation syntax. This is
   a conservative Markdown heuristic, not a complete Markdown parser or
   sentence-level semantic coverage metric.
8. A failed audit gets at most one model repair attempt. Only a candidate passing
   the mechanical audit replaces the original. Otherwise, the original draft and
   unresolved audit remain visible. A passing repair can still be factually wrong.

The source cap counts accepted evidence sources, including sources the writer
might not cite. Search stops at the source cap, depth cap, or no fresh queries.
It does not claim that all aspects of a question have been covered.

## Inspecting a report

```bash
sleuth --depth 3 --breadth 4 --strict-citations --json \
  -o report.json "compare two approaches and identify conflicting evidence"
```

The existing JSON keys `question`, `report`, `sources`, and `generated_at` remain.
Additional fields expose:

- `status`: `complete` (mechanical checks passed), `citation_issues`, or `no_sources`.
- `citation_audit`: cited source IDs, unknown IDs, unsupported citation syntax,
  uncited prose-paragraph indices, and a mechanical `passed` flag.
- `sources[].quotes`, `passages`, and `notes`: retained model-visible snapshots,
  exact quote spans, and the model's source notes, including possible mistakes.
- `sources[].retrieved_at` and `content_sha256`: actual UTC retrieval time and
  SHA-256 of the entire retained extracted text, before passage selection.
- `diagnostics`: provider/model/backend names, depth/breadth/source limits, queries
  attempted, rounds, logical model calls, pages read, duplicate URLs, repair
  attempts, stopping reason, and failed/rejected stages.

Quote offsets can be checked against the saved passages without another fetch.
Recomputing the full retained-text digest requires that original text; the report
does not save the full document. The digest is not a signature, proof of provider
authenticity, or proof that a document has not changed since retrieval.

Diagnostics record error classes, not raw provider exception bodies, to avoid
copying potentially sensitive error responses. The built-in search backends
propagate transport errors to the agent, which records a per-query failure and
continues other queries. Valid empty search responses still return no hits
without a failure. Callers using `web_search` directly must handle exceptions.
An empty response cannot identify a provider-side failure that arrived as a
successful response, and fetchers returning `None` cannot reveal their underlying
error. Logical model
calls include failed calls and the optional repair, but not HTTP retries hidden
inside the chat client. These are not token-usage, cost, or wall-clock guarantees.

Default CLI runs still emit a report even with citation issues. With
`--strict-citations`, unresolved audits or no grounded sources return exit status
**3**, after writing the output. Chat-client errors that escape a stage return
**1**; stage-local planner/extractor/repair failures remain in the diagnostics.
The Markdown renderer includes quotations, unresolved audit results, and warnings;
JSON retains the fuller snapshots and diagnostics.

## Reproducible offline evaluation

From the source checkout:

```bash
python -m examples.evaluate_research
pytest -q
ruff check .
```

The evaluator uses fictional records, a scripted model, and injected search/fetch
functions. It checks grounded output, late-page evidence, invented-excerpt
rejection, citation repair, unresolved citations, partial search failure,
multi-hop follow-up, and a semantic negative control. Its exit code is nonzero
when a specified contract fails. CI runs it on Python 3.10 through 3.13.

For a reproducible input ablation, run
`python -m examples.evaluate_research --opening-only`. Only the late-evidence
contract fails (7/8 pass, expected exit status 1), because each fixture page is
restricted to its first 6,000 characters. The normal view passes 8/8 contracts.
This isolates the opening-text limitation on these scripted fixtures; it does
not reproduce the old agent as a whole or measure live retrieval accuracy.

The negative control intentionally says **2043** when the source says **2042**.
Its quotation spans and citation IDs pass. This demonstrates the exact limitation
of mechanical checks rather than concealing it behind a quality score. Contract
pass counts must not be reported as model accuracy, citation entailment precision,
answer correctness, or performance on an external benchmark.

## Research rationale and non-claims

Primary sources were checked on 2026-12-11. These are relevant foundations, not a
claim to implement every recent research advance or establish state of the art.

| Research | Influence here | Not reproduced |
|---|---|---|
| [ReAct, Yao et al., first submitted 2022](https://arxiv.org/abs/2210.03629) | Iterating retrieval and revising the next search from observations | Its specific prompting trajectories, environments, or benchmark scores |
| [Self-RAG, Asai et al., 2023](https://arxiv.org/abs/2310.11511) | Motivation for conditional retrieval and explicit critique | Trained reflection tokens, its generator, or inference algorithm; an extra prompt is not Self-RAG |
| [ALCE, Gao et al., EMNLP 2023](https://aclanthology.org/2023.emnlp-main.398/) | Separating answer correctness from citation quality | Its datasets, natural-language-inference citation metrics, or entailment evaluation |
| [FRAMES, Krishna et al., first submitted 2024](https://arxiv.org/abs/2409.12941) | Separating retrieval, multi-document synthesis, and factuality | Its dataset, live-model evaluation, or reported accuracy |

Future semantic evaluation needs a declared dataset, actual model/provider
versions, retrieval corpus/snapshots, budgets, human or validated entailment
judgments, and reproducible baseline runs. PDF ingestion, embeddings, caching,
parallel crawling, and automatic credibility scoring are outside this upgrade.
