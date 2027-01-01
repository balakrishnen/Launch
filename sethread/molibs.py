"""Modelica libraries: the catalog, installing from pinned commits, and browsing installed libraries.

The catalog (data/modelica_catalog.json) comes from OpenModelica's package registry: for every library and release
it names the repository, the commit, the path of the library in it, and the libraries it uses. Installing fetches
exactly that commit (a shallow fetch, no history), copies the library into Launch's library folder as
"Name version", and installs what it uses the same way, so two machines that install ThermofluidStream 1.4.1 get the
same files. The library's licence is read from the files that came with it and reported, because a library that is
fine for research can still be unfit to ship inside a commercial product.

Models say which libraries they need with the standard uses() annotation; every omc run loads those libraries at
those versions (see load_lines), and browse() lists a package's classes with their icons for the diagram palette.
"""
from __future__ import annotations

import hashlib, json, os, re, shutil, subprocess, tempfile, time
from functools import lru_cache

CATALOG = os.path.join(os.path.dirname(__file__), "data", "modelica_catalog.json")
MSL_NAMES = ("Modelica", "ModelicaServices", "Complex")


@lru_cache(maxsize=1)
def catalog() -> dict:
    return json.load(open(CATALOG))["libraries"]


def user_dir() -> str:
    d = os.environ.get("LAUNCH_MODELICA_USER_LIBS") or os.path.expanduser("~/.launch/modelica/libraries")
    os.makedirs(d, exist_ok=True)
    return d


