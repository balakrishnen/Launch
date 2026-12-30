"""Enterprise identity: SSO sign-in (OpenID Connect) and SCIM 2.0 user provisioning.

Who can sign in is decided per organization (tenant):

  idps         one row per identity provider: issuer, client id/secret, the email domains it owns, whether it is enforced
               (people in those domains must use it) and whether unknown users are created on first sign-in (just-in-time).
  users        the identity directory: email, name, external id from the IdP, active flag and source (scim | sso | invite).
               A user set inactive by SCIM is locked out at once, existing sessions included. Roles and teams are not kept here:
               they stay on the organization's Members list (org.py), and a newly provisioned person is added there with the
               IdP's default role, so there is one list of people and one place to set what they may do.
  scim_tokens  bearer tokens the IdP uses to provision users; only a SHA-256 hash is stored, the token is shown once.

OIDC is the authorization-code flow with PKCE (RFC 7636): discovery from {issuer}/.well-known/openid-configuration, the ID token's
signature checked against the issuer's JWKS, and iss, aud, exp and nonce verified. Okta, Microsoft Entra ID, Google Workspace,
Auth0, OneLogin, Ping and Keycloak all speak it. SCIM follows RFC 7643/7644 for Users (filter, create, replace, PATCH, delete),
which is what Okta and Entra send. Tables live in the deployment database, or in an SQLite file beside the data when there is none.
"""
from __future__ import annotations
import base64, hashlib, hmac, json, os, re, secrets, time, uuid, urllib.parse, urllib.request
from typing import Any, Callable
from fastapi import Request   # module level: handlers' string annotations must resolve here

DDL = """
CREATE TABLE IF NOT EXISTS idps (tenant TEXT NOT NULL, id TEXT NOT NULL, name TEXT NOT NULL, issuer TEXT NOT NULL, client_id TEXT NOT NULL, client_secret TEXT NOT NULL, domains TEXT NOT NULL, enforce INTEGER NOT NULL DEFAULT 0, jit INTEGER NOT NULL DEFAULT 1, default_role TEXT NOT NULL DEFAULT 'engineer', scopes TEXT NOT NULL DEFAULT 'openid email profile', created REAL NOT NULL, PRIMARY KEY (tenant, id));
CREATE TABLE IF NOT EXISTS users (tenant TEXT NOT NULL, id TEXT NOT NULL, email TEXT NOT NULL, name TEXT NOT NULL DEFAULT '', given TEXT NOT NULL DEFAULT '', family TEXT NOT NULL DEFAULT '', external_id TEXT, active INTEGER NOT NULL DEFAULT 1, deleted INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT 'invite', created REAL NOT NULL, updated REAL NOT NULL, last_login REAL, PRIMARY KEY (tenant, id));
CREATE UNIQUE INDEX IF NOT EXISTS users_email ON users (tenant, email);
CREATE TABLE IF NOT EXISTS scim_tokens (tenant TEXT NOT NULL, id TEXT NOT NULL, hash TEXT NOT NULL, label TEXT NOT NULL DEFAULT '', created REAL NOT NULL, last_used REAL, PRIMARY KEY (tenant, id));
"""

def _now(): return time.time()
def _hash(tok: str) -> str: return hashlib.sha256(tok.encode()).hexdigest()

def open_db(database_url: str | None, data_root: str | None):
    """The deployment database when there is one, else an SQLite file under the data root."""
    from .dbstore import DB
    if not database_url:
        d = os.path.join(data_root or ".", ".launch"); os.makedirs(d, exist_ok=True); database_url = "sqlite:///" + os.path.join(d, "identity.db")
    db = DB(database_url)
    with db.connect() as c:
        for stmt in DDL.strip().split(";"):
            if stmt.strip(): c.execute(stmt if not db.pg else stmt.replace("REAL", "DOUBLE PRECISION"))
        c.commit()
    return db

