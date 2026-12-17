#!/usr/bin/env python3
"""Memory Atoms web view: sessions as atoms, arcs where context is shared.
  python3 umem_web.py [--port 8791]          -> http://127.0.0.1:8791   (localhost only)
Arcs: handoff (a session handed off and the next session of that project started after it), files (both edited the same file),
topic (TF-IDF cosine of the sessions' text, top 3 per session, >= 0.18), sequence (consecutive sessions of one project),
worktree (a git worktree session linked to its parent repository workspace)."""
import argparse, collections, datetime, hashlib, json, math, os, re, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import umem  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
STOP = set("""the a an and or of to in on for with is are was were be been this that it its as at by from not no but if then so we you i
they he she them our your my me us do does did done have has had will would can could should may might there here what which who when
where how all any some more most just also into than too very only out up down over about after before again new one two use used using
let lets now ok okay yes yeah sure please need want like get got make made see run running ran file files line lines""".split())
WT_RE = re.compile(r"^(.*?)/\.claude/worktrees/([^/]+)(?:/(.*))?$")
_cache = {"key": None, "graph": None}
_wt_cache = {"at": 0.0, "data": {}}
_build = threading.Lock()
_ask_lock = threading.Lock()  # one model call at a time
_asks = collections.OrderedDict()  # (question, project, model on) -> (time, answer); repeat questions answer at once
PORT = 8791


def terms(text):
    return [w for w in re.findall(r"[^\W\d_][\w\-]{2,}", text.lower()) if w not in STOP]


def iso(ts):
    return (ts or "").replace(" ", "T")[:19]


def is_scratch(name, root):
    low = (name or "").lower()
    rlow = (root or "").lower()
    return low.startswith("scratch-") or "/scratch-workspaces/" in rlow


def _known_workspace_roots(raw_roots):
    """Identify parent repository roots so historical worktree/subdir sessions group cleanly."""
    parents = {}
    for p in umem.conf().get("projects", []):
        expanded = os.path.expanduser(p["root"].strip())
        if os.path.isabs(expanded):
            r = os.path.realpath(expanded)
            parents[r] = umem.clean(str(p.get("name") or os.path.basename(r) or r))
    for r in raw_roots:
        if not r:
            continue
        m = WT_RE.match(r)
        if m and m.group(1):
            pr = m.group(1)
            parents.setdefault(pr, os.path.basename(pr) or pr)
        elif os.path.isdir(os.path.join(r, ".git")):
            parents.setdefault(r, os.path.basename(r) or r)
    return parents


def resolve_workspace(root, cwd, project_name, known_roots):
    """Map (root, cwd) to (workspace_root, workspace_name, worktree_name, worktree_path, rel_cwd)."""
    root = root or cwd or ""
    cwd = cwd or root
    worktree = ""
    wt_path = ""
    ws_root = root
    ws_name = project_name or os.path.basename(root) or root

    for candidate in (cwd, root):
        m = WT_RE.match(candidate or "")
        if m:
            ws_root = m.group(1)
            worktree = m.group(2)
            wt_path = f"{ws_root}/.claude/worktrees/{worktree}"
            ws_name = known_roots.get(ws_root) or os.path.basename(ws_root) or ws_root
            break

    if not worktree:
        # Check if root is a subdirectory of a known parent repo (e.g. repo/docs, repo/pilot)
        best_parent = None
        for pr in known_roots:
            if pr == umem.HOME:
                continue
            if ws_root == pr or ws_root.startswith(pr.rstrip("/") + "/"):
                if best_parent is None or len(pr) > len(best_parent):
                    best_parent = pr
        if best_parent:
            ws_root = best_parent
            ws_name = known_roots.get(best_parent) or os.path.basename(best_parent) or best_parent

    base = wt_path or ws_root
    rel_cwd = "."
    if base and cwd:
        if cwd == base:
            rel_cwd = "."
        elif cwd.startswith(base.rstrip("/") + "/"):
            rel_cwd = cwd[len(base.rstrip("/")) + 1:]
        else:
            rel_cwd = cwd
    return ws_root, ws_name, worktree, wt_path or ws_root, rel_cwd