def vkey(v: str) -> tuple:
    m = re.match(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?", str(v or ""))
    return tuple(int(x or 0) for x in m.groups()) if m else (0, 0, 0)


def _system_dir() -> str | None:
    from . import modelica as M
    omc = M.find_omc()
    return M._libpath(omc) if omc else None


def search_path() -> list[str]:
    return [p for p in (_system_dir(), user_dir()) if p]


def _entries(d: str, where: str) -> list[dict]:
    out = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.startswith("."):
            continue
        p = os.path.join(d, f)
        base = f[:-3] if f.endswith(".mo") else f
        if not (os.path.isdir(p) and os.path.exists(os.path.join(p, "package.mo"))) and not f.endswith(".mo"):
            continue
        name, _, ver = base.partition(" ")
        meta = {}
        mp = os.path.join(d, ".launch", base + ".json")
        if os.path.exists(mp):
            meta = json.load(open(mp))
        out.append({"name": name, "version": ver or None, "path": p, "where": where,
                    "description": (catalog().get(name) or {}).get("description", ""), **meta})
    return out


def installed() -> list[dict]:
    out = []
    sd = _system_dir()
    if sd:
        out += _entries(sd, "system")
    out += _entries(user_dir(), "user")
    return out


def find_installed(name: str, version: str | None = None) -> dict | None:
    c = [e for e in installed() if e["name"] == name]
    if version:
        c = [e for e in c if e["version"] == version or vkey(e["version"]) == vkey(version)]
    c.sort(key=lambda e: vkey(e["version"]))
    return c[-1] if c else None


def release(name: str, version: str | None = None) -> dict:
    lib = catalog().get(name)
    if not lib:
        raise KeyError(f"{name} is not in the catalog")
    rel = lib["releases"]
    if version:
        exact = [r for r in rel if r["version"] == version or r["ref"] == version]
        same = [r for r in rel if vkey(r["version"]) == vkey(version) and not r["branch"]]
        same.sort(key=lambda r: ("-" in r["version"], r["version"]))
        pick = (exact or same or [None])[0]
        if not pick:
            raise KeyError(f"{name} {version} is not in the catalog (has {', '.join(r['version'] for r in rel[:8])})")
        return pick
    stable = [r for r in rel if not r["branch"] and "-" not in r["version"] and "beta" not in r["version"]]
    return (stable or [r for r in rel if not r["branch"]] or rel)[0]


# ---------------------------------------------------------------- licences

_LICENSES = [
    ("BSD-3-Clause", r"redistribution and use in source and binary forms.*neither the name", "permissive"),
    ("BSD-2-Clause", r"redistribution and use in source and binary forms", "permissive"),
    ("Modelica License 2", r"modelica license,? version 2|modelica license 2", "permissive"),
    ("MIT", r"permission is hereby granted, free of charge", "permissive"),
    ("Apache-2.0", r"apache license,?\s+version 2", "permissive"),
    ("MPL-2.0", r"mozilla public license", "weak copyleft"),
    ("EPL-2.0", r"eclipse public license", "weak copyleft"),
    ("LGPL", r"gnu lesser general public license", "weak copyleft"),
    ("GPL", r"gnu general public license", "copyleft"),
    ("OSMC-PL", r"osmc public license|open source modelica consortium", "copyleft"),
    ("CC-BY", r"creative commons", "permissive"),
]
_NOTES = {"permissive": "can be used in commercial products; keep the copyright notice",
          "weak copyleft": "changes to the library's own files must be shared; using it in a product is usually fine",
          "copyleft": "check with counsel before shipping it inside a commercial product",
          None: "no licence file found: ask the authors before commercial use"}


def detect_license(root: str, libpath: str) -> dict:
    texts = []
    for d in {root, libpath if os.path.isdir(libpath) else os.path.dirname(libpath)}:
        for f in os.listdir(d):
            if re.match(r"(licen[cs]e|copying|notice)", f, re.I) and os.path.isfile(os.path.join(d, f)):
                texts.append(open(os.path.join(d, f), errors="ignore").read(20000))
    pkg = os.path.join(libpath, "package.mo") if os.path.isdir(libpath) else libpath
    if os.path.exists(pkg):
        head = open(pkg, errors="ignore").read(60000)
        m = re.search(r"(licen[cs]e[^\n]{0,400})", head, re.I)
        if m:
            texts.append(m.group(1))
        texts.append(head[:60000])
    blob = re.sub(r"\s+", " ", " ".join(texts)).lower()
    for name, rx, kind in _LICENSES:
        if re.search(rx, blob):
            return {"license": name, "license_kind": kind, "license_note": _NOTES[kind]}
    return {"license": None, "license_kind": None, "license_note": _NOTES[None]}


# ---------------------------------------------------------------- install

def _git(args: list[str], cwd: str, timeout: int = 900) -> None:
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError(f"git {' '.join(args[:2])} failed: {(p.stderr or p.stdout).strip()[-400:]}")


def _checkout(repo: str, sha: str) -> str:
    """A working tree of one commit, cached by commit."""
    d = os.path.join(user_dir(), ".cache", "src", sha)
    if os.path.exists(os.path.join(d, ".done")):
        return d
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    _git(["init", "-q"], d)
    _git(["remote", "add", "origin", repo], d)
    _git(["fetch", "-q", "--depth", "1", "origin", sha], d)
    _git(["-c", "advice.detachedHead=false", "checkout", "-q", "FETCH_HEAD"], d)
    shutil.rmtree(os.path.join(d, ".git"), ignore_errors=True)
    open(os.path.join(d, ".done"), "w").write(sha)
    return d


def satisfied(name: str, version: str | None) -> dict | None:
    """An installed library that satisfies a uses() requirement (same major.minor.patch)."""
    return find_installed(name, version) if version else find_installed(name)


def plan(name: str, version: str | None = None) -> list[dict]:
    """What installing name (and what it uses) would fetch, dependencies first."""
    out, seen = [], set()

    def visit(n, v, top):
        if (n, vkey(v) if v else None) in seen:
            return
        seen.add((n, vkey(v) if v else None))
        if not top and satisfied(n, v):
            return
        r = release(n, v)
        for dn, dv in (r.get("uses") or {}).items():
            visit(dn, dv, False)
        out.append({"name": n, "version": r["version"], "sha": r["sha"], "ref": r["ref"], "path": r["path"], "repo": catalog()[n]["repo"], "uses": r.get("uses") or {}})
    visit(name, version, True)
    return out


def install(name: str, version: str | None = None, log=None) -> list[dict]:
    """Install a library and everything it uses. Returns what was installed (already-present items are skipped)."""
    done = []
    for item in plan(name, version):
        dst_base = f"{item['name']} {item['version']}"
        ud = user_dir()
        dst = os.path.join(ud, dst_base)
        if os.path.exists(dst) or os.path.exists(dst + ".mo"):
            continue
        t0 = time.time()
        if log:
            log(f"fetching {item['name']} {item['version']} ({item['sha'][:8]}) from {item['repo']}")
        src = _checkout(item["repo"], item["sha"])
        lp = os.path.join(src, item["path"])
        if not os.path.exists(lp):
            raise RuntimeError(f"{item['path']} is not in {item['repo']}@{item['sha'][:8]}")
        if os.path.isdir(lp):
            shutil.copytree(lp, dst, symlinks=False)
        else:
            shutil.copy(lp, dst + ".mo")
        lic = detect_license(src, lp)
        meta = {**item, **lic, "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "seconds": round(time.time() - t0, 1),
                "binaries": _binaries(lp)}
        os.makedirs(os.path.join(ud, ".launch"), exist_ok=True)
        json.dump(meta, open(os.path.join(ud, ".launch", dst_base + ".json"), "w"), indent=1)
        done.append(meta)
    return done


def _binaries(lp: str) -> list[str]:
    """Libraries that ship compiled code (Resources/Library) only work where a build for this platform exists."""
    d = os.path.join(lp, "Resources", "Library") if os.path.isdir(lp) else None
    return sorted(os.listdir(d)) if d and os.path.isdir(d) else []


def uninstall(name: str, version: str) -> bool:
    ud = user_dir()
    base = f"{name} {version}"
    hit = False
    for p in (os.path.join(ud, base), os.path.join(ud, base + ".mo")):
        if os.path.isdir(p):
            shutil.rmtree(p); hit = True
        elif os.path.exists(p):
            os.remove(p); hit = True
    mp = os.path.join(ud, ".launch", base + ".json")
    if os.path.exists(mp):
        os.remove(mp)
    shutil.rmtree(os.path.join(ud, ".cache", "browse", base), ignore_errors=True)
    return hit


# ---------------------------------------------------------------- models

def uses_of(txt: str) -> dict:
    """The uses() annotation of a Modelica text: {library: version}."""
    i = txt.find("uses(")
    out = {}
    while i >= 0:
        j, depth = i + 5, 1
        while j < len(txt) and depth:
            depth += {"(": 1, ")": -1}.get(txt[j], 0); j += 1
        for m in re.finditer(r"(\w+)\s*\(\s*version\s*=\s*\"([^\"]*)\"", txt[i + 5:j - 1]):
            out[m.group(1)] = m.group(2)
        i = txt.find("uses(", j)
    return out


def missing(txt: str) -> list[tuple[str, str]]:
    return [(n, v) for n, v in uses_of(txt).items() if not satisfied(n, v)]


def load_lines(txt: str, msl: str | None) -> str:
    """omc commands that load the libraries a model uses, at the versions it names (MSL at the default otherwise)."""
    uses = uses_of(txt)
    lines = []
    uses = {"Modelica": uses.get("Modelica") or msl or "", **{k: v for k, v in uses.items() if k != "Modelica"}}
    for n, v in uses.items():
        inst = satisfied(n, v)
        ver = inst["version"] if inst and inst.get("version") else v
        lines.append(f'loadModel({n}, {{"{ver}"}}); getErrorString();' if ver else f"loadModel({n}); getErrorString();")
    return "\n".join(lines) + "\n"


def set_uses(txt: str, name: str, version: str) -> str:
    """Add or update one library in the top class's uses() annotation."""
    uses = uses_of(txt)
    if uses.get(name) == version:
        return txt
    if "uses(" in txt:
        i = txt.find("uses(") + 5
        if name in uses:
            return re.sub(rf"({name}\s*\(\s*version\s*=\s*\")[^\"]*(\")", rf"\g<1>{version}\g<2>", txt, count=1)
        return txt[:i] + f'{name}(version="{version}"), ' + txt[i:]
    m = re.search(r"^\s*model\s+(\w+)", txt, re.M)
    endm = re.search(rf"\n\s*end\s+{m.group(1)}\s*;", txt) if m else None
    if not endm:
        return txt
    # an existing top-level annotation(...) just before the end: add uses into it
    head = txt[:endm.start()]
    am = list(re.finditer(r"\n\s*annotation\s*\(", head))
    if am and head.rstrip().endswith(");") and _top_level(head, am[-1].start()):
        k = am[-1].end()
        return txt[:k] + f'uses({name}(version="{version}")), ' + txt[k:]
    return txt[:endm.start()] + f'\n  annotation(uses({name}(version="{version}")));' + txt[endm.start():]


def _top_level(txt: str, pos: int) -> bool:
    """Is pos outside any equation/algorithm statement (i.e. after the last ';' at depth 0)?"""
    return txt[:pos].rstrip().endswith(";")


# ---------------------------------------------------------------- browsing

def _omc_script(script: str, wd: str, timeout: int = 900) -> str:
    from . import modelica as M
    return M._omc(script, wd, timeout)


def _lib_load(name: str, version: str | None) -> str:
    from . import modelica as M
    st = M.status()
    msl = st.get("msl")
    lines = []
    if name not in MSL_NAMES:
        inst = find_installed(name, version)
        if not inst:
            raise KeyError(f"{name} {version or ''} is not installed")
        meta_uses = dict(sorted((inst.get("uses") or {}).items(), key=lambda kv: kv[0] != "Modelica"))
        if "Modelica" not in meta_uses:
            lines.append(f'loadModel(Modelica, {{"{msl}"}});')
        for n, v in meta_uses.items():
            s = satisfied(n, v)
            lines.append(f'loadModel({n}, {{"{(s or {}).get("version") or v}"}});')
        lines.append(f'loadModel({name}, {{"{inst["version"]}"}});' if inst.get("version") else f"loadModel({name});")
    else:
        inst = find_installed(name, version or (msl if name == "Modelica" else None))
        lines.append(f'loadModel({name}, {{"{(inst or {}).get("version") or version or msl}"}});')
    return "\n".join(lines) + " getErrorString();\n", (inst or {}).get("version")


def browse(name: str, version: str | None = None, pkg: str | None = None) -> dict:
    """The classes directly inside a package of an installed library, each with its kind, description and icon."""
    from . import modelica as M
    pkg = pkg or name
    if not re.fullmatch(r"[A-Za-z_][\w.]*", pkg) or not pkg.split(".")[0] == name:
        raise ValueError("bad package name")
    load, ver = _lib_load(name, version)
    cdir = os.path.join(user_dir(), ".cache", "browse", f"{name} {ver or ''}".strip())
    os.makedirs(cdir, exist_ok=True)
    cache = os.path.join(cdir, pkg + ".json")
    if os.path.exists(cache):
        return json.load(open(cache))
    with tempfile.TemporaryDirectory() as wd:
        log = _omc_script(load + f'getClassNames({pkg});\n', wd)
        m = re.findall(r"\{([^{}]*)\}", log)
        names = [s.strip() for s in (m[-1].split(",") if m else []) if s.strip()]
        script = load
        for n in names:
            q = f"{pkg}.{n}"
            script += (f'writeFile("{n}.kind", getClassRestriction({q}));\nwriteFile("{n}.doc", getClassComment({q}));\n'
                       f'writeFile("{n}.json", getModelInstance({q}, prettyPrint=false));\n'
                       f'writeFile("{n}.part", String(isPartial({q})));\n')
        _omc_script(script, wd, timeout=1800)
        items = []
        for n in names:
            rd = lambda ext: open(os.path.join(wd, n + ext)).read().strip() if os.path.exists(os.path.join(wd, n + ext)) else ""
            kind = rd(".kind")
            icon, ports = [], []
            try:
                inst = json.loads(rd(".json") or "{}")
                icon = M._icon(inst)
                ports = [{"name": p["name"], "cls": p["cls"]} for p in M._connectors(inst)]
            except Exception:
                pass
            items.append({"name": n, "cls": f"{pkg}.{n}", "kind": kind, "comment": rd(".doc"), "partial": rd(".part") == "true",
                          "icon": icon, "ports": ports, "package": kind in ("package",)})
    out = {"library": name, "version": ver, "package": pkg, "items": items}
    json.dump(out, open(cache, "w"))
    return out


def classes(name: str, version: str | None = None) -> list[str]:
    """Every class in a library (for search), cached."""
    load, ver = _lib_load(name, version)
    cdir = os.path.join(user_dir(), ".cache", "browse", f"{name} {ver or ''}".strip())
    os.makedirs(cdir, exist_ok=True)
    cache = os.path.join(cdir, "_all.json")
    if os.path.exists(cache):
        return json.load(open(cache))
    with tempfile.TemporaryDirectory() as wd:
        log = _omc_script(load + f'getClassNames({name}, recursive=true, qualified=true);\n', wd)
    m = re.findall(r"\{([^{}]*)\}", log)
    out = [s.strip() for s in (m[-1].split(",") if m else []) if s.strip()]
    json.dump(out, open(cache, "w"))
    return out


def summary() -> dict:
    """Catalog with install state, for the UI and the agent."""
    inst = installed()
    by = {}
    for e in inst:
        by.setdefault(e["name"], []).append(e)
    libs = []
    for n, e in catalog().items():
        libs.append({"name": n, "description": e["description"], "domain": e["domain"], "repo": e["repo"], "latest": e["latest"],
                     "versions": [r["version"] for r in e["releases"] if not r["branch"]][:12],
                     "uses": next((r["uses"] for r in e["releases"] if r["version"] == e["latest"]), {}),
                     "installed": [{k: x.get(k) for k in ("version", "where", "license", "license_kind", "license_note", "binaries")} for x in by.get(n, [])]})
    return {"user_dir": user_dir(), "system_dir": _system_dir(), "libraries": libs,
            "installed": [{k: x.get(k) for k in ("name", "version", "where", "license", "license_kind", "license_note", "description", "binaries", "sha", "repo")} for x in inst]}