class Identity:
    ROLES = ("viewer", "reviewer", "engineer", "program_manager", "admin")   # org.py member roles
    def __init__(self, db, on_join: Callable[[str, dict, str], None] | None = None):
        self.db = db; self._cache: dict = {}
        self.on_join = on_join or (lambda tenant, user, role: None)   # adds a newly provisioned person to the org's Members

    # ---- identity providers ----
    def idps(self, tenant: str) -> list[dict]:
        with self.db.connect() as c:
            rows = self.db.exec(c, "SELECT id,name,issuer,client_id,client_secret,domains,enforce,jit,default_role,scopes,created FROM idps WHERE tenant=? ORDER BY created", (tenant,)).fetchall()
        return [{"id": r[0], "name": r[1], "issuer": r[2], "client_id": r[3], "client_secret": r[4], "domains": json.loads(r[5]), "enforce": bool(r[6]), "jit": bool(r[7]), "default_role": r[8], "scopes": r[9], "created": r[10], "tenant": tenant} for r in rows]
    def idp(self, tenant: str, iid: str) -> dict | None: return next((i for i in self.idps(tenant) if i["id"] == iid), None)
    def save_idp(self, tenant: str, cfg: dict) -> dict:
        iid = cfg.get("id") or re.sub(r"[^a-z0-9]+", "-", (cfg.get("name") or "sso").lower()).strip("-") or "sso"
        old = self.idp(tenant, iid) or {}
        secret = cfg.get("client_secret")
        if not secret or set(secret) <= {"•"}: secret = old.get("client_secret", "")
        doms = sorted({d.strip().lower().lstrip("@") for d in (cfg.get("domains") or []) if d.strip()})
        if not cfg.get("issuer") or not cfg.get("client_id"): raise ValueError("issuer and client_id are required")
        for d in doms:   # a domain belongs to one organization's IdP
            o = self.find_by_domain(d)
            if o and (o["tenant"], o["id"]) != (tenant, iid): raise ValueError(f"{d} is already claimed by another identity provider")
        with self.db.connect() as c:
            self.db.exec(c, "DELETE FROM idps WHERE tenant=? AND id=?", (tenant, iid))
            self.db.exec(c, "INSERT INTO idps (tenant,id,name,issuer,client_id,client_secret,domains,enforce,jit,default_role,scopes,created) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                         (tenant, iid, cfg.get("name") or iid, cfg["issuer"].rstrip("/"), cfg["client_id"], secret, json.dumps(doms), int(bool(cfg.get("enforce"))), int(cfg.get("jit", True) is not False),
                          cfg.get("default_role") if cfg.get("default_role") in self.ROLES else "engineer", cfg.get("scopes") or "openid email profile", old.get("created") or _now()))
            c.commit()
        return self.idp(tenant, iid)
    def delete_idp(self, tenant: str, iid: str):
        with self.db.connect() as c: self.db.exec(c, "DELETE FROM idps WHERE tenant=? AND id=?", (tenant, iid)); c.commit()
    def find_by_domain(self, domain: str) -> dict | None:
        domain = domain.lower()
        with self.db.connect() as c: rows = self.db.exec(c, "SELECT tenant FROM idps", ()).fetchall()
        for (t,) in {r for r in rows}:
            for i in self.idps(t):
                if domain in i["domains"]: return i
        return None
    def for_email(self, email: str) -> dict | None: return self.find_by_domain(email.rsplit("@", 1)[-1]) if "@" in email else None

    # ---- users ----
    _COLS = "id,email,name,given,family,external_id,active,deleted,source,created,updated,last_login"
    def _row(self, r) -> dict:
        return dict(zip(["id", "email", "name", "given", "family", "external_id", "active", "deleted", "source", "created", "updated", "last_login"], r)) | {"active": bool(r[6]), "deleted": bool(r[7])}
    def users(self, tenant: str, include_deleted: bool = False) -> list[dict]:
        with self.db.connect() as c: rows = self.db.exec(c, f"SELECT {self._COLS} FROM users WHERE tenant=? ORDER BY email", (tenant,)).fetchall()
        return [u for u in map(self._row, rows) if include_deleted or not u["deleted"]]
    def user(self, tenant: str, *, id: str | None = None, email: str | None = None, external_id: str | None = None) -> dict | None:
        col, val = ("id", id) if id else ("email", (email or "").lower()) if email else ("external_id", external_id)
        with self.db.connect() as c: r = self.db.exec(c, f"SELECT {self._COLS} FROM users WHERE tenant=? AND {col}=?", (tenant, val)).fetchone()
        return self._row(r) if r else None
    def upsert_user(self, tenant: str, email: str, **f) -> dict:
        email = email.strip().lower(); u = self.user(tenant, email=email); now = _now()
        if u is None and f.get("id"): u = self.user(tenant, id=f["id"])
        vals = {k: f[k] for k in ("name", "given", "family", "external_id", "source", "last_login") if k in f and f[k] is not None}
        if "active" in f: vals["active"] = int(bool(f["active"]))
        with self.db.connect() as c:
            if u is None:
                uid = f.get("id") or uuid.uuid4().hex
                self.db.exec(c, "INSERT INTO users (tenant,id,email,name,given,family,external_id,active,deleted,source,created,updated,last_login) VALUES (?,?,?,?,?,?,?,?,0,?,?,?,?)",
                             (tenant, uid, email, vals.get("name", ""), vals.get("given", ""), vals.get("family", ""), vals.get("external_id"), vals.get("active", 1), vals.get("source", "invite"), now, now, vals.get("last_login")))
            else:
                uid = u["id"]; vals["email"] = email; vals["deleted"] = 0 if f.get("undelete") else int(u["deleted"]); vals["updated"] = now
                self.db.exec(c, "UPDATE users SET " + ",".join(f"{k}=?" for k in vals) + " WHERE tenant=? AND id=?", (*vals.values(), tenant, uid))
            c.commit()
        self._cache.pop((tenant, email), None)
        return self.user(tenant, id=uid)
    def set_deleted(self, tenant: str, uid: str):
        u = self.user(tenant, id=uid)
        with self.db.connect() as c: self.db.exec(c, "UPDATE users SET deleted=1, active=0, updated=? WHERE tenant=? AND id=?", (_now(), tenant, uid)); c.commit()
        if u: self._cache.pop((tenant, u["email"]), None)
    def blocked(self, tenant: str, email: str) -> bool:
        """True when the organization has turned this person off (SCIM deactivate or delete). Cached for 5 s per worker."""
        k = (tenant, email.lower()); hit = self._cache.get(k)
        if hit and hit[0] > _now(): return hit[1]
        u = self.user(tenant, email=email); b = bool(u and (not u["active"] or u["deleted"]))
        self._cache[k] = (_now() + 5, b); return b
    # ---- SCIM tokens ----
    def new_scim_token(self, tenant: str, label: str = "") -> str:
        tok = "scim_" + secrets.token_urlsafe(32)
        with self.db.connect() as c:
            self.db.exec(c, "INSERT INTO scim_tokens (tenant,id,hash,label,created) VALUES (?,?,?,?,?)", (tenant, uuid.uuid4().hex[:8], _hash(tok), label, _now())); c.commit()
        return tok
    def scim_tokens(self, tenant: str) -> list[dict]:
        with self.db.connect() as c: rows = self.db.exec(c, "SELECT id,label,created,last_used FROM scim_tokens WHERE tenant=? ORDER BY created", (tenant,)).fetchall()
        return [{"id": r[0], "label": r[1], "created": r[2], "last_used": r[3]} for r in rows]
    def revoke_scim_token(self, tenant: str, tid: str):
        with self.db.connect() as c: self.db.exec(c, "DELETE FROM scim_tokens WHERE tenant=? AND id=?", (tenant, tid)); c.commit()
    def scim_tenant(self, token: str) -> str | None:
        with self.db.connect() as c:
            r = self.db.exec(c, "SELECT tenant,id FROM scim_tokens WHERE hash=?", (_hash(token),)).fetchone()
            if r: self.db.exec(c, "UPDATE scim_tokens SET last_used=? WHERE tenant=? AND id=?", (_now(), r[0], r[1])); c.commit()
        return r[0] if r else None

