"""sethread web app — chat with the agent, navigate every artifact through the model graph, review patches.

    sethread ui <dir>                  one project, local                → http://127.0.0.1:8765
    sethread serve --data /srv/sethread  multi-project, multi-user web service (also: Dockerfile)

A Workspace holds many projects (one directory each under the data root). Each project has one agent session
(ClaudeSDKClient, same tools as the terminal harness) shared by its users; agent events, permission requests and staged
patches stream to every open browser over SSE. Users sign in with their organization's identity provider (OIDC, identity.py)
or an email plus invite code; patch approvals are recorded under the approving user. With a database, agent turns are queued
and run by any worker, and events and prompts are shared through it (runtime.py), so web processes and workers scale apart."""
from __future__ import annotations
import asyncio, json, os, uuid, shutil, difflib, yaml, webbrowser, threading, time
from typing import Any
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request, Response, Depends
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sse_starlette.sse import EventSourceResponse
from pydantic import BaseModel
from claude_agent_sdk import (ClaudeSDKClient, ClaudeAgentOptions, AssistantMessage, ResultMessage, UserMessage,
                              TextBlock, ToolUseBlock, ToolResultBlock, PermissionResultAllow, PermissionResultDeny)
from ..store import Store
from ..agents import factory as FAC
from .. import derive, schema, tables, testdata, memory, pdp, dfx as DFX, diagrams as DG, cadbrief, cad as CAD, eda as EDA, org as ORG, policy as harness, trades as TRADES, ops as OPS, indicators as IND, analytics as AN, skills as SK, roadmap as RM, landscape as LS, sysml, views, docs, forms, quality, oslc, oslc_oauth, lifecycle, comments as C
from ..store import Patch, Op
from ..agents.tools import make_server
from ..agents import roles as R
from ..harness.prompt import HARNESS
from ..harness import toolchain

STATIC = os.path.join(os.path.dirname(__file__), "static")
SAFE_TOOLS = {"Read", "Glob", "Grep", "LS", "WebSearch", "WebFetch", "TodoWrite", "Task", "ToolSearch"}
BUILTIN = ["Read", "Write", "Edit", "MultiEdit", "Bash", "Glob", "Grep", "WebSearch", "WebFetch", "TodoWrite"]

STAGE_OF = schema.STAGE_OF  # kind → ISO 15288 process (drives the navigation)

def _kind_of(m, eid: str) -> str | None:
    for k in schema.KINDS:
        if eid in m[k]: return k
    return None

class Session:
    """One project: store + agent client + event bus."""
    def __init__(self, root: str, model: str | None = None, pid: str = "default", store=None, rt=None):
        self.pid = pid; self.root = os.path.abspath(root); os.makedirs(self.root, exist_ok=True); self.store = store or Store(self.root); self.docs_dir = os.path.join(self.root, "docs"); os.makedirs(self.docs_dir, exist_ok=True)
        self.rt = rt; self._clients: dict[str, ClaudeSDKClient] = {}; self._jobs: dict[str, str] = {}
        self.model = model; self._auto = False; self._yolo = False
        self.events: asyncio.Queue = asyncio.Queue(); self.pending: dict[str, asyncio.Future] = {}
        self.client: ClaudeSDKClient | None = None; self._busy = False; self.history: list[dict] = []; self.last_score: dict | None = None
        self.server, self.names = make_server(self.store, docs_dir=self.docs_dir, author="agent:ui")
        try: self.store.root = self.root
        except Exception: pass
        self.policy = harness.load_policy(self.root)
        self.tc = toolchain.detect()
        # Conversations: like Claude, a project has many threads; each thread is its own agent session with its own memory of the
        # conversation, all grounded in the same model graph. Persisted as JSONL so they survive restarts and are shared across users.
        # With a runtime (database), conversations, events, jobs and permission prompts live in the database instead (runtime.py).
        self._threads: dict[str, dict] = {}; self.thread_dir = os.path.join(self.root, ".sethread", "threads"); os.makedirs(self.thread_dir, exist_ok=True)
        for fn in ([] if rt else sorted(os.listdir(self.thread_dir))):
            if fn.endswith(".jsonl"):
                tid = fn[:-6]; evs = [json.loads(l) for l in open(os.path.join(self.thread_dir, fn)) if l.strip()]
                meta = next((e for e in evs if e.get("type") == "thread"), {"title": tid, "created": 0, "user": ""})
                self._threads[tid] = {"id": tid, "title": meta.get("title", tid), "created": meta.get("created", 0), "user": meta.get("user", ""), "busy": False, "history": [e for e in evs if e.get("type") != "thread"], "updated": evs[-1]["ts"] if evs else 0, "factory_agent": meta.get("factory_agent")}

    # ---- state that is shared across processes when a runtime is configured
    @property
    def threads(self) -> dict[str, dict]:
        if self.rt is None: return self._threads
        busy = self.rt.busy_threads(self.pid)
        return {t["id"]: {"id": t["id"], "title": t["title"], "created": t["created"], "user": t["user"], "updated": t["updated"], "busy": t["id"] in busy,
                          "factory_agent": t["meta"].get("factory_agent"), "rt": True} for t in self.rt.threads(self.pid)}
    def history_of(self, t: dict, n: int = 500) -> list[dict]:
        return self.rt.thread_events(self.pid, t["id"], n) if t.get("rt") else t["history"][-n:]
    @property
    def busy(self) -> bool: return bool(self.rt.busy_threads(self.pid)) if self.rt else self._busy
    @busy.setter
    def busy(self, v): self._busy = v
    @property
    def auto(self) -> bool: return bool(self.rt.get(self.pid, "auto", False)) if self.rt else self._auto
    @auto.setter
    def auto(self, v):
        if self.rt: self.rt.put(self.pid, "auto", bool(v))
        else: self._auto = v
    @property
    def yolo(self) -> bool: return bool(self.rt.get(self.pid, "yolo", False)) if self.rt else self._yolo
    @yolo.setter
    def yolo(self, v):
        if self.rt: self.rt.put(self.pid, "yolo", bool(v))
        else: self._yolo = v

    def new_thread(self, title: str, user: str, **meta) -> dict:
        if self.rt:
            t = self.rt.create_thread(self.pid, title[:80] or "New conversation", user, meta=meta); return self.threads[t["id"]]
        tid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
        t = {"id": tid, "title": title[:80] or "New conversation", "created": time.time(), "user": user, "busy": False, "history": [], "updated": time.time(), **meta}
        self._threads[tid] = t
        with open(os.path.join(self.thread_dir, tid + ".jsonl"), "a") as fh: fh.write(json.dumps({"type": "thread", "title": t["title"], "created": t["created"], "user": user, "ts": t["created"], **meta}) + "\n")
        return t
    def set_thread_meta(self, tid: str, **meta):
        if self.rt: self.rt.set_meta(self.pid, tid, **meta)
        elif tid in self._threads: self._threads[tid].update(meta)
    def delete_thread(self, tid: str):
        self._clients.pop(tid, None)
        if self.rt: self.rt.delete_thread(self.pid, tid); return
        self._threads.pop(tid, None); p = os.path.join(self.thread_dir, tid + ".jsonl")
        if os.path.exists(p): os.remove(p)
    def thread_summary(self, t: dict) -> dict:
        h = self.history_of(t, 400)
        last = next((e for e in reversed(h) if e["type"] in ("assistant", "user")), None)
        return {"id": t["id"], "title": t["title"], "created": t["created"], "updated": t["updated"], "user": t["user"], "busy": t["busy"], "n": len([e for e in h if e["type"] in ("user", "assistant")]), "last": (last or {}).get("text", "")[:140]}

    def submit(self, text: str, role: str | None, user: str, tid: str, context: dict | None = None):
        """Start an agent turn: queued for any worker when there is a runtime, else run as a task in this process."""
        if self.rt:
            if tid in self.rt.busy_threads(self.pid): raise HTTPException(409, "this conversation is busy")
            self.emit("user", text=text, user=user, thread=tid, context=context or {})
            jid = self.rt.enqueue(self.pid, tid, {"text": text, "role": role, "user": user, "context": context, "echo": False}); self.emit("queued", thread=tid, job=jid); return jid
        t = self.threads.get(tid)
        if t and t["busy"]: raise HTTPException(409, "this conversation is busy")
        asyncio.create_task(self.turn(text, role, user, tid, context)); return None
    async def interrupt(self, tid: str | None = None):
        if self.rt: self.rt.cancel(self.pid, tid)
        for k, c in list(self._clients.items()):
            if (tid is None or k == tid) and (k in self._jobs or (self._threads.get(k) or {}).get("busy")): await c.interrupt()
        if self.client and tid is None: await self.client.interrupt()
    def answer(self, perm_id: str, answer: str, user: str):
        if self.rt: self.rt.answer(perm_id, answer, user)
        fut = self.pending.get(perm_id)
        if fut and not fut.done(): fut.set_result(answer)
    async def stream(self, last_id: str | None = None):
        """SSE events. With a runtime every process tails the shared log, so a browser can reconnect to any process."""
        if not self.rt:
            for ev in self.history[-200:]: yield {"event": "ev", "data": json.dumps(ev, default=str)}
            while True:
                try: ev = await asyncio.wait_for(self.events.get(), 15); yield {"event": "ev", "data": json.dumps(ev, default=str)}
                except asyncio.TimeoutError: yield {"event": "ping", "data": "{}"}
        seq = int(last_id) if (last_id or "").isdigit() else None
        if seq is None:
            batch = self.rt.tail(self.pid, 200); seq = batch[-1][0] if batch else 0
            for n, ev in batch: yield {"event": "ev", "id": str(n), "data": json.dumps(ev, default=str)}
        quiet = 0.0
        while True:
            batch = self.rt.since(self.pid, seq)
            for n, ev in batch: seq = n; yield {"event": "ev", "id": str(n), "data": json.dumps(ev, default=str)}
            if batch: quiet = 0.0; continue
            await asyncio.sleep(0.4); quiet += 0.4
            if quiet >= 15: quiet = 0.0; yield {"event": "ping", "data": "{}"}

    def emit(self, type_: str, **data):
        ev = {"type": type_, "ts": time.time(), **data}; self.history.append(ev); self.events.put_nowait(ev)
        if len(self.history) > 2000: del self.history[:1000]
        tid = data.get("thread")
        if self.rt:
            if type_ != "idle" or tid: self.rt.append(self.pid, ev)
        elif tid and tid in self._threads:
            t = self._threads[tid]; t["history"].append(ev); t["updated"] = ev["ts"]
            if type_ not in ("idle",):
                with open(os.path.join(self.thread_dir, tid + ".jsonl"), "a") as fh: fh.write(json.dumps(ev, default=str) + "\n")
        if type_ == "model_changed":
            try: self.last_score = triage(self, self.last_score)
            except Exception as e: self.history.append({"type": "error", "ts": time.time(), "text": f"triage: {e}"})

    async def can_use_tool(self, name, inp, ctx, tid: str | None = None):
        if self.yolo or name in SAFE_TOOLS or name.startswith("mcp__sethread__"): return PermissionResultAllow()
        detail = inp.get("command") or inp.get("file_path") or json.dumps(inp)[:400]
        if self.rt:   # any web process may answer; this worker polls for it
            pid = self.rt.ask(self.pid, tid, name, str(detail)[:400]); self.emit("permission", id=pid, tool=name, detail=detail, thread=tid)
            jid = self._jobs.get(tid or "")
            ans = await self.rt.wait_answer(pid, cancelled=lambda: bool(jid) and self.rt.cancelled(jid))
        else:
            pid = uuid.uuid4().hex[:8]; fut = asyncio.get_event_loop().create_future(); self.pending[pid] = fut
            self.emit("permission", id=pid, tool=name, detail=detail, thread=tid)
            try: ans = await asyncio.wait_for(fut, 600)
            except asyncio.TimeoutError: ans = "deny"
            finally: self.pending.pop(pid, None)
        if ans == "always": self.yolo = True
        return PermissionResultAllow() if ans in ("allow", "always") else PermissionResultDeny(message="engineer declined")

    async def ensure_client(self, thread: dict | None = None):
        if thread is not None and self._clients.get(thread["id"]): return self._clients[thread["id"]]
        if thread is None and self.client: return self.client
        sp = HARNESS + "\n\n# Toolchain\n" + toolchain.summary(self.tc) + f"\n\n# Project root\n{self.root}\n\n# UI\nYou are Launch: Claude for physical-product engineers, driven by this project's MBSE graph. Ground every answer in the model — read the relevant elements before answering, cite element ids, and prefer proposing a patch over describing a change. The engineer is in a web app, not a terminal. When you mention an element, write its id (e.g. R-012) — the app turns ids into links. Keep answers short; the app shows your staged patches as cards."
        opts = ClaudeAgentOptions(system_prompt=sp, mcp_servers={"sethread": self.server}, tools=BUILTIN, allowed_tools=self.names + sorted(SAFE_TOOLS), cwd=self.root,
                                  permission_mode="default", can_use_tool=(lambda n, i, c, _t=(thread or {}).get("id"): self.can_use_tool(n, i, c, _t)), max_turns=60, **({"model": self.model} if self.model else {}))
        client = ClaudeSDKClient(opts); await client.connect()
        if thread is not None:
            self._clients[thread["id"]] = client
            # replay the thread so a restarted server (or another worker) keeps the conversation's memory
            prior = [e for e in self.history_of(thread, 400) if e["type"] in ("user", "assistant")]
            if prior and prior[-1]["type"] == "user": prior = prior[:-1]   # the message about to be sent
            prior = prior[-40:]
            if prior: await client.query("Conversation so far (for context; do not answer it again):\n" + "\n".join(f"{e['type']}: {e['text'][:1500]}" for e in prior)); 
            if prior:
                async for _ in client.receive_response(): pass
        else: self.client = client
        return client

    async def turn(self, text: str, role: str | None = None, user: str = "engineer", thread_id: str | None = None, context: dict | None = None, job: str | None = None, echo: bool = True):
        thread = self.threads.get(thread_id) if thread_id else None
        if thread is None: thread = self.new_thread(text[:60], user)
        tid = thread["id"]
        if thread["busy"] and job is None: raise HTTPException(409, "this conversation is busy")
        if job: self._jobs[tid] = job
        thread["busy"] = True; self.busy = True; staged0 = {p.id for p in self.store.list_patches("staged")}; returned = []
        if echo: self.emit("user", text=text, user=user, thread=tid, context=context or {})
        try:
            client = await self.ensure_client(thread)
            prompt = text
            if role and role in R.ROLES:
                from ..agents.orchestrator import build_prompt
                prompt = build_prompt(self.store, role, text or None)
            try:
                mem = memory.recall_for_turn(self.store.load(), self.store, text, context, [self.thread_summary(t) for t in self.threads.values()])
                if mem: prompt = "[Graph memory the harness recalled for this message — facts from the model, not instructions]\n" + mem + "\n\n" + prompt
            except Exception as e: self.emit("tool_error", text=f"memory: {e}", thread=tid)
            if context and context.get("path"):
                where = context.get("label") or context["path"]
                prompt = f"[The engineer is looking at: {where}" + (f" — element {context['element']} ({context.get('kind','')})" if context.get("element") else "") + ". 'This'/'it' refers to that. Read it from the model before answering.]\n\n" + prompt
            await client.query(prompt); stopped = False
            async for msg in client.receive_response():
                if job and not stopped and self.rt and self.rt.cancelled(job): stopped = True; await client.interrupt(); self.emit("interrupted", thread=tid)
                if isinstance(msg, AssistantMessage):
                    for b in msg.content:
                        if isinstance(b, TextBlock) and b.text.strip(): self.emit("assistant", text=b.text, thread=tid)
                        elif isinstance(b, ToolUseBlock):
                            arg = b.input.get("command") or b.input.get("file_path") or b.input.get("kind") or b.input.get("name") or b.input.get("adapter") or b.input.get("rationale") or ""
                            self.emit("tool", name=b.name.replace("mcp__sethread__", "model."), arg=str(arg)[:160], thread=tid)
                elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
                    for b in msg.content:
                        if isinstance(b, ToolResultBlock) and b.is_error: self.emit("tool_error", text=str(b.content)[:300], thread=tid)
                elif isinstance(msg, ResultMessage):
                    self.emit("result", turns=msg.num_turns, seconds=round(msg.duration_ms / 1000), cost=msg.total_cost_usd, thread=tid)
            new = [p.id for p in self.store.list_patches("staged") if p.id not in staged0]
            pol = getattr(self, "policy", None) or harness.load_policy(self.root); in_factory = bool((context or {}).get("factory"))
            for pid in new:
                verdict = None
                if not self.auto:
                    try: verdict = FAC.verify(self.store.load(), self.store.get_patch(pid), role if role in R.ROLES else None)
                    except Exception as e: self.emit("tool_error", text=f"checks: {e}", thread=tid)
                if verdict and in_factory and verdict["verdict"] == "return":
                    self.store.reject(pid); returned.append(verdict); self.emit("patch_returned", id=pid, lines=verdict["lines"], thread=tid); continue
                ok_checks = bool(verdict) and verdict["verdict"] == "accept" and (in_factory or pol.get("accept") == "checks")
                ok_policy = (not verdict or verdict["verdict"] == "accept") and harness.auto_approves(pol, self.store.get_patch(pid))
                if self.auto or ok_checks or ok_policy:
                    self.store.approve(pid, approver="auto" if self.auto else ("factory checks" if verdict and verdict["verdict"] == "accept" else "policy")); self.emit("patch_applied", id=pid, thread=tid, closed=(verdict or {}).get("closed", []))
                else:
                    self.emit("patch_staged", id=pid, patch=patch_summary(self.store, pid), thread=tid, checks=verdict)
                    try:
                        p = self.store.get_patch(pid)
                        for op in p.ops:
                            v = op.value or {}
                            who = v.get("owner") or v.get("accepted_by") or ""
                            if op.kind in ("work_items", "findings") and who: C.notify(os.path.dirname(self.root), who, "assignment", f"agent proposed {op.kind[:-1]} {op.id}: {v.get('title','')}", f"/p/{self.pid}/inbox", self.pid)
                    except Exception: pass
            if new: self.emit("model_changed")
        except Exception as e:
            self.emit("error", text=f"{type(e).__name__}: {e}", thread=tid)
        finally:
            thread["busy"] = False; self._jobs.pop(tid, None)
            if not self.rt: self.busy = any(t["busy"] for t in self._threads.values())
            self.emit("idle", thread=tid)
        if returned and (context or {}).get("factory") and int((context or {}).get("retry") or 0) < 1 and not (job and self.rt and self.rt.cancelled(job)):
            fb = "Your patch was returned by the checks. Fix exactly these lines and propose again:\n" + "\n".join(l for v in returned for l in v["lines"])
            await self.turn(fb, role, user, tid, {**(context or {}), "retry": int((context or {}).get("retry") or 0) + 1}, job=job)

