"""Evidence freshness: a verification only counts if it was run on the current design.

The failure mode (seen when agents close out V&V: "it had only run 7 of 40 tests, all on outdated CAD models") is evidence
that is real but stale. For every requirement with tests:

  design changes   released change orders affecting the parts that realise it (requirement -> functions -> allocated parts),
                   revision changes synced from CAD/PLM (parts.plm.rev_from, plm.synced), and changes to the requirement itself
  evidence         the latest run of each of its tests (date, result, build)
  status           current   every test has a passing run dated after the last change
                   stale     a passing run exists but predates a change (names the change and the parts)
                   failing   the latest run failed            not run   no run at all

Stale evidence is not a failure: it is a test to repeat. The factory raises a ticket per requirement for the verification
agent, and the ticket closes when a passing run newer than the change is recorded."""
from __future__ import annotations

def _d(s): return (s or "")[:10]

def changes(m) -> dict:
    """part or requirement id -> [(date, what)]"""
    out = {}
    for k, c in m.get("change_orders", {}).items():
        if c.get("status") in ("released", "closed") or c.get("released"):
            d = _d(c.get("released") or c.get("date"))
            for a in c.get("affected") or []: out.setdefault(a, []).append((d, f"{k} released {d}"))
    for k, p in m.get("parts", {}).items():
        pl = p.get("plm") or {}
        if pl.get("rev_from") and pl.get("synced"): out.setdefault(k, []).append((_d(pl["synced"]), f"{k} rev {pl['rev_from']} → {pl.get('rev')} in {pl.get('source')}"))
    for k, r in m.get("requirements", {}).items():
        if r.get("changed") and int(r.get("rev") or 1) > 1: out.setdefault(k, []).append((_d(r["changed"]), f"{k} rev {r.get('rev')} changed {_d(r['changed'])}"))
    return out

def freshness(m) -> dict:
    ch = changes(m); runs = {}
    for k, r in m.get("test_runs", {}).items(): runs.setdefault(r.get("test"), []).append(dict(r, id=k))
    rows = []
    for rid, req in m.get("requirements", {}).items():
        tests = req.get("tests") or []
        if not tests: continue
        parts = sorted({p for f in m.get("functions", {}).values() if rid in (f.get("reqs") or []) for p in f.get("alloc") or []})
        cs = sorted({c for x in parts + [rid] for c in ch.get(x, [])}, reverse=True)
        last = cs[0] if cs else None
        per = []
        for t in tests:
            rs = sorted(runs.get(t, []), key=lambda r: r.get("date") or "")
            if not rs: per.append((t, "not run", None, None)); continue
            lr = rs[-1]; passed = [r for r in rs if r.get("result") == "pass"]
            if lr.get("result") != "pass": per.append((t, "failing", lr, None)); continue
            newest = passed[-1]
            after = [c for c in cs if c[0] > _d(newest.get("date"))]
            per.append((t, "stale" if after else "current", newest, after))
        order = ["failing", "not run", "stale", "current"]
        status = min((p[1] for p in per), key=order.index)
        why = []
        for t, st, run, after in per:
            if st == "stale": why.append(f"{t} passed {_d(run.get('date'))} ({run.get('rev') or 'build ?'}) before " + "; ".join(a[1] for a in after[:3]))
            elif st == "failing": why.append(f"{t} failed on {_d(run.get('date'))}")
            elif st == "not run": why.append(f"{t} has no run")
        rows.append({"req": rid, "status": status, "tests": tests, "parts": parts, "last_change": last and last[1], "why": why,
                     "latest": {t: (run and _d(run.get("date"))) for t, _, run, _ in per}})
    n = {s: sum(1 for r in rows if r["status"] == s) for s in ("current", "stale", "failing", "not run")}
    claimed = [r for r in rows if m["requirements"][r["req"]].get("status") in ("verified", "passed", "closed")
               or all((m.get("tests", {}).get(t) or {}).get("status") == "passed" for t in r["tests"])]
    return {"rows": sorted(rows, key=lambda r: (["failing", "stale", "not run", "current"].index(r["status"]), r["req"])), "counts": n,
            "claimed_verified": len(claimed), "claimed_but_not_current": [r["req"] for r in claimed if r["status"] != "current"]}


def test_is_current(m, test_id: str) -> tuple[bool, str]:
    """For the check ladder: may this test be marked passed? Needs a passing run newer than every change to what it verifies."""
    for r in freshness(m)["rows"]:
        if test_id in r["tests"] and r["status"] in ("stale", "failing", "not run"):
            return False, "; ".join(w for w in r["why"] if w.startswith(test_id)) or r["status"]
    return True, ""