# ---------------------------------------------------------------------------------------------------------------------
# OpenID Connect

Fetch = Callable[..., Any]
def http_fetch(method: str, url: str, data: dict | None = None, headers: dict | None = None) -> dict:
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method, headers={"Accept": "application/json", **({"Content-Type": "application/x-www-form-urlencoded"} if body else {}), **(headers or {})})
    with urllib.request.urlopen(req, timeout=15) as r: return json.loads(r.read().decode())

class OIDC:
    """Authorization code + PKCE. Discovery and JWKS are cached for an hour; `fetch` is swappable for tests."""
    def __init__(self, fetch: Fetch = http_fetch): self.fetch = fetch; self._disc: dict = {}; self._jwks: dict = {}
    def discovery(self, issuer: str) -> dict:
        hit = self._disc.get(issuer)
        if hit and hit[0] > _now(): return hit[1]
        d = self.fetch("GET", issuer.rstrip("/") + "/.well-known/openid-configuration")
        if d.get("issuer", "").rstrip("/") != issuer.rstrip("/"): raise ValueError(f"discovery issuer {d.get('issuer')} does not match {issuer}")
        self._disc[issuer] = (_now() + 3600, d); return d
    def start(self, idp: dict, redirect_uri: str) -> tuple[str, dict]:
        d = self.discovery(idp["issuer"]); verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        st = {"state": secrets.token_urlsafe(24), "nonce": secrets.token_urlsafe(24), "verifier": verifier, "idp": idp["id"], "tenant": idp["tenant"], "exp": _now() + 600}
        q = {"response_type": "code", "client_id": idp["client_id"], "redirect_uri": redirect_uri, "scope": idp.get("scopes") or "openid email profile",
             "state": st["state"], "nonce": st["nonce"], "code_challenge": challenge, "code_challenge_method": "S256"}
        return d["authorization_endpoint"] + ("&" if "?" in d["authorization_endpoint"] else "?") + urllib.parse.urlencode(q), st
    def _key(self, issuer: str, kid: str | None, alg: str):
        import jwt
        d = self.discovery(issuer)
        for attempt in (0, 1):   # refetch once: the IdP may have rotated keys
            hit = self._jwks.get(issuer)
            if attempt or not hit or hit[0] < _now(): self._jwks[issuer] = hit = (_now() + 3600, self.fetch("GET", d["jwks_uri"]))
            keys = [k for k in hit[1].get("keys", []) if (kid is None or k.get("kid") == kid) and k.get("use", "sig") == "sig"]
            if keys: return jwt.PyJWK(keys[0], algorithm=alg).key
        raise ValueError("signing key not found in the issuer's JWKS")
    def finish(self, idp: dict, st: dict, code: str, state: str, redirect_uri: str) -> dict:
        import jwt
        if not hmac.compare_digest(state or "", st.get("state", "")): raise ValueError("state mismatch")
        if st.get("exp", 0) < _now(): raise ValueError("sign-in took too long; start again")
        d = self.discovery(idp["issuer"])
        tok = self.fetch("POST", d["token_endpoint"], {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri, "client_id": idp["client_id"],
                                                        "client_secret": idp["client_secret"], "code_verifier": st["verifier"]})
        idt = tok.get("id_token")
        if not idt: raise ValueError("the identity provider returned no id_token")
        h = jwt.get_unverified_header(idt); alg = h.get("alg", "RS256")
        if alg not in ("RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512"): raise ValueError(f"unsupported id_token alg {alg}")
        claims = jwt.decode(idt, self._key(idp["issuer"], h.get("kid"), alg), algorithms=[alg], audience=idp["client_id"], issuer=d["issuer"], leeway=60, options={"require": ["exp", "iat", "iss", "aud", "sub"]})
        if not hmac.compare_digest(claims.get("nonce", ""), st["nonce"]): raise ValueError("nonce mismatch")
        email = (claims.get("email") or claims.get("preferred_username") or claims.get("upn") or "").strip().lower()
        if "@" not in email: raise ValueError("the identity provider did not send an email for this person")
        if claims.get("email_verified") is False: raise ValueError("email not verified at the identity provider")
        if email.rsplit("@", 1)[1] not in idp["domains"]: raise ValueError(f"{email} is not in a domain this identity provider owns")
        return {"email": email, "name": claims.get("name") or "", "given": claims.get("given_name") or "", "family": claims.get("family_name") or "", "sub": claims["sub"]}