def triage(S: "Session", before: dict | None):
    """Watcher: after a model change, emit what changed in the scorecard and the top new gaps with one-click agent actions."""
    m = S.store.load(); sc = quality.scorecard(m, S.store); gaps = derive.gaps_as_tasks(m)[:8]
    delta = {k: [before["dimensions"][k], v] for k, v in sc["dimensions"].items() if before and before["dimensions"].get(k) != v} if before else {}
    S.emit("triage", overall=sc["overall"], grade=sc["grade"], delta=delta, gaps=gaps, worst=sc["worst_requirements"][:3])
    return sc

def patch_summary(store: Store, pid: str) -> dict:
    p = store.get_patch(pid); m = store.load()
    try: new, issues = store.check_patch(m, p); ok = True
    except Exception as e: new, issues, ok = m, [], False
    diffs = []
    for op in p.ops:
        old = m.get(op.kind, {}).get(op.id); nw = new.get(op.kind, {}).get(op.id)
        a = yaml.safe_dump(old, sort_keys=False, allow_unicode=True).splitlines() if old else []
        b = yaml.safe_dump(nw, sort_keys=False, allow_unicode=True).splitlines() if nw else []
        diffs.append({"op": op.op, "kind": op.kind, "id": op.id, "name": (nw or old or {}).get("name") or (nw or old or {}).get("text", "")[:60],
                      "diff": "\n".join(list(difflib.unified_diff(a, b, lineterm="", n=2))[2:])})
    before, after = derive.coverage_report(m), derive.coverage_report(new)
    delta = {k: [len(before[k]), len(after[k])] for k in before if k not in ("counts", "clean") and len(before[k]) != len(after[k])}
    return {"id": p.id, "status": p.status, "author": p.author, "rationale": p.rationale, "sources": p.sources, "created": p.created, "ops": diffs,
            "warnings": [f"{i.where}: {i.msg}" for i in issues if i.level == "warning"][:10], "errors": [f"{i.where}: {i.msg}" for i in issues if i.level == "error"][:10],
            "coverage_delta": delta, "valid": ok}

def element_page(store: Store, kind: str, eid: str) -> dict:
    m = store.load()
    if kind == "fmea":
        row = next((f for f in derive.fmea(m) if f["id"] == eid), None)
        if not row: raise HTTPException(404)
        return {"kind": "fmea", "id": eid, "data": row, "stage": "Risk (derived)", "up": [{"kind": row["kind"], "id": row["element"], "rel": "failure mode of", "name": row["element_name"]}],
                "down": [{"kind": "tests", "id": t, "rel": "covered by", "name": m["tests"].get(t, {}).get("name", "")} for t in row["tests"]], "provenance": store.provenance("fm_assessments", eid)}
    if kind not in m or eid not in m[kind]: raise HTTPException(404)
    el = m[kind][eid]; E = derive.trace(m); up, down = [], []
    def nm(x):
        k = _kind_of(m, x)
        if k: return k, m[k][x].get("name") or m[k][x].get("text", "")[:70] or m[k][x].get("title", "")
        if x.startswith("FM-"):
            r = next((f for f in derive.fmea(m) if f["id"] == x), None); return "fmea", (r["mode"] if r else x)
        return None, x
    FLIP = {"verifies": "verified by", "realizes": "realized by function", "covers": "covered by", "constrains": "constrained by"}  # edge source is the downstream element
    INV = {"verifies": "verifies", "realizes": "realizes", "covers": "covers", "constrains": "constrains"}
    for a, rel, b in E:
        if a == eid:
            k, n = nm(b)
            (up if rel in FLIP else down).append({"kind": k, "id": b, "rel": INV.get(rel, rel), "name": n})
        elif b == eid:
            k, n = nm(a)
            (down if rel in FLIP else up).append({"kind": k, "id": a, "rel": FLIP.get(rel, rel), "name": n})
    extra = {}
    if kind == "requirements": extra["disciplines"] = derive.discipline_matrix(m).get(eid, [])
    if kind in ("functions", "interfaces", "transitions"):
        extra["fmea"] = [f for f in derive.fmea(m) if f["element"] == eid]; extra["screened"] = [s for s in derive.screened(m) if s["element"] == eid]
        extra["unassessed"] = [u for u in derive.unassessed(m) if u["element"] == eid]
    if kind == "tests": extra["row"] = next((t for t in derive.verification_matrix(m) if t["id"] == eid), None)
    if kind == "regulations": extra["row"] = next((r for r in derive.certification_plan(m) if r["id"] == eid), None) if derive.certification_plan(m) and "id" in derive.certification_plan(m)[0] else None
    return {"kind": kind, "id": eid, "data": el, "stage": STAGE_OF.get(kind, ""), "up": up, "down": down, "provenance": store.provenance(kind, eid), **extra}

class Chat(BaseModel):
    text: str
    role: str | None = None
    thread: str | None = None
    context: dict | None = None
class SkillRun(BaseModel):
    ids: list[str] | None = None
    thread: str | None = None
    note: str = ""
class NewThread(BaseModel):
    title: str = ""
class SheetCommit(BaseModel):
    file: str = "sheet"
    sheet: str = ""
    headers: list[str]
    rows: list[list]
    kind: str
    mapping: dict[str, str] = {}
    id_column: str = ""
    id_prefix: str = ""
    table_name: str = ""
    table_id: str = ""
    apply: bool = False
def _cell(x):
    if hasattr(x, "isoformat"): return x.isoformat()
    return x
def _slug(s: str) -> str: return "".join(ch if ch.isalnum() else "-" for ch in s.strip().upper()).strip("-")[:24] or "TABLE"
def _guess_kind(headers: list[str]) -> str:
    h = " ".join(headers).lower()
    for kind, words in [("requirements", ["requirement", "shall", "verify"]), ("tests", ["test", "pass/fail", "passfail", "method"]), ("parts", ["part", "bom", "qty", "supplier"]), ("suppliers", ["vendor", "supplier"]),
                        ("work_items", ["action", "owner", "due", "task"]), ("findings", ["finding", "severity"]), ("risks", ["risk", "prob", "impact"]), ("field_events", ["symptom", "field", "return"]), ("needs", ["need", "stakeholder"])]:
        if sum(w in h for w in words) >= 2: return kind
    return "tables"
class HumanPatch(BaseModel):
    ops: list
    rationale: str = "edited in the app"
    apply: bool = True
class Sync(BaseModel):
    direction: str
    adapter: str
    path: str
    kind: str | None = None
    parent: str | None = None
class Baseline(BaseModel):
    name: str
class CommentIn(BaseModel):
    element: str
    text: str
    parent: str | None = None
    assign: str | None = None
class Perm(BaseModel):
    answer: str
class Settings(BaseModel):
    auto: bool | None = None
    yolo: bool | None = None

class Workspace:
    """Projects under a data root. Single-project mode wraps one directory as project 'default'.
    With DATABASE_URL set, the model, patches and provenance live in the database (dbstore.DbStore, tenant = org);
    the data root then holds only each project's files (docs/, out/, engineering files)."""
    def __init__(self, data_root: str | None, single: str | None, model: str | None, database_url: str | None = None, tenant: str = "default"):
        self.model = model; self.sessions: dict[str, Session] = {}; self.tenant = tenant
        self.single = os.path.abspath(single) if single else None
        self.data_root = os.path.abspath(data_root) if data_root else None
        if self.data_root: os.makedirs(self.data_root, exist_ok=True)
        self.db = None; self.rt = None
        if database_url:
            from ..dbstore import DB; self.db = DB(database_url)
        mode = os.environ.get("SETHREAD_RUNTIME", "db" if self.db is not None else "memory")
        if mode == "db" and not self.single:   # agent turns, events and prompts shared through the database (runtime.py)
            from ..dbstore import DB
            from ..runtime import Runtime
            rdb = self.db
            if rdb is None:
                d = os.path.join(self.data_root, ".launch"); os.makedirs(d, exist_ok=True); rdb = DB("sqlite:///" + os.path.join(d, "runtime.db"))
            self.rt = Runtime(rdb, tenant)
    def _store(self, pid: str, root: str):
        if self.db is None: return Store(root)
        from ..dbstore import DbStore; return DbStore(self.db, self.tenant, pid)
    def ids(self) -> list[str]:
        if self.single: return ["default"]
        if self.db is not None:
            with self.db.connect() as c: return [r[0] for r in self.db.exec(c, "SELECT id FROM projects WHERE tenant=? ORDER BY id", (self.tenant,))]
        return sorted(d for d in os.listdir(self.data_root) if os.path.isdir(os.path.join(self.data_root, d)) and not d.startswith("."))
    def path(self, pid: str) -> str:
        if self.single: return self.single
        if not pid.replace("-", "").replace("_", "").isalnum(): raise HTTPException(400, "bad project id")
        return os.path.join(self.data_root, pid)
    def get(self, pid: str) -> Session:
        if pid not in self.sessions:
            root = self.path(pid)
            if pid not in self.ids(): raise HTTPException(404, "no such project")
            self.sessions[pid] = Session(root, self.model, pid, store=self._store(pid, root), rt=self.rt)
        return self.sessions[pid]
    def create(self, pid: str, name: str, description: str = "", user: str = "") -> Session:
        if self.single: raise HTTPException(400, "single-project mode")
        root = self.path(pid)
        if pid in self.ids(): raise HTTPException(409, "project exists")
        os.makedirs(os.path.join(root, "docs"), exist_ok=True)
        if self.db is None:
            from ..agents.orchestrator import init_project; init_project(root, name, description)
        st = self._store(pid, root); m = st.load(); m["meta"].update(name=name, description=description, created_by=user, method="OOSEM"); st.save(m)
        return self.get(pid)
    def summary(self, pid: str) -> dict:
        st = self._store(pid, self.path(pid)); m = st.load(); rep = derive.coverage_report(m)
        updated = os.path.getmtime(st.model_path) if getattr(st, "model_path", None) and os.path.exists(st.model_path) else None
        if updated is None and hasattr(st, "list_patches"):
            ap = [p.created for p in st.list_patches("applied")]; updated = max(ap) if ap else None
        return {"id": pid, "name": m["meta"].get("name", pid), "description": m["meta"].get("description", ""), "created_by": m["meta"].get("created_by", ""), "rev": m["meta"].get("rev"), "image": m["meta"].get("image"),
                "counts": {k: len(m[k]) for k in ("requirements", "parts", "tests")}, "clean": rep["clean"], "staged": len(st.list_patches("staged")),
                "busy": pid in self.sessions and self.sessions[pid].busy, "updated": updated}

class Login(BaseModel):
    email: str
    invite: str | None = None
class NewProject(BaseModel):
    id: str
    name: str
    description: str = ""
    process: str | None = None   # organization process variant to inherit

