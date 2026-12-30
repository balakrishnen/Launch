"""SSO (OIDC + PKCE against a fake IdP with real RS256 signatures) and SCIM 2.0 provisioning, end to end through the web app."""
import base64, hashlib, json, time, urllib.parse
import jwt, pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sethread.web.server import create_app

ISS = "https://idp.example.com"

class FakeIdP:
    def __init__(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key())); jwk.update(kid="k1", use="sig", alg="RS256")
        self.jwks = {"keys": [jwk]}; self.codes = {}; self.claims = {}
    def fetch(self, method, url, data=None, headers=None):
        if url.endswith("/.well-known/openid-configuration"):
            return {"issuer": ISS, "authorization_endpoint": ISS + "/authorize", "token_endpoint": ISS + "/token", "jwks_uri": ISS + "/jwks"}
        if url == ISS + "/jwks": return self.jwks
        if url == ISS + "/token":
            c = self.codes.pop(data["code"])
            assert data["client_secret"] == "s3cret" and data["redirect_uri"].endswith("/api/sso/callback")
            assert base64.urlsafe_b64encode(hashlib.sha256(data["code_verifier"].encode()).digest()).decode().rstrip("=") == c["challenge"]
            now = int(time.time())
            claims = {"iss": ISS, "aud": "launch-app", "sub": "00u1", "iat": now, "exp": now + 300, "nonce": c["nonce"], "email": "maya@acme.com", "name": "Maya Torres", **self.claims}
            return {"id_token": jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": "k1"}), "access_token": "x"}
        raise AssertionError(url)
    def authorize(self, url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        assert q["code_challenge_method"] == "S256" and q["client_id"] == "launch-app"
        self.codes["c1"] = {"challenge": q["code_challenge"], "nonce": q["nonce"]}; return q["state"]

@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("SETHREAD_INVITE", "twinmo"); monkeypatch.setenv("SETHREAD_SECRET", "test")
    import os, uuid
    pg = os.environ.get("LAUNCH_TEST_PG")
    if pg:   # fresh identity tables so domain claims from earlier runs do not collide
        from sethread.dbstore import DB
        with DB(pg).connect() as c:
            for t in ("idps", "users", "scim_tokens"): c.execute(f"DROP TABLE IF EXISTS {t}")
            c.commit()
    app = create_app(data_root=str(tmp_path), database_url=pg, tenant="t" + uuid.uuid4().hex[:6]); idp = FakeIdP(); app.state.oidc.fetch = idp.fetch
    c = TestClient(app, follow_redirects=False)
    c.post("/api/login", json={"email": "bala@twinmo.ai", "invite": "twinmo"})   # bootstrap admin
    r = c.post("/api/admin/identity/idp", json={"name": "Okta", "issuer": ISS, "client_id": "launch-app", "client_secret": "s3cret", "domains": ["acme.com"], "enforce": True})
    assert r.status_code == 200, r.text
    assert r.json()["client_secret"] == "••••••"
    return app, c, idp

def sso(app, idp, claims=None):
    u = TestClient(app, follow_redirects=False); idp.claims = claims or {}
    r = u.post("/api/login", json={"email": "maya@acme.com"}); assert r.json()["sso"] is True
    r = u.get(r.json()["url"]); assert r.status_code == 302
    state = idp.authorize(r.headers["location"])
    return u, u.get(f"/api/sso/callback?code=c1&state={state}")

def test_oidc_sign_in_creates_user_and_session(env):
    app, admin, idp = env
    u, r = sso(app, idp)
    assert r.status_code == 302 and r.headers["location"] == "/app/", r.text
    assert u.get("/api/me").json()["user"] == "maya@acme.com"
    people = {p["email"]: p for p in admin.get("/api/admin/identity").json()["users"]}
    assert people["maya@acme.com"]["source"] == "sso" and people["maya@acme.com"]["name"] == "Maya Torres"
    members = {m["email"]: m["role"] for m in admin.get("/api/org").json()["members"]}   # one list of people, roles kept there
    assert members == {"bala@twinmo.ai": "admin", "maya@acme.com": "engineer"}
    assert u.get("/api/admin/identity").status_code == 403

def test_enforced_domain_cannot_use_invite_code(env):
    app, _, _ = env
    r = TestClient(app).post("/api/login", json={"email": "maya@acme.com", "invite": "twinmo"})
    assert r.json().get("sso") is True and "user" not in r.json()

def test_bad_nonce_wrong_domain_and_tampered_state_fail(env):
    app, _, idp = env
    assert sso(app, idp, {"nonce": "evil"})[1].status_code == 400
    assert sso(app, idp, {"email": "eve@other.com"})[1].status_code == 400
    u = TestClient(app, follow_redirects=False); r = u.get("/api/sso/start?idp=okta"); idp.authorize(r.headers["location"])
    assert u.get("/api/sso/callback?code=c1&state=forged").status_code == 400

def test_signature_from_another_key_is_rejected(env):
    app, _, idp = env
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048); good = idp.key
    real = idp.fetch
    def swap(method, url, data=None, headers=None):
        if url == ISS + "/token": idp.key = other
        try: return real(method, url, data, headers)
        finally: idp.key = good
    idp_fetch = app.state.oidc.fetch; app.state.oidc.fetch = swap
    try: assert sso(app, idp)[1].status_code == 400
    finally: app.state.oidc.fetch = idp_fetch

def test_scim_provision_deactivate_locks_out(env):
    app, admin, idp = env
    tok = admin.post("/api/admin/identity/scim_token", json={"label": "okta"}).json()["token"]
    s = TestClient(app); H = {"Authorization": f"Bearer {tok}"}
    assert s.get("/scim/v2/Users", headers={"Authorization": "Bearer nope"}).status_code == 401
    r = s.post("/scim/v2/Users", headers=H, json={"schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"], "userName": "maya@acme.com", "externalId": "00u1",
                                                  "name": {"givenName": "Maya", "familyName": "Torres"}, "active": True})
    assert r.status_code == 201 and r.headers["content-type"].startswith("application/scim+json"); uid = r.json()["id"]
    assert s.post("/scim/v2/Users", headers=H, json={"userName": "maya@acme.com"}).status_code == 409
    f = s.get('/scim/v2/Users?filter=userName eq "maya@acme.com"', headers=H).json(); assert f["totalResults"] == 1 and f["Resources"][0]["name"]["givenName"] == "Maya"
    # signs in through SSO, then Okta deactivates her (Okta's PATCH shape); her session stops working at once
    u, r = sso(app, idp); assert u.get("/api/projects").status_code == 200
    r = s.patch(f"/scim/v2/Users/{uid}", headers=H, json={"schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"], "Operations": [{"op": "replace", "value": {"active": False}}]})
    assert r.status_code == 200 and r.json()["active"] is False
    assert u.get("/api/projects").status_code == 401   # existing session locked out
    assert sso(app, idp)[1].status_code == 403
    # Entra's PATCH shape: path + string boolean, then delete
    r = s.patch(f"/scim/v2/Users/{uid}", headers=H, json={"Operations": [{"op": "Replace", "path": "active", "value": "True"}, {"op": "replace", "path": "name.familyName", "value": "Torres-Lee"}]})
    assert r.json()["active"] is True and r.json()["name"]["familyName"] == "Torres-Lee"
    assert s.delete(f"/scim/v2/Users/{uid}", headers=H).status_code == 204
    assert s.get(f"/scim/v2/Users/{uid}", headers=H).status_code == 404
    assert s.get("/scim/v2/ServiceProviderConfig", headers=H).json()["patch"]["supported"] is True

def test_non_admin_cannot_configure(env):
    app, admin, _ = env
    other = TestClient(app); other.post("/api/login", json={"email": "sam@twinmo.ai", "invite": "twinmo"})
    assert other.get("/api/admin/identity").status_code == 403
