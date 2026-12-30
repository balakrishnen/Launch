"""Agent runtime in the database, so agent work no longer lives inside one web process.

Before: each web process held the project's conversations, the agent clients, the event stream and pending permission prompts in
memory, so Launch ran one worker per container and a restart dropped running work. Now, when a database is configured:

  threads   conversations (title, who started it, meta such as the factory seat it belongs to)
  events    append-only log of everything an agent or a person did in a project, numbered by `seq`; every web process streams it
            to browsers (SSE with Last-Event-ID), so it does not matter which process a browser is connected to
  jobs      agent turns waiting or running: a worker claims one with a lease (an atomic conditional UPDATE, safe on Postgres and
            SQLite), renews it while working, and another worker takes it over if the lease lapses (crash, deploy)
  perms     tool-permission prompts: the worker writes the question, any web process records the answer, the worker picks it up
  settings  per-project switches (auto-approve, no prompts) shared by every process

Web processes enqueue; workers run turns. Workers run inside the web process (SETHREAD_WORKERS, default 2) or on their own
(`sethread worker`), and both can run at once. A thread never has two turns running together. Agent clients are cached per
worker; a worker that picks up a conversation it has not seen replays the conversation, as after a restart.
"""
from __future__ import annotations
import asyncio, json, os, socket, time, uuid

def ddl(pg: bool) -> list[str]:
    seq = "BIGSERIAL PRIMARY KEY" if pg else "INTEGER PRIMARY KEY AUTOINCREMENT"; R = "DOUBLE PRECISION" if pg else "REAL"
    return [
        f"CREATE TABLE IF NOT EXISTS rt_threads (tenant TEXT NOT NULL, project TEXT NOT NULL, id TEXT NOT NULL, title TEXT NOT NULL, usr TEXT NOT NULL DEFAULT '', meta TEXT NOT NULL DEFAULT '{{}}', created {R} NOT NULL, updated {R} NOT NULL, PRIMARY KEY (tenant, project, id))",
        f"CREATE TABLE IF NOT EXISTS rt_events (seq {seq}, tenant TEXT NOT NULL, project TEXT NOT NULL, thread TEXT, type TEXT NOT NULL, ts {R} NOT NULL, body TEXT NOT NULL)",
        "CREATE INDEX IF NOT EXISTS rt_events_proj ON rt_events (tenant, project, seq)",
        "CREATE INDEX IF NOT EXISTS rt_events_thread ON rt_events (tenant, project, thread, seq)",
        f"CREATE TABLE IF NOT EXISTS rt_jobs (id TEXT PRIMARY KEY, tenant TEXT NOT NULL, project TEXT NOT NULL, thread TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL, worker TEXT, lease_until {R}, attempts INTEGER NOT NULL DEFAULT 0, cancel INTEGER NOT NULL DEFAULT 0, error TEXT, created {R} NOT NULL, started {R}, finished {R})",
        "CREATE INDEX IF NOT EXISTS rt_jobs_status ON rt_jobs (status, created)",
        f"CREATE TABLE IF NOT EXISTS rt_perms (id TEXT PRIMARY KEY, tenant TEXT NOT NULL, project TEXT NOT NULL, thread TEXT, tool TEXT NOT NULL, detail TEXT NOT NULL, answer TEXT, answered_by TEXT, created {R} NOT NULL)",
        "CREATE TABLE IF NOT EXISTS rt_settings (tenant TEXT NOT NULL, project TEXT NOT NULL, k TEXT NOT NULL, v TEXT NOT NULL, PRIMARY KEY (tenant, project, k))",
    ]

LEASE = 60.0; MAX_ATTEMPTS = 3