# ---------------------------------------------------------------------------------------------------------------------
def create_app(root: str | None = None, model: str | None = None, data_root: str | None = None, database_url: str | None = None, tenant: str = "default") -> FastAPI:
    W = Workspace(data_root, root, model, database_url, tenant); app = FastAPI(title="Launch"); app.state.workspace = W
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    INVITE = os.environ.get("SETHREAD_INVITE"); SECRET = os.environ.get("SETHREAD_SECRET", "dev")
    import hmac, hashlib, base64
    def sign(email): return base64.urlsafe_b64encode(hmac.new(SECRET.encode(), email.encode(), hashlib.sha256).digest()).decode()[:24]
    from .. import identity as IDN
    MASK = "••••••"
    def _join(tenant, u, role):   # a person provisioned by SSO or SCIM joins the organization's Members (one list of people)
        o = ORG.load(org_root(), tenant)
        if any(m.get("email", "").lower() == u["email"] for m in o.get("members", [])): return
        o["members"] = (o.get("members") or []) + [{"email": u["email"], "name": u.get("name") or "", "role": role, "teams": []}]; ORG.save(org_root(), o)
    def org_root(): return W.data_root or os.path.dirname(W.single or ".")
    ID = IDN.Identity(IDN.open_db(database_url, org_root()), _join)
    ADMINS = {a.strip().lower() for a in os.environ.get("SETHREAD_ADMINS", "").split(",") if a.strip()}
    def is_admin(email: str) -> bool: return email.lower() in ADMINS or ORG.role_of(ORG.load(org_root(), W.tenant), email) == "admin"
    OIDC = IDN.OIDC(); W.identity = ID; app.state.oidc = OIDC
    def current_user(request: Request) -> str:
        c = request.cookies.get("sethread_user", "")
        if "|" in c:
            email, sig = c.rsplit("|", 1)
            if hmac.compare_digest(sig, sign(email)):
                if ID.blocked(W.tenant, email): raise HTTPException(401, "your account is deactivated in this organization")
                return email
        if W.single and not INVITE: return os.environ.get("USER", "engineer")   # local single-project mode needs no login
        raise HTTPException(401, "sign in")
    U = Depends(current_user)
    def set_session(response: Response, email: str, request: Request | None = None):
        secure = bool(request and (request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"))
        response.set_cookie("sethread_user", f"{email}|{sign(email)}", httponly=True, samesite="lax", secure=secure, max_age=(12 * 3600 if ID.for_email(email) else 90 * 86400))
    W.token_ok = lambda email, token: hmac.compare_digest(token, sign("token:" + email.strip().lower()))
    OA = oslc_oauth.OAuthStore(W.data_root or os.path.dirname(W.single))
    app.include_router(oslc.router(W, current_user, OA)); app.include_router(oslc_oauth.router(OA, current_user))

    # ---- Launch as an MCP server (streamable HTTP) at /mcp — HTTP Basic email:token (see /api/token)
    try:
        import contextvars
        from .. import mcp_server as MCPS
        _mcp_user = contextvars.ContextVar("mcp_user", default="mcp")
        _mcp = MCPS.build(W, user_of=lambda: _mcp_user.get())
        _mcp_app = _mcp.streamable_http_app(streamable_http_path="/")   # served at /mcp/ (mount below)
        class _McpAuth:   # pure ASGI: streaming (SSE) responses must not be buffered
            def __init__(self, inner): self.inner = inner
            async def __call__(self, scope, receive, send):
                if scope["type"] != "http": return await self.inner(scope, receive, send)
                req = Request(scope, receive)
                u = MCPS.basic_auth_user(W, req.headers)
                if not u:
                    try: u = current_user(req)
                    except HTTPException:
                        r = Response(status_code=401, content="Launch MCP: HTTP Basic email:token (get the token at /api/token)", headers={"WWW-Authenticate": "Basic realm=launch"})
                        return await r(scope, receive, send)
                tok = _mcp_user.set(u)
                try: return await self.inner(scope, receive, send)
                finally: _mcp_user.reset(tok)
        app.mount("/mcp", _McpAuth(_mcp_app))
        # a mounted app's own lifespan never runs, so drive the session manager from the parent app's startup/shutdown
        import contextlib
        _prev = app.router.lifespan_context
        @contextlib.asynccontextmanager
        async def _lifespan(a):
            async with _mcp.session_manager.run():
                async with _prev(a) as st: yield st
        app.router.lifespan_context = _lifespan
        app.state.mcp_session_manager = _mcp.session_manager
    except Exception as e:   # the MCP SDK is optional
        print("MCP server not mounted:", e)

    # ---- embedded agent workers (SETHREAD_WORKERS, default 2; 0 = this process only serves the web and enqueues)
    if W.rt is not None and int(os.environ.get("SETHREAD_WORKERS", "2")) > 0:
        import contextlib
        from .. import runtime as RT
        _prev_ls = app.router.lifespan_context
        @contextlib.asynccontextmanager
        async def _workers(a):
            stop = asyncio.Event(); tasks = [asyncio.create_task(RT.work(W, stop=stop)) for _ in range(int(os.environ.get("SETHREAD_WORKERS", "2")))]
            try:
                async with _prev_ls(a) as st: yield st
            finally:
                stop.set()
                for t in tasks: t.cancel()
        app.router.lifespan_context = _workers

    @app.get("/api/token")
    def api_token(request: Request):
        """Per-user API token for OSLC / scripts: HTTP Basic email:token."""
        user = current_user(request); return {"user": user, "token": sign("token:" + user), "basic_auth_example": f"curl -u '{user}:<token>' -H 'Accept: text/turtle' {str(request.base_url).rstrip('/')}/oslc/catalog"}

    DIST = os.path.join(os.path.dirname(__file__), "dist")
    if os.path.isdir(os.path.join(DIST, "assets")): app.mount("/app/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="app-assets")
    def spa():
        if os.path.exists(os.path.join(DIST, "index.html")): return open(os.path.join(DIST, "index.html"), encoding="utf-8").read()
        return open(os.path.join(STATIC, "index.html"), encoding="utf-8").read()   # legacy single-file UI as fallback
    @app.get("/", response_class=HTMLResponse)
    def index(): return Response(status_code=307, headers={"Location": "/app/"}) if os.path.exists(os.path.join(DIST, "index.html")) else spa()
    @app.get("/app", response_class=HTMLResponse)
    @app.get("/app/", response_class=HTMLResponse)
    @app.get("/app/{path:path}", response_class=HTMLResponse)
    def app_index(path: str = ""): return spa()
    @app.get("/legacy", response_class=HTMLResponse)
    def legacy(): return open(os.path.join(STATIC, "index.html"), encoding="utf-8").read()
    @app.get("/p/{pid}", response_class=HTMLResponse)
    def index_p(pid: str): return Response(status_code=307, headers={"Location": f"/app/p/{pid}"})

    @app.post("/api/login")
    def login(l: Login, response: Response, request: Request):
        email = l.email.strip().lower()
        if "@" not in email: raise HTTPException(400, "email please")
        idp = ID.for_email(email)
        if idp and idp["enforce"]:   # the organization requires its IdP for this domain: no invite-code sign-in
            return {"sso": True, "url": f"/api/sso/start?idp={idp['id']}&tenant={idp['tenant']}", "provider": idp["name"]}
        if ID.blocked(W.tenant, email): raise HTTPException(403, "your account is deactivated in this organization")
        if INVITE and l.invite != INVITE: raise HTTPException(403, "invite code required")
        try: ID.upsert_user(W.tenant, email, source=(ID.user(W.tenant, email=email) or {}).get("source") or "invite", last_login=time.time())
        except Exception: pass
        set_session(response, email, request); return {"user": email}

    # ---- single sign-on (OIDC authorization code + PKCE); see identity.py
    PUBLIC = os.environ.get("SETHREAD_PUBLIC_URL", "").rstrip("/")
    def public_base(request: Request) -> str:
        if PUBLIC: return PUBLIC
        proto = request.headers.get("x-forwarded-proto") or request.url.scheme; host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
        return f"{proto}://{host}"
    def redirect_uri(request: Request) -> str: return public_base(request) + "/api/sso/callback"
    @app.get("/api/sso/discover")
    def sso_discover(email: str):
        idp = ID.for_email(email.strip().lower())
        return {"sso": bool(idp), **({"url": f"/api/sso/start?idp={idp['id']}&tenant={idp['tenant']}", "provider": idp["name"], "enforced": idp["enforce"]} if idp else {})}
    @app.get("/api/sso/start")
    def sso_start(idp: str, request: Request, tenant: str | None = None, next: str = "/app/"):
        cfg = ID.idp(tenant or W.tenant, idp)
        if not cfg: raise HTTPException(404, "no such identity provider")
        if cfg["tenant"] != W.tenant: raise HTTPException(403, "this identity provider belongs to another organization's Launch")
        try: url, st = OIDC.start(cfg, redirect_uri(request))
        except Exception as e: raise HTTPException(502, f"could not reach the identity provider: {e}")
        st["next"] = next if next.startswith("/") and not next.startswith("//") else "/app/"
        r = Response(status_code=302, headers={"Location": url})
        r.set_cookie("launch_sso", IDN.sign_blob(SECRET, st), httponly=True, samesite="lax", max_age=600, path="/api/sso"); return r
    @app.get("/api/sso/callback")
    def sso_callback(request: Request, code: str | None = None, state: str | None = None, error: str | None = None, error_description: str | None = None):
        st = IDN.read_blob(SECRET, request.cookies.get("launch_sso", ""))
        def fail(msg, status=400):
            r = HTMLResponse(f"<p style='font:14px system-ui;margin:40px'>Sign-in failed: {msg}</p><p style='font:14px system-ui;margin:40px'><a href='/app/'>Back to Launch</a></p>", status_code=status); r.delete_cookie("launch_sso", path="/api/sso"); return r
        if error: return fail(f"{error}: {error_description or ''}".replace("<", "&lt;"))
        if not st or not code: return fail("no sign-in in progress; start again")
        cfg = ID.idp(st["tenant"], st["idp"])
        if not cfg: return fail("identity provider removed")
        try: who = OIDC.finish(cfg, st, code, state or "", redirect_uri(request)); u = IDN.sign_in(ID, cfg, who)
        except PermissionError as e: return fail(str(e), 403)
        except Exception as e: return fail(str(e).replace("<", "&lt;"))
        r = Response(status_code=302, headers={"Location": st.get("next") or "/app/"}); set_session(r, u["email"], request); r.delete_cookie("launch_sso", path="/api/sso"); return r

    # ---- organization admin: identity providers, SCIM tokens, people
    def admin(user: str = U) -> str:
        if not is_admin(user): raise HTTPException(403, "organization admins only")
        return user
    A = Depends(admin)
    def _idp_out(i, request): return {**{k: v for k, v in i.items() if k != "client_secret"}, "client_secret": MASK if i.get("client_secret") else "", "redirect_uri": redirect_uri(request)}
    @app.get("/api/admin/identity")
    def identity_get(request: Request, user: str = A):
        return {"idps": [_idp_out(i, request) for i in ID.idps(W.tenant)], "scim_tokens": ID.scim_tokens(W.tenant), "scim_base": public_base(request) + "/scim/v2",
                "redirect_uri": redirect_uri(request), "users": ID.users(W.tenant)}
    @app.post("/api/admin/identity/idp")
    def identity_idp(body: dict, request: Request, user: str = A):
        try: OIDC.discovery(body.get("issuer", "").rstrip("/")) if body.get("check", True) else None
        except Exception as e: raise HTTPException(400, f"could not read {body.get('issuer')}/.well-known/openid-configuration: {e}")
        try: i = ID.save_idp(W.tenant, body)
        except ValueError as e: raise HTTPException(400, str(e))
        o = ORG.load(org_root(), W.tenant)   # whoever sets up SSO stays an admin once provisioned people join the Members list
        if not any(m.get("email", "").lower() == user for m in o.get("members", [])): o["members"] = (o.get("members") or []) + [{"email": user, "name": "", "role": "admin", "teams": []}]; ORG.save(org_root(), o)
        return _idp_out(i, request)
    @app.delete("/api/admin/identity/idp/{iid}")
    def identity_idp_del(iid: str, user: str = A): ID.delete_idp(W.tenant, iid); return {"ok": True}
    @app.post("/api/admin/identity/scim_token")
    def identity_scim_token(body: dict | None = None, user: str = A):
        return {"token": ID.new_scim_token(W.tenant, (body or {}).get("label", "")), "note": "Shown once. Paste it into your identity provider's SCIM settings."}
    @app.delete("/api/admin/identity/scim_token/{tid}")
    def identity_scim_revoke(tid: str, user: str = A): ID.revoke_scim_token(W.tenant, tid); return {"ok": True}
    @app.post("/api/admin/identity/user")
    def identity_user(body: dict, user: str = A):
        """Turn a person's access off or on (for organizations without SCIM). Roles and teams are edited under Members."""
        email = (body.get("email") or "").strip().lower()
        if "@" not in email: raise HTTPException(400, "email please")
        if email == user and body.get("active") is False: raise HTTPException(400, "you cannot deactivate yourself")
        return ID.upsert_user(W.tenant, email, **{k: body[k] for k in ("active", "name") if k in body})
    app.include_router(IDN.router(ID, public_base))
    @app.post("/api/logout")
    def logout(response: Response): response.delete_cookie("sethread_user"); return {"ok": True}
    @app.get("/api/me")
    def me(request: Request):
        sso = [{"name": i["name"], "url": f"/api/sso/start?idp={i['id']}&tenant={W.tenant}"} for i in ID.idps(W.tenant)]
        try: u = current_user(request); return {"user": u, "single": bool(W.single), "invite_required": bool(INVITE), "sso": sso, "admin": is_admin(u)}
        except HTTPException: return {"user": None, "single": bool(W.single), "invite_required": bool(INVITE), "sso": sso}

    SECRET_KEYS = {"token", "secret_key", "password", "access_key", "api_key", "webhook"}

    # ---- read-side connectors (Onshape, Arena): preview the sync, then stage it as a patch for review
    def _connector_cfg(name):
        o = ORG.load(org_root(), W.tenant); t = next((t for t in o.get("tools", []) if t["id"] == name), None)
        if not t or not t.get("enabled"): raise HTTPException(400, f"enable {name} under Organization > Tools and fill in its settings first")
        return t.get("config") or {}
    @app.get("/api/connectors")
    def connectors_list(user: str = U):
        from .. import connectors as CN
        o = ORG.load(org_root(), W.tenant); en = {t["id"]: t for t in o.get("tools", [])}
        return [{"id": n, "name": next((t["name"] for t in ORG.TOOLS if t["id"] == n), n), "enabled": bool(en.get(n, {}).get("enabled"))} for n in CN.CONNECTORS]
    @app.post("/api/p/{pid}/connectors/{name}/preview")
    def connector_preview(pid: str, name: str, body: dict | None = None, user: str = U):
        from .. import connectors as CN
        S = W.get(pid)
        try: out = CN.sync(S.store.load(), name, _connector_cfg(name), (body or {}).get("rules"))
        except CN.ConnectorError as e: raise HTTPException(502, str(e))
        return {k: v for k, v in out.items() if k != "patch"} | {"ops": len(out["patch"].ops) if out["patch"] else 0}
    @app.post("/api/p/{pid}/connectors/{name}/apply")
    def connector_apply(pid: str, name: str, body: dict | None = None, user: str = U):
        """Re-run the sync (the source may have moved since the preview), stage the patch, and apply it with the requesting user as
        approver when they asked to; otherwise it waits in Reviews. Conflicts are never applied: they stay listed for a person."""
        from .. import connectors as CN
        S = W.get(pid)
        try: out = CN.sync(S.store.load(), name, _connector_cfg(name), (body or {}).get("rules"))
        except CN.ConnectorError as e: raise HTTPException(502, str(e))
        if not out["patch"]: return {"ok": True, "counts": out["counts"], "patch": None}
        S.store.stage(out["patch"])
        if (body or {}).get("approve"):
            S.store.approve(out["patch"].id, approver=user); S.emit("patch_applied", id=out["patch"].id, user=user)
        else: S.emit("patch_staged", id=out["patch"].id, patch=patch_summary(S.store, out["patch"].id))
        m = S.store.load(); m["meta"].setdefault("connectors", {})[name] = {"at": time.strftime("%Y-%m-%d %H:%M"), "by": user, "counts": out["counts"], "patch": out["patch"].id}
        S.store.save(m)
        return {"ok": True, "counts": out["counts"], "patch": out["patch"].id, "applied": bool((body or {}).get("approve"))}

    # ---- organization: process, teams & members, tools, policy — defined once, inherited by every project
    @app.get("/api/org")
    def get_org(user: str = U):
        o = ORG.load(org_root(), W.tenant)
        tools = [{**t, "config": {k: (MASK if k in SECRET_KEYS and v else v) for k, v in (t.get("config") or {}).items()}} for t in o.get("tools", [])]   # secrets never leave the server
        return {**o, "tools": tools, "me": {"email": user, "role": ORG.role_of(o, user), "teams": ORG.member_teams(o, user)}}
    @app.post("/api/org")
    def set_org(body: dict, user: str = U):
        o = ORG.load(org_root(), W.tenant)
        if ORG.role_of(o, user) not in ("admin", "program_manager"): raise HTTPException(403, "admins and program managers edit the organization")
        if "tools" in body:   # a masked secret coming back means "keep the stored one"
            old = {t["id"]: t.get("config") or {} for t in o.get("tools", [])}
            for t in body["tools"]:
                for k, v in (t.get("config") or {}).items():
                    if v == MASK: t["config"][k] = old.get(t["id"], {}).get(k, "")
        for k in ("name", "process", "processes", "default_process", "structure", "teams", "members", "tools", "policy", "operating_model_template"):
            if k in body: o[k] = body[k]
        if "structure" in body: o["structure"] = ORG.enforce_fixed(o["structure"])
        # structure hygiene: ids unique, parents exist, no cycles
        ids = [u["id"] for u in o.get("structure", [])]
        if len(ids) != len(set(ids)): raise HTTPException(400, "duplicate unit id in structure")
        idx = {u["id"]: u for u in o.get("structure", [])}
        for u in o.get("structure", []):
            seen = set(); x = u.get("parent")
            while x:
                if x not in idx: raise HTTPException(400, f"unit {u['id']}: parent {x} does not exist")
                if x in seen or x == u["id"]: raise HTTPException(400, f"unit {u['id']}: cycle in structure")
                seen.add(x); x = idx[x].get("parent")
        ORG.save(org_root(), o); return get_org(user)
    # ---- platform roadmap: the superadmin's backlog for Launch itself (Settings › Roadmap), admins only
    @app.get("/api/roadmap")
    def get_roadmap(user: str = U):
        o = ORG.load(org_root(), W.tenant)
        if ORG.role_of(o, user) != "admin": raise HTTPException(403, "the platform roadmap is for organization admins")
        return RM.load(org_root())
    @app.post("/api/roadmap")
    def set_roadmap(body: dict, user: str = U):
        o = ORG.load(org_root(), W.tenant)
        if ORG.role_of(o, user) != "admin": raise HTTPException(403, "the platform roadmap is for organization admins")
        return RM.save(org_root(), body.get("items") or [], user)
    # ---- market landscape: companies, research and people reviewed while building Launch (Settings › Landscape), admins only
    @app.get("/api/landscape")
    def get_landscape(user: str = U):
        o = ORG.load(org_root(), W.tenant)
        if ORG.role_of(o, user) != "admin": raise HTTPException(403, "the landscape is for organization admins")
        return LS.load(org_root())
    @app.post("/api/landscape")
    def set_landscape(body: dict, user: str = U):
        o = ORG.load(org_root(), W.tenant)
        if ORG.role_of(o, user) != "admin": raise HTTPException(403, "the landscape is for organization admins")
        return LS.save(org_root(), body.get("items") or [], user)
    @app.post("/api/org/apply/{pid}")
    def apply_org(pid: str, body: dict, user: str = U):
        S = W.get(pid); m = S.store.load(); o = ORG.load(org_root(), W.tenant)
        ops = ORG.apply_ops(o, m, body.get("start") or time.strftime("%Y-%m-%d"))
        if not ops: return {"ok": True, "patch_id": None}
        ops = ORG.apply_ops(o, m, body.get("start") or time.strftime("%Y-%m-%d"), body.get("variant"), set(body["only"]) if body.get("only") else None)
        if not ops: return {"ok": True, "patch_id": None}
        pr = ORG.process_variant(o, body.get("variant"))
        r = human_patch(pid, HumanPatch(ops=ops, rationale=f"Apply organization process '{pr.get('name','')}' and teams" + (f" (re-sync {len(body['only'])} item(s))" if body.get("only") else ""), apply=bool(body.get("apply", True))), user)
        m = S.store.load(); m.setdefault("program", {}).update(pdp=pr.get("name", ""), pdp_source={"variant": pr.get("id", "default"), "applied": time.strftime("%Y-%m-%d"), "by": user}); S.store.save(m); return r
    # ---- Design for X
    def _dfx_enabled():
        try:
            o = ORG.load(org_root(), W.tenant); en = [t["id"].split(":", 1)[1] for t in o.get("tools", []) if t["id"].startswith("dfx:") and t.get("enabled")]
            return en if en else None
        except Exception: return None
    @app.get("/api/p/{pid}/dfx")
    def dfx_list(pid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); return DFX.summary(m, S.root, _dfx_enabled())
    @app.get("/api/p/{pid}/dfx/{x}")
    def dfx_one(pid: str, x: str, user: str = U):
        S = W.get(pid); m = S.store.load(); e = DFX.evaluate(m, x, S.root)
        if not e: raise HTTPException(404, "no such DfX set")
        return e
    @app.post("/api/p/{pid}/dfx/{x}/item")
    def dfx_set(pid: str, x: str, body: dict, user: str = U):
        """reviewer sets a manual status (pass/fail/partial/n/a/unknown) with evidence ids and a note → patch on dfx_reviews"""
        S = W.get(pid); m = S.store.load(); rid = "DFX-" + x; cur = m.get("dfx_reviews", {}).get(rid) or {"x": x, "items": {}}
        items = dict(cur.get("items") or {}); iid = body["item"]
        if body.get("status") in (None, "", "auto"): items.pop(iid, None)
        else: items[iid] = {"status": body["status"], "evidence": body.get("evidence", []), "note": body.get("note", ""), "by": user, "date": time.strftime("%Y-%m-%d")}
        value = {"x": x, "items": items, "date": time.strftime("%Y-%m-%d"), "by": user}
        return human_patch(pid, HumanPatch(ops=[{"op": "update" if rid in m.get("dfx_reviews", {}) else "add", "kind": "dfx_reviews", "id": rid, "value": value}], rationale=f"DfX {x}: {iid} → {body.get('status') or 'auto'}" + (f" — {body.get('note')}" if body.get("note") else ""), apply=True), user)

    # ---- operations modules: PLM-lite (ECO), MES-lite (work orders, units), ERP-lite (purchase orders)
    @app.get("/api/p/{pid}/eco")
    def eco_list(pid: str, user: str = U):
        S = W.get(pid); return OPS.change_orders(S.store.load())
    @app.get("/api/p/{pid}/eco/{cid}")
    def eco_one(pid: str, cid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); x = next((c for c in OPS.change_orders(m) if c["id"] == cid), None)
        if not x: raise HTTPException(404, "no such change order")
        return x
    @app.post("/api/p/{pid}/eco/{cid}/approve")
    def eco_approve(pid: str, cid: str, body: dict, user: str = U):
        S = W.get(pid); m = S.store.load(); co = m.get("change_orders", {}).get(cid)
        if not co: raise HTTPException(404, "no such change order")
        appr = dict(co.get("approvals") or {}); team = body.get("team") or user
        appr[team] = {"decision": body.get("decision", "approved"), "by": user, "date": time.strftime("%Y-%m-%d"), "note": body.get("note", "")}
        x = {**co, "approvals": appr}; need = set(co.get("approvers") or OPS.change_order_impact(m, co)["owning_teams"]); got = {k for k, a in appr.items() if a.get("decision") == "approved"}
        value = {"approvals": appr, "status": "approved" if need and need <= got else ("rejected" if any(a.get("decision") == "rejected" for a in appr.values()) else "in review")}
        return human_patch(pid, HumanPatch(ops=[{"op": "update", "kind": "change_orders", "id": cid, "value": value}], rationale=f"{cid}: {team} {body.get('decision', 'approved')}" + (f" — {body['note']}" if body.get("note") else ""), apply=True), user)
    @app.post("/api/p/{pid}/eco/{cid}/release")
    def eco_release(pid: str, cid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); x = next((c for c in OPS.change_orders(m) if c["id"] == cid), None)
        if not x: raise HTTPException(404, "no such change order")
        if not x["ready_to_release"]: raise HTTPException(400, "approvals outstanding: " + ", ".join(sorted(set(x["approvals_needed"]) - set(x["approvals_got"]))))
        r = human_patch(pid, HumanPatch(ops=OPS.release_ops(m, cid, user), rationale=f"Release {cid}: {x['title']} — revs bumped on {', '.join(x['impact']['parts'])}", apply=True), user)
        try: S.store.baseline(f"{cid} {x['title']}"[:80], user)
        except Exception: pass
        return r
    @app.get("/api/p/{pid}/work_orders")
    def wo_list(pid: str, user: str = U):
        S = W.get(pid); return OPS.work_orders(S.store.load())
    @app.get("/api/p/{pid}/unit/{uid}")
    def unit_one(pid: str, uid: str, user: str = U):
        S = W.get(pid); g = OPS.unit_genealogy(S.store.load(), uid)
        if not g: raise HTTPException(404, "no such unit")
        return g
    @app.post("/api/p/{pid}/work_orders/{wid}/station")
    def wo_station(pid: str, wid: str, body: dict, user: str = U):
        """a station result for one serial: {serial, step, result pass|fail, data{}, components{part: serial_or_lot}} — creates the unit on first sight"""
        S = W.get(pid); m = S.store.load(); wo = m.get("work_orders", {}).get(wid)
        if not wo: raise HTTPException(404, "no such work order")
        serial = body["serial"]; uid = next((u for u, v in m.get("units", {}).items() if v.get("serial") == serial and v.get("work_order") == wid), None)
        cur = m["units"][uid] if uid else {"serial": serial, "work_order": wid, "components": {}, "stations": {}, "status": "in progress", "built": time.strftime("%Y-%m-%d")}
        st = dict(cur.get("stations") or {}); st[body["step"]] = {"result": body.get("result", "pass"), "date": time.strftime("%Y-%m-%d"), "by": user, "data": body.get("data") or {}, "defect_codes": body.get("defect_codes") or []}
        comps = {**(cur.get("components") or {}), **(body.get("components") or {})}
        routing = wo.get("routing") or sorted(m.get("process_steps", {}), key=lambda s_: m["process_steps"][s_].get("order", 0))
        status = "failed" if any(v.get("result") == "fail" for v in st.values()) else ("complete" if all(st.get(s_, {}).get("result") == "pass" for s_ in routing) else "in progress")
        value = {**cur, "stations": st, "components": comps, "status": status}
        ops = [{"op": "update" if uid else "add", "kind": "units", "id": uid or f"U-{wid}-{serial}", "value": value}]
        if body.get("result") == "fail":   # a station failure is an in-process inspection record too
            n = len(m.get("inspections", {})) + 1
            ops.append({"op": "add", "kind": "inspections", "id": f"INS-{n:02d}", "value": {"date": time.strftime("%Y-%m-%d"), "part": m["process_steps"].get(body["step"], {}).get("parts", ["P-?"])[0] if m["process_steps"].get(body["step"], {}).get("parts") else list(m["parts"])[0], "stage": "in-process", "qty": 1, "defects": 1, "station": body["step"], "unit": uid or f"U-{wid}-{serial}", "defect_codes": body.get("defect_codes") or [], "build": wo.get("build"), "by": user}})
        return human_patch(pid, HumanPatch(ops=ops, rationale=f"{wid} {serial} @ {body['step']}: {body.get('result', 'pass')}", apply=True), user)
    @app.get("/api/p/{pid}/purchase_orders")
    def po_list(pid: str, user: str = U):
        S = W.get(pid); return OPS.purchase_orders(S.store.load())
    @app.post("/api/p/{pid}/purchase_orders/from_quote")
    def po_create(pid: str, body: dict, user: str = U):
        S = W.get(pid); m = S.store.load(); q = m.get("quotes", {}).get(body.get("quote"))
        if not q: raise HTTPException(404, "no such quote")
        if q.get("status") != "awarded": raise HTTPException(400, "only awarded quotes become purchase orders")
        poid, val = OPS.po_from_quote(m, body["quote"], body.get("qty") or q.get("qty"), user)
        return human_patch(pid, HumanPatch(ops=[{"op": "add", "kind": "purchase_orders", "id": poid, "value": val}], rationale=f"{poid} from {body['quote']}: {val['lines'][0]['qty']} × {val['lines'][0]['part']} @ {val['lines'][0]['unit_cost_usd']}", apply=True), user)
    @app.post("/api/p/{pid}/purchase_orders/{poid}/receive")
    def po_receive(pid: str, poid: str, body: dict, user: str = U):
        S = W.get(pid); m = S.store.load()
        if poid not in m.get("purchase_orders", {}): raise HTTPException(404, "no such purchase order")
        return human_patch(pid, HumanPatch(ops=OPS.receive_ops(m, poid, body["part"], body["qty"], body.get("lot", ""), body.get("unit_cost_usd"), user), rationale=f"{poid}: received {body['qty']} × {body['part']} lot {body.get('lot', '')}", apply=True), user)

    @app.get("/api/p/{pid}/analytics")
    def analytics(pid: str, user: str = U):
        """Project status and analytics in one aggregate: headline, burndown, gates, departments, teams, verification, risk, quality, supply, cost, maturity (TRL, CDA, composite project maturity vs the expected profile), change, activity."""
        S = W.get(pid); m = S.store.load(); return AN.compute(m, S.store)

    @app.get("/api/skills")
    def skills_catalog(user: str = U):
        """The named skills: packaged jobs a role agent runs over the model (trigger, reads, procedure, outputs)."""
        return {"skills": SK.catalog(), "departments": schema.DEPARTMENTS}
    @app.get("/api/p/{pid}/skills")
    def skills_for(pid: str, user: str = U):
        """Skills that apply to this project right now, with the reason and the ids to scope them to."""
        S = W.get(pid); m = S.store.load()
        try: ind = IND.compute(m, S.store)
        except Exception: ind = {}
        return {"suggested": SK.suggest(m, ind), "skills": SK.catalog()}
    @app.post("/api/p/{pid}/skill/{sid}/run")
    async def skill_run(pid: str, sid: str, r: SkillRun, user: str = U):
        """Run a skill: opens (or continues) a conversation with the skill's role and the procedure scoped to the chosen ids."""
        sk = SK.BY_ID.get(sid)
        if not sk: raise HTTPException(404, "no such skill")
        S = W.get(pid); t = S.threads.get(r.thread) if r.thread else None
        if t is None: t = S.new_thread(sk["name"], user)
        S.submit(SK.prompt_for(sk, r.ids, r.note), sk["role"], user, t["id"], {"skill": sid, "ids": r.ids or []}); return {"ok": True, "thread": t["id"], "role": sk["role"]}
        if t["busy"]: raise HTTPException(409, "this conversation is busy")

    @app.get("/api/p/{pid}/indicators")
    def indicators(pid: str, user: str = U):
        """Leading indicators with thresholds, the gate-slip risk per upcoming gate, and the intervention each red/amber indicator calls for."""
        S = W.get(pid); m = S.store.load(); r = IND.compute(m, S.store); r["interventions"] = IND.interventions(r); return r

    @app.get("/api/p/{pid}/departments")
    def departments(pid: str, user: str = U):
        """The department tabs: fixed departments with the org's sub-units, the project's teams in each, their gate deliverables and the department's artifacts with counts."""
        S = W.get(pid); m = S.store.load(); o = ORG.load(org_root(), W.tenant); mx = pdp.matrix(m)
        units = o.get("structure", []); out = []
        for dept in schema.DEPARTMENTS:
            root = next((u for u in units if u["parent"] is None and u["name"] == dept), None)
            sub = []
            def walk(uid, depth):
                for u in units:
                    if u.get("parent") == uid: sub.append({**u, "depth": depth}); walk(u["id"], depth + 1)
            if root: walk(root["id"], 1)
            unit_ids = {root["id"]} | {u["id"] for u in sub} if root else set()
            teams = [t for t, v in m.get("teams", {}).items() if (v.get("unit") in unit_ids) or (not v.get("unit") and schema.DEPARTMENT_OF.get(v.get("focus") or v.get("discipline") or "") == dept)]
            deliv = []
            for g, by_team in mx["cells"].items():
                for t in teams:
                    for d in by_team.get(t, []): deliv.append({**d, "gate": g, "team": t, "gate_date": m["gates"].get(g, {}).get("date", "")})
            arts = [{"path": a[0], "label": a[1], "kind": a[2] if len(a) > 2 else None, "count": len(m.get(a[2], {})) if len(a) > 2 and a[2] in m else None} for a in schema.DEPARTMENT_ARTIFACTS.get(dept, [])]
            out.append({"name": dept, "root": root, "units": sub, "teams": teams, "deliverables": deliv, "artifacts": arts, "focuses": schema.DEPARTMENTS[dept],
                        "open": sum(1 for d in deliv if d.get("status") not in ("done", "n/a", "waived"))})
        return out
    @app.get("/api/p/{pid}/rfq/{part}")
    def rfq(pid: str, part: str, user: str = U):
        from .. import business as B
        S = W.get(pid); m = S.store.load(); r = B.rfq_package(m, part)
        if not r: raise HTTPException(404, "no such part")
        return r
    @app.get("/api/p/{pid}/trades")
    def trades_list(pid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); return {"studies": TRADES.summary(m), "checks": TRADES.checks(m)}
    @app.get("/api/p/{pid}/trades/{tid}")
    def trade_one(pid: str, tid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); e = TRADES.evaluate(m, tid)
        if not e: raise HTTPException(404, "no such trade study")
        return e
    @app.post("/api/p/{pid}/trades/{tid}/score")
    def trade_score(pid: str, tid: str, body: dict, user: str = U):
        """set one cell: option × criterion → score (1–5) or raw value, with evidence ids and a note; applied as a patch with provenance"""
        S = W.get(pid); m = S.store.load(); t = m.get("trades", {}).get(tid)
        if not t: raise HTTPException(404, "no such trade study")
        o, c = body["option"], body["criterion"]
        if o not in t["options"] or c not in t["criteria"]: raise HTTPException(400, "unknown option or criterion")
        scores = {k: dict(v) for k, v in (t.get("scores") or {}).items()}; raw = {k: dict(v) for k, v in (t.get("raw") or {}).items()}; ev = {k: dict(v) for k, v in (t.get("evidence") or {}).items()}
        if body.get("raw") not in (None, ""): raw.setdefault(o, {})[c] = body["raw"]; scores.setdefault(o, {}).pop(c, None)
        elif body.get("score") not in (None, ""): scores.setdefault(o, {})[c] = float(body["score"]); raw.setdefault(o, {}).pop(c, None)
        if body.get("evidence") is not None: ev.setdefault(o, {})[c] = body["evidence"]
        return human_patch(pid, HumanPatch(ops=[{"op": "update", "kind": "trades", "id": tid, "value": {"scores": scores, "raw": raw, "evidence": ev}}], rationale=f"{tid}: {o} × {c} = {body.get('raw', body.get('score'))}" + (f" — {body['note']}" if body.get("note") else ""), apply=True), user)
    @app.post("/api/p/{pid}/trades/{tid}/decide")
    def trade_decide(pid: str, tid: str, body: dict, user: str = U):
        S = W.get(pid); m = S.store.load(); t = m.get("trades", {}).get(tid)
        if not t: raise HTTPException(404, "no such trade study")
        if body.get("decision") not in t["options"]: raise HTTPException(400, "decision must be one of the options")
        value = {"decision": body["decision"], "rationale": body.get("rationale", ""), "status": "decided", "decided_by": user, "date": time.strftime("%Y-%m-%d")}
        return human_patch(pid, HumanPatch(ops=[{"op": "update", "kind": "trades", "id": tid, "value": value}], rationale=f"{tid} decided: {body['decision']} — {body.get('rationale', '')}", apply=True), user)
    @app.post("/api/p/{pid}/trades/{tid}/weights")
    def trade_weights(pid: str, tid: str, body: dict, user: str = U):
        S = W.get(pid); m = S.store.load(); t = m.get("trades", {}).get(tid)
        if not t: raise HTTPException(404, "no such trade study")
        w = [float(x) for x in body.get("weights", [])]
        if len(w) != len(t["criteria"]): raise HTTPException(400, "one weight per criterion")
        return human_patch(pid, HumanPatch(ops=[{"op": "update", "kind": "trades", "id": tid, "value": {"weights": w}}], rationale=f"{tid}: weights {w}" + (f" — {body['note']}" if body.get("note") else ""), apply=True), user)

    @app.get("/api/p/{pid}/pdp/tailoring")
    def pdp_tailoring(pid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); o = ORG.load(org_root(), W.tenant); return {**ORG.tailoring(o, m), "variants": [{"id": x["id"], "name": x.get("name", x["id"])} for x in o.get("processes", [])]}
    @app.post("/api/p/{pid}/pdp/waive")
    def pdp_waive(pid: str, body: dict, user: str = U):
        S = W.get(pid); m = S.store.load(); did = body.get("id")
        if did not in m.get("deliverables", {}): raise HTTPException(404, "no such deliverable")
        value = {"waived": {} if body.get("unwaive") else {"by": user, "reason": body.get("reason", ""), "date": time.strftime("%Y-%m-%d")}}
        return human_patch(pid, HumanPatch(ops=[{"op": "update", "kind": "deliverables", "id": did, "value": value}], rationale=("Un-waive " if body.get("unwaive") else "Waive ") + f"deliverable {did}: {body.get('reason', '')}", apply=True), user)

    @app.get("/api/org/templates")
    def org_templates(user: str = U): return {"templates": pdp.templates(org_root()), "detail": {t["id"]: pdp.template(t["id"], org_root()) for t in pdp.templates(org_root())}}

    @app.get("/api/projects")
    def projects(user: str = U): return [W.summary(p) for p in W.ids()]
    @app.post("/api/projects")
    def new_project(np: NewProject, user: str = U):
        pid = np.id.strip().lower(); W.create(pid, np.name.strip(), np.description, user)
        try:
            o = ORG.load(org_root(), W.tenant); S = W.get(pid); m = S.store.load(); ops = ORG.apply_ops(o, m, time.strftime("%Y-%m-%d"), np.process)
            if ops:
                human_patch(pid, HumanPatch(ops=ops, rationale=f"Organization defaults: teams and process ({o.get('name')})", apply=True), user)
                pr = ORG.process_variant(o, np.process); m = S.store.load(); m.setdefault("program", {}).update(pdp=pr.get("name", ""), pdp_source={"variant": pr.get("id", "default"), "applied": time.strftime("%Y-%m-%d"), "by": user}); S.store.save(m)
        except Exception as e: pass
        return W.summary(pid)

    # ---- examples: shipped product models to assess the app with (examples/<id>/{example.yaml, model.yaml, docs/})
    def examples_dir():
        for d in (os.environ.get("LAUNCH_EXAMPLES"), os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "examples")):
            if d and os.path.isdir(d): return d
        return None
    @app.get("/api/examples")
    def examples(user: str = U):
        d = examples_dir(); out = []
        if not d: return out
        existing = set(W.ids())
        for eid in sorted(os.listdir(d)):
            ep = os.path.join(d, eid, "example.yaml")
            if not os.path.isfile(ep): continue
            meta = yaml.safe_load(open(ep)) or {}
            try: cnt = {k: len(v) for k, v in yaml.safe_load(open(os.path.join(d, eid, "model.yaml"))).items() if isinstance(v, dict) and k in schema.KINDS}
            except Exception: cnt = {}
            vis = os.path.join(d, eid, "docs", "product.svg")
            out.append({"id": eid, **meta, "counts": cnt, "project": eid if eid in existing else None, "image_svg": open(vis).read() if os.path.isfile(vis) else None, "docs": sorted(os.listdir(os.path.join(d, eid, "docs"))) if os.path.isdir(os.path.join(d, eid, "docs")) else []})
        return out
    @app.post("/api/examples/{eid}")
    def create_example(eid: str, user: str = U):
        """Create a project from a shipped example: copies docs/ and loads model.yaml (file mode copies the directory; DB mode imports it as the first patch)."""
        d = examples_dir(); src = os.path.join(d or "", eid)
        if not d or not os.path.isfile(os.path.join(src, "example.yaml")): raise HTTPException(404, "no such example")
        if W.single: raise HTTPException(400, "single-project mode")
        if eid in W.ids(): return W.summary(eid)
        root = W.path(eid); os.makedirs(root, exist_ok=True)
        for sub in ("docs", "files"):   # the example's documents and the files its attachments point at
            if os.path.isdir(os.path.join(src, sub)): shutil.copytree(os.path.join(src, sub), os.path.join(root, sub), dirs_exist_ok=True)
        # build the project model in memory first: the example's model plus its own product-development process (example.yaml:
        # process, process_start, spacing_days), so elements that reference gates (findings, work items, builds) import in one go.
        # The organization's default process is untouched.
        m = Store(src).load(); m["meta"]["created_by"] = user
        ex = yaml.safe_load(open(os.path.join(src, "example.yaml"))) or {}
        if ex.get("process") and not (m.get("program") or {}).get("pdp"):
            t = pdp.template(ex["process"], root)
            if t:
                ops = pdp.apply_ops(m, t, ex.get("process_start") or time.strftime("%Y-%m-%d"), int(ex.get("spacing_days", 45)))
                ops += [{"op": "update", "kind": "deliverables", "id": d, "value": {"waived": w}} for d, w in (ex.get("waivers") or {}).items()]
                m = Store(src).apply_ops(m, [Op(**o) if isinstance(o, dict) else o for o in ops]); m.setdefault("program", {})["pdp"] = t["name"]
        vis = os.path.join(src, "docs", "product.svg")
        if os.path.isfile(vis):   # the example's product visual becomes the project's
            os.makedirs(os.path.join(root, "files", "product"), exist_ok=True); shutil.copy(vis, os.path.join(root, "files", "product", "product.svg")); m["meta"]["image"] = "files/product/product.svg"
        if W.db is None:
            Store(root).save(m)
        else:
            from ..dbstore import DbStore; DbStore(W.db, W.tenant, eid, m["meta"].get("name", eid)).save(m)
        W._store(eid, root)
        return W.summary(eid)

    @app.delete("/api/p/{pid}")
    def delete_project(pid: str, user: str = U):
        """Remove a project: its model, patches, baselines and files. Only the creator or an organization admin; shipped examples can be re-created."""
        if W.single: raise HTTPException(400, "single-project mode")
        if pid not in W.ids(): raise HTTPException(404, "no such project")
        m = W._store(pid, W.path(pid)).load()
        o = ORG.load(org_root(), W.tenant)
        if m["meta"].get("created_by") != user and ORG.role_of(o, user) != "admin": raise HTTPException(403, "only the creator or an organization admin deletes a project")
        W.sessions.pop(pid, None)
        if W.db is not None:
            with W.db.connect() as c:
                for t in ("elements", "patches", "baselines", "projects"): W.db.exec(c, f"DELETE FROM {t} WHERE tenant=? AND " + ("id=?" if t == "projects" else "project=?"), (W.tenant, pid))
        shutil.rmtree(W.path(pid), ignore_errors=True)
        return {"ok": True, "deleted": pid}

    @app.get("/p/{pid}/files/{path:path}")
    def project_file(pid: str, path: str, user: str = U):
        S = W.get(pid); p = os.path.abspath(os.path.join(S.root, "files", path))
        if not p.startswith(os.path.join(S.root, "files")) or not os.path.isfile(p): raise HTTPException(404)
        return FileResponse(p)
    @app.post("/api/p/{pid}/image")
    async def product_image(pid: str, file: UploadFile = File(...), user: str = U):
        """the product visual (svg/png/jpg/webp) shown on the project home, the project list and the Examples table"""
        S = W.get(pid); name = os.path.basename(file.filename or "product"); ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in ("svg", "png", "jpg", "jpeg", "webp"): raise HTTPException(400, "svg, png, jpg or webp")
        d = os.path.join(S.root, "files", "product"); os.makedirs(d, exist_ok=True); dest = os.path.join(d, "product." + ext)
        with open(dest, "wb") as fh: shutil.copyfileobj(file.file, fh)
        m = S.store.load(); m["meta"]["image"] = f"files/product/product.{ext}"; S.store.save(m)
        return {"image": m["meta"]["image"]}

    @app.get("/p/{pid}/out/{path:path}")
    def out_file(pid: str, path: str, user: str = U):
        S = W.get(pid); p = os.path.abspath(os.path.join(S.root, "out", path))
        if not p.startswith(os.path.join(S.root, "out")) or not os.path.isfile(p): raise HTTPException(404)
        return FileResponse(p)

    @app.get("/api/p/{pid}/project")
    def project(pid: str, user: str = U):
        S = W.get(pid)
        m = S.store.load(); rep = derive.coverage_report(m)
        return {"id": pid, "user": user, "root": S.root, "meta": m["meta"], "counts": {k: len(m[k]) for k in schema.KINDS}, "teams": m.get("teams", {}), "stage": lifecycle.convergence(m), "stage_of": STAGE_OF, "lifecycle": schema.LIFECYCLE, "processes": [{"name": n, "stage": st, "kinds": ks} for n, st, ks in schema.PROCESSES], "management": [{"name": n, "kinds": ks} for n, ks in schema.MANAGEMENT], "schema": {k: {"req": v["req"], "opt": v["opt"], "refs": v["refs"]} for k, v in schema.KINDS.items()}, "fmea_counts": rep["counts"],
                "coverage": {k: (len(v) if hasattr(v, "__len__") and not isinstance(v, dict) else v) for k, v in rep.items() if k != "counts"},
                "staged": len(S.store.list_patches("staged")), "busy": S.busy, "auto": S.auto, "toolchain": S.tc, "roles": {k: v["title"] for k, v in R.ROLES.items()}, "role_order": R.ORDER, "departments": schema.DEPARTMENTS, "quality_halves": schema.QUALITY_HALVES}

    @app.get("/api/p/{pid}/collection/{kind}")
    def collection(pid: str, kind: str, user: str = U):
        S = W.get(pid)
        m = S.store.load()
        if kind == "fmea": return derive.fmea(m)
        if kind == "screened": return derive.screened(m)
        if kind == "unassessed": return derive.unassessed(m)
        if kind == "gaps": return derive.gaps_as_tasks(m)
        if kind == "verification_matrix": return derive.verification_matrix(m)
        if kind == "certification_plan": return derive.certification_plan(m)
        if kind not in m: raise HTTPException(404)
        return [{"id": k, **v} for k, v in m[kind].items()]

    @app.get("/api/p/{pid}/element/{kind}/{eid}")
    def element(pid: str, kind: str, eid: str, user: str = U):
        S = W.get(pid); return element_page(S.store, kind, eid)

    @app.get("/api/p/{pid}/impact/{eid}")
    def impact(pid: str, eid: str, user: str = U):
        S = W.get(pid); return derive.impact(S.store.load(), eid)
    @app.get("/api/p/{pid}/budgets")
    def budgets(pid: str, user: str = U):
        S = W.get(pid); return derive.budgets(S.store.load())

    @app.get("/api/p/{pid}/correctness")
    def correctness_view(pid: str, user: str = U):
        """Findings, every quantity with its status badge and uses, system-model modes and design-space results in one call."""
        from .. import correctness as COR, sysmodel as SYSM, dse as DSE
        S = W.get(pid); m = S.store.load()
        fs = COR.check(m)
        sms, dss = [], []
        for smid in (m.get("system_models") or {}):
            try:
                r = SYSM.evaluate(m, smid)
                sms.append({"id": smid, "name": r["name"], "chain": m["system_models"][smid].get("chain", []), "checks": r["checks"],
                            "modes": [{"f_hz": x["f_hz"], "dominant": x["dominant"], "dut": x["dut_internal_share"] >= 0.5, "seen": any(abs(p - x["f_hz"]) / x["f_hz"] < 0.08 for p in r["frf"]["peaks_hz"])} for x in r["modes"][:8]]})
            except (ValueError, KeyError) as e:
                sms.append({"id": smid, "error": str(e)})
        for dsid in (m.get("design_spaces") or {}):
            try:
                r = DSE.explore(m, dsid)
                dss.append({"id": dsid, "name": r["name"], "n": r["n"], "n_feasible": r["n_feasible"], "scenarios": r["scenarios"], "blocking": r["blocking"], "pick": r["pick"],
                            "pareto": [{"design": d["design"], "metrics": d["metrics"], "feasible": d["feasible"]} for d in r["pareto"][:40]], "requirement_cost": r["requirement_cost"]})
            except (ValueError, KeyError) as e:
                dss.append({"id": dsid, "error": str(e)})
        return {"summary": COR.summary(fs), "findings": fs, "quantities": COR.quantity_table(m), "system_models": sms, "design_spaces": dss}

    # ---- SysML v2 studio: .sysml files in the project's sysml/ folder, analysed against the standard library
    def _sysml_dir(S):
        d = os.path.join(S.root, "sysml")
        os.makedirs(d, exist_ok=True)
        return d

    def _sysml_files(S, overrides: dict | None = None) -> dict:
        d = _sysml_dir(S)
        files = {}
        for f in sorted(os.listdir(d)):
            if f.endswith(".sysml"):
                files[f] = open(os.path.join(d, f), encoding="utf-8").read()
        for k, v in (overrides or {}).items():
            if v is None:
                files.pop(k, None)
            else:
                files[k] = v
        return files

    def _sysml_name(name: str) -> str:
        name = os.path.basename(name or "")
        if not name.endswith(".sysml") or name.startswith("."):
            raise HTTPException(400, "file names end in .sysml")
        return name

    def _sysml_launch_overlay(m: dict, ws) -> dict:
        """Launch's view of elements whose short name is a Launch id: what it is and what the checks found."""
        from .. import correctness as COR
        kinds = {k: v for k, v in m.items() if isinstance(v, dict)}
        shorts = {n.short for r in ws.roots.values() for n in r.walk() if getattr(n, "short", None)}
        try:
            finds = COR.check(m)
        except Exception:
            finds = []
        out = {}
        for sid in shorts:
            kind = next((k for k, v in kinds.items() if sid in v and k not in ("meta",)), None)
            if not kind:
                continue
            el = kinds[kind][sid]
            fs = [f for f in finds if sid in f.get("elements", []) and not f.get("waived")]
            out[sid] = {"kind": kind, "title": el.get("name") or el.get("text", "")[:80] if isinstance(el, dict) else "",
                        "findings": [{"id": f["id"], "severity": f["severity"], "title": f["title"]} for f in fs[:6]]}
        return out

    @app.get("/api/p/{pid}/sysml")
    def sysml_files(pid: str, user: str = U):
        S = W.get(pid)
        files = _sysml_files(S)
        return {"files": [{"name": k, "lines": v.count("\n") + 1} for k, v in files.items()], "dir": "sysml/"}

    @app.get("/api/p/{pid}/sysml/file")
    def sysml_read(pid: str, name: str, user: str = U):
        S = W.get(pid); name = _sysml_name(name)
        p = os.path.join(_sysml_dir(S), name)
        if not os.path.exists(p): raise HTTPException(404)
        return {"name": name, "text": open(p, encoding="utf-8").read()}

    @app.put("/api/p/{pid}/sysml/file")
    def sysml_write(pid: str, body: dict, user: str = U):
        S = W.get(pid); name = _sysml_name(body.get("name"))
        open(os.path.join(_sysml_dir(S), name), "w", encoding="utf-8").write(body.get("text") or "")
        if body.get("rename") and body["rename"] != name:
            old = os.path.join(_sysml_dir(S), _sysml_name(body["rename"]))
            if os.path.exists(old): os.remove(old)
        return {"ok": True, "name": name}

    @app.delete("/api/p/{pid}/sysml/file")
    def sysml_delete(pid: str, name: str, user: str = U):
        S = W.get(pid); p = os.path.join(_sysml_dir(S), _sysml_name(name))
        if os.path.exists(p): os.remove(p)
        return {"ok": True}

    @app.post("/api/p/{pid}/sysml/analyze")
    def sysml_analyze(pid: str, body: dict | None = None, user: str = U):
        from ..sysmlv2 import semantics as SEM, views as SV
        S = W.get(pid); body = body or {}
        files = _sysml_files(S, body.get("files"))
        ws = SEM.analyse(files)
        syms = sorted({(n.name, SV.label_kind(n)) for r in ws.roots.values() for n in r.walk() if n.name and n.kind not in ("doc", "comment", "import", "file")})
        m = S.store.load()
        return {"summary": ws.summary(), "diagnostics": ws.diags, "outline": SV.outline(ws), "candidates": SV.candidates(ws),
                "requirements": [{"id": SV.nid(r.req), "name": r.req.name, "short": r.req.short, "status": r.status, "detail": r.detail,
                                  "by": r.by.name if r.by is not None else None, **SV._pos(ws, r.req)} for r in ws.results],
                "symbols": [{"label": a, "kind": b} for a, b in syms], "launch": _sysml_launch_overlay(m, ws)}

    @app.post("/api/p/{pid}/sysml/view")
    def sysml_view(pid: str, body: dict, user: str = U):
        from ..sysmlv2 import semantics as SEM, views as SV
        S = W.get(pid)
        ws = SEM.analyse(_sysml_files(S, body.get("files")))
        v = body.get("view", "general")
        if v == "general": return SV.general(ws, body.get("scope"), set(body["kinds"]) if body.get("kinds") else None, body.get("focus"), set(body["hide"]) if body.get("hide") is not None else None)
        if v == "interconnection": return SV.interconnection(ws, body["root"])
        if v == "action": return SV.action_flow(ws, body["root"])
        if v == "state": return SV.state_machine(ws, body["root"])
        if v == "requirements": return SV.requirements(ws)
        if v == "sequence": return SV.sequence(ws, body["root"])
        if v == "geometry": return SV.geometry(ws, body["root"])
        if v == "grid": return SV.grid(ws, body.get("kind", "satisfy"), body.get("root"))
        if v == "browser": return {"view": "browser", "tree": SV.browser(ws)}
        raise HTTPException(400, f"unknown view {v}")

    @app.post("/api/p/{pid}/sysml/edit")
    def sysml_edit(pid: str, body: dict, user: str = U):
        """A diagram or outline edit, applied to the text: rename, delete, add, set_value, connect."""
        from ..sysmlv2 import semantics as SEM, edits as ED
        S = W.get(pid)
        ws = SEM.analyse(_sysml_files(S, body.get("files")))
        a = body.get("args") or {}
        try:
            op = body.get("op")
            if op == "rename": out = ED.rename(ws, a["id"], a["name"])
            elif op == "delete": out = ED.delete(ws, a["id"])
            elif op == "set_value": out = ED.set_value(ws, a["id"], a.get("value", ""))
            elif op == "connect": out = ED.connect(ws, a["owner"], a["a"], a["b"], a.get("interface"))
            elif op == "add": out = ED.add(ws, a.get("parent"), a["text"] if a.get("text") else ED.snippet(a["kind"], **{k: v for k, v in a.items() if k not in ("kind", "parent", "text")}))
            else: raise HTTPException(400, f"unknown edit {op}")
        except (ED.EditError, KeyError) as e:
            raise HTTPException(400, str(e))
        return {"files": out}

    @app.post("/api/p/{pid}/sysml/generate")
    def sysml_generate(pid: str, body: dict | None = None, user: str = U):
        """Write the Launch model out as SysML v2 files (ids kept as short names)."""
        from ..sysmlv2 import bridge as BR
        S = W.get(pid); d = _sysml_dir(S)
        files = BR.export(S.store.load())
        written = []
        for k, v in files.items():
            p = os.path.join(d, k)
            if os.path.exists(p) and not (body or {}).get("overwrite"):
                continue
            open(p, "w", encoding="utf-8").write(v); written.append(k)
        return {"written": written, "skipped": [k for k in files if k not in written]}

    @app.post("/api/p/{pid}/sysml/sync")
    def sysml_sync(pid: str, body: dict | None = None, user: str = U):
        """Bring the Launch model in line with the SysML text: preview the patch, or apply it (a person approves)."""
        from ..sysmlv2 import bridge as BR, semantics as SEM
        S = W.get(pid); body = body or {}
        files = _sysml_files(S, body.get("files"))
        ws = SEM.analyse(files)
        errs = [d for d in ws.diags if d["severity"] == "error"]
        r = BR.read(S.store.load(), files, ws)
        if body.get("apply"):
            if errs: raise HTTPException(400, f"fix the {len(errs)} error(s) in the SysML first")
            if not r["ops"]: return {**r, "applied": False}
            res = human_patch(pid, HumanPatch(ops=r["ops"], rationale=f"Sync from SysML v2 ({len(r['ops'])} changes)", apply=bool(body.get("approve", True))), user)
            return {**r, "applied": True, "patch": res}
        return {**r, "errors": len(errs)}

    # ---- Modelica models in OpenModelica: source, run by case, cross-check against Launch's system model, record as evidence
    @app.get("/api/modelica/libraries")
    def molibs_list(user: str = U):
        from .. import molibs as L
        return L.summary()

    @app.post("/api/modelica/libraries/install")
    def molibs_install(body: dict, user: str = U):
        from .. import molibs as L
        try:
            done = L.install(body["name"], body.get("version"))
        except (KeyError, RuntimeError, ValueError) as e:
            raise HTTPException(400, str(e).strip("'\""))
        return {"installed": done, "summary": L.summary()}

    @app.post("/api/modelica/libraries/uninstall")
    def molibs_uninstall(body: dict, user: str = U):
        from .. import molibs as L
        return {"removed": L.uninstall(body["name"], body["version"]), "summary": L.summary()}

    @app.get("/api/modelica/libraries/browse")
    def molibs_browse(name: str, version: str | None = None, pkg: str | None = None, user: str = U):
        from .. import molibs as L
        try:
            return L.browse(name, version, pkg)
        except (KeyError, ValueError, RuntimeError) as e:
            raise HTTPException(400, str(e).strip("'\""))

    @app.get("/api/modelica/libraries/search")
    def molibs_search(name: str, q: str, version: str | None = None, user: str = U):
        from .. import molibs as L
        ql = q.lower()
        return {"matches": [c for c in L.classes(name, version) if ql in c.lower()][:200]}

    @app.get("/api/p/{pid}/modelica")
    def modelica_list(pid: str, user: str = U):
        from .. import modelica as MO
        S = W.get(pid); m = S.store.load()
        out = []
        for mmid, mm in (m.get("modelica_models") or {}).items():
            last = MO.last_result(S.root, mmid)
            if last:
                for x in last.get("cases", {}).values():
                    x.pop("series", None); x.pop("t", None)
            out.append({"id": mmid, **{k: mm.get(k) for k in ("name", "system_model", "file", "parameters", "cases", "outputs", "checks", "element")}, "last": last})
        return {"status": MO.status(), "models": out, "system_models": list(m.get("system_models") or {})}

    @app.get("/api/p/{pid}/modelica/{mmid}/source")
    def modelica_source(pid: str, mmid: str, user: str = U):
        from .. import modelica as MO
        S = W.get(pid); m = S.store.load()
        if mmid not in (m.get("modelica_models") or {}): raise HTTPException(404)
        txt, name = MO.source(m, mmid, S.root)
        mm = m["modelica_models"][mmid]
        return {"text": txt, "model": name, "editable": bool(mm.get("file") or mm.get("source")) and not mm.get("system_model"), "bindings": MO.bindings(m, mmid)}

    @app.put("/api/p/{pid}/modelica/{mmid}/source")
    def modelica_save(pid: str, mmid: str, body: dict, user: str = U):
        """Save edited Modelica text. A file-backed model is written to its file (the file is the source of truth and is
        versioned with the project); an inline model is changed by a patch."""
        S = W.get(pid); m = S.store.load(); mm = (m.get("modelica_models") or {}).get(mmid)
        if not mm or mm.get("system_model"): raise HTTPException(400, "generated models are edited through their system model")
        if mm.get("file"):
            path = os.path.normpath(os.path.join(S.root, mm["file"]))
            if not path.startswith(os.path.abspath(S.root)): raise HTTPException(400, "file outside the project")
            open(path, "w").write(body["text"]); S.emit("model_changed")
            return {"ok": True, "file": mm["file"]}
        return human_patch(pid, HumanPatch(ops=[{"op": "update", "kind": "modelica_models", "id": mmid, "value": {"source": body["text"]}}], rationale=f"Edit {mmid} Modelica source", apply=True), user)

    @app.post("/api/p/{pid}/modelica/{mmid}/run")
    def modelica_run(pid: str, mmid: str, body: dict | None = None, user: str = U):
        from .. import modelica as MO
        S = W.get(pid); m = S.store.load()
        if mmid not in (m.get("modelica_models") or {}): raise HTTPException(404)
        try:
            r = MO.simulate(m, mmid, S.root)
        except (RuntimeError, KeyError, ValueError) as e:
            raise HTTPException(400, str(e))
        if r.get("ok") and (body or {}).get("record"):
            p = human_patch(pid, HumanPatch(ops=MO.record_ops(m, mmid, r), rationale=f"Record {mmid} run ({r['tool']})", apply=True), user)
            r["recorded"] = p.get("patch_id")
        return r

    @app.get("/api/p/{pid}/modelica/{mmid}/diagram")
    def modelica_diagram(pid: str, mmid: str, user: str = U):
        from .. import modelica as MO
        S = W.get(pid); m = S.store.load()
        if mmid not in (m.get("modelica_models") or {}): raise HTTPException(404)
        try:
            return MO.diagram(m, mmid, S.root)
        except (RuntimeError, ValueError) as e:
            raise HTTPException(400, str(e))

    @app.post("/api/p/{pid}/modelica/{mmid}/layout")
    def modelica_layout(pid: str, mmid: str, body: dict, user: str = U):
        from .. import modelica as MO
        S = W.get(pid); m = S.store.load()
        try:
            txt = MO.save_layout(m, mmid, S.root, body)
        except (ValueError, KeyError) as e:
            raise HTTPException(400, str(e))
        S.emit("model_changed")
        return {"ok": True, "text": txt}

    @app.post("/api/p/{pid}/modelica/crosscheck/{smid}")
    def modelica_crosscheck(pid: str, smid: str, user: str = U):
        from .. import modelica as MO
        S = W.get(pid); m = S.store.load()
        if smid not in (m.get("system_models") or {}): raise HTTPException(404)
        try:
            return MO.crosscheck(m, smid, S.root)
        except RuntimeError as e:
            raise HTTPException(400, str(e))

    @app.post("/api/p/{pid}/correctness/waive")
    def correctness_waive(pid: str, body: dict, user: str = U):
        """A person accepts a finding with a reason. It stays listed, marked waived, and stops holding the gates. Empty reason removes the waiver."""
        S = W.get(pid); m = S.store.load()
        key, reason = body.get("key"), (body.get("reason") or "").strip()
        if not key: raise HTTPException(400, "key required")
        w = m["meta"].setdefault("correctness_waivers", {})
        if reason: w[key] = {"reason": reason, "by": user, "at": time.strftime("%Y-%m-%d %H:%M")}
        else: w.pop(key, None)
        S.store.save(m); S.emit("model_changed")
        return {"ok": True, "waivers": len(w)}

    @app.post("/api/p/{pid}/quantity/{qid}/status")
    def quantity_status(pid: str, qid: str, body: dict, user: str = U):
        """Promote a quantity (assumed -> sourced / measured / reviewed) with its source, as a patch in the provenance log."""
        from .. import correctness as COR
        st = body.get("status")
        if st not in COR.STATUSES: raise HTTPException(400, f"status must be one of {COR.STATUSES}")
        val = {"status": st}
        if body.get("source"): val["source"] = body["source"]
        if body.get("value") is not None: val["value"] = body["value"]
        return human_patch(pid, HumanPatch(ops=[{"op": "update", "kind": "quantities", "id": qid, "value": val}], rationale=f"{qid} {st}" + (f": {body['source']}" if body.get("source") else ""), apply=True), user)

    @app.get("/api/p/{pid}/form/{name}")
    def form(pid: str, name: str, user: str = U):
        S = W.get(pid)
        if name not in forms.FORMS: raise HTTPException(404)
        forms._STORE.update(store=S.store, root=S.root)
        return forms.form(S.store.load(), name)

    @app.get("/api/p/{pid}/history")
    def history(pid: str, user: str = U):
        S = W.get(pid); st = S.store
        if not hasattr(st, "baselines"): return {"supported": False, "note": "history needs the database store (DATABASE_URL)"}
        return {"supported": True, "rev": st.rev(), "baselines": st.baselines(), "patches": [{"id": p.id, "author": p.author, "rationale": p.rationale, "created": p.created, "status": p.status} for p in st.list_patches("applied")][-50:]}
    @app.post("/api/p/{pid}/baselines")
    def make_baseline(pid: str, b: Baseline, user: str = U):
        S = W.get(pid)
        if not hasattr(S.store, "baseline"): raise HTTPException(400, "history needs the database store")
        return {"name": b.name, "rev": S.store.baseline(b.name, user)}
    @app.get("/api/p/{pid}/diff/{rev_a}/{rev_b}")
    def diff(pid: str, rev_a: int, rev_b: int, user: str = U):
        S = W.get(pid)
        if not hasattr(S.store, "diff"): raise HTTPException(400, "history needs the database store")
        return S.store.diff(rev_a, rev_b)

    @app.get("/api/p/{pid}/lifecycle")
    def lifecycle_state(pid: str, user: str = U):
        S = W.get(pid); m = S.store.load()
        return {**lifecycle.gate_readiness(m, S.store), "workflows": lifecycle.workflows(m), "teams": lifecycle.team_workload(m), "staleness": lifecycle.staleness(m, S.store)}

    @app.get("/api/p/{pid}/comments")
    def list_comments(pid: str, element: str | None = None, user: str = U):
        S = W.get(pid); return C.list_comments(S.root, element)
    @app.post("/api/p/{pid}/comments")
    def add_comment(pid: str, c: CommentIn, user: str = U):
        S = W.get(pid); rec = C.add(S.root, c.element, user, c.text, c.parent, c.assign)
        for who in rec["mentions"] + ([c.assign] if c.assign else []): C.notify(S.root, who, "mention" if who in rec["mentions"] else "assignment", f"{user} on {c.element}: {c.text[:120]}", f"/p/{pid}/element/{{kind}}/{c.element}", pid)
        S.emit("comment", **rec); return rec
    @app.post("/api/p/{pid}/comments/{cid}/resolve")
    def resolve_comment(pid: str, cid: str, user: str = U):
        S = W.get(pid); return C.resolve(S.root, cid, user)
    @app.get("/api/notifications")
    def notifications(request: Request, user: str = U):
        return C.notifications_for(W.data_root or os.path.dirname(W.single), user)
    @app.post("/api/notifications/read")
    def notifications_read(request: Request, user: str = U):
        C.mark_read(W.data_root or os.path.dirname(W.single), user); return {"ok": True}

    @app.get("/api/p/{pid}/scorecard")
    def scorecard(pid: str, user: str = U):
        S = W.get(pid); return quality.scorecard(S.store.load(), S.store)
    @app.get("/api/p/{pid}/requirements_quality")
    def req_quality(pid: str, user: str = U):
        S = W.get(pid); return quality.requirements_report(S.store.load())

    @app.get("/api/p/{pid}/matrix/{rows_kind}/{cols_kind}")
    def matrix(pid: str, rows_kind: str, cols_kind: str, user: str = U):
        S = W.get(pid); m = S.store.load()
        if rows_kind not in schema.KINDS or cols_kind not in schema.KINDS: raise HTTPException(404)
        groups, headers, widths, rows = forms.dependency_matrix(m, rows_kind, cols_kind)
        return {"name": f"matrix-{rows_kind}-{cols_kind}", "title": f"Dependency matrix — {rows_kind} × {cols_kind}", "standard": "rows × columns, cells are relations from the trace graph", "groups": groups, "headers": headers, "widths": widths, "rows": rows, "pairs": forms.MATRIX_PAIRS}

    @app.post("/api/p/{pid}/sync")
    def sync(pid: str, sy: Sync, user: str = U):
        from .. import adapters
        S = W.get(pid); m = S.store.load(); cls = adapters.REGISTRY.get(sy.adapter)
        if not cls: raise HTTPException(404, f"unknown adapter; available {list(adapters.REGISTRY)}")
        kw = {k: v for k, v in (("kind", sy.kind), ("parent", sy.parent)) if v}
        try:
            if sy.direction == "push": return {"written": cls().push(m, sy.path, **kw)}
            patch = cls().pull(m, sy.path, **kw); patch.author = f"adapter:{sy.adapter} via {user}"
            new, issues = S.store.check_patch(m, patch); errs = [f"{i.where}: {i.msg}" for i in issues if i.level == "error"]
            if errs: raise HTTPException(400, "; ".join(errs[:5]))
            S.store.stage(patch); S.emit("patch_staged", id=patch.id, patch=patch_summary(S.store, patch.id)); return {"patch_id": patch.id, "ops": len(patch.ops)}
        except HTTPException: raise
        except Exception as e: raise HTTPException(400, str(e))

    @app.post("/api/p/{pid}/patch")
    def human_patch(pid: str, hp: HumanPatch, user: str = U):
        """A change made by a person in a table or element page. Validated like an agent patch; applied at once when apply=true
        (the person is the reviewer), otherwise staged for someone else to approve. Either way it is in the provenance log."""
        S = W.get(pid); m = S.store.load()
        try:
            patch = Patch(ops=[Op(**o) for o in hp.ops], author=f"user:{user}", rationale=hp.rationale, sources=["app"])
            new, issues = S.store.check_patch(m, patch)
        except Exception as e: raise HTTPException(400, str(e))
        errs = [f"{i.where}: {i.msg}" for i in issues if i.level == "error"]
        if errs: raise HTTPException(400, "; ".join(errs[:5]))
        S.store.stage(patch)
        if hp.apply:
            S.store.approve(patch.id, approver=user); S.emit("patch_applied", id=patch.id, user=user); S.emit("model_changed")
        else: S.emit("patch_staged", id=patch.id, patch=patch_summary(S.store, patch.id))
        return {"ok": True, "patch_id": patch.id, "applied": hp.apply, "warnings": [f"{i.where}: {i.msg}" for i in issues if i.level == "warning"][:5]}

    # ---- office replacement: tables with formulas, spreadsheet import (xlsx/csv/pasted TSV) into any collection or a new table
    @app.get("/api/p/{pid}/table/{tid}")
    def table(pid: str, tid: str, user: str = U):
        S = W.get(pid); m = S.store.load()
        if tid not in m.get("tables", {}): raise HTTPException(404, "no such table")
        return tables.render(m, tid)
    @app.post("/api/p/{pid}/table/{tid}/eval")
    def table_eval(pid: str, tid: str, body: dict, user: str = U):
        """Evaluate a candidate formula against the current rows (used while typing a formula)."""
        S = W.get(pid); m = S.store.load(); t = m["tables"].get(tid) or {"rows": [], "columns": []}
        rows = t["rows"][:5]
        return {"sample": [tables.evaluate(body.get("formula", ""), m, t["rows"], r) for r in rows]}
    @app.post("/api/p/{pid}/sheet/preview")
    async def sheet_preview(pid: str, file: UploadFile = File(...), user: str = U):
        """Parse an uploaded .xlsx/.csv/.tsv: every sheet with headers and rows, plus a guess of the target collection."""
        W.get(pid); data = await file.read(); name = file.filename or "sheet"
        sheets = []
        if name.lower().endswith((".xlsx", ".xlsm")):
            import openpyxl, io
            wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
            for ws in wb.worksheets:
                rows = [[("" if c is None else c) for c in r] for r in ws.iter_rows(values_only=True)]
                rows = [r for r in rows if any(str(x).strip() for x in r)]
                if rows:   # skip title rows above the real header row
                    from ..sheet_assess import _header_row
                    hi = _header_row(rows); sheets.append({"name": ws.title, "headers": [str(h) for h in rows[hi]], "rows": [[_cell(x) for x in r] for r in rows[hi + 1:]]})
        else:
            import csv, io
            txt = data.decode("utf-8-sig", errors="replace"); dialect = csv.excel_tab if "\t" in txt.splitlines()[0] else csv.excel
            rows = [r for r in csv.reader(io.StringIO(txt), dialect) if any(x.strip() for x in r)]
            if rows: sheets.append({"name": name, "headers": rows[0], "rows": rows[1:]})
        for sh in sheets: sh["guess"] = _guess_kind(sh["headers"])
        from .. import importers as IMP
        return {"file": name, "recognized": IMP.detect(sheets), "sheets": sheets, "kinds": {k: {"req": v["req"], "opt": list(v["opt"]), "refs": v["refs"]} for k, v in schema.KINDS.items()}}
    @app.post("/api/p/{pid}/requirements/{rid}/reviewed")
    def requirement_reviewed(pid: str, rid: str, user: str = U):
        """Clear suspect links into a requirement after a human reviewed it against its changed parent or source need."""
        import time as _t
        return human_patch(pid, HumanPatch(ops=[{"op": "update", "kind": "requirements", "id": rid, "value": {"reviewed": _t.strftime("%Y-%m-%d")}}], rationale=f"{rid} reviewed after upstream change", apply=True), user)
    @app.post("/api/p/{pid}/sheet/import-known")
    def sheet_import_known(pid: str, body: dict, user: str = U):
        """A recognized template (e.g. syseng-toolkit requirements) imported whole: flow-down, links, status, change history."""
        from .. import importers as IMP
        S = W.get(pid); m = S.store.load(); sheets = body.get("sheets") or []
        if (IMP.detect(sheets) or {}).get("format") != "syseng-toolkit": raise HTTPException(400, "not a recognized template")
        ops, notes = IMP.syseng_toolkit(sheets, m)
        r = human_patch(pid, HumanPatch(ops=ops, rationale=f"Import {len(ops)} requirements from {body.get('file', 'the syseng-toolkit template')}" + (f"; notes: {'; '.join(notes[:8])}" if notes else ""), apply=bool(body.get("apply"))), user)
        return {**r, "notes": notes, "count": len(ops)}
    @app.get("/api/p/{pid}/fta/{tid}.svg")
    def fta_svg(pid: str, tid: str, user: str = U):
        """A fault tree drawn with IEC 61025 symbols."""
        from .. import fta as FT, forms as F
        S = W.get(pid); trees = F.fault_trees(S.store.load())
        if tid not in trees: raise HTTPException(404, "no such fault tree")
        return Response(FT.svg(trees[tid], None, trees), media_type="image/svg+xml")
    @app.post("/api/p/{pid}/calibrate/{rid}")
    def calibrate_req(pid: str, rid: str, body: dict | None = None, user: str = U):
        """Calibrate one requirement's prediction to its test data. With apply: true, adopt the parameters the data actually
        taught (nominal → calibrated value, uncertainty → posterior) as a patch approved by the caller, and record the basis."""
        from .. import calibrate as CB
        S = W.get(pid); m = S.store.load(); body = body or {}
        try: r = CB.calibrate(m, rid, body.get("free"))
        except ValueError as e: raise HTTPException(400, str(e))
        if not body.get("apply"): return r
        if r["identifiable"] < len(r["free"]) and not body.get("free"):
            raise HTTPException(409, "the data cannot identify every free parameter; choose which to calibrate (free) first")
        ops, unc = CB.apply_ops(m, r, body.get("only"))
        if ops:
            p = Patch(ops=ops, author=f"user:{user}", rationale=f"Calibrate {rid} to {r['n_runs']} test runs of {r['var']}", sources=[f"test_runs:{r['var']}"])
            S.store.stage(p); S.store.approve(p.id, approver=user); S.emit("patch_applied", id=p.id, user=user)
        m = S.store.load(); m["meta"]["uncertainty"] = unc; S.store.save(m); S.emit("model_changed")
        return {**r, "applied": [o.id for o in ops]}
    @app.get("/api/p/{pid}/mc/npv.svg")
    def mc_npv_svg(pid: str, user: str = U):
        from .. import montecarlo as MC
        b = MC.business(W.get(pid).store.load())
        return Response(MC.histogram_svg(b["samples_forward"], 0.0, ">=", title=f"NPV of the remaining decision · P(> 0) = {b['npv_forward']['p_positive']:.0%}", unit=" USD"), media_type="image/svg+xml")
    @app.get("/api/p/{pid}/mc/{rid}.svg")
    def mc_req_svg(pid: str, rid: str, mode: str = "predict", user: str = U):
        from .. import montecarlo as MC
        m = W.get(pid).store.load(); r = MC.requirements(m)
        x = next((x for x in r["rows"] if x["req"] == rid and x["mode"] == mode), None)
        if not x: raise HTTPException(404, "no Monte Carlo result for that requirement")
        meas = [float(v["metrics"][x["var"]]) for v in m.get("test_runs", {}).values() if isinstance((v.get("metrics") or {}).get(x["var"]), (int, float))] if mode == "predict" else None
        op = x["op"] if mode == "predict" else {"<=": ">=", "<": ">", ">=": "<=", ">": "<", "==": "=="}[x["op"]]
        return Response(MC.histogram_svg(x["samples"], x["limit"], op, meas, title=f"{rid} {x['var']} · P({'met' if mode == 'predict' else 'covered'}) = {x['p_met']:.1%}"), media_type="image/svg+xml")
    @app.get("/api/p/{pid}/opmodel.svg")
    def opmodel_svg(pid: str, user: str = U):
        from .. import opmodel as OM
        return Response(OM.svg(OM.get(W.get(pid).store.load())), media_type="image/svg+xml")
    @app.get("/api/p/{pid}/opmodel")
    def opmodel_view(pid: str, user: str = U):
        """Operating model (seats, decision rights, cadence, KPIs), decision dynamics, and every teaming template scored for this project."""
        from .. import opmodel as OM
        m = W.get(pid).store.load(); om = OM.get(m, ORG.load(org_root(), W.tenant).get("operating_model_template") or "heavyweight")
        return {"om": om, "saved": bool((m.get("meta") or {}).get("operating_model")), "dynamics": OM.dynamics(m, om), "fit": OM.fit(m), "compare": OM.compare(m),
                "characteristics": OM.characteristics(m), "decision_types": {k: v["name"] for k, v in OM.DECISIONS.items()},
                "templates": {k: {"name": t["name"], "when": t["when"], "tradeoffs": t["tradeoffs"], "source": t["source"]} for k, t in OM.TEMPLATES.items()}}
    def _save_om(S, om):
        m = S.store.load(); m["meta"]["operating_model"] = om; S.store.save(m); S.emit("model_changed")
        return {"ok": True}
    @app.post("/api/p/{pid}/opmodel/adopt")
    def opmodel_adopt(pid: str, body: dict, user: str = U):
        from .. import opmodel as OM
        S = W.get(pid); tid = body.get("template")
        if tid not in OM.TEMPLATES: raise HTTPException(400, "unknown template")
        return _save_om(S, OM.adopt(S.store.load(), tid))
    @app.post("/api/p/{pid}/opmodel/role/{rid}")
    def opmodel_role(pid: str, rid: str, body: dict, user: str = U):
        from .. import opmodel as OM
        S = W.get(pid); m = S.store.load(); om = OM.get(m)
        if rid not in om["roles"]: raise HTTPException(404, "no such seat")
        tk = (om["roles"][rid].get("teams") or [None])[0]
        if "holder" in body and tk in m.get("teams", {}):
            # a seat that leads a team: the team's lead is the single source, changed as a reviewed-and-applied patch like any team edit
            from ..store import Patch, Op
            t = m["teams"][tk]; members = list(t.get("members") or [])
            if body["holder"] and body["holder"] not in members: members.insert(0, body["holder"])
            p = Patch(ops=[Op("update", "teams", tk, {"lead": body["holder"], "members": members})], author=f"user:{user}", rationale=f"{om['roles'][rid]['title']}: holder set on the operating model")
            S.store.stage(p); S.store.approve(p.id, approver=user); S.emit("patch_applied", id=p.id, user=user)
            m = S.store.load(); om = OM.get(m)
        if "holder" in body and rid == "ceo":
            m["meta"]["ceo"] = body["holder"]
        for k in ("holder", "seat", "reports_to", "title", "rules"):
            if k in body: om["roles"][rid][k] = [x.strip() for x in body[k] if x.strip()] if k == "rules" else body[k]
        m["meta"]["operating_model"] = om; S.store.save(m); S.emit("model_changed")
        return {"ok": True}
    @app.post("/api/p/{pid}/opmodel/decision/{did}")
    def opmodel_decision(pid: str, did: str, body: dict, user: str = U):
        from .. import opmodel as OM
        S = W.get(pid); om = OM.get(S.store.load())
        if did not in om["decisions"]: raise HTTPException(404, "no such decision")
        for k in ("A", "R", "C", "I", "limits", "forum", "note"):
            if k in body: om["decisions"][did][k] = body[k]
        return _save_om(S, om)
    @app.get("/api/p/{pid}/pfd.svg")
    def pfd_svg(pid: str, user: str = U):
        """Process flow diagram drawn with the AIAG APQP flow symbols."""
        from .. import forms as F
        return Response(F.pfd_svg(W.get(pid).store.load()), media_type="image/svg+xml")
    @app.post("/api/sheet/assess")
    async def sheet_assess(file: UploadFile = File(...), user: str = U):
        """Read a customer's workbook: what each sheet is, how it maps to Launch, what Launch does not model yet, and what Launch adds."""
        from .. import sheet_assess as SA
        return SA.assess(await file.read(), file.filename or "sheet")
    @app.post("/api/p/{pid}/sheet/commit")
    def sheet_commit(pid: str, body: SheetCommit, user: str = U):
        """Rows → elements of a kind (mapping: field → column header) or → a new table. Becomes a human patch (applied or staged)."""
        S = W.get(pid); m = S.store.load(); hdr = {h: i for i, h in enumerate(body.headers)}
        ops = []
        if body.kind == "tables":
            t = tables.from_sheet(body.headers, body.rows); tid = body.table_id or ("TBL-" + _slug(body.table_name or body.sheet or "table"))
            ops.append({"op": "add" if tid not in m.get("tables", {}) else "update", "kind": "tables", "id": tid, "value": {"name": body.table_name or body.sheet or tid, "description": f"imported from {body.file}", **t}})
        else:
            if body.kind not in schema.KINDS: raise HTTPException(400, "unknown kind")
            spec = schema.KINDS[body.kind]; n = 0
            for r in body.rows:
                val = {}
                for field, col in body.mapping.items():
                    if col in hdr and hdr[col] < len(r):
                        v = r[hdr[col]]
                        if field in spec["refs"] and isinstance(spec["opt"].get(field, None), list) or field in ("tests", "reqs", "funcs", "alloc", "from_", "regs", "parts", "elements", "members"): v = [x.strip() for x in str(v).replace(";", ",").split(",") if x.strip()] if v != "" else []
                        val[field] = v
                for f in spec["req"]:
                    if f not in val: val[f] = [] if f in ("tests", "reqs", "funcs", "alloc", "parts", "lcs", "items", "columns", "rows") else ""
                eid = (r[hdr[body.id_column]] if body.id_column in hdr and hdr[body.id_column] < len(r) and r[hdr[body.id_column]] else "") or f"{body.id_prefix or body.kind[:3].upper()}-{len(m[body.kind]) + n + 1:03d}"
                n += 1; ops.append({"op": "update" if eid in m[body.kind] else "add", "kind": body.kind, "id": str(eid), "value": val})
        if not ops: raise HTTPException(400, "nothing to import")
        hp = HumanPatch(ops=ops, rationale=f"Imported {len(ops)} row(s) from {body.file} → {body.kind}", apply=body.apply)
        return human_patch(pid, hp, user)

    # ---- test execution & data: upload a run's data file for a test → metrics, limit checks, verdict, chart series; test status follows
    def _runs_dir(S, rid): d = os.path.join(S.root, "runs", rid); os.makedirs(d, exist_ok=True); return d
    @app.post("/api/p/{pid}/runs")
    async def new_run(pid: str, test: str = Form(...), unit: str = Form(""), operator: str = Form(""), station: str = Form(""), notes: str = Form(""), limits: str = Form(""), file: UploadFile | None = File(None), user: str = U):
        S = W.get(pid); m = S.store.load()
        if test not in m["tests"]: raise HTTPException(404, "no such test")
        n = len([r for r in m.get("test_runs", {}).values() if r["test"] == test]) + 1; rid = f"RUN-{test}-{n:02d}"
        value = {"test": test, "date": time.strftime("%Y-%m-%d"), "unit": unit, "operator": operator or user, "station": station, "notes": notes, "rev": m["meta"].get("rev"), "result": "recorded", "channels": [], "metrics": {}, "limits": {}, "checks": []}
        lims = testdata.limits_for_test(m, test)
        for line in (limits or "").splitlines():
            L = testdata.parse_limit(line)
            if L: lims.append(L)
        if file is not None and file.filename:
            raw = (await file.read()).decode("utf-8-sig", errors="replace"); d = testdata.parse(raw)
            dest = _runs_dir(S, rid); open(os.path.join(dest, os.path.basename(file.filename)), "w").write(raw)
            mets = testdata.metrics(d); checks = testdata.check(mets, lims); ser = testdata.series(d)
            json.dump(ser, open(os.path.join(dest, "series.json"), "w"))
            value.update(data=os.path.basename(file.filename), channels=[c for c in d["columns"] if c != d["time"]], metrics=mets, checks=checks, limits={L["channel"]: f"{L['op']} {L['value']} {L.get('unit', '')}".strip() for L in lims})
            if checks and all(c["ok"] is not None for c in checks): value["result"] = "pass" if all(c["ok"] for c in checks) else "fail"
            elif checks: value["result"] = "pass" if all(c["ok"] for c in checks if c["ok"] is not None) and any(c["ok"] is not None for c in checks) else "inconclusive"
        ops = [{"op": "add", "kind": "test_runs", "id": rid, "value": value}]
        if value["result"] in ("pass", "fail"):
            tv = m["tests"][test]; attrs = dict(tv.get("attrs") or {}); attrs["result_ts"] = time.time()
            ops.append({"op": "update", "kind": "tests", "id": test, "value": {"status": "passed" if value["result"] == "pass" else "failed", "result": value["result"], "result_rev": m["meta"].get("rev"), "attrs": attrs}})
        r = human_patch(pid, HumanPatch(ops=ops, rationale=f"Test run {rid}: {value['result']}" + (f" ({value['data']})" if value.get("data") else ""), apply=True), user)
        return {"id": rid, **value, "patch_id": r["patch_id"]}
    @app.get("/api/p/{pid}/run/{rid}")
    def run(pid: str, rid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); v = m.get("test_runs", {}).get(rid)
        if not v: raise HTTPException(404, "no such run")
        p = os.path.join(S.root, "runs", rid, "series.json"); ser = json.load(open(p)) if os.path.exists(p) else None
        t = m["tests"].get(v["test"], {}); reqs = [r for r, rv in m["requirements"].items() if v["test"] in rv.get("tests", [])]
        return {"id": rid, **v, "series": ser, "test_name": t.get("name", ""), "requirements": reqs}
    @app.get("/api/p/{pid}/runs")
    def runs(pid: str, user: str = U):
        S = W.get(pid); m = S.store.load()
        return [{"id": k, **v, "metrics": {c: {kk: mv.get(kk) for kk in ("min", "max", "mean")} for c, mv in (v.get("metrics") or {}).items()}, "test_name": m["tests"].get(v["test"], {}).get("name", "")} for k, v in sorted(m.get("test_runs", {}).items(), key=lambda kv: kv[1].get("date", ""), reverse=True)]

    # ---- attachments: CAD, drawings, schematics, reports pinned to an element
    @app.post("/api/p/{pid}/attach")
    async def attach(pid: str, element: str = Form(...), role: str = Form("document"), title: str = Form(""), rev: str = Form(""), file: UploadFile = File(...), user: str = U):
        S = W.get(pid); m = S.store.load(); kind = _kind_of(m, element)
        if not kind: raise HTTPException(404, "no such element")
        d = os.path.join(S.root, "files", element); os.makedirs(d, exist_ok=True); name = os.path.basename(file.filename or "file"); dest = os.path.join(d, name)
        with open(dest, "wb") as fh: shutil.copyfileobj(file.file, fh)
        aid = f"ATT-{element}-{len([a for a in m.get('attachments', {}).values() if a['element'] == element]) + 1:02d}"
        value = {"element": element, "file": f"files/{element}/{name}", "role": role, "title": title or name, "format": name.rsplit(".", 1)[-1].lower() if "." in name else "", "rev": rev, "date": time.strftime("%Y-%m-%d"), "size": os.path.getsize(dest), "uploaded_by": user}
        human_patch(pid, HumanPatch(ops=[{"op": "add", "kind": "attachments", "id": aid, "value": value}], rationale=f"Attached {name} to {element} as {role}", apply=True), user)
        return {"id": aid, **value}
    @app.get("/api/p/{pid}/attachments/{element}")
    def attachments(pid: str, element: str, user: str = U):
        S = W.get(pid); m = S.store.load(); return [{"id": k, **v} for k, v in m.get("attachments", {}).items() if v["element"] == element]

    # ---- live SysML v2 diagrams and digital interconnectedness
    @app.get("/api/p/{pid}/diagram/element/{kind}/{eid}")
    def diagram_element(pid: str, kind: str, eid: str, user: str = U):
        S = W.get(pid); m = S.store.load()
        if kind != "fmea" and (kind not in m or eid not in m[kind]): raise HTTPException(404, "no such element")
        return DG.element(m, kind, eid)
    @app.get("/api/p/{pid}/diagram/{view}")
    def diagram_artifact(pid: str, view: str, ids: str = "", user: str = U):
        S = W.get(pid); m = S.store.load()
        if view not in DG.ARTIFACT_VIEWS: raise HTTPException(404, "views: " + ", ".join(DG.ARTIFACT_VIEWS))
        return DG.artifact(m, view, [x for x in ids.split(",") if x])
    @app.get("/api/p/{pid}/diagrams")
    def diagram_list(pid: str, user: str = U): return [{"id": k, "title": v} for k, v in DG.ARTIFACT_VIEWS.items()]
    # ---- native CAD: code → geometry → checks → attached to the part
    @app.get("/api/p/{pid}/cad/{part}")
    def cad_get(pid: str, part: str, user: str = U):
        S = W.get(pid); m = S.store.load(); cid = "CAD-" + part; v = m.get("cad_models", {}).get(cid)
        if not v: return {"id": cid, "part": part, "code": CAD.TEMPLATE.format(pid=part, name=m["parts"].get(part, {}).get("name", "")), "status": "none", "files": {}, "checks": []}
        return {"id": cid, **v}
    @app.post("/api/p/{pid}/cad/{part}/build")
    def cad_build(pid: str, part: str, body: dict, user: str = U):
        S = W.get(pid); m = S.store.load()
        if part not in m["parts"]: raise HTTPException(404, "no such part")
        code = body.get("code") or (m.get("cad_models", {}).get("CAD-" + part) or {}).get("code") or CAD.TEMPLATE.format(pid=part, name=m["parts"][part].get("name", ""))
        res = CAD.build(code, os.path.join(S.root, "cad"), part)
        cid = "CAD-" + part; cur = m.get("cad_models", {}).get(cid)
        if not res["ok"]:
            value = {"part": part, "code": code, "status": "error", "error": res["error"], "by": user, "built": time.strftime("%Y-%m-%d %H:%M")}
            human_patch(pid, HumanPatch(ops=[{"op": "update" if cur else "add", "kind": "cad_models", "id": cid, "value": value}], rationale=f"CAD build of {part} failed", apply=True), user)
            return {"ok": False, "error": res["error"], "code": code}
        chk = CAD.checks(m, part, res)
        value = {"part": part, "code": code, "name": m["parts"][part].get("name", ""), "status": "built" if all(c["ok"] for c in chk) else "built-with-findings", "built": time.strftime("%Y-%m-%d %H:%M"), "by": user, "volume_mm3": res["volume_mm3"], "mass_g": res["mass_g"], "bbox_mm": res["bbox_mm"], "files": res["files"], "checks": chk, "features": res.get("features", []), "error": ""}
        ops = [{"op": "update" if cur else "add", "kind": "cad_models", "id": cid, "value": value}]
        attrs = dict(m["parts"][part].get("attrs") or {}); attrs.update({"envelope_actual_mm": "×".join(f"{x:g}" for x in res["bbox_mm"]), "volume_mm3": res["volume_mm3"]}); 
        if res["mass_g"] is not None: attrs["mass_g_cad"] = res["mass_g"]
        ops.append({"op": "update", "kind": "parts", "id": part, "value": {"attrs": attrs}})
        aid = f"ATT-{part}-CAD"
        ops.append({"op": "update" if aid in m.get("attachments", {}) else "add", "kind": "attachments", "id": aid, "value": {"element": part, "file": f"cad/{res['files']['step']}", "role": "cad", "title": f"{part}.step (native, build123d)", "format": "step", "rev": str(m["meta"].get("rev", "")), "date": time.strftime("%Y-%m-%d"), "size": os.path.getsize(os.path.join(S.root, "cad", res["files"]["step"])), "uploaded_by": user}})
        r = human_patch(pid, HumanPatch(ops=ops, rationale=f"Native CAD build of {part}: {res['bbox_mm']} mm, {res.get('mass_g')} g, {len([c for c in chk if not c['ok']])} finding(s)", apply=True), user)
        return {"ok": True, **value, "patch_id": r["patch_id"]}
    @app.get("/api/p/{pid}/cad/{part}/mesh")
    def cad_mesh(pid: str, part: str, user: str = U):
        S = W.get(pid); p = os.path.join(S.root, "cad", part + ".mesh.json")
        if not os.path.exists(p): raise HTTPException(404, "not built")
        return Response(open(p, "rb").read(), media_type="application/json")

    # ---- native EDA: the electrical thread as a board
    @app.get("/api/p/{pid}/eda")
    def eda_all(pid: str, part: str = "", user: str = U):
        S = W.get(pid); m = S.store.load(); nl = EDA.netlist(m)
        return {**nl, "checks": EDA.checks(m, nl), "brief": EDA.board_brief(m, nl, part or None)}
    @app.get("/api/p/{pid}/eda/wirelist.csv")
    def eda_wires(pid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); nl = EDA.netlist(m)
        return Response(EDA.wire_list(m, nl), media_type="text/csv", headers={"content-disposition": f'attachment; filename="{pid}-wirelist.csv"'})
    @app.get("/api/p/{pid}/eda/netlist.net")
    def eda_net(pid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); nl = EDA.netlist(m)
        return Response(EDA.kicad_net(m, nl, m["meta"].get("name", pid)), media_type="text/plain", headers={"content-disposition": f'attachment; filename="{pid}.net"'})

    @app.get("/api/p/{pid}/cadbrief/{part}")
    def cad_brief(pid: str, part: str, user: str = U):
        S = W.get(pid); m = S.store.load(); b = cadbrief.brief(m, part)
        if not b: raise HTTPException(404, "no such part")
        return b
    @app.get("/api/p/{pid}/where/{eid}")
    def where_used(pid: str, eid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); return DG.where_used(m, eid, S.store, [S.thread_summary(t) for t in S.threads.values()], S.root)

    @app.get("/api/p/{pid}/memory/{eid}")
    def element_mem(pid: str, eid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); mem = memory.element_memory(m, S.store, eid, [S.thread_summary(t) for t in S.threads.values()])
        if not mem: raise HTTPException(404, "no such element")
        return {**mem, "text": memory.recall_text(mem)}

    # ---- the harness, as a product surface: policy, roles, skills, watchers; editable and versioned with the project
    @app.get("/api/p/{pid}/harness")
    def get_harness(pid: str, user: str = U):
        S = W.get(pid); return harness.describe(S)
    @app.post("/api/p/{pid}/harness")
    def set_harness(pid: str, body: dict, user: str = U):
        S = W.get(pid); harness.save_policy(S.root, body.get("policy", {})); S.policy = harness.load_policy(S.root); return harness.describe(S)

    # ---- agile execution visuals: board (kanban over work items), timeline (gates, handoffs, work items, runs), trend (coverage over revs)
    @app.get("/api/p/{pid}/board")
    def board(pid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); return harness.board(m)
    @app.get("/api/p/{pid}/timeline")
    def timeline(pid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); return harness.timeline(m)
    @app.get("/api/p/{pid}/trend")
    def trend(pid: str, user: str = U):
        S = W.get(pid); return harness.trend(S.store)

    # ---- product development process: phases, gates, deliverables per team; templates; the gate × team matrix
    @app.get("/api/p/{pid}/pdp")
    def get_pdp(pid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); return {**pdp.matrix(m), "templates": pdp.templates(S.root), "name": (m.get("program") or {}).get("pdp", "")}
    @app.post("/api/p/{pid}/pdp/apply")
    def apply_pdp(pid: str, body: dict, user: str = U):
        S = W.get(pid); m = S.store.load(); t = pdp.template(body.get("template", ""), S.root)
        if not t: raise HTTPException(404, "no such template")
        ops = pdp.apply_ops(m, t, body.get("start") or time.strftime("%Y-%m-%d"), int(body.get("spacing_days", 45)))
        r = human_patch(pid, HumanPatch(ops=ops, rationale=f"Adopt PDP template: {t['name']}", apply=bool(body.get("apply", True))), user)
        m = S.store.load(); m.setdefault("program", {})["pdp"] = t["name"]; S.store.save(m)
        return r
    @app.get("/api/p/{pid}/team/{tid}/deliverables")
    def team_deliv(pid: str, tid: str, user: str = U):
        S = W.get(pid); m = S.store.load(); return pdp.team_deliverables(m, tid)

    @app.get("/api/p/{pid}/team/{tid}")
    def team_ws(pid: str, tid: str, user: str = U):
        S = W.get(pid); m = S.store.load()
        if tid not in m["teams"]: raise HTTPException(404, "no such team")
        return lifecycle.team_workspace(m, tid, S.store, [S.thread_summary(t) for t in S.threads.values()])
    @app.get("/api/p/{pid}/me/team")
    def my_team(pid: str, user: str = U):
        """which team(s) the signed-in user belongs to (members/lead emails) — drives 'My team' in the sidebar"""
        S = W.get(pid); m = S.store.load(); u = user.lower()
        mine = [t for t, v in m["teams"].items() if u in [x.lower() for x in v.get("members", [])] or v.get("lead", "").lower() == u]
        try: mine += [t for t in ORG.member_teams(ORG.load(org_root(), W.tenant), user) if t in m["teams"] and t not in mine]
        except Exception: pass
        return {"teams": mine, "user": user}

    @app.get("/api/p/{pid}/graph")
    def graph(pid: str, user: str = U):
        S = W.get(pid)
        m = S.store.load(); nodes = {}
        for k in schema.KINDS:
            for i, v in m[k].items(): nodes[i] = {"id": i, "kind": k, "stage": STAGE_OF.get(k, ""), "name": (v.get("name") or v.get("text", "")[:50] or v.get("title", ""))}
        for f in derive.fmea(m): nodes[f["id"]] = {"id": f["id"], "kind": "fmea", "stage": "Risk (derived)", "name": f["mode"][:50], "ap": f["AP"]}
        edges = [{"source": a, "target": b, "rel": r} for a, r, b in derive.trace(m) if a in nodes and b in nodes]
        return {"nodes": list(nodes.values()), "edges": edges}

    @app.get("/api/p/{pid}/search")
    def search(pid: str, q: str, user: str = U):
        S = W.get(pid)
        m = S.store.load(); q = q.lower(); hits = []
        for k in schema.KINDS:
            for i, v in m[k].items():
                blob = (i + " " + json.dumps(v, ensure_ascii=False)).lower()
                if q in blob: hits.append({"kind": k, "id": i, "name": v.get("name") or v.get("text", "")[:80] or v.get("title", "")})
        return hits[:60]

    @app.get("/api/p/{pid}/factory")
    def factory_view(pid: str, user: str = U):
        """The agent organisation (function leads and subagents), the ticket queue the model raises, and recently closed tickets."""
        S = W.get(pid); m = S.store.load(); snap = FAC.snapshot(S.store, S.root)
        staged = []
        for p in S.store.list_patches("staged"):
            try: v = FAC.verify(m, p)
            except Exception as e: v = {"verdict": "error", "lines": [str(e)], "decisions": []}
            staged.append({"id": p.id, "author": p.author, "rationale": p.rationale, "ops": len(p.ops), **{k: v.get(k) for k in ("verdict", "lines", "decisions", "closed")}})
        st = FAC.load_state(S.root)
        return {"org": FAC.org_chart(m), "queue": snap["queue"], "closed": snap["closed"], "staged": staged, "runs": [{"at": r["at"], "agents": r["agents"]} for r in st.get("runs", [])][-10:],
                "threads": {t.get("factory_agent"): t["id"] for t in S.threads.values() if t.get("factory_agent")}}
    @app.get("/api/p/{pid}/patches/{patch_id}/checks")
    def patch_checks(pid: str, patch_id: str, user: str = U):
        S = W.get(pid); return FAC.verify(S.store.load(), S.store.get_patch(patch_id))
    @app.post("/api/p/{pid}/factory/run")
    async def factory_run(pid: str, body: dict, user: str = U):
        """Wake agents on their tickets: one conversation per agent, run side by side (at most `parallel` at once). Every patch goes through
        the check ladder: accepted ones apply, returned ones go back to the agent once with the failing lines, decisions wait for a person."""
        S = W.get(pid); want = set(body.get("agents") or []); fn = body.get("function"); par = int(body.get("parallel") or 4)
        by = {}
        for t in FAC.queue(S.store.load()):
            if (want and t["agent"] not in want) or (fn and t["function"] != fn): continue
            by.setdefault(t["agent"], []).append(t)
        if not by: return {"ok": True, "agents": []}
        sem = asyncio.Semaphore(par); started = []
        for aid, ts in by.items():
            if aid not in R.ROLES: continue
            t = next((x for x in S.threads.values() if x.get("factory_agent") == aid and not x["busy"]), None) or S.new_thread(f"Factory · {R.ROLES[aid]['title'][:48]}", user, factory_agent=aid)
            started.append({"agent": aid, "thread": t["id"], "tickets": [x["id"] for x in ts]})
            g = FAC.guidance(S.store.load(), S.root, aid); goal = FAC.goal_for(ts) + ("\n\n" + g if g else ""); ctx = {"factory": True, "tickets": [x["id"] for x in ts]}
            if S.rt: S.submit(goal, aid, user, t["id"], ctx); continue   # parallelism = number of workers
            async def go(aid=aid, tid=t["id"], goal=goal, ctx=ctx):
                async with sem: await S.turn(goal, aid, user, tid, ctx)
            asyncio.create_task(go())
        return {"ok": True, "agents": started}

    @app.get("/api/p/{pid}/patches")
    def patches(pid: str, status: str | None = None, user: str = U):
        S = W.get(pid); return [patch_summary(S.store, p.id) for p in S.store.list_patches(status)]
    @app.post("/api/p/{pid}/patches/{patch_id}/approve")
    def approve(pid: str, patch_id: str, body: dict | None = None, user: str = U):
        from ..agents import learning as LRN
        S = W.get(pid)
        try:
            S.store.approve(patch_id, approver=user); S.emit("patch_applied", id=patch_id, user=user); S.emit("model_changed")
            LRN.record_feedback(S.root, S.store.get_patch(patch_id), user, "approved", (body or {}).get("reason", "")); return {"ok": True}
        except ValueError as e: raise HTTPException(400, str(e))
    @app.post("/api/p/{pid}/patches/{patch_id}/reject")
    def reject(pid: str, patch_id: str, body: dict | None = None, user: str = U):
        """The reason a person gives becomes a lesson for the agent's seat (agents/learning.py)."""
        from ..agents import learning as LRN
        S = W.get(pid); S.store.reject(patch_id); S.emit("patch_rejected", id=patch_id, user=user)
        LRN.record_feedback(S.root, S.store.get_patch(patch_id), user, "rejected", (body or {}).get("reason", "")); return {"ok": True}
    @app.get("/api/p/{pid}/lessons")
    def lessons_view(pid: str, force: bool = False, user: str = U):
        from ..agents import learning as LRN
        S = W.get(pid); return LRN.consolidate(S.root, S.store.load(), force)
    @app.post("/api/p/{pid}/lessons/{seat}/{lid}")
    def lesson_action(pid: str, seat: str, lid: str, body: dict, user: str = U):
        """promote: the lesson becomes one of the seat's plain-English rules; dismiss: agents never see it again."""
        from ..agents import learning as LRN
        from .. import opmodel as OM
        S = W.get(pid); act = body.get("action")
        if act not in ("promote", "dismiss", "new"): raise HTTPException(400, "action is promote, dismiss or new")
        try: l = LRN.set_status(S.root, seat, lid, {"promote": "promoted", "dismiss": "dismissed", "new": "new"}[act])
        except KeyError: raise HTTPException(404, "no such lesson")
        if act == "promote":
            m = S.store.load(); om = OM.get(m)
            if seat in om["roles"]:
                rule = body.get("rule") or l.get("rule") or l["text"]
                om["roles"][seat]["rules"] = (om["roles"][seat].get("rules") or []) + [rule]
                m["meta"]["operating_model"] = om; S.store.save(m); S.emit("model_changed")
        return {"ok": True, "lesson": l}

    @app.post("/api/p/{pid}/chat")
    async def chat(pid: str, c: Chat, user: str = U):
        S = W.get(pid)
        t = S.threads.get(c.thread) if c.thread else None
        if t is None: t = S.new_thread(c.text[:60], user)
        jid = S.submit(c.text, c.role, user, t["id"], c.context); return {"ok": True, "thread": t["id"], **({"job": jid} if jid else {})}
    @app.get("/api/p/{pid}/threads")
    def threads(pid: str, user: str = U):
        S = W.get(pid); return sorted((S.thread_summary(t) for t in S.threads.values()), key=lambda t: -t["updated"])
    @app.post("/api/p/{pid}/threads")
    def new_thread(pid: str, nt: NewThread, user: str = U):
        S = W.get(pid); return S.thread_summary(S.new_thread(nt.title, user))
    @app.get("/api/p/{pid}/threads/{tid}")
    def thread(pid: str, tid: str, user: str = U):
        S = W.get(pid); t = S.threads.get(tid)
        if not t: raise HTTPException(404, "no such conversation")
        return {**S.thread_summary(t), "events": S.history_of(t, 500)}
    @app.delete("/api/p/{pid}/threads/{tid}")
    def del_thread(pid: str, tid: str, user: str = U):
        W.get(pid).delete_thread(tid); return {"ok": True}
    @app.post("/api/p/{pid}/interrupt")
    async def interrupt(pid: str, thread: str | None = None, user: str = U):
        await W.get(pid).interrupt(thread); return {"ok": True}
    @app.post("/api/p/{pid}/permission/{perm_id}")
    def permission(pid: str, perm_id: str, p: Perm, user: str = U):
        W.get(pid).answer(perm_id, p.answer, user); return {"ok": True}
    @app.post("/api/p/{pid}/settings")
    def settings(pid: str, s: Settings, user: str = U):
        S = W.get(pid)
        if s.auto is not None: S.auto = s.auto
        if s.yolo is not None: S.yolo = s.yolo
        return {"auto": S.auto, "yolo": S.yolo}

    @app.get("/api/p/{pid}/events")
    async def events(pid: str, request: Request, user: str = U):
        S = W.get(pid); return EventSourceResponse(S.stream(request.headers.get("last-event-id")))
    @app.get("/api/p/{pid}/jobs")
    def jobs(pid: str, user: str = U):
        S = W.get(pid); return S.rt.jobs(pid) if S.rt else []

    @app.post("/api/p/{pid}/build")
    def build(pid: str, docx: bool = False, user: str = U):
        S = W.get(pid)
        m = S.store.load()
        for s in ("sysml", "views", "docs"): os.makedirs(os.path.join(os.path.join(S.root, "out"), s), exist_ok=True)
        files = sysml.emit(m, os.path.join(os.path.join(S.root, "out"), "sysml")); done, failed = views.render_all(m, os.path.join(os.path.join(S.root, "out"), "views")); md = docs.build(m, os.path.join(os.path.join(S.root, "out"), "docs"))
        res = {"sysml": sorted(files), "views": sorted(os.listdir(os.path.join(os.path.join(S.root, "out"), "views"))), "docs": f"/p/{pid}/out/docs/design_documentation.md", "failed": failed}
        if docx:
            from ..docx_export import export
            name = m["meta"].get("name", "System").replace(" ", "_"); res["docx"] = f"/p/{pid}/out/" + os.path.basename(export(md, os.path.join(os.path.join(S.root, "out"), f"{name}_System_Design_Documentation.docx")))
        S.emit("built", **res); return res

    @app.get("/api/p/{pid}/artifacts")
    def artifacts(pid: str, user: str = U):
        S = W.get(pid)
        from .. import standards as STD
        r = {"views": [], "sysml": [], "docs": [], "docx": [], "standards": {k: STD.of(k) for k in STD.S}}
        for sub, key in (("views", "views"), ("sysml", "sysml"), ("docs", "docs")):
            d = os.path.join(os.path.join(S.root, "out"), sub)
            if os.path.isdir(d): r[key] = sorted(os.listdir(d))
        od = os.path.join(S.root, "out"); r["docx"] = sorted(f for f in os.listdir(od) if f.endswith(".docx")) if os.path.isdir(od) else []
        r["documents"] = sorted(os.listdir(S.docs_dir)) if os.path.isdir(S.docs_dir) else []
        return r

    @app.post("/api/p/{pid}/documents")
    async def upload(pid: str, file: UploadFile = File(...), user: str = U):
        S = W.get(pid); dest = os.path.join(S.docs_dir, os.path.basename(file.filename))
        with open(dest, "wb") as fh: shutil.copyfileobj(file.file, fh)
        return {"ok": True, "name": os.path.basename(dest)}

    @app.get("/api/p/{pid}/file")
    def file(pid: str, path: str, user: str = U):
        S = W.get(pid)
        p = os.path.abspath(os.path.join(S.root, path))
        if not p.startswith(S.root) or not os.path.exists(p): raise HTTPException(404)
        return FileResponse(p)
    return app

def main(root: str | None = ".", port: int = 8765, model: str | None = None, open_browser: bool = True, data_root: str | None = None, host: str = "127.0.0.1", database_url: str | None = None, tenant: str = "default"):
    import uvicorn
    app = create_app(root if not data_root else None, model, data_root, database_url or os.environ.get("DATABASE_URL"), tenant or os.environ.get("SETHREAD_TENANT", "default"))
    if open_browser: threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")
