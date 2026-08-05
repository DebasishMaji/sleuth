"""Prompt text for each step of the research loop, kept in one place."""

PLANNER = """You are a research planner. Break the user's question into {breadth} focused web \
search queries that together cover the topic from different angles. Prefer specific, \
keyword-style queries over full sentences. Reply with a JSON array of strings only.

Question: {question}"""

FOLLOW_UP = """You are refining an ongoing research effort. Below are notes gathered so far.
Propose up to {breadth} new web search queries that fill the most important remaining gaps.
Avoid repeating earlier queries. If the notes already answer the question well, reply with [].
Reply with a JSON array of strings only.

Question: {question}

Notes so far:
{notes}

Queries already tried:
{tried}"""

EXTRACT = """You are reading a web page to answer a research question. Pull out only the facts, \
figures, and arguments from this page that help answer it. Be concise and neutral. Do not add \
information that is not on the page. If the page is irrelevant, reply with exactly NONE.

Question: {question}

Source title: {title}
Source URL: {url}

Page content:
{content}"""

SYNTHESIZE = """You are writing the final research report. Use only the numbered findings below.
Write a clear, well-structured Markdown answer to the question. Cite every claim with the \
matching source number in square brackets, like [2]. Combine sources where they agree and note \
disagreements where they differ. Do not invent facts or citations. Do not add a sources list; \
that is appended automatically.

Question: {question}

Findings:
{findings}"""