def sign_blob(secret: str, obj: dict) -> str:
    raw = base64.urlsafe_b64encode(json.dumps(obj).encode()).decode()
    return raw + "." + base64.urlsafe_b64encode(hmac.new(secret.encode(), raw.encode(), hashlib.sha256).digest()).decode()
def read_blob(secret: str, s: str) -> dict | None:
    if "." not in (s or ""): return None
    raw, sig = s.rsplit(".", 1)
    if not hmac.compare_digest(sig, base64.urlsafe_b64encode(hmac.new(secret.encode(), raw.encode(), hashlib.sha256).digest()).decode()): return None
    try: return json.loads(base64.urlsafe_b64decode(raw.encode()))
    except Exception: return None

def sign_in(I: Identity, idp: dict, who: dict) -> dict:
    """After a verified ID token: refuse people the organization turned off, create unknown people only if JIT is on."""
    t = idp["tenant"]; u = I.user(t, email=who["email"]) or (I.user(t, external_id=who["sub"]) if who.get("sub") else None)
    if u and (not u["active"] or u["deleted"]): raise PermissionError("your account is deactivated in this organization")
    if u is None and not idp["jit"]: raise PermissionError("you have not been given access to Launch yet; ask your administrator")
    out = I.upsert_user(t, who["email"], name=who["name"] or (u or {}).get("name"), given=who["given"] or None, family=who["family"] or None,
                        source=(u or {}).get("source") or "sso", last_login=_now())
    I.on_join(t, out, idp["default_role"]); return out

