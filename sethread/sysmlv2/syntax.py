"""SysML v2 textual notation: tokens, an error-recovering recursive-descent parser and the AST.

The parser covers the constructs engineers write every day: packages and imports, definitions and usages of
parts, attributes, ports, items, connections, interfaces, actions, states, requirements, constraints, calcs,
use cases, enums and occurrences; typing (:), specialization and subsetting (:>), redefinition (:>>),
conjugated ports (~), multiplicities, directions, values with units (5 [kg]), doc and comments, connect, bind,
flow, satisfy, verify, allocate, successions (first / then / succession), transitions (first S accept E if g do
a then T), entry and done, subject, actor, objective, require / assume / assert constraint, include use case,
return, and expression bodies. Every node keeps its source span, so edits made on a diagram are applied to the
text, which stays the source of truth.

A construct the parser does not interpret is skipped to the end of its statement and reported as a note,
never as an error: a valid model must never be marked wrong because Launch has not learnt a keyword yet.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field

KEYWORDS = {
    "about", "abstract", "accept", "action", "actor", "after", "alias", "all", "allocate", "allocation", "analysis", "and", "as", "assert",
    "assign", "assume", "at", "attribute", "bind", "by", "calc", "case", "comment", "concern", "connect", "connection", "constant", "constraint",
    "decide", "def", "default", "defined", "dependency", "derived", "do", "doc", "else", "end", "entry", "enum", "event", "exhibit", "exit", "expose",
    "false", "filter", "first", "flow", "for", "fork", "frame", "from", "hastype", "if", "implies", "import", "in", "include", "individual",
    "inout", "interface", "istype", "item", "join", "language", "library", "locale", "loop", "merge", "message", "meta", "metadata", "nonunique",
    "not", "null", "objective", "occurrence", "of", "or", "ordered", "out", "package", "parallel", "part", "perform", "port", "private",
    "protected", "public", "readonly", "redefines", "ref", "references", "render", "rendering", "rep", "require", "requirement", "return",
    "satisfy", "send", "snapshot", "specializes", "stakeholder", "standard", "state", "subject", "subsets", "succession", "then", "timeslice",
    "to", "transition", "true", "until", "use", "variant", "variation", "verification", "verify", "via", "view", "viewpoint", "when", "while", "xor", "terminate", "binding", "frame", "crosses",
}
# keyword that names the kind of a definition or usage
KINDS = {"part", "attribute", "port", "item", "connection", "interface", "action", "state", "requirement", "constraint", "calc", "case",
         "analysis", "verification", "use", "allocation", "occurrence", "enum", "flow", "view", "viewpoint", "concern", "metadata", "rendering",
         "event", "message", "individual", "snapshot", "timeslice"}
PREFIXES = {"abstract", "variation", "readonly", "derived", "end", "ref", "in", "out", "inout", "individual", "constant", "ordered", "nonunique",
            "public", "private", "protected", "variant", "parallel"}
SYMBOLS = ["::>", ":>>", "===", "!==", "::", ":>", ":=", "=>", "==", "!=", "<=", ">=", "->", "..", "**", "@@",
           "{", "}", "(", ")", "[", "]", ";", ",", ".", ":", "=", "<", ">", "+", "-", "*", "/", "^", "%", "~", "@", "#", "?", "!", "&", "|", "$"]

@dataclass
class Tok:
    kind: str      # name | kw | num | str | sym | note | short | eof
    text: str
    start: int
    end: int
    line: int
    col: int

class Diag(dict):
    """{severity: error | warning | info, message, file, line, col, endLine, endCol, code}"""

_WS = re.compile(r"[ \t\r\n\f]+")
_NUM = re.compile(r"(?:\d+\.\d+|\d+\.(?![.\d])|\.\d+|\d+)(?:[eE][+-]?\d+)?")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_QNAME = re.compile(r"'(?:[^'\\]|\\.)*'")
_STR = re.compile(r'"(?:[^"\\]|\\.)*"')
_SHORT = re.compile(r"<\s*('(?:[^'\\]|\\.)*'|[A-Za-z_][A-Za-z0-9_\-.]*)\s*>")

def lex(text: str, file: str = "") -> tuple[list[Tok], list[Diag]]:
    toks, diags = [], []
    i, n, line, lstart = 0, len(text), 1, 0
    def pos(k):
        return line, k - lstart + 1
    while i < n:
        m = _WS.match(text, i)
        if m:
            chunk = m.group(0)
            nl = chunk.count("\n")
            if nl:
                line += nl; lstart = i + chunk.rfind("\n") + 1
            i = m.end(); continue
        c = text[i]
        if text.startswith("//", i) and not text.startswith("//*", i):
            j = text.find("\n", i); i = n if j < 0 else j; continue
        if text.startswith("/*", i) or text.startswith("//*", i):
            j = text.find("*/", i + 2)
            end = n if j < 0 else j + 2
            if j < 0:
                diags.append(Diag(severity="error", message="unclosed comment", file=file, line=line, col=i - lstart + 1, endLine=line, endCol=i - lstart + 3, code="syntax"))
            body = text[i:end]
            ln, cl = pos(i)
            toks.append(Tok("note", body, i, end, ln, cl))
            nl = body.count("\n")
            if nl:
                line += nl; lstart = i + body.rfind("\n") + 1
            i = end; continue
        ln, cl = pos(i)
        if c == "<":
            m = _SHORT.match(text, i)
            prev = toks[-1] if toks else None
            # a short name follows a declaring keyword or opens a member; '<' after a value is less-than
            if m and (prev is None or prev.kind == "kw" or prev.text in (";", "{", "}") or prev.kind == "note"):
                raw = m.group(1)
                toks.append(Tok("short", raw[1:-1] if raw.startswith("'") else raw, i, m.end(), ln, cl)); i = m.end(); continue
        if c == '"':
            m = _STR.match(text, i)
            if m:
                toks.append(Tok("str", m.group(0)[1:-1], i, m.end(), ln, cl)); i = m.end(); continue
        if c == "'":
            m = _QNAME.match(text, i)
            if m:
                toks.append(Tok("name", m.group(0)[1:-1], i, m.end(), ln, cl)); i = m.end(); continue
        if c.isdigit() or (c == "." and i + 1 < n and text[i + 1].isdigit()):
            m = _NUM.match(text, i)
            toks.append(Tok("num", m.group(0), i, m.end(), ln, cl)); i = m.end(); continue
        if c.isalpha() or c == "_":
            m = _NAME.match(text, i)
            w = m.group(0)
            toks.append(Tok("kw" if w in KEYWORDS else "name", w, i, m.end(), ln, cl)); i = m.end(); continue
        for s in SYMBOLS:
            if text.startswith(s, i):
                toks.append(Tok("sym", s, i, i + len(s), ln, cl)); i += len(s); break
        else:
            diags.append(Diag(severity="error", message=f"unexpected character {c!r}", file=file, line=ln, col=cl, endLine=ln, endCol=cl + 1, code="syntax"))
            i += 1
    ln, cl = pos(n)
    toks.append(Tok("eof", "", n, n, ln, cl))
    return toks, diags

# ----------------------------------------------------------------------------------------------------------- AST

@dataclass
class Ref:
    """A qualified name or feature chain as written, with its span; resolved later."""
    parts: list[str]
    start: int
    end: int
    line: int
    col: int
    conj: bool = False
    chain: bool = False
    target: "Node | None" = None
    def text(self):
        return ".".join(self.parts) if self.chain else "::".join(self.parts)

@dataclass
class Expr:
    op: str                     # num | str | bool | null | ref | unit | bin | un | call | seq | if | index
    args: list = field(default_factory=list)
    value: object = None
    unit: str | None = None
    start: int = 0
    end: int = 0

@dataclass
class Node:
    kind: str                           # package | part | attribute | ... | connect | satisfy | verify | allocate | succession | transition | import | alias | doc | comment | expr | bind | flow | entry | unknown
    is_def: bool = False
    name: str | None = None
    short: str | None = None
    name_span: tuple[int, int] | None = None
    types: list[Ref] = field(default_factory=list)        # ':' typed by / defined by
    specs: list[Ref] = field(default_factory=list)        # ':>' specializes (defs) / subsets (usages)
    redefs: list[Ref] = field(default_factory=list)       # ':>>' redefines
    refs: dict = field(default_factory=dict)              # connect: {src, dst}; satisfy: {req, by}; transition: {src, dst, trigger}; import: {target}
    mult: tuple | None = None                             # (lower, upper) with None for *
    direction: str | None = None
    prefixes: set = field(default_factory=set)
    value: Expr | None = None
    value_span: tuple[int, int] | None = None
    exprs: list[Expr] = field(default_factory=list)       # constraint / calc bodies
    doc: str | None = None
    children: list["Node"] = field(default_factory=list)
    parent: "Node | None" = None
    file: str = ""
    start: int = 0
    end: int = 0
    line: int = 0
    col: int = 0
    body: tuple[int, int] | None = None                   # offsets of '{' and '}' when the body has braces
    role: str | None = None                               # subject | actor | objective | require | assume | assert | include | return | stakeholder | enum
    text: str = ""                                        # doc / comment text, skipped statement text

    def qname(self) -> str | None:
        names = []
        n = self
        while n is not None:
            if n.kind != "file":
                if not n.name:
                    return None
                names.append(n.name)
            n = n.parent
        return "::".join(reversed(names)) if names else None

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    def __repr__(self):
        return f"<{self.kind}{' def' if self.is_def else ''} {self.name or ''}>"

def _clean_doc(t: str) -> str:
    t = t.strip()
    if t.startswith("//*"): t = t[3:]
    elif t.startswith("/*"): t = t[2:]
    if t.endswith("*/"): t = t[:-2]
    lines = [re.sub(r"^\s*\*\s?", "", l) for l in t.splitlines()]
    return "\n".join(l.rstrip() for l in lines).strip()

# ----------------------------------------------------------------------------------------------------------- parser

class ParseError(Exception):
    pass

class Parser:
    def __init__(self, text: str, file: str = ""):
        self.text, self.file = text, file
        self.toks, self.diags = lex(text, file)
        self.i = 0

    # -- token helpers
    @property
    def t(self) -> Tok:
        return self.toks[self.i]
    def peek(self, k=1) -> Tok:
        return self.toks[min(self.i + k, len(self.toks) - 1)]
    def at(self, *texts) -> bool:
        return self.t.kind in ("kw", "sym") and self.t.text in texts
    def take(self) -> Tok:
        t = self.t
        if t.kind != "eof":
            self.i += 1
        return t
    def accept(self, *texts) -> Tok | None:
        return self.take() if self.at(*texts) else None
    def expect(self, text, what=None) -> Tok:
        if self.at(text):
            return self.take()
        self.err(f"expected '{text}'" + (f" {what}" if what else "") + (f" but found '{self.t.text}'" if self.t.kind != "eof" else " before the end of the file"), self.t)
        raise ParseError()
    def err(self, msg, tok: Tok, sev="error", code="syntax", end: int | None = None):
        e = end if end is not None else max(tok.end, tok.start + 1)
        el, ec = self.linecol(e)
        self.diags.append(Diag(severity=sev, message=msg, file=self.file, line=tok.line, col=tok.col, endLine=el, endCol=ec, code=code))
    def linecol(self, off: int) -> tuple[int, int]:
        line = self.text.count("\n", 0, off) + 1
        return line, off - (self.text.rfind("\n", 0, off) + 1) + 1
    def skip_notes(self):
        while self.t.kind == "note":
            self.take()

    # -- recovery: skip to the end of the current statement (a ';' at depth 0, or a balanced {...})
    def recover(self):
        depth = 0
        while self.t.kind != "eof":
            if self.at("{"):
                depth += 1
            elif self.at("}"):
                if depth == 0:
                    return
                depth -= 1
                if depth == 0:
                    self.take(); return
            elif self.at(";") and depth == 0:
                self.take(); return
            self.take()

    # -- entry
    def parse(self) -> Node:
        root = Node("file", file=self.file, start=0, end=len(self.text), line=1, col=1)
        self.members(root, top=True)
        return root

    def members(self, owner: Node, top=False):
        while True:
            self.skip_notes_as_comments(owner)
            if self.t.kind == "eof":
                if not top:
                    self.err(f"missing '}}' to close {owner.kind} {owner.name or ''}".rstrip(), self.toks[max(0, self.i - 1)])
                return
            if self.at("}"):
                if top:
                    self.err("unmatched '}'", self.t); self.take(); continue
                return
            start = self.i
            try:
                n = self.member(owner)
                if n is not None:
                    n.parent = owner
                    owner.children.append(n)
            except ParseError:
                if self.i == start:
                    self.take()
                self.recover()

    def skip_notes_as_comments(self, owner):
        while self.t.kind == "note":
            t = self.take()
            owner.children.append(Node("comment", text=_clean_doc(t.text), file=self.file, start=t.start, end=t.end, line=t.line, col=t.col, parent=owner))

    def qname(self, chain=False) -> Ref:
        """A::B::c or a.b.c (feature chain). '~' before a type marks a conjugated port."""
        conj = bool(self.accept("~"))
        t = self.t
        if t.kind not in ("name",) and not (t.kind == "kw" and t.text in ("done", "start")):
            self.err(f"expected a name but found '{t.text or 'end of file'}'", t); raise ParseError()
        parts = [self.take().text]
        start, line, col = t.start, t.line, t.col
        end = t.end
        dotted = False
        while self.at("::", ".") and (self.peek().kind in ("name", "kw") or (self.at("::") and self.peek().text in ("*", "**"))):
            sep = self.take().text
            if self.at("**"):
                end = self.take().end; parts.append("**"); break
            if self.at("*"):         # import A::*
                end = self.take().end; parts.append("*")
                if self.at("*"):
                    end = self.take().end; parts[-1] = "**"
                break
            nt = self.take(); parts.append(nt.text); end = nt.end
            dotted = dotted or sep == "."
        if self.at("::") and self.peek().text == "**":
            self.take(); st = self.take(); parts.append("**"); end = st.end
        if self.at("::") and self.peek().text == "*":
            self.take(); st = self.take(); parts.append("*"); end = st.end
            if self.at("*"):
                end = self.take().end; parts[-1] = "**"
        return Ref(parts, start, end, line, col, conj, chain=dotted)

    def mult(self):
        """[n], [n..m], [*], [0..*]"""
        self.expect("[")
        lo = hi = None
        t = self.t
        if self.at("*"):
            self.take(); lo, hi = 0, None
        elif t.kind == "num":
            lo = int(float(self.take().text)); hi = lo
            if self.accept(".."):
                if self.accept("*"):
                    hi = None
                elif self.t.kind == "num":
                    hi = int(float(self.take().text))
                elif self.t.kind == "name":
                    self.qname(); hi = None
                else:
                    self.err("expected a number or '*' in the multiplicity", self.t); raise ParseError()
        elif t.kind == "name":
            self.qname(); lo, hi = 0, None
            if self.accept(".."):
                if not self.accept("*"):
                    if self.t.kind == "num": self.take()
                    else: self.qname()
        else:
            self.err("expected a multiplicity such as [1], [0..*] or [2..4]", t); raise ParseError()
        self.expect("]")
        if hi is not None and lo is not None and lo > hi:
            self.err(f"multiplicity lower bound {lo} is above the upper bound {hi}", t, code="multiplicity")
        return (lo, hi)

    def member(self, owner: Node) -> Node | None:
        t0 = self.t
        start = t0.start
        prefixes = set()
        # metadata annotations: #Safety, @Meta {...}
        while self.at("#"):
            self.take(); self.qname()
        if self.at("@") or (self.t.kind == "kw" and self.t.text == "metadata" and self.peek().kind == "name" and self.peek(2).text in (";", "{", "about", ":")):
            at = self.take()
            n = Node("metadata", start=start, line=t0.line, col=t0.col, file=self.file)
            if self.t.kind == "name" and self.peek().text == ":":
                n.name = self.take().text; self.take()
            n.types.append(self.qname())
            if self.accept("about"):
                n.refs["about"] = self.qname(chain=True)
                while self.accept(","):
                    self.qname(chain=True)
            self.body(n)
            return n
        pre_mult = None
        while True:
            if self.at("["):
                pre_mult = self.mult(); continue
            if (self.t.kind == "kw" and self.t.text in PREFIXES) and not (self.t.text in ("in", "out", "inout") and self.peek().text in ("=", ";")):
                # 'end' before a feature in a connection def; 'in'/'out' are directions
                prefixes.add(self.take().text); continue
            if self.at("#"):
                self.take(); self.qname(); continue
            if "end" in prefixes and self.t.kind == "name" and self.peek().text == "[" :
                self.take(); continue
            break
        while self.t.kind == "kw" and self.t.text in ("event", "timeslice", "snapshot", "individual") and self.peek().text in KINDS:
            prefixes.add(self.take().text)
        if self.t.kind == "kw" and self.t.text == "event" and self.peek().kind in ("name", "short"):
            self.take()
            n = Node("occurrence", role="event", start=start, line=t0.line, col=t0.col, file=self.file, prefixes=prefixes)
            if self.peek().text in (".", "::"):
                r = self.qname(chain=True); n.specs.append(r); n.name = r.parts[-1]; n.name_span = (r.start, r.end); n.refs["implicit_name"] = True
            self.decl_head(n); self.body(n)
            return n
        t = self.t
        w = t.text if t.kind == "kw" else None
        direction = next((p for p in ("in", "out", "inout") if p in prefixes), None)
        if w in ("if", "else", "while", "loop", "until", "assign", "for", "terminate", "filter", "expose", "render") or (w in ("entry", "do", "exit") and self.peek().text not in (";", "then")):
            if w in ("entry", "do", "exit") and self.peek().text in ("action", "state", "send", "accept", "assign", "perform"):
                self.take()
                inner = self.member(owner)
                if inner is not None:
                    inner.role = w
                return inner
            return self.control(start, t0, w)

        if w == "library" or w == "standard":
            self.take(); self.accept("library"); w = self.t.text
        if w == "package":
            self.take()
            n = self.decl_head(Node("package", start=start, line=t0.line, col=t0.col, file=self.file))
            self.body(n)
            return n
        if w == "import":
            self.take(); self.accept("all")
            r = self.qname()
            self.expect(";", "after the import")
            return Node("import", refs={"target": r}, start=start, end=self.toks[self.i - 1].end, line=t0.line, col=t0.col, file=self.file, prefixes=prefixes)
        if w == "alias":
            self.take()
            n = self.decl_head(Node("alias", start=start, line=t0.line, col=t0.col, file=self.file))
            self.expect("for"); n.refs["target"] = self.qname(); self.body(n)
            return n
        if w in ("rep", "language"):
            while self.t.kind not in ("note", "eof"):
                self.take()
            nt = self.take()
            return Node("comment", role="rep", text=_clean_doc(nt.text), start=start, end=nt.end, line=t0.line, col=t0.col, file=self.file)
        if w in ("doc", "comment"):
            self.take()
            n = Node(w, start=start, line=t0.line, col=t0.col, file=self.file)
            if self.t.kind == "short": n.short = self.take().text
            if self.t.kind == "name": n.name = self.take().text
            if self.accept("locale"):
                self.take()
            if w == "comment" and self.accept("about"):
                n.refs["about"] = [self.qname()]
                while self.accept(","):
                    n.refs["about"].append(self.qname())
            if self.accept("locale"):
                self.take()
            if self.t.kind == "note":
                nt = self.take(); n.text = _clean_doc(nt.text); n.end = nt.end
            else:
                self.err(f"expected /* text */ after {w}", self.t); raise ParseError()
            self.accept(";")
            if w == "doc" and owner.doc is None:
                owner.doc = n.text
            return n
        if w == "connect" or (w in ("connection", "interface") and self._is_connect_usage()):
            return self.connect_stmt(start, t0, prefixes)
        if w == "binding":
            self.take()
            n = Node("bind", start=start, line=t0.line, col=t0.col, file=self.file)
            if self.t.kind == "name" and self.peek().text != "=":
                nt = self.take(); n.name = nt.text; n.name_span = (nt.start, nt.end)
            if self.accept(":"): n.types.append(self.qname())
            if self.at("["): self.mult()
            self.expect("bind")
            if self.at("["): self.mult()
            n.refs["src"] = self.qname(chain=True); self.expect("=")
            if self.at("["): self.mult()
            n.refs["dst"] = self.qname(chain=True)
            self.body(n); return n
        if w == "terminate":
            return self.control(start, t0, w)
        if w == "bind":
            self.take()
            if self.at("["): self.mult()
            a = self.qname(chain=True); self.expect("=")
            if self.at("["): self.mult()
            b = self.qname(chain=True)
            n = Node("bind", refs={"src": a, "dst": b}, start=start, line=t0.line, col=t0.col, file=self.file)
            self.body(n)
            return n
        if w == "succession" and self.peek().text == "flow":
            self.take(); w = "flow"
        if w in ("flow", "message") and not self.peek().text == "def" and self._flow_has_from():
            return self.flow_stmt(start, t0)
        if w == "satisfy" or (w in ("assert",) and (self.peek().text == "satisfy" or (self.peek().text == "not" and self.peek(2).text == "satisfy"))) or (w == "not" and self.peek().text == "satisfy"):
            neg = False
            while self.at("assert", "not"):
                neg = neg or self.t.text == "not"; self.take()
            self.take(); self.accept("requirement")
            n = Node("satisfy", start=start, line=t0.line, col=t0.col, file=self.file)
            n.refs["req"] = self.qname(chain=True)
            if self.at(":"):
                self.take(); n.types.append(self.qname())
            if self.accept("by"):
                n.refs["by"] = self.qname(chain=True)
            if neg: n.prefixes.add("not")
            self.body(n)
            return n
        if w == "verify" and self.peek().text != "def":
            self.take(); self.accept("requirement")
            n = Node("verify", start=start, line=t0.line, col=t0.col, file=self.file)
            if self.at(":"):
                self.take(); n.refs["req"] = self.qname()
            else:
                if self.t.kind == "name" and self.peek().text == ":":
                    self.take(); self.take()
                n.refs["req"] = self.qname(chain=True)
            self.body(n)
            return n
        if w == "allocate":
            self.take()
            n = Node("allocate", start=start, line=t0.line, col=t0.col, file=self.file)
            if self.t.kind == "name" and self.peek().text in (":", "allocate"):
                n.name = self.take().text
                if self.accept(":"): n.types.append(self.qname())
                self.accept("allocate")
            if self.at("("):
                ends = self.nary_ends(); n.refs["src"], n.refs["dst"] = ends[0], ends[-1]
            else:
                n.refs["src"] = self.qname(chain=True); self.expect("to"); n.refs["dst"] = self.qname(chain=True)
            self.body(n)
            return n
        if w == "first" or w == "succession":
            return self.succession(start, t0, owner)
        if w == "then":
            return self.then_member(start, t0, owner)
        if w == "entry" and self.peek().text in (";", "then"):
            self.take()
            n = Node("entry", start=start, line=t0.line, col=t0.col, file=self.file)
            if self.accept("then"):
                n.refs["dst"] = self.qname(chain=True)
            self.expect(";")
            n.end = self.toks[self.i - 1].end
            return n
        if w == "transition":
            return self.transition(start, t0)
        if w == "accept" and owner.kind == "state":
            # shorthand transition inside a state: accept E then S;
            return self.transition(start, t0, implicit_src=owner)
        if w in ("subject", "actor", "objective", "stakeholder", "return"):
            role = self.take().text
            while self.t.kind == "kw" and self.t.text in PREFIXES:
                self.take()
            n = self.usage_after_role(role, start, t0, direction, prefixes)
            return n
        if w in ("require", "assume", "assert") and self.peek().text == "#":
            j = self.i + 1
            while self.toks[j].text == "#":
                j += 2
                while self.toks[j].text == "::": j += 2
            if self.toks[j].text in ("constraint", "{", "requirement"):
                role = self.take().text
                while self.at("#"):
                    self.take(); self.qname()
                self.accept("constraint"); self.accept("requirement")
                n = Node("constraint", role=role, start=start, line=t0.line, col=t0.col, file=self.file)
                if self.at("{"):
                    self.constraint_body(n)
                else:
                    self.decl_head(n); self.body(n, exprs=True)
                return n
        if w == "assert" and (self.peek().kind == "name" or self.peek().text == "not") and self.peek(2).text != "satisfy" and not (self.peek().text == "not" and self.peek(2).text == "satisfy"):
            self.take()
            neg = bool(self.accept("not"))
            n = Node("constraint", role="assert", start=start, line=t0.line, col=t0.col, file=self.file)
            if neg: n.prefixes.add("not")
            if self.t.kind == "name" and self.peek().text in ("{", ";", ".", "::"):
                r = self.qname(chain=True); n.specs.append(r); n.name = r.parts[-1]; n.name_span = (r.start, r.end); n.refs["implicit_name"] = True
            self.decl_head(n); self.body(n, exprs=True)
            return n
        if w == "dependency":
            self.take()
            n = Node("dependency", start=start, line=t0.line, col=t0.col, file=self.file)
            if self.t.kind in ("name", "short") and self.peek().text in ("from",) or self.t.kind == "short":
                self.decl_head(n)
            self.accept("from")
            srcs = [self.qname(chain=True)]
            while self.accept(","):
                srcs.append(self.qname(chain=True))
            self.expect("to")
            dsts = [self.qname(chain=True)]
            while self.accept(","):
                dsts.append(self.qname(chain=True))
            n.refs["src"], n.refs["dst"] = srcs[0], dsts[0]
            self.body(n)
            return n
        if w == "locale":
            self.take(); self.take()
            if self.t.kind == "note": self.take()
            return None
        if w in ("require", "assume", "assert") and self.peek().text in ("constraint", "{"):
            role = self.take().text
            self.accept("constraint")
            n = Node("constraint", role=role, start=start, line=t0.line, col=t0.col, file=self.file)
            if self.at("{"):
                self.constraint_body(n)
            else:
                self.decl_head(n); self.body(n, exprs=True)
            return n
        if w in ("require", "assume", "frame"):
            role = self.take().text
            while self.at("#"):
                self.take(); self.qname()
            kw = self.accept("concern", "requirement")
            n = Node("constraint" if role != "frame" else "concern", role=role, start=start, line=t0.line, col=t0.col, file=self.file)
            if self.t.kind == "name" and (self.peek().text in (":", ":>", ":>>") or (kw is not None and self.peek().text in (";", "{", "["))):
                self.decl_head(n)
            else:
                n.specs.append(self.qname(chain=True))
                if self.at("["): n.mult = self.mult()
            self.body(n)
            return n
        if w == "include":
            self.take(); self.accept("use"); self.accept("case")
            n = Node("use case", role="include", start=start, line=t0.line, col=t0.col, file=self.file)
            if self.t.kind == "name" and self.peek().text in (".", "::", ";"):
                r = self.qname(chain=True); n.specs.append(r); n.name = r.parts[-1]; n.name_span = (r.start, r.end); n.refs["implicit_name"] = True
            self.decl_head(n); self.body(n)
            return n
        if w == "perform" or w == "exhibit":
            self.take(); k = self.accept("action", "state")
            n = Node(k.text if k else ("action" if w == "perform" else "state"), role=w, start=start, line=t0.line, col=t0.col, file=self.file)
            if self.t.kind == "name" and self.peek().text in (".", "::"):
                r = self.qname(chain=True); n.specs.append(r); n.name = r.parts[-1]; n.name_span = (r.start, r.end); n.refs["implicit_name"] = True
            self.decl_head(n); self.body(n)
            return n
        if w == "enum" and self.peek().text != "def":
            self.take()
            n = Node("enum", role="enum", start=start, line=t0.line, col=t0.col, file=self.file)
            self.decl_head(n); self.body(n)
            return n
        if w == "use" and self.peek().text == "case":
            self.take(); self.take()
            return self.def_or_usage("use case", start, t0, direction, prefixes)
        if w == "verification" and self.peek().text in ("def", "case") or w == "analysis" or w == "case":
            k = self.take().text
            if k != "case": self.accept("case")
            kind = {"verification": "verification", "analysis": "analysis", "case": "case"}[k]
            return self.def_or_usage(kind, start, t0, direction, prefixes)
        if w == "merge" or w == "decide" or w == "fork" or w == "join":
            k = self.take().text
            n = Node("control", role=k, start=start, line=t0.line, col=t0.col, file=self.file)
            self.decl_head(n)
            self.body(n)
            return n
        if w == "accept" or w == "send":
            k = self.take().text
            n = Node("action", role=k, start=start, line=t0.line, col=t0.col, file=self.file)
            self.action_tail(n, k)
            self.body(n)
            return n
        if w == "def":
            return self.def_or_usage("occurrence", start, t0, direction, prefixes)
        if w in KINDS:
            kind = self.take().text
            if kind == "individual" and self.t.text in KINDS:
                kind = self.take().text
            return self.def_or_usage(kind, start, t0, direction, prefixes)
        if (owner.kind in ("constraint", "calc", "analysis", "case", "verification") or owner.role in ("require", "assume", "assert")) and not self._looks_like_decl() and not (self.t.kind == "kw" and self.t.text in KINDS):
            e = self.expr()
            self.accept(";")
            owner.exprs.append(e)
            return None
        if self.at(":>>", ":>", ":", "::>") or self.t.kind in ("name", "short") or w in ("redefines", "subsets", "references"):
            # a bare feature: ':>> mass = 5 [kg];' or 'x : T;' (kind decided by what it redefines)
            return self.def_or_usage("feature", start, t0, direction, prefixes)
        if self.at("{") and owner.kind in ("constraint", "calc", "requirement"):
            n = Node("constraint", role="require", start=start, line=t0.line, col=t0.col, file=self.file)
            self.constraint_body(n); return n
        if self.at(";"):
            self.take(); return None
        # an expression member (calc result, constraint body)
        if owner.kind in ("constraint", "calc", "requirement", "attribute") or owner.role in ("require", "assume", "assert"):
            e = self.expr()
            self.accept(";")
            owner.exprs.append(e)
            return None
        # something we do not interpret: note it and move on
        k = self.t
        self.recover()
        end = self.toks[self.i - 1].end if self.i else k.end
        self.err(f"'{self.text[k.start:min(end, k.start + 40)].split(chr(10))[0].strip()}' is not interpreted by Launch yet; it is kept as written", k, sev="info", code="unsupported", end=min(end, k.end))
        return Node("unknown", start=k.start, end=end, line=k.line, col=k.col, file=self.file, text=self.text[k.start:end])

    def control(self, start, t0, w) -> Node:
        """Action control flow kept as written: if / else / while / loop / until / assign / for."""
        n = Node("control", role=w, start=start, line=t0.line, col=t0.col, file=self.file)
        depth = 0
        while self.t.kind != "eof":
            if self.at("{"):
                depth += 1
            elif self.at("}"):
                if depth == 0:
                    break
                depth -= 1
                if depth == 0:
                    self.take(); break
            elif self.at(";") and depth == 0:
                self.take(); break
            self.take()
        n.end = self.toks[self.i - 1].end
        n.text = self.text[start:n.end]
        return n

    def action_tail(self, n: Node, k: str):
        """the rest of 'accept [name :] Sig [after|at|when expr] [via p]' or 'send expr [via p] [to q]' or 'assign x := e'"""
        if k == "accept":
            if self.at("after", "at", "when"):
                self.take(); n.refs["trigger_expr"] = self.expr()
            else:
                if self.t.kind == "name" and self.peek().text == ":":
                    n.name = self.take().text; self.take()
                if self.t.kind == "name" or self.at("~"):
                    n.refs["trigger"] = self.qname(chain=True)
                    if self.at("["): self.mult()
                if self.accept("after", "at", "when"):
                    n.refs["trigger_expr"] = self.expr()
        elif k == "send":
            if not self.at("via", "to", ";", "{"):
                n.refs["payload"] = self.expr()
        elif k == "assign":
            self.qname(chain=True); self.expect(":="); self.expr()
        while self.at("via", "to"):
            self.take(); n.refs["via"] = self.qname(chain=True)

    def _looks_like_decl(self) -> bool:
        if self.at(":>>", ":>", "redefines", "subsets", ":"):
            return True
        if self.t.kind not in ("name", "short"):
            return False
        nx = self.peek().text
        return nx in (":", ":>", ":>>", ";", "{", "[", ":=", "=", "redefines", "subsets", "specializes", "defined") or (self.t.kind == "short")

    def _is_connect_usage(self) -> bool:
        """connection / interface usages that carry 'connect' (vs a def or a plain usage)"""
        j = self.i + 1
        depth = 0
        while j < len(self.toks) and self.toks[j].kind != "eof":
            x = self.toks[j]
            if x.text in ("def",) and depth == 0 and j == self.i + 1:
                return False
            if x.text in ("connect", "to") and depth == 0:
                return True
            if x.text in (";", "{", "}") and depth == 0:
                return False
            j += 1
        return False

    def _flow_has_from(self) -> bool:
        j = self.i + 1
        toks = self.toks
        while j < len(self.toks) and self.toks[j].text not in (";", "{", "}") and self.toks[j].kind != "eof":
            if self.toks[j].text == "from" or self.toks[j].text == "to":
                return True
            j += 1
        return False

    def _skip_of(self, n: Node):
        if self.accept("of"):
            if self.t.kind == "name" and self.peek().text == ":":
                self.take(); self.take()
            n.refs["item"] = self.qname()
            if self.at("["): self.mult()

    def connect_stmt(self, start, t0, prefixes) -> Node:
        kind = "connection"
        if self.at("interface", "connection"):
            kind = self.take().text
        n = Node(kind, start=start, line=t0.line, col=t0.col, file=self.file, prefixes=prefixes, role="connect")
        if not self.at("connect") and not (self.t.kind == "name" and self.peek().text in (".", "to")):
            self.decl_head(n)
        self.accept("connect")
        if self.at("("):
            ends = self.nary_ends()
            n.refs["src"], n.refs["dst"] = ends[0], ends[-1]
        else:
            if self.at("["): self.mult()
            if self.t.kind == "name" and self.peek().text == "::>":
                self.take(); self.take()
            n.refs["src"] = self.qname(chain=True)
            self.expect("to", "between the two ends of connect")
            if self.at("["): self.mult()
            if self.t.kind == "name" and self.peek().text == "::>":
                self.take(); self.take()
            n.refs["dst"] = self.qname(chain=True)
        self.body(n)
        return n

    def nary_ends(self) -> list[Ref]:
        """( a, b ) or ( role1 ::> a, role2 references b, ... )"""
        self.expect("(")
        ends = []
        while True:
            if self.t.kind == "name" and self.peek().text in ("::>", "references"):
                self.take(); self.take()
            ends.append(self.qname(chain=True))
            if not self.accept(","):
                break
        self.expect(")")
        return ends

    def flow_stmt(self, start, t0) -> Node:
        w = self.take().text
        n = Node("flow", role="message" if w == "message" else None, start=start, line=t0.line, col=t0.col, file=self.file)
        j = self.i; has_from = False
        while self.toks[j].text not in (";", "{", "}") and self.toks[j].kind != "eof":
            if self.toks[j].text == "from": has_from = True; break
            j += 1
        if has_from or (self.t.kind == "name" and self.peek().text in (":", "of", ":>", ":>>")) or self.at(":>>", ":>"):
            if not self.at("of", "from"):
                self.decl_head(n)
        if self.accept("of"):
            if self.t.kind == "name" and self.peek().text == ":":
                self.take(); self.take()
            n.refs["item"] = self.qname()
            if self.at("["): self.mult()
        if self.accept("from"):
            n.refs["src"] = self.qname(chain=True)
        elif "src" not in n.refs:
            n.refs["src"] = self.qname(chain=True)
        self.expect("to"); n.refs["dst"] = self.qname(chain=True)
        self.body(n)
        return n

    def succession(self, start, t0, owner) -> Node:
        n = Node("succession", start=start, line=t0.line, col=t0.col, file=self.file)
        if self.accept("succession"):
            if self.t.kind == "name" and self.peek().text in (":", "first", "["):
                n.name = self.take().text
            if self.accept(":"): n.types.append(self.qname())
            if self.at("["): self.mult()
            self.expect("first")
        else:
            self.expect("first")
        if self.at("["): self.mult()
        n.refs["src"] = self.qname(chain=True)
        if self.at("[") : self.mult()
        if self.accept("if"):
            n.refs["guard"] = self.expr()
        if self.accept("then"):
            if self.at("["): self.mult()
            n.refs["dst"] = self.qname(chain=True)
            if self.at("[") : self.mult()
        self.body(n)
        return n

    def then_member(self, start, t0, owner) -> Node:
        """'then X;' (succession from the previous member) or 'then action x : T {...}' (a usage that follows)."""
        self.take()
        if self.t.kind == "kw" and self.t.text in ("private", "public", "protected") and self.peek().kind == "kw":
            self.take()
        if self.t.kind == "kw" and (self.t.text in KINDS or self.t.text in ("merge", "decide", "fork", "join", "accept", "send", "perform", "if", "while", "loop", "for", "assign", "terminate", "event")):
            inner = self.member(owner)
            if inner is not None:
                inner.role = inner.role or "then"
                inner.refs["after"] = True
            return inner
        n = Node("succession", start=start, line=t0.line, col=t0.col, file=self.file)
        n.refs["dst"] = self.qname(chain=True)
        n.refs["implicit_src"] = True
        self.expect(";")
        n.end = self.toks[self.i - 1].end
        return n

    def transition(self, start, t0, implicit_src: Node | None = None) -> Node:
        n = Node("transition", start=start, line=t0.line, col=t0.col, file=self.file)
        if self.accept("transition"):
            if self.t.kind == "short":
                n.short = self.take().text
            if self.t.kind == "name" and self.peek().text in ("first", ":"):
                nt = self.take(); n.name = nt.text; n.name_span = (nt.start, nt.end)
                if self.accept(":"): n.types.append(self.qname())
            if self.accept("first"):
                n.refs["src"] = self.qname(chain=True)
            elif self.t.kind == "name" and self.peek().text in ("then", "accept", "if", "."):
                n.refs["src"] = self.qname(chain=True)
            elif self.t.kind == "name" and self.peek().text == "to":   # tolerated: transition A to B (common shorthand)
                n.refs["src"] = self.qname(chain=True)
                self.take(); n.refs["dst"] = self.qname(chain=True)
        elif implicit_src is not None:
            n.refs["implicit_src"] = True
        if self.accept("accept"):
            if self.t.kind == "name" and self.peek().text == ":":
                self.take(); self.take()
            if self.accept("after", "at", "when"):
                n.refs["trigger_expr"] = self.expr()
            else:
                n.refs["trigger"] = self.qname(chain=True)
            if self.accept("via"):
                n.refs["via"] = self.qname(chain=True)
        if self.accept("if"):
            n.refs["guard"] = self.expr()
        if self.accept("do"):
            k = self.accept("action", "send", "assign", "accept")
            if k is not None and k.text in ("send", "assign", "accept"):
                self.action_tail(n, k.text)
            elif self.t.kind == "name":
                n.refs["effect"] = self.qname(chain=True)
            if self.at("{"):
                b = self.take(); self._skip_braces(b)
        if self.accept("then"):
            n.refs["dst"] = self.qname(chain=True)
        if "dst" not in n.refs:
            self.err("a transition needs a target: ... then State;", self.t); raise ParseError()
        self.body(n)
        return n

    def _skip_braces(self, open_tok):
        depth = 1
        while self.t.kind != "eof" and depth:
            if self.at("{"): depth += 1
            elif self.at("}"): depth -= 1
            self.take()

    def usage_after_role(self, role, start, t0, direction, prefixes) -> Node:
        kind = "part"
        if self.t.kind == "kw" and self.t.text in KINDS and self.t.text != "use":
            kind = self.take().text
        elif role == "objective":
            kind = "requirement"
        elif role == "return":
            kind = "attribute"
        n = Node(kind, role=role, start=start, line=t0.line, col=t0.col, file=self.file, direction=direction, prefixes=prefixes)
        self.decl_head(n)
        self.body(n, exprs=kind in ("requirement", "constraint"))
        return n

    def def_or_usage(self, kind, start, t0, direction, prefixes) -> Node:
        is_def = bool(self.accept("def"))
        n = Node(kind, is_def=is_def, start=start, line=t0.line, col=t0.col, file=self.file, direction=direction, prefixes=prefixes)
        self.decl_head(n)
        if kind == "enum" and is_def:
            self.body(n, enum=True)
        else:
            self.body(n, exprs=kind in ("constraint", "calc", "requirement", "analysis", "case", "verification"))
        return n

    def decl_head(self, n: Node) -> Node:
        """[<short>] [name] [multiplicity] (: T, :> S, :>> R, specializes/subsets/redefines/references/defined by)* [mult] [= expr]"""
        if self.t.kind == "short":
            n.short = self.take().text
        if self.t.kind == "name" or (self.t.kind == "kw" and self.t.text in ("start", "done") and n.kind in ("action",)):
            nt = self.take(); n.name = nt.text; n.name_span = (nt.start, nt.end)
        while True:
            if self.at("["):
                n.mult = self.mult(); continue
            if self.at("ordered", "nonunique", "parallel"):
                self.take(); continue
            if self.at("crosses"):
                self.take(); n.specs.append(self.qname(chain=True)); continue
            if self.at(":", "defined") and not self.at("::"):
                if self.take().text == "defined":
                    self.expect("by")
                n.types.append(self.qname())
                while self.accept(","):
                    n.types.append(self.qname())
                continue
            if self.at(":>", "specializes", "subsets"):
                self.take(); n.specs.append(self.qname(chain=True))
                while self.accept(","):
                    n.specs.append(self.qname(chain=True))
                continue
            if self.at(":>>", "redefines"):
                self.take(); r = self.qname(chain=True); n.redefs.append(r)
                while self.accept(","):
                    n.redefs.append(self.qname(chain=True))
                if n.name is None:
                    n.name = r.parts[-1]; n.name_span = (r.start, r.end)
                    n.refs["implicit_name"] = True
                continue
            if self.at("::>", "references"):
                self.take(); n.specs.append(self.qname(chain=True)); continue
            if self.at("~"):
                n.types.append(self.qname()); continue
            break
        if self.at("=", ":=", "default"):
            if self.take().text == "default":
                self.accept("=", ":=")
            e = self.expr()
            n.value = e
            n.value_span = (e.start, e.end)
        return n

    def body(self, n: Node, exprs=False, enum=False):
        if self.at("of") and n.kind in ("flow", "message", "event"):
            self._skip_of(n)
        if self.at("send", "accept", "assign") and n.kind in ("action", "feature", "state", "transition"):
            self.action_tail(n, self.take().text)
        if self.at("allocate") and n.kind in ("allocation",):
            self.take()
            if self.at("("):
                ends = self.nary_ends(); n.refs["src"], n.refs["dst"] = ends[0], ends[-1]
            else:
                n.refs["src"] = self.qname(chain=True); self.expect("to"); n.refs["dst"] = self.qname(chain=True)
        if self.at("while", "loop") and n.kind in ("action", "feature"):
            if self.take().text == "while":
                self.expr()
        if self.at("then") and n.kind in ("action", "state", "feature") and self.peek().kind == "name":
            self.take(); n.refs["next"] = self.qname(chain=True)
        if self.at(";"):
            n.end = self.take().end
            return
        if not self.at("{"):
            self.err(f"expected ';' or '{{' to end the {n.kind}{(' ' + n.name) if n.name else ''} declaration" + (f" but found '{self.t.text}'" if self.t.kind != "eof" else ""), self.t)
            raise ParseError()
        ob = self.take()
        if enum:
            while not self.at("}") and self.t.kind != "eof":
                self.skip_notes_as_comments(n)
                if self.at("}"): break
                st = self.t
                while self.at("#"):
                    self.take(); self.qname()
                self.accept("enum")
                if self.at("="):
                    lit = Node("enum", role="literal", start=st.start, line=st.line, col=st.col, file=self.file, parent=n)
                    self.take(); lit.value = self.expr(); self.accept(";"); lit.end = self.toks[self.i - 1].end
                    n.children.append(lit); continue
                if self.t.kind in ("name", "short"):
                    lit = Node("enum", role="literal", start=st.start, line=st.line, col=st.col, file=self.file, parent=n)
                    self.decl_head(lit); self.body(lit) if not self.at(";") else setattr(lit, "end", self.take().end)
                    n.children.append(lit)
                elif self.at("doc", "comment"):
                    c = self.member(n)
                    if c: c.parent = n; n.children.append(c)
                else:
                    self.err("expected an enumeration literal", self.t); self.recover()
        else:
            self.members(n)
        if self.at("}"):
            cb = self.take()
            n.body = (ob.start, cb.start)
            n.end = cb.end
            if self.at("until"):
                self.take(); self.expr(); self.accept(";"); n.end = self.toks[self.i - 1].end
        else:
            n.body = (ob.start, len(self.text)); n.end = len(self.text)

    def constraint_body(self, n: Node):
        ob = self.expect("{")
        while not self.at("}") and self.t.kind != "eof":
            if self.t.kind == "note":
                self.take(); continue
            if self.at("rep", "language"):
                while self.t.kind not in ("note", "eof"):
                    self.take()
                self.take(); continue
            if self.at("doc", "comment", "attribute", "in", "out", "return") or (self.t.kind == "kw" and self.t.text in KINDS):
                c = self.member(n)
                if c: c.parent = n; n.children.append(c)
                continue
            e = self.expr()
            n.exprs.append(e)
            self.accept(";")
        cb = self.expect("}", "to close the constraint")
        n.body = (ob.start, cb.start); n.end = cb.end

    # -- expressions (precedence climbing)
    BIN = [("if",), ("implies",), ("or", "||", "|"), ("xor",), ("and", "&&", "&"), ("==", "!=", "===", "!=="),
           ("<", "<=", ">", ">="), ("..",), ("+", "-"), ("*", "/", "%"), ("^", "**")]

    def expr(self) -> Expr:
        if self.at("if"):
            st = self.take()
            c = self.expr_bin(1); self.expect("?"); a = self.expr(); self.expect("else"); b = self.expr()
            return Expr("if", [c, a, b], start=st.start, end=b.end)
        return self.expr_bin(1)

    def expr_bin(self, level) -> Expr:
        if level >= len(self.BIN):
            return self.unary()
        left = self.expr_bin(level + 1)
        while self.t.kind in ("kw", "sym") and self.t.text in self.BIN[level] and not (self.t.text in ("<", ">") and self._looks_like_short()):
            op = self.take().text
            op = {"||": "or", "|": "or", "&&": "and", "&": "and", "**": "^", "===": "==", "!==": "!="}.get(op, op)
            right = self.expr_bin(level + 1) if op != "^" else self.expr_bin(level)   # right-assoc power
            left = Expr("bin", [left, right], value=op, start=left.start, end=right.end)
        return left

    def _looks_like_short(self):
        return False

    def unary(self) -> Expr:
        if self.at("-", "+", "not", "!", "~"):
            t = self.take()
            e = self.unary()
            op = {"!": "not"}.get(t.text, t.text)
            return Expr("un", [e], value=op, start=t.start, end=e.end)
        return self.postfix(self.primary())

    def postfix(self, e: Expr) -> Expr:
        while True:
            if self.at("[") :
                # a unit: 5 [kg], 80 [N*m], 3 [SI::m/s^2]
                ob = self.take()
                j = self.i; depth = 1
                while self.toks[j].kind != "eof":
                    if self.toks[j].text == "[": depth += 1
                    elif self.toks[j].text == "]":
                        depth -= 1
                        if depth == 0: break
                    j += 1
                cb = self.toks[j]
                raw = self.text[ob.end:cb.start].strip()
                self.i = j
                self.expect("]")
                e = Expr("unit", [e], unit=raw, start=e.start, end=cb.end)
                continue
            if self.at(".") and self.peek().text == "?":
                self.take(); self.take()
                if self.at("{"):
                    b = self.take(); self._skip_braces(b)
                e = Expr("select", [e], start=e.start, end=self.toks[self.i - 1].end); continue
            if self.at(".") and self.peek().kind == "name":
                self.take(); nt = self.take()
                e = Expr("dot", [e], value=nt.text, start=e.start, end=nt.end); continue
            if self.at("(") and e.op == "ref":
                self.take(); args = []
                def arg():
                    if self.t.kind == "name" and self.peek().text == "=":
                        self.take(); self.take()
                    return self.expr()
                if not self.at(")"):
                    args.append(arg())
                    while self.accept(","):
                        args.append(arg())
                cp = self.expect(")")
                e = Expr("call", [e] + args, start=e.start, end=cp.end); continue
            if self.at("->") :
                self.take(); nt = self.take()
                args = [e]
                if self.at("{"):
                    b = self.take(); self._skip_braces(b)
                elif self.at("("):
                    self.take(); depth = 1
                    while self.t.kind != "eof" and depth:
                        if self.at("("): depth += 1
                        elif self.at(")"): depth -= 1
                        self.take()
                e = Expr("call", [Expr("ref", value=Ref([nt.text], nt.start, nt.end, nt.line, nt.col))] + args, start=e.start, end=self.toks[self.i - 1].end); continue
            if self.at("as", "istype", "hastype", "@", "meta", "@@") :
                op = self.take().text; r = self.qname()
                e = Expr("cast", [e], value=op, start=e.start, end=r.end); continue
            if self.at("#") and self.peek().text == "(":
                self.take(); self.take(); idx = self.expr(); cp = self.expect(")")
                e = Expr("index", [e, idx], start=e.start, end=cp.end); continue
            return e

    def primary(self) -> Expr:
        t = self.t
        if t.kind == "num":
            self.take(); v = float(t.text)
            return Expr("num", value=int(v) if re.fullmatch(r"\d+", t.text) else v, start=t.start, end=t.end)
        if t.kind == "str":
            self.take(); return Expr("str", value=t.text, start=t.start, end=t.end)
        if self.at("true", "false"):
            self.take(); return Expr("bool", value=t.text == "true", start=t.start, end=t.end)
        if self.at("null"):
            self.take(); return Expr("null", start=t.start, end=t.end)
        if self.at("("):
            self.take()
            if self.at(")"):
                cp = self.take(); return Expr("seq", [], start=t.start, end=cp.end)
            e = self.expr()
            if self.at(","):
                items = [e]
                while self.accept(","):
                    items.append(self.expr())
                cp = self.expect(")"); return Expr("seq", items, start=t.start, end=cp.end)
            cp = self.expect(")")
            e.start, e.end = t.start, cp.end
            return e
        if self.at("{"):
            ob = self.take(); self._skip_braces(ob)
            return Expr("null", start=t.start, end=self.toks[self.i - 1].end)
        if t.kind == "name" and t.text == "new" and self.peek().kind == "name":
            self.take()
            r = self.qname()
            args = []
            if self.accept("("):
                def arg():
                    if self.t.kind == "name" and self.peek().text == "=":
                        self.take(); self.take()
                    return self.expr()
                if not self.at(")"):
                    args.append(arg())
                    while self.accept(","):
                        args.append(arg())
                self.expect(")")
            return Expr("call", [Expr("ref", value=r, start=r.start, end=r.end)] + args, start=t.start, end=self.toks[self.i - 1].end, value="new")
        if self.at("meta", "@"):
            self.take(); r = self.qname()
            return Expr("ref", value=r, start=t.start, end=r.end)
        if t.kind == "name" or (t.kind == "kw" and t.text in ("start", "done")) or self.at("~"):
            r = self.qname(chain=True)
            return Expr("ref", value=r, start=r.start, end=r.end)
        self.err(f"expected a value or expression but found '{t.text or 'end of file'}'", t)
        raise ParseError()

def parse(text: str, file: str = "") -> tuple[Node, list[Diag]]:
    p = Parser(text, file)
    root = p.parse()
    return root, p.diags
