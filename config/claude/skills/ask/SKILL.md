---
name: ask
description: Quick side-bar answer from all past Claude Code conversations and project notes (the Memory Atoms archive), with the responsible text highlighted. Runs on a small model (Haiku) in a forked subagent inside this session. Use for "/ask <question>", or when past sessions may already hold the answer (what X is, what was decided, which numbers were measured).
argument-hint: <question>
context: fork
agent: archive-answerer
---
Question: $ARGUMENTS

Answer it from the archive as your instructions say: `umem.py ask --sources`, then `umem.py cite`, then the short answer with the
verified, highlighted evidence.
