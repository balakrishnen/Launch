"""sethread command line.

  sethread init <dir> --name "Product"          new project (model.yaml + docs/)
  sethread check [dir]                          validate + coverage report
  sethread eval [dir] [--min 80]                quality scorecard (CI gate)
  sethread correctness [dir] [--json]            engineering-correctness findings; exit 1 on any critical
  sethread sysmodel [dir] [--id SM-01] [--modelica out.mo] [--run]   natural modes, checks; Modelica export
  sethread explore [dir] [--id DS-01] [--json]   design-space exploration: feasible set, Pareto, pick, requirement cost
  sethread doe [dir] [--id EX-01] [--json]       designed experiments: run matrix, effects, surface, robust settings
  sethread sysml [dir] [--generate] [--sync] [--json]   check SysML v2 files in sysml/ against the standard library; requirement constraints evaluated
  sethread modelica [dir] [--id MM-02] [--record] [--status] [--json]   run Modelica models in OpenModelica, check, record
  sethread stack [dir] [--id TS-01] [--json]     tolerance stacks: worst case, RSS, Monte Carlo yield and Cpk
  sethread life [dir] [--id LD-01] [--json]      Weibull life analysis and reliability demonstration plan
  sethread grr [dir] [--id MSA-01] [--json]      gauge R&R by ANOVA
  sethread derive [dir] <fmea|vm|cert|disc|gaps|trace>
  sethread build [dir] [--docx]                 sysml + views + docs (+ Word)
  sethread patches [dir] [--status staged]      list patches
  sethread approve|reject <dir> <patch-id>
  sethread show <dir> <patch-id>
  sethread sync pull <dir> <adapter> <path> [--parent P-X]
  sethread sync push <dir> <adapter> <path>
  sethread agent <dir> <stage|all> [--goal ...] [--auto-approve] [--model m]
  sethread serve-mcp <dir>                      expose the model tools as a stdio MCP server for other agents/IDEs
  sethread ui [dir] [--port 8765]               web app, one local project
  sethread serve --data <root> [--database URL]  multi-project, multi-user web service (SETHREAD_INVITE, SETHREAD_SECRET, DATABASE_URL)
  sethread import <dir…> --database URL        migrate YAML projects into the database
  sethread [chat] [dir] [--model m] [--auto] [--yolo]   interactive harness (default when no subcommand)
"""
from __future__ import annotations
import argparse, json, os, sys
from . import schema, derive, sysml, views, docs
from .store import Store

SUBS = {"correctness","sysmodel","modelica","sysml","explore","doe","stack","life","grr","ui","serve","worker","import","eval","init","check","derive","build","patches","show","approve","reject","sync","agent","serve-mcp","chat"}

def _store(d): return Store(d or ".")

def cmd_init(a):
    from .agents.orchestrator import init_project
    init_project(a.dir, a.name, a.description or "", a.system)
    print(f"created {a.dir}/model.yaml and {a.dir}/docs/ — drop source documents (PRD, standards, BOMs) into docs/ and run `sethread agent {a.dir} needs`")

def cmd_check(a):
    st = _store(a.dir); m = st.load(); issues = schema.validate(m)
    for i in issues: print(f"{i.level:8} {i.where}: {i.msg}")
    rep = derive.coverage_report(m)
    print(json.dumps({k: (len(v) if hasattr(v, "__len__") and not isinstance(v, dict) else v) for k, v in rep.items()}, indent=1))
    sys.exit(1 if any(i.level == "error" for i in issues) or not rep["clean"] else 0)

def cmd_eval(a):
    """Quality scorecard; exit 1 below --min. Use in CI so a model cannot regress."""
    from . import quality
    st = _store(a.dir); sc = quality.scorecard(st.load(), st)
    print(json.dumps(sc if a.verbose else {k: sc[k] for k in ("overall", "grade", "dimensions", "gaps")}, indent=1, ensure_ascii=False))
    sys.exit(0 if sc["overall"] >= a.min else 1)

