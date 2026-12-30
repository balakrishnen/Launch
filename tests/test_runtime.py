"""Agent work out of the web process: two app instances share one runtime database; one only enqueues, the other's worker runs
the turn, and the first sees every event, answers the tool prompt and streams the log. Plus queue semantics (claim, lease, cancel)."""
import asyncio, json, os, time, uuid
import pytest
PG = os.environ.get("LAUNCH_TEST_PG")   # e.g. postgresql://launch@/launch?host=/tmp&port=55432 to run against Postgres too
from fastapi.testclient import TestClient
from claude_agent_sdk import AssistantMessage, TextBlock, PermissionResultAllow
from sethread import runtime as RT
from sethread.dbstore import DB
from sethread.web import server as SV

class FakeClient:
    """Stands in for ClaudeSDKClient: answers, asks to run a shell command once, then answers again."""
    def __init__(self, S, tid, ask=True): self.S, self.tid, self.ask, self.prompt, self.interrupted = S, tid, ask, None, False
    async def query(self, p): self.prompt = p
    async def interrupt(self): self.interrupted = True
    async def receive_response(self):
        yield AssistantMessage(content=[TextBlock(text=f"working on: {self.prompt[-40:]}")], model="fake")
        if self.ask:
            r = await self.S.can_use_tool("Bash", {"command": "make test"}, None, self.tid)
            yield AssistantMessage(content=[TextBlock(text="ran it" if isinstance(r, PermissionResultAllow) else "declined")], model="fake")

@pytest.fixture
def two(tmp_path, monkeypatch):
    monkeypatch.setenv("SETHREAD_RUNTIME", "db"); monkeypatch.setenv("SETHREAD_SECRET", "t"); monkeypatch.delenv("SETHREAD_INVITE", raising=False)
    monkeypatch.setenv("SETHREAD_WORKERS", "0")          # web A: enqueue only
    t = "t" + uuid.uuid4().hex[:6]
    a = SV.create_app(data_root=str(tmp_path), database_url=PG, tenant=t)
    b = SV.create_app(data_root=str(tmp_path), database_url=PG, tenant=t)          # B: same data + runtime db, we drive its worker by hand
    async def fake_client(self, thread=None):
        c = self._clients.get(thread["id"]) or FakeClient(self, thread["id"]); self._clients[thread["id"]] = c; return c
    monkeypatch.setattr(SV.Session, "ensure_client", fake_client)
    ca = TestClient(a); ca.post("/api/login", json={"email": "bala@twinmo.ai"})
    assert ca.post("/api/projects", json={"id": "bm", "name": "BrewMaster"}).status_code == 200
    return a, b, ca

def test_turn_runs_on_another_worker_and_prompts_cross_processes(two):
    a, b, ca = two
    r = ca.post("/api/p/bm/chat", json={"text": "check R-02 margin"}).json(); tid, jid = r["thread"], r["job"]
    assert ca.get("/api/p/bm/threads").json()[0]["busy"] is True
    assert ca.post("/api/p/bm/chat", json={"text": "again", "thread": tid}).status_code == 409   # one turn per thread
    Wb = b.state.workspace
    async def run():
        task = asyncio.create_task(RT.work(Wb, once=True))
        for _ in range(100):   # wait for the worker's permission prompt to show up in A
            ev = [e for e in ca.get(f"/api/p/bm/threads/{tid}").json()["events"] if e["type"] == "permission"]
            if ev: break
            await asyncio.sleep(0.05)
        assert ev and ev[0]["tool"] == "Bash"
        assert ca.post(f"/api/p/bm/permission/{ev[0]['id']}", json={"answer": "allow"}).status_code == 200   # answered in process A
        await asyncio.wait_for(task, 10)
    asyncio.run(run())
    evs = ca.get(f"/api/p/bm/threads/{tid}").json()["events"]; kinds = [e["type"] for e in evs]
    assert kinds[0] == "user" and "queued" in kinds and kinds[-1] == "idle"
    assert [e["text"] for e in evs if e["type"] == "assistant"] == ["working on: check R-02 margin", "ran it"]
    assert Wb.rt.job(jid)["status"] == "done" and ca.get("/api/p/bm/threads").json()[0]["busy"] is False
    # the shared log resumes from any id (what a browser's Last-Event-ID does after reconnecting to another process)
    S = a.state.workspace.get("bm"); tail = S.rt.tail("bm", 500); mid = tail[len(tail) // 2][0]
    async def resume():
        g = S.stream(str(mid)); out = []
        while len(out) < len(tail) - len(tail) // 2 - 1: out.append(await g.__anext__())
        return out
    got = asyncio.run(resume()); assert int(got[0]["id"]) == mid + 1 and json.loads(got[-1]["data"])["type"] == "idle"

def test_interrupt_from_web_reaches_worker(two):
    a, b, ca = two
    r = ca.post("/api/p/bm/chat", json={"text": "long job"}).json(); tid = r["thread"]
    async def run():
        task = asyncio.create_task(RT.work(b.state.workspace, once=True))
        for _ in range(100):
            if any(e["type"] == "permission" for e in ca.get(f"/api/p/bm/threads/{tid}").json()["events"]): break
            await asyncio.sleep(0.05)
        ca.post(f"/api/p/bm/interrupt?thread={tid}")
        await asyncio.wait_for(task, 10)
    asyncio.run(run())
    texts = [e["text"] for e in ca.get(f"/api/p/bm/threads/{tid}").json()["events"] if e["type"] == "assistant"]
    assert texts[-1] == "declined" and b.state.workspace.rt.job(r["job"])["status"] == "cancelled"

def test_queue_claim_lease_and_retry_limit(tmp_path):
    rt = RT.Runtime(DB(PG or "sqlite:///" + str(tmp_path / "rt.db")), "acme" + uuid.uuid4().hex[:6])
    t = rt.create_thread("p", "x", "u"); j1 = rt.enqueue("p", t["id"], {"text": "a"}); j2 = rt.enqueue("p", t["id"], {"text": "b"})
    other = rt.create_thread("p", "y", "u"); j3 = rt.enqueue("p", other["id"], {"text": "c"})
    assert rt.claim("w1")["id"] == j1
    assert rt.claim("w2")["id"] == j3            # j2 waits: same thread as the running j1
    assert rt.claim("w3") is None
    rt.finish(j1, "w1"); assert rt.claim("w3")["id"] == j2
    # a worker that dies: its lease lapses and another takes over, up to MAX_ATTEMPTS
    rt._x("UPDATE rt_jobs SET lease_until=? WHERE id=?", (time.time() - 1, j2))
    assert rt.claim("w4")["id"] == j2 and rt.job(j2)["attempts"] == 2
    assert not rt.renew(j2, "w3") and rt.renew(j2, "w4")
    rt._x("UPDATE rt_jobs SET lease_until=?, attempts=? WHERE id=?", (time.time() - 1, RT.MAX_ATTEMPTS, j2))
    assert rt.claim("w5") is None and rt.job(j2)["status"] == "failed"
    # other organizations never see these jobs
    assert RT.Runtime(rt.db, "other" + uuid.uuid4().hex[:6]).claim("w9") is None
    j4 = rt.enqueue("p", t["id"], {}); rt.cancel("p", t["id"]); assert rt.job(j4)["status"] == "cancelled"