# ---------------------------------------------------------------------------------------------------------------------
# SCIM 2.0 (RFC 7643 / 7644), Users

USER_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:User"
LIST_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:ListResponse"
PATCH_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:PatchOp"
ERR_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:Error"

class ScimError(Exception):
    def __init__(self, status: int, detail: str, scim_type: str | None = None): super().__init__(detail); self.status, self.detail, self.scim_type = status, detail, scim_type
    def body(self): return {"schemas": [ERR_SCHEMA], "status": str(self.status), "detail": self.detail, **({"scimType": self.scim_type} if self.scim_type else {})}

def _truthy(v) -> bool: return v if isinstance(v, bool) else str(v).strip().lower() in ("true", "1", "yes")

def to_scim(u: dict, base: str) -> dict:
    return {"schemas": [USER_SCHEMA], "id": u["id"], "externalId": u.get("external_id"), "userName": u["email"], "displayName": u.get("name") or u["email"],
            "name": {"givenName": u.get("given") or "", "familyName": u.get("family") or "", "formatted": u.get("name") or ""},
            "emails": [{"value": u["email"], "type": "work", "primary": True}], "active": bool(u["active"]),
            "meta": {"resourceType": "User", "created": _iso(u["created"]), "lastModified": _iso(u["updated"]), "location": f"{base}/Users/{u['id']}"}}
def _iso(ts): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts or 0))

def from_scim(body: dict) -> dict:
    email = body.get("userName") or next((e.get("value") for e in body.get("emails") or [] if e.get("primary")), None) or next((e.get("value") for e in body.get("emails") or []), None)
    if not email or "@" not in email: raise ScimError(400, "userName must be an email address", "invalidValue")
    n = body.get("name") or {}
    f = {"email": email.lower(), "given": n.get("givenName") or "", "family": n.get("familyName") or "", "external_id": body.get("externalId")}
    f["name"] = body.get("displayName") or n.get("formatted") or " ".join(x for x in (f["given"], f["family"]) if x)
    if "active" in body: f["active"] = _truthy(body["active"])
    return f

FILTER = re.compile(r'^\s*(userName|externalId|emails(?:\.value)?|id)\s+eq\s+"([^"]*)"\s*$', re.I)
def scim_list(I: Identity, tenant: str, base: str, flt: str | None, start: int = 1, count: int = 100) -> dict:
    us = I.users(tenant)
    if flt:
        m = FILTER.match(flt)
        if not m: raise ScimError(400, f"unsupported filter: {flt}", "invalidFilter")
        attr, val = m.group(1).lower(), m.group(2)
        key = {"username": "email", "externalid": "external_id", "emails": "email", "emails.value": "email", "id": "id"}[attr]
        us = [u for u in us if str(u.get(key) or "").lower() == val.lower()]
    page = us[max(start, 1) - 1: max(start, 1) - 1 + max(count, 0)]
    return {"schemas": [LIST_SCHEMA], "totalResults": len(us), "startIndex": max(start, 1), "itemsPerPage": len(page), "Resources": [to_scim(u, base) for u in page]}

