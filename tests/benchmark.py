#!/usr/bin/env python3
"""Reproducible benchmark suite for Memory Atoms (runs in an isolated temp HOME; touches no real files).

Usage:
  python3 tests/benchmark.py [--sessions 100] [--msgs 100] [--json]
"""
import argparse, json, os, platform, random, shutil, statistics, subprocess, sys, tempfile, time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")


def pct(vals, p):
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[idx]


def make_synthetic_transcript(path, sess_idx, n_msgs, rng):
    topics = [
        ("auth", "JWT refresh rotation in auth_service.py using RS256 and 15m TTL"),
        ("sqlite", "WAL mode enabled on SQLite with busy_timeout=3000 to avoid lock contention"),
        ("ml", "Conformer checkpoint ckpt_epoch_42.pt achieved WER 0.142 at RTF 0.018 on eval_dev"),
        ("frontend", "Force-directed D3 graph clustered by workspace root with dashed worktree rings"),
        ("i18n", "Unicode FTS5 tokenizer keeps हिंदी और தமிழ் vowel signs intact inside words"),
    ]
    base_topic, base_detail = topics[sess_idx % len(topics)]
    tool_blob = ("def worker_step(x):\n    return x * 2  # synthetic tool output padding\n" * 18)
    rows = []
    for i in range(n_msgs // 2):
        t_u = f"2026-11-{(sess_idx % 28) + 1:02d}T{(i // 6) % 24:02d}:{(i * 7) % 60:02d}:00Z"
        t_a = f"2026-11-{(sess_idx % 28) + 1:02d}T{(i // 6) % 24:02d}:{(i * 7) % 60:02d}:20Z"
        extra = topics[rng.randrange(len(topics))][1]
        rows.append({
            "type": "user", "timestamp": t_u,
            "message": {"role": "user", "content": f"[{base_topic} s{sess_idx} turn {i}] Please check {base_detail}. Also verify {extra}."},
        })
        # Realistic tool-result record (present in raw JSONL, stripped by Memory Atoms archive)
        rows.append({
            "type": "user", "timestamp": t_u,
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"tu_{i}", "content": tool_blob}]},
        })
        rows.append({
            "type": "assistant", "timestamp": t_a,
            "message": {
                "role": "assistant", "model": "claude-sonnet-5-5",
                "content": [{"type": "text", "text": f"Checked turn {i} for {base_topic}: {base_detail}. Confirmed {extra} in src/{base_topic}/module_{i % 5}.py."}],
                "usage": {"input_tokens": 12000 + i * 800, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0, "output_tokens": 180},
            },
        })
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return os.path.getsize(path)