def scan_git_worktrees(ws_roots):
    """Scan `git worktree list --porcelain` for existing repo roots (cached 15s)."""
    now_t = time.time()
    if now_t - _wt_cache["at"] < 15 and _wt_cache["data"]:
        return _wt_cache["data"]
    out = {}
    for root in sorted(set(ws_roots)):
        if not root or not os.path.isdir(root):
            continue
        if not os.path.exists(os.path.join(root, ".git")):
            continue
        try:
            res = subprocess.run(
                ["git", "-C", root, "worktree", "list", "--porcelain"],
                capture_output=True, text=True, timeout=2,
            )
            if res.returncode != 0:
                continue
        except Exception:  # noqa: BLE001
            continue
        entries = []
        cur = {}
        for line in res.stdout.splitlines() + [""]:
            if not line.strip():
                if cur.get("path"):
                    entries.append(cur)
                cur = {}
                continue
            k, _, v = line.partition(" ")
            if k == "worktree":
                cur["path"] = os.path.realpath(v.strip())
            elif k == "HEAD":
                cur["head"] = v.strip()[:8]
            elif k == "branch":
                b = v.strip()
                cur["branch"] = b[len("refs/heads/"):] if b.startswith("refs/heads/") else b
            elif k == "detached":
                cur["branch"] = cur.get("branch") or "detached"
            elif k == "bare":
                cur["bare"] = True
        if entries:
            out[root] = entries
    _wt_cache["at"] = now_t
    _wt_cache["data"] = out
    return out


def _is_stale_live(last_seen, hours=2):
    if not last_seen:
        return False
    try:
        dt = datetime.datetime.fromisoformat(iso(last_seen))
        return (datetime.datetime.now() - dt).total_seconds() > hours * 3600
    except ValueError:
        return False