class Runtime:
    def __init__(self, db, tenant: str):
        self.db, self.tenant = db, tenant
        with db.connect() as c:
            for s in ddl(db.pg): c.execute(s)
            c.commit()
    def _x(self, sql, args=(), fetch=None, commit=False):
        with self.db.connect() as c:
            cur = self.db.exec(c, sql, args); out = cur.fetchall() if fetch == "all" else cur.fetchone() if fetch == "one" else cur.rowcount
            if commit or fetch is None: c.commit()
            return out

    # ---- threads ----
    def _thread(self, r) -> dict: return {"id": r[0], "title": r[1], "user": r[2], "meta": json.loads(r[3] or "{}"), "created": r[4], "updated": r[5]}
    def threads(self, project: str) -> list[dict]:
        return [self._thread(r) for r in self._x("SELECT id,title,usr,meta,created,updated FROM rt_threads WHERE tenant=? AND project=? ORDER BY updated DESC", (self.tenant, project), "all")]
    def thread(self, project: str, tid: str) -> dict | None:
        r = self._x("SELECT id,title,usr,meta,created,updated FROM rt_threads WHERE tenant=? AND project=? AND id=?", (self.tenant, project, tid), "one"); return self._thread(r) if r else None
    def create_thread(self, project: str, title: str, user: str, tid: str | None = None, meta: dict | None = None) -> dict:
        tid = tid or time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]; now = time.time()
        self._x("INSERT INTO rt_threads (tenant,project,id,title,usr,meta,created,updated) VALUES (?,?,?,?,?,?,?,?)", (self.tenant, project, tid, (title or "New conversation")[:80], user, json.dumps(meta or {}), now, now))
        return self.thread(project, tid)
    def set_meta(self, project: str, tid: str, **meta):
        t = self.thread(project, tid)
        if t: self._x("UPDATE rt_threads SET meta=? WHERE tenant=? AND project=? AND id=?", (json.dumps({**t["meta"], **meta}), self.tenant, project, tid))
    def delete_thread(self, project: str, tid: str):
        self.cancel(project, tid)
        for t in ("rt_threads",): self._x(f"DELETE FROM {t} WHERE tenant=? AND project=? AND id=?", (self.tenant, project, tid))
        self._x("DELETE FROM rt_events WHERE tenant=? AND project=? AND thread=?", (self.tenant, project, tid))
    def busy_threads(self, project: str) -> set[str]:
        return {r[0] for r in self._x("SELECT DISTINCT thread FROM rt_jobs WHERE tenant=? AND project=? AND status IN ('queued','running')", (self.tenant, project), "all")}

    # ---- events ----
    def append(self, project: str, ev: dict) -> int:
        tid = ev.get("thread"); body = json.dumps(ev, default=str)
        with self.db.connect() as c:
            if self.db.pg: seq = self.db.exec(c, "INSERT INTO rt_events (tenant,project,thread,type,ts,body) VALUES (?,?,?,?,?,?) RETURNING seq", (self.tenant, project, tid, ev["type"], ev["ts"], body)).fetchone()[0]
            else: seq = self.db.exec(c, "INSERT INTO rt_events (tenant,project,thread,type,ts,body) VALUES (?,?,?,?,?,?)", (self.tenant, project, tid, ev["type"], ev["ts"], body)).lastrowid
            if tid: self.db.exec(c, "UPDATE rt_threads SET updated=? WHERE tenant=? AND project=? AND id=?", (ev["ts"], self.tenant, project, tid))
            c.commit()
            if self.db.pg:
                try: c.execute("SELECT pg_notify('launch_events', %s)", (f"{self.tenant}/{project}",)); c.commit()
                except Exception: pass
        return seq
    def since(self, project: str, seq: int, limit: int = 500) -> list[tuple[int, dict]]:
        return [(r[0], json.loads(r[1])) for r in self._x("SELECT seq,body FROM rt_events WHERE tenant=? AND project=? AND seq>? ORDER BY seq LIMIT ?", (self.tenant, project, seq, limit), "all")]
    def tail(self, project: str, n: int = 200) -> list[tuple[int, dict]]:
        rows = self._x("SELECT seq,body FROM rt_events WHERE tenant=? AND project=? ORDER BY seq DESC LIMIT ?", (self.tenant, project, n), "all")
        return [(r[0], json.loads(r[1])) for r in reversed(rows)]
    def thread_events(self, project: str, tid: str, n: int = 500) -> list[dict]:
        rows = self._x("SELECT body FROM rt_events WHERE tenant=? AND project=? AND thread=? ORDER BY seq DESC LIMIT ?", (self.tenant, project, tid, n), "all")
        return [json.loads(r[0]) for r in reversed(rows)]

    # ---- jobs ----
    def enqueue(self, project: str, thread: str, payload: dict, kind: str = "turn") -> str:
        jid = uuid.uuid4().hex[:12]
        self._x("INSERT INTO rt_jobs (id,tenant,project,thread,kind,payload,status,created) VALUES (?,?,?,?,?,?,'queued',?)", (jid, self.tenant, project, thread, kind, json.dumps(payload), time.time()))
        return jid
    def job(self, jid: str) -> dict | None:
        r = self._x("SELECT id,project,thread,kind,payload,status,worker,lease_until,attempts,cancel,error FROM rt_jobs WHERE id=?", (jid,), "one")
        return dict(zip(["id", "project", "thread", "kind", "payload", "status", "worker", "lease_until", "attempts", "cancel", "error"], r)) | {"payload": json.loads(r[4])} if r else None
    def claim(self, worker: str, lease: float = LEASE) -> dict | None:
        """Oldest runnable job of this organization: queued, or running with a lapsed lease. One running turn per thread."""
        now = time.time()
        cands = self._x("""SELECT id FROM rt_jobs j WHERE tenant=? AND (status='queued' OR (status='running' AND lease_until<?)) AND attempts<?
                           AND NOT EXISTS (SELECT 1 FROM rt_jobs o WHERE o.tenant=j.tenant AND o.project=j.project AND o.thread=j.thread AND o.status='running' AND o.lease_until>=? AND o.id<>j.id)
                           ORDER BY created LIMIT 5""", (self.tenant, now, MAX_ATTEMPTS, now), "all")
        for (jid,) in cands:
            n = self._x("UPDATE rt_jobs SET status='running', worker=?, lease_until=?, started=?, attempts=attempts+1 WHERE id=? AND (status='queued' OR (status='running' AND lease_until<?))",
                        (worker, now + lease, now, jid, now))
            if n == 1: return self.job(jid)
        # jobs that kept dying are failed rather than retried forever
        self._x("UPDATE rt_jobs SET status='failed', error='worker lost the job too many times', finished=? WHERE tenant=? AND status='running' AND lease_until<? AND attempts>=?", (now, self.tenant, now, MAX_ATTEMPTS))
        return None
    def renew(self, jid: str, worker: str, lease: float = LEASE) -> bool:
        return self._x("UPDATE rt_jobs SET lease_until=? WHERE id=? AND worker=? AND status='running'", (time.time() + lease, jid, worker)) == 1
    def finish(self, jid: str, worker: str, status: str = "done", error: str | None = None):
        self._x("UPDATE rt_jobs SET status=?, error=?, finished=? WHERE id=? AND worker=?", (status, error, time.time(), jid, worker))
    def cancel(self, project: str, thread: str | None = None) -> int:
        q = "UPDATE rt_jobs SET cancel=1 WHERE tenant=? AND project=? AND status='running'" + (" AND thread=?" if thread else "")
        n = self._x(q, (self.tenant, project) + ((thread,) if thread else ()))
        q = "UPDATE rt_jobs SET status='cancelled', finished=? WHERE tenant=? AND project=? AND status='queued'" + (" AND thread=?" if thread else "")
        return n + self._x(q, (time.time(), self.tenant, project) + ((thread,) if thread else ()))
    def cancelled(self, jid: str) -> bool:
        r = self._x("SELECT cancel FROM rt_jobs WHERE id=?", (jid,), "one"); return bool(r and r[0])
    def jobs(self, project: str, n: int = 50) -> list[dict]:
        rows = self._x("SELECT id FROM rt_jobs WHERE tenant=? AND project=? ORDER BY created DESC LIMIT ?", (self.tenant, project, n), "all")
        return [self.job(r[0]) for r in rows]

    # ---- permissions ----
    def ask(self, project: str, thread: str | None, tool: str, detail: str) -> str:
        pid = uuid.uuid4().hex[:8]
        self._x("INSERT INTO rt_perms (id,tenant,project,thread,tool,detail,created) VALUES (?,?,?,?,?,?,?)", (pid, self.tenant, project, thread, tool, detail, time.time())); return pid
    def answer(self, pid: str, answer: str, user: str) -> bool:
        return self._x("UPDATE rt_perms SET answer=?, answered_by=? WHERE id=? AND tenant=? AND answer IS NULL", (answer, user, pid, self.tenant)) == 1
    async def wait_answer(self, pid: str, timeout: float = 600, poll: float = 0.5, cancelled=lambda: False) -> str:
        end = time.time() + timeout
        while time.time() < end:
            r = self._x("SELECT answer FROM rt_perms WHERE id=?", (pid,), "one")
            if r and r[0]: return r[0]
            if cancelled(): return "deny"
            await asyncio.sleep(poll)
        self.answer(pid, "deny", "timeout"); return "deny"

    # ---- settings ----
    def get(self, project: str, k: str, default=None):
        r = self._x("SELECT v FROM rt_settings WHERE tenant=? AND project=? AND k=?", (self.tenant, project, k), "one"); return json.loads(r[0]) if r else default
    def put(self, project: str, k: str, v):
        with self.db.connect() as c:
            self.db.exec(c, "DELETE FROM rt_settings WHERE tenant=? AND project=? AND k=?", (self.tenant, project, k))
            self.db.exec(c, "INSERT INTO rt_settings (tenant,project,k,v) VALUES (?,?,?,?)", (self.tenant, project, k, json.dumps(v))); c.commit()

def worker_id() -> str: return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:4]}"

async def work(W, wid: str | None = None, stop: asyncio.Event | None = None, idle: float = 0.5, once: bool = False):
    """Claim and run agent turns until `stop` is set. Lease renewed every LEASE/3 while a turn runs."""
    rt: Runtime = W.rt; wid = wid or worker_id(); stop = stop or asyncio.Event()
    while not stop.is_set():
        try: job = rt.claim(wid)
        except Exception as e: print("runtime claim:", e); job = None
        if job is None:
            if once: return
            try: await asyncio.wait_for(stop.wait(), idle)
            except asyncio.TimeoutError: pass
            continue
        async def keep():
            while True:
                await asyncio.sleep(LEASE / 3)
                if not rt.renew(job["id"], wid): return
        hb = asyncio.create_task(keep())
        try:
            S = W.get(job["project"]); p = job["payload"]
            await S.turn(p.get("text", ""), p.get("role"), p.get("user", "engineer"), job["thread"], p.get("context"), job=job["id"])
            rt.finish(job["id"], wid, "cancelled" if rt.cancelled(job["id"]) else "done")
        except Exception as e:
            rt.finish(job["id"], wid, "failed", f"{type(e).__name__}: {e}")
        finally: hb.cancel()
        if once: return