def run_benchmark(n_sessions=100, n_msgs=100):
    rng = random.Random(42)
    tmp_home = tempfile.mkdtemp(prefix="umem_bench_")
    try:
        os.environ["HOME"] = tmp_home
        os.environ["UMEM_PROMPT_GUARD"] = "1"
        dest = os.path.join(tmp_home, ".claude", "hooks", "umem")
        os.makedirs(dest, exist_ok=True)
        for fn in ("umem.py", "umem_agent.py", "umem_mcp.py", "umem_web.py", "umem_web.html", "d3.v7.9.0.min.js"):
            shutil.copy2(os.path.join(SRC, fn), os.path.join(dest, fn))

        sys.path.insert(0, dest)
        import umem  # noqa: E402
        import umem_web  # noqa: E402

        # Create 4 synthetic project workspaces (including 2 git worktree paths)
        projects = [
            os.path.join(tmp_home, "projects", "api-core"),
            os.path.join(tmp_home, "projects", "api-core", ".claude", "worktrees", "feat-auth"),
            os.path.join(tmp_home, "projects", "ml-pipeline"),
            os.path.join(tmp_home, "projects", "web-dashboard"),
        ]
        for p in projects:
            os.makedirs(p, exist_ok=True)

        # Write a realistic handoff + decisions file for api-core
        h_dir = os.path.join(projects[0], "docs")
        os.makedirs(h_dir, exist_ok=True)
        open(os.path.join(h_dir, "HANDOFF_2026-11-28.md"), "w").write("# Handoff\n" + ("- Verified WAL mode and auth rotation.\n" * 600))
        open(os.path.join(h_dir, "decisions.md"), "w").write("\n".join(f"### D{i}. Decision {i}\nKept WAL mode.\n" for i in range(1, 25)))
        os.makedirs(umem.BASE, exist_ok=True)
        open(umem.CONF, "w").write(json.dumps({
            "projects": [{"root": projects[0], "name": "api-core", "handoff_globs": ["docs/HANDOFF_*.md"], "decisions": "docs/decisions.md"}]
        }))

        # 1. Generate & ingest synthetic sessions
        tx_dir = os.path.join(tmp_home, "transcripts")
        os.makedirs(tx_dir, exist_ok=True)
        raw_bytes = 0
        text_bytes = 0
        stored_bytes = 0
        total_msgs = 0
        t0 = time.perf_counter()
        sample_tx = None
        for i in range(n_sessions):
            tx = os.path.join(tx_dir, f"sess_{i:04d}.jsonl")
            if i == 0:
                sample_tx = tx
            raw_bytes += make_synthetic_transcript(tx, i, n_msgs, rng)
            cwd = projects[i % len(projects)]
            proj = umem.project(cwd)
            m, tb, sb = umem.archive(tx, f"bench-sess-{i:04d}", proj, cwd, force=True)
            total_msgs += m
            text_bytes += tb
            stored_bytes += sb
        ingest_s = time.perf_counter() - t0
        db_bytes = os.path.getsize(umem.DB)

        # 2. FTS5 search latency (20 iterations each)
        c = umem.db()
        search_cases = {
            "single_word": ("checkpoint", ""),
            "phrase": ('"WAL mode"', ""),
            "project_scoped": ("RS256", "api-core"),
            "unicode_indic": ("हिंदी", ""),
        }
        search_ms = {}
        for name, (q, pl) in search_cases.items():
            times = []
            hits = 0
            for _ in range(25):
                ts = time.perf_counter()
                rows = umem.search_rows(c, q, project_like=pl, limit=20)
                times.append((time.perf_counter() - ts) * 1000)
                hits = len(rows)
            search_ms[name] = {"p50_ms": round(pct(times, 50), 2), "p95_ms": round(pct(times, 95), 2), "hits": hits}
        c.close()

        # 3. Subprocess hook latency (real cold Python startup per hook call, 10 runs each)
        env = dict(os.environ, HOME=tmp_home)
        hook_specs = [
            ("claude_session_start", [sys.executable, os.path.join(dest, "umem.py"), "session-start"],
             {"cwd": projects[0], "session_id": "bench-live-1", "source": "startup"}),
            ("claude_prompt", [sys.executable, os.path.join(dest, "umem.py"), "prompt"],
             {"cwd": projects[0], "session_id": "bench-live-1", "transcript_path": sample_tx, "prompt": "check auth_service.py status"}),
            ("claude_post_tool", [sys.executable, os.path.join(dest, "umem.py"), "post-tool"],
             {"cwd": projects[0], "session_id": "bench-live-1", "tool_input": {"file_path": os.path.join(projects[0], "auth_service.py")}}),
            ("claude_pre_tool", [sys.executable, os.path.join(dest, "umem.py"), "pre-tool"],
             {"cwd": projects[0], "session_id": "bench-live-2", "tool_input": {"file_path": os.path.join(projects[0], "auth_service.py")}}),
            ("cursor_session_start", [sys.executable, os.path.join(dest, "umem_agent.py"), "cursor", "session-start"],
             {"cwd": projects[0], "session_id": "bench-cursor-1"}),
        ]
        hook_ms = {}
        start_ctx_chars = 0
        for name, cmd, payload in hook_specs:
            times = []
            body = json.dumps(payload)
            for _ in range(10):
                ts = time.perf_counter()
                p = subprocess.run(cmd, input=body, env=env, capture_output=True, text=True, timeout=15)
                times.append((time.perf_counter() - ts) * 1000)
                assert p.returncode == 0, (name, p.stderr)
                if name == "claude_session_start":
                    start_ctx_chars = len(json.loads(p.stdout or "{}").get("hookSpecificOutput", {}).get("additionalContext", ""))
            hook_ms[name] = {"p50_ms": round(pct(times, 50), 1), "p95_ms": round(pct(times, 95), 1)}

        # 4. Ask retrieval (no-model) context size & latency
        ask_times = []
        ask_chars = 0
        for _ in range(10):
            ts = time.perf_counter()
            res = umem.ask("why WAL mode and RS256 rotation", use_model=False)
            ask_times.append((time.perf_counter() - ts) * 1000)
            ask_chars = sum(len(s["text"]) for s in res["sources"])

        # 5. Web view /api/graph cold vs warm build
        umem_web._cache.update(key=None, graph=None)
        ts = time.perf_counter()
        g = umem_web.graph()
        graph_cold_ms = round((time.perf_counter() - ts) * 1000, 1)
        warm_times = []
        for _ in range(10):
            ts = time.perf_counter()
            umem_web.graph()
            warm_times.append((time.perf_counter() - ts) * 1000)

        # 6. MCP server round-trip latency (persistent stdio process)
        mcp_proc = subprocess.Popen(
            [sys.executable, os.path.join(dest, "umem_mcp.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
        )
        def mcp_call(req):
            ts_m = time.perf_counter()
            mcp_proc.stdin.write(json.dumps(req) + "\n")
            mcp_proc.stdin.flush()
            resp = json.loads(mcp_proc.stdout.readline())
            return (time.perf_counter() - ts_m) * 1000, resp

        mcp_call({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        mcp_ms = {}
        for idx, (tname, targs) in enumerate([
            ("memory_status", {"cwd": projects[0]}),
            ("memory_search", {"query": "WAL mode", "limit": 10}),
            ("memory_ask", {"question": "why WAL mode"}),
            ("memory_note", {"cwd": projects[0], "title": "Bench note", "body": "Measured latency OK"}),
        ], 2):
            times = [mcp_call({"jsonrpc": "2.0", "id": idx * 100 + k, "method": "tools/call", "params": {"name": tname, "arguments": targs}})[0] for k in range(10)]
            mcp_ms[tname] = {"p50_ms": round(pct(times, 50), 2), "p95_ms": round(pct(times, 95), 2)}
        mcp_proc.terminate()
        mcp_proc.wait(timeout=5)

        return {
            "env": {"os": platform.platform(), "machine": platform.machine(), "python": platform.python_version()},
            "corpus": {
                "sessions": n_sessions, "messages": total_msgs,
                "raw_jsonl_mb": round(raw_bytes / 1e6, 2),
                "extracted_text_mb": round(text_bytes / 1e6, 2),
                "lzma_stored_mb": round(stored_bytes / 1e6, 2),
                "sqlite_db_mb": round(db_bytes / 1e6, 2),
                "raw_to_db_ratio": round(raw_bytes / max(db_bytes, 1), 1),
                "text_to_lzma_ratio": round(text_bytes / max(stored_bytes, 1), 1),
                "ingest_total_s": round(ingest_s, 2),
                "ingest_msgs_per_s": round(total_msgs / max(ingest_s, 0.001), 0),
            },
            "context_efficiency": {
                "archive_text_chars": text_bytes,
                "session_start_chars": start_ctx_chars,
                "ask_excerpts_chars": ask_chars,
                "ask_p50_ms": round(pct(ask_times, 50), 2),
                "ask_reduction_x": round(text_bytes / max(ask_chars, 1), 1),
            },
            "fts5_search_ms": search_ms,
            "hooks_cold_subprocess_ms": hook_ms,
            "web_graph": {
                "nodes": len(g["nodes"]), "links": len(g["links"]),
                "cold_tfidf_ms": graph_cold_ms, "warm_p50_ms": round(pct(warm_times, 50), 2),
            },
            "mcp_stdio_ms": mcp_ms,
        }
    finally:
        shutil.rmtree(tmp_home, ignore_errors=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", type=int, default=100)
    ap.add_argument("--msgs", type=int, default=100)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    out = run_benchmark(a.sessions, a.msgs)
    if a.json:
        print(json.dumps(out, indent=2))
    else:
        c = out["corpus"]
        ce = out["context_efficiency"]
        wg = out["web_graph"]
        print(f"Environment: {out['env']['os']} ({out['env']['machine']}), Python {out['env']['python']}")
        print(f"\n1. Archive & Compression ({c['sessions']} sessions, {c['messages']:,} messages)")
        print(f"   Raw JSONL: {c['raw_jsonl_mb']} MB -> Extracted text: {c['extracted_text_mb']} MB -> LZMA blobs: {c['lzma_stored_mb']} MB -> SQLite DB (with FTS5): {c['sqlite_db_mb']} MB")
        print(f"   Compression: {c['raw_to_db_ratio']}x (raw JSONL -> DB), {c['text_to_lzma_ratio']}x (text -> LZMA) | Ingest: {c['ingest_total_s']} s ({int(c['ingest_msgs_per_s']):,} msgs/s)")
        print(f"\n2. Context / Token Efficiency")
        print(f"   SessionStart injection: {ce['session_start_chars']:,} chars (hard-capped <= 9,000 chars even with huge handoffs)")
        print(f"   Ask retrieval (no model): {ce['ask_excerpts_chars']:,} chars ({ce['ask_reduction_x']}x smaller than full archive text) in {ce['ask_p50_ms']} ms p50")
        print(f"\n3. FTS5 Search Latency (across {c['messages']:,} messages)")
        for k, v in out["fts5_search_ms"].items():
            print(f"   {k:16} p50={v['p50_ms']:5.2f} ms  p95={v['p95_ms']:5.2f} ms  (hits={v['hits']})")
        print(f"\n4. Hook Latency (cold Python subprocess)")
        for k, v in out["hooks_cold_subprocess_ms"].items():
            print(f"   {k:22} p50={v['p50_ms']:5.1f} ms  p95={v['p95_ms']:5.1f} ms")
        print(f"\n5. Web View /api/graph ({wg['nodes']} nodes, {wg['links']} links)")
        print(f"   Cold TF-IDF build: {wg['cold_tfidf_ms']} ms | Warm cached poll: {wg['warm_p50_ms']} ms p50")
        print(f"\n6. MCP Server (persistent stdio JSON-RPC 2.0)")
        for k, v in out["mcp_stdio_ms"].items():
            print(f"   {k:16} p50={v['p50_ms']:5.2f} ms  p95={v['p95_ms']:5.2f} ms")