def scim_create(I: Identity, tenant: str, body: dict) -> dict:
    f = from_scim(body)
    ex = I.user(tenant, email=f["email"])
    if ex and not ex["deleted"]: raise ScimError(409, f"{f['email']} already exists", "uniqueness")
    u = I.upsert_user(tenant, f.pop("email"), source="scim", active=f.pop("active", True), undelete=True, **f)
    I.on_join(tenant, u, next((i["default_role"] for i in I.idps(tenant)), "engineer")); return u

def scim_replace(I: Identity, tenant: str, uid: str, body: dict) -> dict:
    u = I.user(tenant, id=uid)
    if not u or u["deleted"]: raise ScimError(404, "no such user")
    f = from_scim(body); email = f.pop("email")
    if email != u["email"] and I.user(tenant, email=email): raise ScimError(409, f"{email} already exists", "uniqueness")
    return I.upsert_user(tenant, email, id=uid, active=f.pop("active", u["active"]), **f) if email == u["email"] else _rename(I, tenant, u, email, f)

def _rename(I, tenant, u, email, f):
    with I.db.connect() as c: I.db.exec(c, "UPDATE users SET email=?, updated=? WHERE tenant=? AND id=?", (email, _now(), tenant, u["id"])); c.commit()
    I._cache.pop((tenant, u["email"]), None)
    return I.upsert_user(tenant, email, active=f.pop("active", u["active"]), **f)

def scim_patch(I: Identity, tenant: str, uid: str, body: dict) -> dict:
    u = I.user(tenant, id=uid)
    if not u or u["deleted"]: raise ScimError(404, "no such user")
    cur = to_scim(u, "")
    for op in body.get("Operations") or []:
        kind = (op.get("op") or "").lower(); path = op.get("path"); val = op.get("value")
        if kind not in ("add", "replace", "remove"): raise ScimError(400, f"unsupported op {op.get('op')}", "invalidSyntax")
        if path is None:   # Okta/Entra: {"op": "replace", "value": {"active": false, "name.givenName": "x"}}
            if not isinstance(val, dict): raise ScimError(400, "value must be an object when path is absent", "invalidSyntax")
            for k, v in val.items(): _set(cur, k, v)
        elif kind == "remove": _set(cur, path, None)
        else: _set(cur, path, val)
    f = from_scim(cur); email = f.pop("email")
    if email != u["email"]: return _rename(I, tenant, u, email, f)
    return I.upsert_user(tenant, email, id=uid, active=f.pop("active", u["active"]), **f)

def _set(doc: dict, path: str, val):
    p = path.strip()
    if p.lower().startswith("emails"): doc["emails"] = [{"value": val if not isinstance(val, list) else (val[0] or {}).get("value"), "primary": True}] if val else doc.get("emails"); return
    if p.lower().startswith(USER_SCHEMA.lower() + ":"): p = p[len(USER_SCHEMA) + 1:]
    parts = p.split(".")
    canon = {"username": "userName", "displayname": "displayName", "externalid": "externalId", "active": "active", "name": "name", "givenname": "givenName", "familyname": "familyName", "formatted": "formatted"}
    parts = [canon.get(x.lower(), x) for x in parts]
    tgt = doc
    for k in parts[:-1]: tgt = tgt.setdefault(k, {})
    if val is None: tgt.pop(parts[-1], None)
    elif isinstance(val, dict) and isinstance(tgt.get(parts[-1]), dict): tgt[parts[-1]].update(val)
    else: tgt[parts[-1]] = val

