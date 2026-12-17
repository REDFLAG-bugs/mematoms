#!/usr/bin/env python3
"""Memory Atoms — zero-dependency stdio MCP server for ANY MCP-capable coding agent.

Works with Claude Code, Antigravity, Codex CLI, Gemini CLI, Cursor, Windsurf, Cline,
Roo Code, OpenCode, Zed, Continue, VS Code Copilot, and any other MCP client.

Run (configured in your agent's mcp.json):
  /usr/bin/python3 ~/.claude/hooks/umem/umem_mcp.py

Tools exposed:
  - memory_status(cwd)                         Load project handoff, decisions, recent & live sessions
  - memory_search(query, project, role, limit) Full-text search across all agents' archived sessions
  - memory_ask(question, project)              Retrieve top redacted passages & notes for a question
  - memory_recall(target, words)               Load another project's memory on demand
  - memory_note(cwd, title, body)              Append a ### decision / note to the project's notes.md
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import umem  # noqa: E402
import umem_agent  # noqa: E402

SERVER_INFO = {"name": "mematoms", "version": "1.0.0"}
PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "memory_status",
        "description": "Load the current project's latest handoff, recent decisions, recent sessions, and live concurrent sessions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cwd": {"type": "string", "description": "Absolute path of the current workspace or working directory."},
            },
            "required": ["cwd"],
        },
    },
    {
        "name": "memory_search",
        "description": "Full-text search (FTS5) across all archived conversations from every connected coding agent.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query (words, \"exact phrase\", OR, NOT, prefix*)."},
                "project": {"type": "string", "description": "Optional project name or path substring filter."},
                "role": {"type": "string", "enum": ["user", "assistant"], "description": "Optional role filter."},
                "limit": {"type": "integer", "description": "Max results (1-30, default 10)."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "memory_ask",
        "description": "Retrieve the best-matching redacted excerpts from past conversations and project notes for a question (no model call).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "Question to look up in past conversations and notes."},
                "project": {"type": "string", "description": "Optional project name or path substring filter."},
            },
            "required": ["question"],
        },
    },
    {
        "name": "memory_recall",
        "description": "Load another project's handoff, decisions, memory index, recent sessions, and live sessions. Leave target empty to list all projects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Project name or path (or empty string to list projects)."},
                "words": {"type": "string", "description": "Optional keywords to search within that project."},
            },
        },
    },
    {
        "name": "memory_note",
        "description": "Append a structured ### decision or note entry (redacted for secrets) to a project's notes.md.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cwd": {"type": "string", "description": "Absolute path of the project workspace."},
                "title": {"type": "string", "description": "Short heading title for the note or decision."},
                "body": {"type": "string", "description": "Note details (what, why, numbers, files, next steps)."},
            },
            "required": ["cwd", "title", "body"],
        },
    },
]


def call_tool(name, args):
    args = args if isinstance(args, dict) else {}
    if name == "memory_status":
        cwd = str(args.get("cwd") or umem.HOME)
        proj = umem.project(cwd)
        return umem_agent.build_start_context("mcp", proj)

    if name == "memory_search":
        q = str(args.get("query") or "").strip()
        if not q:
            return "query is required"
        proj_like = str(args.get("project") or "")
        role = args.get("role") if args.get("role") in ("user", "assistant") else None
        limit = max(1, min(30, int(args.get("limit") or 10)))
        c = umem.db()
        try:
            rows = umem.search_rows(c, q, project_like=proj_like, role=role, limit=limit)
            cache, lines = {}, []
            for sid, seq in rows:
                msgs = cache.setdefault(sid, umem.load(c, sid))
                if seq >= len(msgs):
                    continue
                ts, r, text = msgs[seq]
                pname = (c.execute("SELECT project_name FROM sessions WHERE session_id=?", (sid,)).fetchone() or ["?"])[0]
                snippet = " ".join(umem.redact(text).split())[:350]
                lines.append(f"[{sid[:8]} #{seq}] {ts[:16]} {r} ({pname}): {snippet}")
            return "\n".join(lines) if lines else "No matching messages found."
        finally:
            c.close()

    if name == "memory_ask":
        q = str(args.get("question") or "").strip()
        if not q:
            return "question is required"
        res = umem.ask(q, str(args.get("project") or ""), use_model=False)
        if not res["sources"]:
            return res.get("answer") or "Not found in the archive."
        parts = [f"Words: {' '.join(res['terms'])} ({len(res['sources'])} sources)"]
        for s in res["sources"]:
            where = (f"session {s['session'][:8]} #{s['seq']}, {s['ts']}, {s['role']}, {s['project']}"
                     if s["kind"] == "msg" else f"notes {s['path']}: {s['title']}, {s['project']}")
            parts.append(f"[{s['id']}] ({where})\n{s['text']}")
        return "\n\n".join(parts)

    if name == "memory_recall":
        return umem.recall(str(args.get("target") or ""), str(args.get("words") or ""))

    if name == "memory_note":
        cwd = str(args.get("cwd") or umem.HOME)
        title = umem.clean(str(args.get("title") or "")).strip()
        body = umem.redact_strong(umem.clean(str(args.get("body") or ""))).strip()
        if not title or not body:
            return "title and body are required"
        proj = umem.project(cwd)
        os.makedirs(proj["store"], exist_ok=True)
        notes_path = os.path.join(proj["store"], "notes.md")
        entry = f"\n### {title} ({umem.now('%F %H:%M')})\n{body}\n"
        with umem.FileLock(notes_path + ".lock"):
            with open(notes_path, "a", encoding="utf-8") as fh:
                fh.write(entry)
        umem.touch_index(proj, f"note: {title[:100]}")
        return f"Saved note to {notes_path}"

    raise ValueError(f"unknown tool: {name}")


def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle(req):
    rid = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}
    if method == "initialize":
        return send({"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        }})
    if method == "notifications/initialized":
        return
    if method == "ping":
        return send({"jsonrpc": "2.0", "id": rid, "result": {}})
    if method == "tools/list":
        return send({"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}})
    if method == "tools/call":
        try:
            text = call_tool(params.get("name"), params.get("arguments"))
            send({"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": text}]}})
        except Exception as e:  # noqa: BLE001
            send({"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": f"error: {e}"}], "isError": True}})
        return
    if rid is not None:
        send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Method not found: {method}"}})


def main():
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            continue
        if isinstance(req, dict):
            handle(req)


if __name__ == "__main__":
    main()