def cmd_correctness(a):
    """Physics and consistency checks over the model; exit 1 if any finding is critical (a CI gate like eval)."""
    from . import correctness as C
    fs = C.check(_store(a.dir).load())
    if a.json:
        print(json.dumps(fs, indent=1, ensure_ascii=False))
    else:
        for x in fs:
            print(f"{x['id']} {x['severity']:8} [{x['rule']}] {x['title']}\n    evidence: {x['evidence']}\n    fix: {x['fix']}")
        print(json.dumps(C.summary(fs)))
    sys.exit(1 if any(x["severity"] == "critical" for x in fs) else 0)

def cmd_sysmodel(a):
    from . import sysmodel as SM, modelica as MO
    m = _store(a.dir).load()
    ids = [a.id] if a.id else list(m.get("system_models") or {})
    for smid in ids:
        r = SM.evaluate(m, smid)
        print(f"{smid} {r['name']}")
        for row in SM.table(r):
            print(f"  mode {row[0]}: {row[1]:>6} Hz  {row[2]:15} dominant {row[3]:8} {row[4]}  seen at sensor: {row[5]}")
        for c in r["checks"]:
            print(f"  {c['req']}: {c['metric']} = {c['value']:.0f} {c['op']} {c['limit']:g}: {'met' if c['met'] else 'NOT MET'}")
        if a.modelica:
            txt = MO.generate(m, smid)
            open(a.modelica, "w").write(txt)
            print(f"  wrote {a.modelica}")
        if a.run:
            x = MO.crosscheck(m, smid, _store(a.dir).root)
            if not x["ok"]:
                print("  OpenModelica: " + "; ".join(x["errors"])); continue
            print(f"  OpenModelica linearization ({x['n_states']} states): " + ("agrees" if x["agree"] else "DISAGREES") + f" within {x['tolerance']:.0%}")
            for r in x["modes"]:
                print(f"    {r['launch_hz']:9.2f} Hz Launch  {r['omc_hz'] or float('nan'):9.2f} Hz omc  {(r['diff'] or 0):+.2e}")

def cmd_explore(a):
    from . import dse
    m = _store(a.dir).load()
    ids = [a.id] if a.id else list(m.get("design_spaces") or {})
    for dsid in ids:
        r = dse.explore(m, dsid)
        if a.json:
            print(json.dumps({k: v for k, v in r.items() if k != "designs"}, indent=1, default=str)); continue
        print(f"{dsid} {r['name']}: {r['n']} designs x {r['scenarios']} scenarios, {r['n_feasible']} feasible")
        if r["blocking"]:
            print("  no feasible design; blocked by " + ", ".join(f"{k} ({v})" for k, v in r["blocking"].items()))
        if r["pick"]:
            print(f"  weighted pick: {r['pick']['design']}  {json.dumps({k: round(v, 3) for k, v in r['pick']['metrics'].items()})}")
        for d in r["pareto"]:
            print(f"  pareto: {d['design']}  {json.dumps({k: round(v, 3) for k, v in d['metrics'].items()})}  {'feasible' if d['feasible'] else 'fails ' + ','.join(d['fails'])}")
        for c in r["requirement_cost"]:
            print(f"  {c['req']} {c['metric']} >= {c['level']:g}{' (req)' if c['is_requirement'] else ''}: cheapest {c['cheapest']} at {c['cost']}")

