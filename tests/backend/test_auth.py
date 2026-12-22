from conftest import auth_headers, register_and_login


def test_register_login_me_and_duplicate_email(client):
    user, token = register_and_login(client, "alice@nexora.example.com", "Alice Owner")
    assert user["email"] == "alice@nexora.example.com"
    assert "password_hash" not in user

    dup = client.post(
        "/api/v1/auth/register",
        json={"email": "ALICE@nexora.example.com", "full_name": "Alice Dup", "password": "StrongPass!2026"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_EXISTS"

    me = client.get("/api/v1/auth/me", headers=auth_headers(token))
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]

    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@nexora.example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "INVALID_CREDENTIALS"

    good_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@nexora.example.com", "password": "StrongPass!2026"},
    )
    assert good_login.status_code == 200
    assert "nexora_refresh" in good_login.cookies


def test_unauthenticated_and_invalid_token_rejected(client):
    res1 = client.get("/api/v1/auth/me")
    assert res1.status_code == 401
    assert res1.json()["error"]["code"] == "UNAUTHENTICATED"

    res2 = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert res2.status_code == 401
    assert res2.json()["error"]["code"] == "INVALID_TOKEN"


def test_refresh_token_rotation_and_reuse_revokes_family(client):
    register_and_login(client, "rotator@nexora.example.com", "Rotator User")
    old_cookie = client.cookies.get("nexora_refresh")
    assert old_cookie is not None

    # First refresh rotates the cookie
    r1 = client.post("/api/v1/auth/refresh")
    assert r1.status_code == 200
    assert "access_token" in r1.json()
    new_cookie = client.cookies.get("nexora_refresh")
    assert new_cookie is not None and new_cookie != old_cookie

    # Replaying the old revoked cookie must fail AND revoke the family
    client.cookies.set("nexora_refresh", old_cookie)
    reused = client.post("/api/v1/auth/refresh")
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "REFRESH_REUSED"

    # Even the rotated token from that same family is now revoked
    client.cookies.set("nexora_refresh", new_cookie)
    after_revoke = client.post("/api/v1/auth/refresh")
    assert after_revoke.status_code == 401
    assert after_revoke.json()["error"]["code"] == "REFRESH_REUSED"


def test_logout_revokes_session(client):
    register_and_login(client, "logout@nexora.example.com", "Logout User")
    old_cookie = client.cookies.get("nexora_refresh")
    res = client.post("/api/v1/auth/logout")
    assert res.status_code == 204

    client.cookies.set("nexora_refresh", old_cookie)
    after = client.post("/api/v1/auth/refresh")
    assert after.status_code == 401