SERVICE_PROVIDER = {"schemas": ["urn:ietf:params:scim:schemas:core:2.0:ServiceProviderConfig"], "documentationUri": "https://github.com/balakrishnen/Launch",
                    "patch": {"supported": True}, "bulk": {"supported": False, "maxOperations": 0, "maxPayloadSize": 0}, "filter": {"supported": True, "maxResults": 200},
                    "changePassword": {"supported": False}, "sort": {"supported": False}, "etag": {"supported": False},
                    "authenticationSchemes": [{"type": "oauthbearertoken", "name": "OAuth Bearer Token", "description": "Token created under Organization > Single sign-on", "primary": True}]}
RESOURCE_TYPES = {"schemas": [LIST_SCHEMA], "totalResults": 1, "Resources": [{"schemas": ["urn:ietf:params:scim:schemas:core:2.0:ResourceType"], "id": "User", "name": "User", "endpoint": "/Users", "schema": USER_SCHEMA}]}

def router(I: Identity, base_url: Callable[[Any], str]):
    """FastAPI router for /scim/v2. Every call needs `Authorization: Bearer <token>`; the token decides the organization."""
    from fastapi import APIRouter
    from fastapi.responses import JSONResponse, Response
    r = APIRouter(prefix="/scim/v2")
    J = lambda body, status=200: JSONResponse(body, status_code=status, media_type="application/scim+json")
    def tenant_of(req: Request) -> str:
        a = req.headers.get("authorization", "")
        t = I.scim_tenant(a[7:].strip()) if a.lower().startswith("bearer ") else None
        if not t: raise ScimError(401, "a valid SCIM bearer token is required")
        return t
    def wrap(fn):
        async def h(req: Request, uid: str | None = None):
            try:
                t = tenant_of(req); body = None
                if req.method in ("POST", "PUT", "PATCH"):
                    try: body = await req.json()
                    except Exception: raise ScimError(400, "body must be JSON", "invalidSyntax")
                out = fn(t, req, uid, body)
                return out if isinstance(out, Response) else J(*out) if isinstance(out, tuple) else J(out)
            except ScimError as e: return J(e.body(), e.status)
        return h
    B = lambda req: base_url(req).rstrip("/") + "/scim/v2"
    def lst(t, req, uid, body):
        q = req.query_params
        return scim_list(I, t, B(req), q.get("filter"), int(q.get("startIndex") or 1), min(int(q.get("count") or 100), 200))
    def get(t, req, uid, body):
        u = I.user(t, id=uid)
        if not u or u["deleted"]: raise ScimError(404, "no such user")
        return to_scim(u, B(req))
    def delete(t, req, uid, body):
        u = I.user(t, id=uid)
        if not u or u["deleted"]: raise ScimError(404, "no such user")
        I.set_deleted(t, uid); return Response(status_code=204)
    r.add_api_route("/Users", wrap(lst), methods=["GET"])
    r.add_api_route("/Users", wrap(lambda t, req, uid, b: (to_scim(scim_create(I, t, b), B(req)), 201)), methods=["POST"])
    r.add_api_route("/Users/{uid}", wrap(get), methods=["GET"])
    r.add_api_route("/Users/{uid}", wrap(lambda t, req, uid, b: to_scim(scim_replace(I, t, uid, b), B(req))), methods=["PUT"])
    r.add_api_route("/Users/{uid}", wrap(lambda t, req, uid, b: to_scim(scim_patch(I, t, uid, b), B(req))), methods=["PATCH"])
    r.add_api_route("/Users/{uid}", wrap(delete), methods=["DELETE"])
    r.add_api_route("/Groups", wrap(lambda t, req, uid, b: {"schemas": [LIST_SCHEMA], "totalResults": 0, "startIndex": 1, "itemsPerPage": 0, "Resources": []}), methods=["GET"])
    r.add_api_route("/ServiceProviderConfig", wrap(lambda t, req, uid, b: SERVICE_PROVIDER), methods=["GET"])
    r.add_api_route("/ResourceTypes", wrap(lambda t, req, uid, b: RESOURCE_TYPES), methods=["GET"])
    r.add_api_route("/Schemas", wrap(lambda t, req, uid, b: {"schemas": [LIST_SCHEMA], "totalResults": 1, "Resources": [{"id": USER_SCHEMA, "name": "User"}]}), methods=["GET"])
    return r