def cmd_doe(a):
    from . import doe
    m = _store(a.dir).load()
    ids = [a.id] if a.id else list(m.get("experiments") or {})
    for exid in ids:
        r = doe.analyse(m, exid)
        if a.json:
            print(json.dumps(r, indent=1, default=str)); continue
        print(f"{exid} {r['name']}: {r['design']}" + (f" resolution {r['resolution']} {r['generators']}" if r['resolution'] else "") + f", {r['n_runs']} runs x {r['n_noise']} noise")
        for met, x in r["responses"].items():
            if not x.get("complete"):
                print(f"  {met}: waiting for {x['missing']} results"); continue
            for e in x["effects"][:8]:
                print(f"  {met} effect {e['term']:28} {e['effect']:+10.4g}  {'significant' if e['significant'] else ''}" + (f"  aliased with {e['aliases']}" if e["aliases"] else ""))
            if "robust" in x:
                print(f"  robust settings: {x['robust']['settings']}  roles {x['robust']['roles']}")
                print(f"  predicted S/N {x['robust']['predicted_sn']:.2f} dB" + (f"; confirmation S/N {x['confirmation']['sn']:.2f} dB, worst {x['confirmation']['worst']:.4g}" if x.get('confirmation') else ""))
            if "surface" in x:
                print(f"  surface R2 {x['surface']['r2']:.3f}, best {x['surface']['best_actual']} -> {x['surface']['best_predicted']:.4g}")

def cmd_sysml(a):
    from .sysmlv2 import semantics as SEM, bridge as BR
    st = _store(a.dir); d = os.path.join(st.root, "sysml"); os.makedirs(d, exist_ok=True)
    if a.generate:
        for k, v in BR.export(st.load()).items():
            open(os.path.join(d, k), "w", encoding="utf-8").write(v); print(f"wrote sysml/{k}")
    files = {f: open(os.path.join(d, f), encoding="utf-8").read() for f in sorted(os.listdir(d)) if f.endswith(".sysml")}
    if not files:
        print("no .sysml files in sysml/ (use --generate to write the Launch model out)"); return
    ws = SEM.analyse(files)
    if a.json:
        print(json.dumps({"summary": ws.summary(), "diagnostics": ws.diags, "requirements": [{"req": r.req.short or r.req.name, "status": r.status, "detail": r.detail} for r in ws.results]}, indent=1)); return
    for x in ws.diags:
        if x["severity"] != "info" or x["code"] == "requirement":
            print(f"{x['file']}:{x['line']}:{x['col']}: {x['severity']}: {x['message']}")
    for r in ws.results:
        print(f"  {(r.req.short or '') + ' ' + (r.req.name or ''):30} {r.status:9} {r.detail}")
    s = ws.summary(); print(f"{s['diagnostics']['error']} errors, {s['diagnostics']['warning']} warnings; requirements {s['requirements']}")
    if a.sync:
        r = BR.read(st.load(), files, ws)
        print(json.dumps(r["summary"])); [print("  ", o) for o in r["ops"]]
    if s["diagnostics"]["error"]:
        sys.exit(1)