def build_static(c):
    """The heavy part (TF-IDF, links); rebuilt only when archived data, handoffs or edits change."""
    cols = {r[1] for r in c.execute("PRAGMA table_info(sessions)")}
    has_agent = "agent" in cols
    q_cols = "session_id, project_root, project_name, cwd, first_ts, last_ts, n_msgs, text_bytes, stored_bytes, archived" + (", agent" if has_agent else "")
    raw_rows = c.execute(f"SELECT {q_cols} FROM sessions").fetchall()
    known_roots = _known_workspace_roots([r[1] for r in raw_rows] + [r[3] for r in raw_rows])
    sess = {}
    for r in raw_rows:
        ws_root, ws_name, wt_name, wt_path, rel_cwd = resolve_workspace(r[1], r[3], r[2], known_roots)
        agent_val = (r[10] if has_agent and len(r) > 10 and r[10] else "")
        sess[r[0]] = dict(
            id=r[0], project=r[2], root=r[1], cwd=r[3], agent=agent_val,
            workspace=ws_name, workspace_root=ws_root, worktree=wt_name, worktree_path=wt_path, rel_cwd=rel_cwd,
            scratch=is_scratch(ws_name, ws_root),
            first=iso(r[4]), last=iso(r[5]), msgs=r[6] or 0,
            text_kb=round((r[7] or 0) / 1e3, 1), stored_kb=round((r[8] or 0) / 1e3, 1),
            files=[],
        )
    tf, df = {}, collections.Counter()
    for sid in sess:
        cnt = collections.Counter(terms(" ".join(m[2] for m in umem.load(c, sid))))
        tf[sid] = cnt
        df.update(cnt.keys())
    n = max(len(tf), 1)
    vec = {}
    for sid, cnt in tf.items():
        tot = sum(cnt.values()) or 1
        v = {w: (k / tot) * math.log((n + 1) / df[w]) for w, k in cnt.items()}
        top = dict(sorted(v.items(), key=lambda x: -x[1])[:60])
        norm = math.sqrt(sum(x * x for x in top.values())) or 1
        vec[sid] = {w: x / norm for w, x in top.items()}
        sess[sid]["top_terms"] = list(top)[:12]
    links = []
    ids = sorted(sess, key=lambda s: sess[s]["first"])
    best = collections.defaultdict(list)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            sim = sum(x * vec[b].get(w, 0) for w, x in vec[a].items())
            if sim >= 0.18:
                best[a].append((sim, b))
                best[b].append((sim, a))
    seen = set()
    for a, lst in best.items():
        for sim, b in sorted(lst, reverse=True)[:3]:
            key = tuple(sorted((a, b)))
            if key not in seen:
                seen.add(key)
                links.append(dict(source=key[0], target=key[1], kind="topic", weight=round(sim, 3)))
    by_ws = collections.defaultdict(list)
    by_ws_main = collections.defaultdict(list)
    for s in ids:
        ws_r = sess[s]["workspace_root"]
        by_ws[ws_r].append(s)
        if not sess[s]["worktree"]:
            by_ws_main[ws_r].append(s)
    # Sequence links within the same worktree/main track
    by_track = collections.defaultdict(list)
    for s in ids:
        by_track[(sess[s]["workspace_root"], sess[s]["worktree"])].append(s)
    for lst in by_track.values():
        links += [dict(source=a, target=b, kind="sequence", weight=0.1) for a, b in zip(lst, lst[1:])]
    # Worktree links: connect each worktree session to the nearest main-repo session of the same workspace
    for s in ids:
        if sess[s]["worktree"]:
            mains = by_ws_main.get(sess[s]["workspace_root"], [])
            if mains:
                # Pick latest main session at or before this worktree session, else the earliest main session
                before = [m for m in mains if sess[m]["first"] <= sess[s]["first"]]
                anchor = before[-1] if before else mains[0]
                links.append(dict(source=anchor, target=s, kind="worktree", weight=1))
    files = collections.defaultdict(set)
    sess_files = collections.defaultdict(list)
    for sid, path in c.execute("SELECT session_id, path FROM touches ORDER BY ts DESC"):
        files[path].add(sid)
        if path not in sess_files[sid] and len(sess_files[sid]) < 12:
            sess_files[sid].append(path)
    for sid, flist in sess_files.items():
        if sid in sess:
            sess[sid]["files"] = flist
    shared = collections.Counter()
    for ss in files.values():
        ss = sorted(x for x in ss if x in sess)
        if len(ss) > 12:  # a file everyone edits says little
            continue
        for i, a in enumerate(ss):
            for b in ss[i + 1:]:
                shared[(a, b)] += 1
    links += [dict(source=a, target=b, kind="files", weight=k) for (a, b), k in shared.items()]
    hand = []
    for path, sid, root, ts, reason, request in c.execute("SELECT * FROM handoffs"):
        hand.append(dict(path=path, session=sid, ts=iso(ts), reason=reason, request=request))
        ws_r = sess[sid]["workspace_root"] if sid in sess else root
        nxt = [s for s in by_ws.get(ws_r, []) if s != sid and sess[s]["first"] >= iso(ts)]
        if sid in sess and nxt:
            links.append(dict(source=sid, target=nxt[0], kind="handoff", weight=1, path=path))
    st = c.execute("SELECT count(*), sum(n_msgs), sum(text_bytes), sum(stored_bytes) FROM sessions").fetchone()
    stats = dict(sessions=st[0], messages=st[1] or 0, text_mb=round((st[2] or 0) / 1e6, 2), stored_mb=round((st[3] or 0) / 1e6, 2))
    return dict(nodes=sess, links=links, handoffs=hand, stats=stats, known_roots=known_roots, sess_files=dict(sess_files))


