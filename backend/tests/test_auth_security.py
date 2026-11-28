"""Session cookie attributes, JWT handling, password hashing, secret encryption."""
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app import security
from app.config import settings
from tests.conftest import register

CREDS = {"email": "sec@example.com", "password": "password123"}


def _set_cookie_header(resp) -> str:
    return resp.headers["set-cookie"]


def _flags(header: str) -> dict:
    parts = [p.strip() for p in header.split(";")]
    flags = {"value": parts[0].split("=", 1)[1]}
    for p in parts[1:]:
        k, _, v = p.partition("=")
        flags[k.lower()] = v or True
    return flags


def _token(sub="1", secret=None, exp_delta=timedelta(days=1), alg="HS256", **extra):
    now = datetime.now(timezone.utc)
    payload = {"sub": sub, "iat": now, "exp": now + exp_delta, **extra}
    return jwt.encode(payload, secret or settings.secret_key, algorithm=alg)


# ----------------------------------------------------------------- cookie attributes
def test_session_cookie_attributes_in_dev_config(client):
    r = client.post("/api/auth/register", json={"name": "Sec", **CREDS})
    flags = _flags(_set_cookie_header(r))
    assert flags["httponly"] is True
    assert flags["samesite"].lower() == "lax"
    assert flags["max-age"] == str(30 * 86400) == "2592000"
    assert flags["path"] == "/"
    assert "secure" not in flags  # COOKIE_SECURE is off in dev / tests
    assert "domain" not in flags


def test_session_cookie_is_secure_when_configured_for_production(client, monkeypatch):
    monkeypatch.setattr(settings, "cookie_secure", True)
    r = client.post("/api/auth/register", json={"name": "Sec", **CREDS})
    flags = _flags(_set_cookie_header(r))
    assert flags["secure"] is True and flags["httponly"] is True and flags["samesite"].lower() == "lax"
    r = client.post("/api/auth/login", json=CREDS)
    assert _flags(_set_cookie_header(r))["secure"] is True


def test_login_sets_a_fresh_cookie_with_the_same_attributes(client):
    register(client, email=CREDS["email"])
    r = client.post("/api/auth/login", json=CREDS)
    flags = _flags(_set_cookie_header(r))
    assert flags["max-age"] == "2592000" and flags["httponly"] is True
    assert security.decode_session_token(flags["value"]) == r.json()["id"]


def test_logout_expires_the_cookie_and_is_idempotent(client):
    register(client, email=CREDS["email"])
    r = client.post("/api/auth/logout")
    assert r.status_code == 204
    flags = _flags(_set_cookie_header(r))
    assert flags["max-age"] == "0" and flags["path"] == "/"
    assert client.post("/api/auth/logout").status_code == 204  # no session needed
    assert client.get("/api/me").status_code == 401


def test_token_lifetime_is_thirty_days():
    payload = jwt.decode(security.create_session_token(7), settings.secret_key, algorithms=["HS256"])
    assert payload["sub"] == "7"
    assert payload["exp"] - payload["iat"] == 30 * 86400


# ----------------------------------------------------------------- registration / login rules
def test_register_login_logout_flow(client):
    me = register(client, email=CREDS["email"])
    assert client.get("/api/me").json()["id"] == me["id"]
    client.post("/api/auth/logout")
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/auth/login", json=CREDS).status_code == 200
    assert client.get("/api/me").json()["id"] == me["id"]


@pytest.mark.parametrize("email", ["sec@example.com", "SEC@EXAMPLE.COM", "  Sec@Example.com  "])
def test_duplicate_email_is_rejected_case_insensitively(client, email):
    register(client, email=CREDS["email"])
    r = client.post("/api/auth/register", json={"name": "x", "email": email, "password": "password123"})
    assert r.status_code == 409 and r.json()["detail"] == "email_taken"


def test_wrong_password_and_unknown_email_look_identical(client):
    register(client, email=CREDS["email"])
    bad_pw = client.post("/api/auth/login", json={**CREDS, "password": "not-the-password"})
    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "password123"})
    assert bad_pw.status_code == unknown.status_code == 401
    assert bad_pw.json() == unknown.json() == {"detail": "invalid_credentials"}
    assert "set-cookie" not in bad_pw.headers


def test_google_only_account_cannot_log_in_with_a_password(client, monkeypatch):
    from app.services import google_auth

    monkeypatch.setattr(
        google_auth, "verify_google_credential",
        lambda c: {"sub": "g-77", "email": "g@example.com", "name": "G", "email_verified": True},
    )
    assert client.post("/api/auth/google", json={"credential": "x" * 20}).status_code == 200
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"email": "g@example.com", "password": "anything-at-all"})
    assert r.status_code == 401 and r.json()["detail"] == "invalid_credentials"