def cmd_modelica(a):
    from . import modelica as MO
    if a.status:
        print(json.dumps(MO.status(), indent=1)); return
    if a.libs is not None or a.install or a.uninstall:
        from . import molibs as L
        if a.install:
            n, _, v = a.install.partition("@")
            for x in L.install(n, v or None, log=lambda t: print("  " + t)):
                print(f"installed {x['name']} {x['version']} ({x['sha'][:8]}), licence {x['license'] or 'not found'}: {x['license_note']}"
                      + (f"; ships compiled code for {', '.join(x['binaries'])}" if x.get("binaries") else ""))
            return
        if a.uninstall:
            n, _, v = a.uninstall.partition("@")
            print("removed" if L.uninstall(n, v) else "not installed (only libraries in the Launch folder can be removed)"); return
        s = L.summary(); q = (a.libs or "").lower()
        inst = {(x["name"], x["version"]) for x in s["installed"]}
        for x in s["libraries"]:
            if q and q not in (x["name"] + " " + x["description"] + " " + x["domain"]).lower():
                continue
            have = ", ".join(f"{i['version'] or '-'} ({i['where']})" for i in x["installed"])
            print(f"{x['name']:28} {x['latest'] or '-':16} {x['domain']:28} {x['description'][:60]}" + (f"  [installed {have}]" if have else ""))
        return
    st = _store(a.dir); m = st.load()
    ids = [a.id] if a.id else list(m.get("modelica_models") or {})
    bad = False
    for mmid in ids:
        r = MO.simulate(m, mmid, st.root)
        if a.json:
            print(json.dumps({k: v for k, v in r.items() if k != "cases"} | {"cases": {c: {k: v for k, v in x.items() if k not in ("t", "series")} for c, x in r.get("cases", {}).items()}}, indent=1, default=float)); continue
        print(f"{mmid} {m['modelica_models'][mmid].get('name', '')}")
        if not r["ok"] and r.get("stage") == "build":
            print("  build failed: " + "; ".join(r["errors"])); bad = True; continue
        print(f"  {r['tool']}, model {r['model']}")
        for c, x in r["cases"].items():
            print(f"  case {c:22} " + ("  ".join(f"{k} {v:.4g}" for k, v in x["metrics"].items()) if x.get("ok") else "FAILED"))
        for c in r["checks"]:
            print(f"  {c['req']}: {c['metric']} {c['value']:.4g} {c['op']} {c['limit']:g} in the worst case ({c['worst_case']}): {'met' if c['met'] else 'NOT MET'}")
            bad |= not c["met"]
        if a.record:
            from .store import Patch, Op
            p = Patch(ops=[Op(**o) for o in MO.record_ops(m, mmid, r)], author="cli", rationale=f"Record {mmid} run ({r['tool']})", sources=["openmodelica"])
            st.stage(p); st.approve(p.id, approver="cli"); m = st.load()
            print(f"  recorded as {p.ops[0].id}")
    if bad:
        sys.exit(1)

def _robust_cmd(modname, kind):
    def run(a):
        import importlib
        mod = importlib.import_module(f"sethread.{modname}")
        m = _store(a.dir).load()
        for i in ([a.id] if a.id else list(m.get(kind) or {})):
            r = mod.analyse(m, i)
            if a.json:
                print(json.dumps(r, indent=1, default=float)); continue
            title, headers, widths, rows = mod.form({**m, kind: {i: m[kind][i]}})
            for row in rows:
                print("  ".join(str(c) for c in row[1:] if c != ""))
    return run

def cmd_derive(a):
    m = _store(a.dir).load()
    fn = {"fmea": derive.fmea, "vm": derive.verification_matrix, "cert": derive.certification_plan, "disc": derive.discipline_matrix,
          "gaps": derive.gaps_as_tasks, "trace": derive.trace, "screened": derive.screened, "unassessed": derive.unassessed}[a.what]
    print(json.dumps(fn(m), indent=1, ensure_ascii=False, default=str))

def cmd_build(a):
    st = _store(a.dir); m = st.load(); out = os.path.join(st.root, "out")
    for s in ("sysml", "views", "docs"): os.makedirs(os.path.join(out, s), exist_ok=True)
    files = sysml.emit(m, os.path.join(out, "sysml")); print(f"sysml: {len(files)} packages")
    done, failed = views.render_all(m, os.path.join(out, "views")); print(f"views: {len(done)} rendered" + (f", failed: {failed}" if failed else ""))
    md = docs.build(m, os.path.join(out, "docs")); print(f"docs: {md} ({os.path.getsize(md)//1024} KB)")
    if a.docx:
        from .docx_export import export
        name = (m["meta"].get("name", "System")).replace(" ", "_")
        print("docx:", export(md, os.path.join(out, f"{name}_System_Design_Documentation.docx")))

def cmd_patches(a):
    for p in _store(a.dir).list_patches(a.status):
        print(f"{p.id}  {p.status:8} {p.author:22} ops={len(p.ops):3}  {p.rationale[:90]}")

def cmd_show(a):
    p = _store(a.dir).get_patch(a.patch); print(json.dumps(p.to_dict(), indent=1, ensure_ascii=False, default=str))