def build_workspaces(nodes, git_wts):
    """Build grouped workspace -> worktrees + directories tree for the UI sidebar."""
    ws_map = {}
    for n in nodes.values():
        wr = n["workspace_root"]
        w = ws_map.setdefault(wr, dict(
            root=wr, name=n["workspace"], scratch=n.get("scratch", False),
            sessions=0, msgs=0, live=0, idle_live=0, last="",
            worktrees={}, dirs={},
        ))
        w["sessions"] += 1
        w["msgs"] += n.get("msgs", 0)
        if n.get("live"):
            if n.get("stale_live"):
                w["idle_live"] += 1
            else:
                w["live"] += 1
        if n.get("last", "") > w["last"]:
            w["last"] = n.get("last", "")
        wt_key = n.get("worktree") or ""
        wt_path = n.get("worktree_path") or wr
        wt = w["worktrees"].setdefault(wt_key, dict(
            name=wt_key or "main", key=wt_key, path=wt_path,
            branch=n.get("branch", ""), head="", exists=os.path.isdir(wt_path),
            sessions=0, live=0, last="",
        ))
        wt["sessions"] += 1
        if n.get("live") and not n.get("stale_live"):
            wt["live"] += 1
        if n.get("last", "") > wt["last"]:
            wt["last"] = n.get("last", "")
        rel = n.get("rel_cwd") or "."
        d = w["dirs"].setdefault(rel, dict(rel=rel, path=n.get("cwd") or wr, sessions=0, live=0, last=""))
        d["sessions"] += 1
        if n.get("live") and not n.get("stale_live"):
            d["live"] += 1
        if n.get("last", "") > d["last"]:
            d["last"] = n.get("last", "")

    # Merge live git worktrees discovered on disk (even if a worktree has 0 archived sessions yet)
    for wr, entries in git_wts.items():
        if wr not in ws_map:
            continue
        w = ws_map[wr]
        for e in entries:
            ep = e["path"]
            m = WT_RE.match(ep)
            wt_key = m.group(2) if m else ("" if ep == wr else os.path.basename(ep))
            wt = w["worktrees"].setdefault(wt_key, dict(
                name=wt_key or "main", key=wt_key, path=ep,
                branch="", head="", exists=True, sessions=0, live=0, last="",
            ))
            wt["branch"] = e.get("branch") or wt["branch"]
            wt["head"] = e.get("head") or wt["head"]
            wt["exists"] = os.path.isdir(ep)

    result = []
    for w in ws_map.values():
        wts = sorted(w["worktrees"].values(), key=lambda x: (x["key"] != "", -x["live"], -x["sessions"], x["name"]))
        dirs = sorted(w["dirs"].values(), key=lambda x: (x["rel"] != ".", -x["live"], -x["sessions"], x["rel"]))
        result.append(dict(
            root=w["root"], name=w["name"], scratch=w["scratch"],
            sessions=w["sessions"], msgs=w["msgs"], live=w["live"], idle_live=w["idle_live"], last=w["last"],
            worktrees=wts, dirs=dirs,
        ))
    result.sort(key=lambda x: x["last"], reverse=True)
    result.sort(key=lambda x: (1 if x["scratch"] else 0, -(1 if x["live"] else 0), -(1 if x["idle_live"] else 0)))
    return result