def test_google_login_edge_cases(client, monkeypatch):
    from app.services import google_auth

    monkeypatch.setattr(settings, "google_client_id", "")
    r = client.post("/api/auth/google", json={"credential": "x" * 20})
    assert r.status_code == 400 and r.json()["detail"] == "google_not_configured"
    assert client.get("/api/auth/config").json() == {"google_client_id": None}
    monkeypatch.setattr(settings, "google_client_id", "cid.apps.googleusercontent.com")

    for claims in (
        {"sub": "s", "email": "u@example.com", "email_verified": False},  # unverified email
        {"sub": "", "email": "u@example.com"},  # no subject
        {"sub": "s", "email": ""},  # no email
    ):
        monkeypatch.setattr(google_auth, "verify_google_credential", lambda c, claims=claims: claims)
        r = client.post("/api/auth/google", json={"credential": "x" * 20})
        assert r.status_code == 401 and r.json()["detail"] == "invalid_google_token", claims
    assert client.post("/api/auth/google", json={"credential": "short"}).status_code == 422

    # a name-less Google profile falls back to the e-mail local part
    monkeypatch.setattr(google_auth, "verify_google_credential", lambda c: {"sub": "s9", "email": "noname@example.com"})
    assert client.post("/api/auth/google", json={"credential": "x" * 20}).json()["name"] == "noname"


# ----------------------------------------------------------------- bad / expired / forged tokens
def _assert_rejected(client, token):
    client.cookies.clear()
    client.cookies.set(security.COOKIE_NAME, token)
    r = client.get("/api/me")
    assert r.status_code == 401 and r.json() == {"detail": "not_authenticated"}


def test_expired_token_is_rejected(client):
    me = register(client, email=CREDS["email"])
    _assert_rejected(client, _token(sub=str(me["id"]), exp_delta=timedelta(seconds=-5)))


def test_token_just_before_expiry_still_works(client):
    me = register(client, email=CREDS["email"])
    client.cookies.clear()
    client.cookies.set(security.COOKIE_NAME, _token(sub=str(me["id"]), exp_delta=timedelta(minutes=1)))
    assert client.get("/api/me").status_code == 200


def test_tampered_signature_is_rejected(client):
    me = register(client, email=CREDS["email"])
    good = _token(sub=str(me["id"]))
    head, payload, sig = good.split(".")
    flipped = ("A" if sig[0] != "A" else "B") + sig[1:]
    _assert_rejected(client, f"{head}.{payload}.{flipped}")


def test_tampered_payload_is_rejected(client):
    me = register(client, email=CREDS["email"])
    head, _payload, sig = _token(sub=str(me["id"])).split(".")
    other_payload = _token(sub="999999").split(".")[1]
    _assert_rejected(client, f"{head}.{other_payload}.{sig}")


def test_token_signed_with_another_secret_is_rejected(client):
    me = register(client, email=CREDS["email"])
    _assert_rejected(client, _token(sub=str(me["id"]), secret="x" * 40))


def test_unsigned_alg_none_token_is_rejected(client):
    me = register(client, email=CREDS["email"])
    forged = jwt.encode({"sub": str(me["id"]), "exp": datetime.now(timezone.utc) + timedelta(days=1)}, key=None, algorithm="none")
    _assert_rejected(client, forged)


@pytest.mark.parametrize("sub", ["not-a-number", "", "-1", "0", "99999999"])
def test_token_with_a_bogus_or_unknown_subject_is_rejected(client, sub):
    register(client, email=CREDS["email"])
    _assert_rejected(client, _token(sub=sub))


def test_token_without_subject_is_rejected(client):
    register(client, email=CREDS["email"])
    now = datetime.now(timezone.utc)
    _assert_rejected(client, jwt.encode({"exp": now + timedelta(days=1)}, settings.secret_key, algorithm="HS256"))


@pytest.mark.parametrize("garbage", ["", "abc", "a.b.c", "Bearer xyz"])
def test_garbage_cookies_are_rejected(client, garbage):
    register(client, email=CREDS["email"])
    client.cookies.clear()
    client.headers["cookie"] = f"{security.COOKIE_NAME}={garbage}"
    assert client.get("/api/me").status_code == 401
    client.headers.pop("cookie")


def test_token_of_a_deleted_user_is_rejected(client):
    me = register(client, email=CREDS["email"])
    token = _token(sub=str(me["id"]))
    assert client.delete("/api/me").status_code == 204
    _assert_rejected(client, token)


def test_authorization_header_is_not_a_session(client):
    me = register(client, email=CREDS["email"])
    token = _token(sub=str(me["id"]))
    client.cookies.clear()
    assert client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


# ----------------------------------------------------------------- primitives
def test_password_hashing_roundtrip():
    h = security.hash_password("correct horse battery")
    assert h != "correct horse battery" and h.startswith("$argon2")
    assert security.hash_password("correct horse battery") != h  # salted
    assert security.verify_password("correct horse battery", h) is True
    assert security.verify_password("wrong", h) is False
    assert security.verify_password("anything", None) is False
    assert security.verify_password("anything", "") is False
    assert security.verify_password("anything", "not-a-hash") is False


def test_secret_encryption_roundtrip_and_tamper_detection():
    enc = security.encrypt_secret("fake-placeholder-key-0000")
    assert "fake-placeholder" not in enc and security.decrypt_secret(enc) == "fake-placeholder-key-0000"
    assert security.encrypt_secret("x") != security.encrypt_secret("x")  # random IV
    assert security.decrypt_secret(None) is None and security.decrypt_secret("") is None
    assert security.decrypt_secret(enc[:-4] + "AAAA") is None
    assert security.decrypt_secret("garbage") is None


def test_secrets_do_not_decrypt_under_a_different_secret_key(monkeypatch):
    enc = security.encrypt_secret("fake-placeholder-key-0000")
    monkeypatch.setattr(settings, "secret_key", "a-completely-different-secret-key-value")
    assert security.decrypt_secret(enc) is None  # rotating SECRET_KEY invalidates stored keys, as documented