def cmd_approve(a):
    st = _store(a.dir)
    for pid in a.patch:
        st.approve(pid, approver=a.by); print("applied", pid)
    rep = derive.coverage_report(st.load()); print("coverage clean:", rep["clean"])

def cmd_reject(a):
    st = _store(a.dir)
    for pid in a.patch: st.reject(pid); print("rejected", pid)

def cmd_sync(a):
    from . import adapters
    st = _store(a.dir); m = st.load(); cls = adapters.REGISTRY.get(a.adapter)
    if not cls: sys.exit(f"unknown adapter {a.adapter}; available: {list(adapters.REGISTRY)}")
    if a.direction == "pull":
        patch = cls().pull(m, a.path, **({"parent": a.parent} if a.parent else {}))
        new, issues = st.check_patch(m, patch); errs = [i for i in issues if i.level == "error"]
        if errs: sys.exit("\n".join(f"{i.where}: {i.msg}" for i in errs))
        st.stage(patch); print(f"staged {patch.id} ({len(patch.ops)} ops) — review with `sethread show`, then approve")
    else:
        print("written", cls().push(m, a.path))

def cmd_agent(a):
    from .agents import orchestrator as O, roles as R
    st = _store(a.dir); docs_dir = os.path.join(st.root, "docs")
    def ev(kind, s): print(("  ⚙ " + s) if kind == "tool" else s, flush=True)
    stages = R.ORDER if a.stage == "all" else [a.stage]
    for stg in stages:
        print(f"\n=== {R.ROLES[stg]['title']} ===")
        res = O.run_stage(st, stg, a.goal, docs_dir=docs_dir, model=a.model, max_turns=a.max_turns, on_event=ev)
        print(f"\n-- staged patches: {res.patches_staged}  tool calls: {res.tool_calls}  cost: {res.cost_usd}")
        print("-- coverage before:", json.dumps(res.coverage_before)); print("-- coverage after (if approved):", json.dumps(res.coverage_after))
        if res.patches_staged and a.auto_approve:
            for pid in res.patches_staged: st.approve(pid, approver="auto"); print("applied", pid)
        elif res.patches_staged or res.needs_human:
            print("stopping for human review: `sethread patches`, `sethread show <id>`, `sethread approve <dir> <id>`"); break

def cmd_serve_mcp(a):
    """Expose the model tools over stdio so Claude Code, Cursor or any MCP client can use the digital thread directly."""
    import anyio
    from .agents.tools import make_server
    from claude_agent_sdk import create_sdk_mcp_server  # noqa: F401 (same server object)
    st = _store(a.dir); server, names = make_server(st, docs_dir=os.path.join(st.root, "docs"), author="mcp-client")
    inst = server["instance"]
    from mcp.server.stdio import stdio_server
    async def main():
        async with stdio_server() as (r, w): await inst.run(r, w, inst.create_initialization_options())
    anyio.run(main)

def cmd_ui(a):
    from .web.server import main as ui
    ui(a.dir, a.port, a.model, not a.no_browser)

def cmd_mcp(a):
    """Organization-wide MCP server over stdio: every project, read tools in standard shape, proposals staged for review."""
    from .web.server import Workspace
    from . import mcp_server as MCPS
    W = Workspace(a.data, None, None, a.database or os.environ.get("DATABASE_URL"), a.tenant)
    MCPS.build(W, user_of=lambda: a.user).run("stdio")

def cmd_serve(a):
    from .web.server import main as ui
    ui(None, a.port, a.model, False, data_root=a.data, host=a.host, database_url=a.database, tenant=a.tenant)