def graph():
    c = umem.db()
    try:
        key = (c.execute("SELECT count(*), max(archived), sum(n_msgs) FROM sessions").fetchone(),
               c.execute("SELECT count(*) FROM handoffs").fetchone(), c.execute("SELECT count(*), max(ts) FROM touches").fetchone())
        with _build:
            if _cache["key"] != key:
                _cache.update(key=key, graph=build_static(c))
        g = _cache["graph"]
        known_roots = g["known_roots"]
        sess_files = g["sess_files"]
        nodes = {k: dict(v, live=False, stale_live=False, task="", branch="") for k, v in g["nodes"].items()}
        live_cols = {r[1] for r in c.execute("PRAGMA table_info(live)")}
        has_live_agent = "agent" in live_cols
        l_cols = "session_id, project_root, project_name, cwd, pid, pidsig, started, last_seen, task, ended" + (", agent" if has_live_agent else "")
        live_rows = c.execute(f"SELECT {l_cols} FROM live").fetchall()
        live_sig = []
        for row in live_rows:
            sid, root, pname, cwd, pid, sig, started, seen, task, ended = row[:10]
            l_agent = (row[10] if has_live_agent and len(row) > 10 and row[10] else "")
            live = ended is None and bool(pid) and umem.pid_alive(pid, sig)
            if sid not in nodes:
                if not live:
                    continue
                ws_root, ws_name, wt_name, wt_path, rel_cwd = resolve_workspace(root, cwd, pname, known_roots)
                nodes[sid] = dict(
                    id=sid, project=pname, root=root, cwd=cwd, agent=l_agent,
                    workspace=ws_name, workspace_root=ws_root, worktree=wt_name, worktree_path=wt_path, rel_cwd=rel_cwd,
                    scratch=is_scratch(ws_name, ws_root),
                    first=iso(started), last=iso(seen), msgs=0, text_kb=0, stored_kb=0, top_terms=[],
                    files=sess_files.get(sid, []), branch="",
                )
            elif l_agent and not nodes[sid].get("agent"):
                nodes[sid]["agent"] = l_agent
            stale = _is_stale_live(seen) if live else False
            clean_task = umem.safe_task(task or "") if live else ""
            nodes[sid].update(live=live, stale_live=stale, task=clean_task)
            if live:
                live_sig.append((sid, iso(seen), clean_task, stale))
        git_wts = scan_git_worktrees([n["workspace_root"] for n in nodes.values()])
        wt_branch_by_path = {}
        for entries in git_wts.values():
            for e in entries:
                if e.get("path") and e.get("branch"):
                    wt_branch_by_path[e["path"]] = e["branch"]
        for n in nodes.values():
            n["branch"] = wt_branch_by_path.get(n.get("worktree_path") or n.get("workspace_root"), "")
        workspaces = build_workspaces(nodes, git_wts)
        active_live = sum(1 for n in nodes.values() if n["live"] and not n["stale_live"])
        idle_live = sum(1 for n in nodes.values() if n["live"] and n["stale_live"])
        stats = dict(
            g["stats"],
            db_mb=round(os.path.getsize(umem.DB) / 1e6, 2),
            live=active_live,
            idle_live=idle_live,
            workspaces=sum(1 for w in workspaces if not w["scratch"]),
            worktrees=sum(max(0, len([wt for wt in w["worktrees"] if wt["key"]])) for w in workspaces),
        )
        ver_raw = json.dumps([key, sorted(live_sig), sorted(wt_branch_by_path.items())], default=str)
        version = hashlib.sha1(ver_raw.encode("utf-8")).hexdigest()[:16]
        return dict(
            version=version,
            nodes=list(nodes.values()),
            links=g["links"],
            handoffs=g["handoffs"],
            workspaces=workspaces,
            stats=stats,
        )
    finally:
        c.close()


def search(q, project="", limit=40):
    c = umem.db()
    try:
        rows = umem.search_rows(c, q, project_like=project, limit=limit) if q.strip() else []
        cache, hits = {}, []
        words = [w.lower() for w in re.findall(r"\w+", q) if w.upper() not in ("OR", "AND", "NOT", "NEAR")]
        for sid, seq in rows:
            msgs = cache.setdefault(sid, umem.load(c, sid))
            if seq >= len(msgs):
                continue
            ts, role, text = msgs[seq]
            low = text.lower()
            pos = min([low.find(w) for w in words if w in low] or [0])
            hits.append(dict(session=sid, seq=seq, ts=ts, role=role, snippet=" ".join(text[max(0, pos - 120): pos + 220].split())))
        return dict(hits=hits)
    finally:
        c.close()


def ask(q, project="", use_model=True):
    key = (" ".join(q.lower().split()), project, use_model)
    hit = _asks.get(key)
    if hit and time.time() - hit[0] < 3600:
        return dict(hit[1], cached=True)
    if not _ask_lock.acquire(blocking=False):
        raise Busy("another question is being answered; try again in a few seconds")
    try:
        res = umem.ask(q, project, use_model=use_model)
    finally:
        _ask_lock.release()
    if not res.get("error"):
        _asks[key] = (time.time(), res)
        while len(_asks) > 100:
            _asks.popitem(last=False)
    return res


def session(sid, start, count):
    c = umem.db()
    try:
        msgs = umem.load(c, sid)
    finally:
        c.close()
    return dict(total=len(msgs), start=start, messages=[dict(seq=i, ts=m[0], role=m[1], text=m[2])
                                                        for i, m in enumerate(msgs) if start <= i < start + count])


class Bad(Exception):
    pass


class Busy(Exception):
    pass


def int_param(q, name, default, lo, hi):
    try:
        v = int(q.get(name, default))
    except (TypeError, ValueError):
        raise Bad(f"{name} must be a whole number")
    return max(lo, min(hi, v))


class H(BaseHTTPRequestHandler):
    timeout = 10  # a client that stops reading cannot hold a thread forever

    def log_message(self, *a):
        pass

    def reply(self, code, body, ctype="application/json"):
        b = body.encode() if isinstance(body, str) else body
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(b)
        except OSError:
            pass

    def do_GET(self):
        host = (self.headers.get("Host") or "").lower()
        if host not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):  # blocks DNS-rebinding pages
            return self.reply(403, json.dumps(dict(error="forbidden host")))
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/":
                body, ctype = open(os.path.join(HERE, "umem_web.html"), encoding="utf-8").read(), "text/html"
            elif u.path == "/d3.v7.9.0.min.js":
                body, ctype = open(os.path.join(HERE, "d3.v7.9.0.min.js"), "rb").read(), "text/javascript"
            elif not os.path.exists(umem.DB):
                return self.reply(503, json.dumps(dict(error="no archive yet: run umem.py ingest-all")))
            elif u.path == "/api/graph":
                body, ctype = json.dumps(graph(), ensure_ascii=False), "application/json"
            elif u.path == "/api/search":
                body, ctype = json.dumps(search(q.get("q", "")[:500], q.get("p", "")[:200]), ensure_ascii=False), "application/json"
            elif u.path == "/api/ask":
                if self.headers.get("X-Umem-Ask") != "1":  # set only by this page; a plain link or <img> from elsewhere cannot spend model calls
                    return self.reply(403, json.dumps(dict(error="missing X-Umem-Ask header")))
                if not q.get("q", "").strip():
                    raise Bad("q is required")
                body = json.dumps(ask(q["q"][:500], q.get("p", "")[:200], q.get("model", "1") != "0"), ensure_ascii=False)
                ctype = "application/json"
            elif u.path == "/api/session":
                if not q.get("id"):
                    raise Bad("id is required")
                body = json.dumps(session(q["id"], int_param(q, "start", 0, 0, 10**7), int_param(q, "count", 60, 1, 500)), ensure_ascii=False)
                ctype = "application/json"
            else:
                return self.reply(404, json.dumps(dict(error="not found")))
        except Bad as e:
            return self.reply(400, json.dumps(dict(error=str(e))))
        except Busy as e:
            return self.reply(429, json.dumps(dict(error=str(e))))
        except Exception as e:  # noqa: BLE001
            return self.reply(500, json.dumps(dict(error=type(e).__name__ + ": " + str(e)[:200])))
        self.reply(200, body, ctype)

    def do_POST(self):
        self.reply(405, json.dumps(dict(error="read-only")))

    do_PUT = do_DELETE = do_PATCH = do_POST


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8791)
    PORT = ap.parse_args().port
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    srv.daemon_threads = True
    srv.serve_forever()