def cmd_worker(a):
    """Agent workers with no web server: claim queued agent turns from the database and run them (scale these separately)."""
    import asyncio, signal
    from .web.server import Workspace
    from . import runtime as RT
    os.environ.setdefault("SETHREAD_RUNTIME", "db")
    W = Workspace(a.data, None, a.model, a.database or os.environ.get("DATABASE_URL"), a.tenant)
    if W.rt is None: raise SystemExit("worker needs a runtime: set DATABASE_URL (or SETHREAD_RUNTIME=db with a shared --data folder)")
    async def main():
        stop = asyncio.Event(); loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try: loop.add_signal_handler(sig, stop.set)
            except NotImplementedError: pass
        print(f"launch worker: {a.concurrency} agent slots, tenant {a.tenant}")
        await asyncio.gather(*(RT.work(W, stop=stop) for _ in range(a.concurrency)))
    asyncio.run(main())

def cmd_import(a):
    """Phase-1 migration: load YAML projects into the database as patch chains."""
    from .dbstore import DB, import_yaml_project
    db = DB(a.database or os.environ["DATABASE_URL"])
    for d in a.dirs:
        pid = os.path.basename(os.path.abspath(d)); st = import_yaml_project(db, a.tenant, pid, d); print(f"imported {d} → {a.tenant}/{pid} rev {st.rev()}")

def cmd_chat(a):
    from .harness.repl import main as chat
    chat(a.dir, a.model, a.auto, a.yolo)

def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or (argv[0] not in SUBS and argv[0] not in ("-h", "--help") and (os.path.isdir(argv[0]) or argv[0].startswith("--"))): argv = ["chat"] + argv
    p = argparse.ArgumentParser(prog="sethread", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("init"); s.add_argument("dir"); s.add_argument("--name", required=True); s.add_argument("--description"); s.add_argument("--system", help="part id of the system of interest"); s.set_defaults(f=cmd_init)
    s = sp.add_parser("check"); s.add_argument("dir", nargs="?", default="."); s.set_defaults(f=cmd_check)
    s = sp.add_parser("eval"); s.add_argument("dir", nargs="?", default="."); s.add_argument("--min", type=int, default=0); s.add_argument("--verbose", action="store_true"); s.set_defaults(f=cmd_eval)
    s = sp.add_parser("correctness"); s.add_argument("dir", nargs="?", default="."); s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_correctness)
    s = sp.add_parser("sysmodel"); s.add_argument("dir", nargs="?", default="."); s.add_argument("--id"); s.add_argument("--modelica"); s.add_argument("--run", action="store_true"); s.set_defaults(f=cmd_sysmodel)
    s = sp.add_parser("explore"); s.add_argument("dir", nargs="?", default="."); s.add_argument("--id"); s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_explore)
    s = sp.add_parser("doe"); s.add_argument("dir", nargs="?", default="."); s.add_argument("--id"); s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_doe)
    s = sp.add_parser("sysml"); s.add_argument("dir", nargs="?", default="."); s.add_argument("--generate", action="store_true"); s.add_argument("--sync", action="store_true"); s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_sysml)
    s = sp.add_parser("modelica"); s.add_argument("dir", nargs="?", default="."); s.add_argument("--id"); s.add_argument("--record", action="store_true"); s.add_argument("--status", action="store_true"); s.add_argument("--json", action="store_true")
    s.add_argument("--libs", nargs="?", const="", help="list the Modelica library catalog (optionally filtered)"); s.add_argument("--install", metavar="NAME[@VERSION]"); s.add_argument("--uninstall", metavar="NAME@VERSION")
    s.set_defaults(f=cmd_modelica)
    for name, modname, kind in (("stack", "tolerance", "stacks"), ("life", "reliability", "life_data"), ("grr", "msa", "msa_studies")):
        s = sp.add_parser(name); s.add_argument("dir", nargs="?", default="."); s.add_argument("--id"); s.add_argument("--json", action="store_true"); s.set_defaults(f=_robust_cmd(modname, kind))
    s = sp.add_parser("derive"); s.add_argument("dir"); s.add_argument("what", choices=["fmea", "vm", "cert", "disc", "gaps", "trace", "screened", "unassessed"]); s.set_defaults(f=cmd_derive)
    s = sp.add_parser("build"); s.add_argument("dir", nargs="?", default="."); s.add_argument("--docx", action="store_true"); s.set_defaults(f=cmd_build)
    s = sp.add_parser("patches"); s.add_argument("dir", nargs="?", default="."); s.add_argument("--status"); s.set_defaults(f=cmd_patches)
    s = sp.add_parser("show"); s.add_argument("dir"); s.add_argument("patch"); s.set_defaults(f=cmd_show)
    s = sp.add_parser("approve"); s.add_argument("dir"); s.add_argument("patch", nargs="+"); s.add_argument("--by", default=os.environ.get("USER", "human")); s.set_defaults(f=cmd_approve)
    s = sp.add_parser("reject"); s.add_argument("dir"); s.add_argument("patch", nargs="+"); s.set_defaults(f=cmd_reject)
    s = sp.add_parser("sync"); s.add_argument("direction", choices=["pull", "push"]); s.add_argument("dir"); s.add_argument("adapter"); s.add_argument("path"); s.add_argument("--parent"); s.set_defaults(f=cmd_sync)
    s = sp.add_parser("agent"); s.add_argument("dir"); s.add_argument("stage"); s.add_argument("--goal"); s.add_argument("--model"); s.add_argument("--max-turns", type=int, default=40); s.add_argument("--auto-approve", action="store_true"); s.set_defaults(f=cmd_agent)
    s = sp.add_parser("chat"); s.add_argument("dir", nargs="?", default="."); s.add_argument("--model"); s.add_argument("--auto", action="store_true", help="auto-approve agent patches"); s.add_argument("--yolo", action="store_true", help="no permission prompts for shell/file writes"); s.set_defaults(f=cmd_chat)
    s = sp.add_parser("ui"); s.add_argument("dir", nargs="?", default="."); s.add_argument("--port", type=int, default=8765); s.add_argument("--model"); s.add_argument("--no-browser", action="store_true"); s.set_defaults(f=cmd_ui)
    s = sp.add_parser("serve"); s.add_argument("--data", required=True, help="directory holding one sub-directory per project (files; the model too unless --database)"); s.add_argument("--database", help="postgresql://… or sqlite:///… (default: env DATABASE_URL; unset = YAML files)"); s.add_argument("--tenant", default=os.environ.get("SETHREAD_TENANT", "default")); s.add_argument("--host", default="0.0.0.0"); s.add_argument("--port", type=int, default=8765); s.add_argument("--model"); s.set_defaults(f=cmd_serve)
    s = sp.add_parser("worker", help="run agent turns queued by the web service (needs DATABASE_URL)"); s.add_argument("--data", required=True); s.add_argument("--database"); s.add_argument("--tenant", default=os.environ.get("SETHREAD_TENANT", "default")); s.add_argument("--model"); s.add_argument("--concurrency", type=int, default=int(os.environ.get("SETHREAD_WORKERS", "4"))); s.set_defaults(f=cmd_worker)
    s = sp.add_parser("import"); s.add_argument("dirs", nargs="+"); s.add_argument("--database"); s.add_argument("--tenant", default=os.environ.get("SETHREAD_TENANT", "default")); s.set_defaults(f=cmd_import)
    s = sp.add_parser("serve-mcp"); s.add_argument("dir", nargs="?", default="."); s.set_defaults(f=cmd_serve_mcp)
    s = sp.add_parser("mcp", help="Launch as an MCP server over stdio for the whole organization (multi-project); for Claude Code / desktop configs"); s.add_argument("--data", required=True); s.add_argument("--database"); s.add_argument("--tenant", default=os.environ.get("SETHREAD_TENANT", "default")); s.add_argument("--user", default=os.environ.get("USER", "mcp")); s.set_defaults(f=cmd_mcp)
    a = p.parse_args(argv); a.f(a)

if __name__ == "__main__": main()
