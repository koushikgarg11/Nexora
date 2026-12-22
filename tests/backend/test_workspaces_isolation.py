from conftest import auth_headers, register_and_login


def test_workspace_crud_and_cross_user_isolation(client):
    _, alice_token = register_and_login(client, "alice.ws@nexora.example.com", "Alice WS")
    bob, bob_token = register_and_login(client, "bob.ws@nexora.example.com", "Bob WS")

    # Alice creates a workspace
    ws_res = client.post(
        "/api/v1/workspaces",
        json={"name": "Alice Retail", "industry": "Retail"},
        headers=auth_headers(alice_token),
    )
    assert ws_res.status_code == 201
    ws_id = ws_res.json()["id"]
    assert ws_res.json()["role"] == "owner"

    # Bob cannot see or mutate Alice's workspace
    assert client.get("/api/v1/workspaces", headers=auth_headers(bob_token)).json()["total"] == 0
    assert client.get(f"/api/v1/workspaces/{ws_id}", headers=auth_headers(bob_token)).status_code == 404
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws_id}",
            json={"name": "Hacked"},
            headers=auth_headers(bob_token),
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/workspaces/{ws_id}", headers=auth_headers(bob_token)).status_code == 404

    # Alice adds Bob as viewer; Bob can read but NOT update or delete
    add_res = client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"email": bob["email"], "role": "viewer"},
        headers=auth_headers(alice_token),
    )
    assert add_res.status_code == 201
    assert client.get(f"/api/v1/workspaces/{ws_id}", headers=auth_headers(bob_token)).status_code == 200
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws_id}",
            json={"name": "Viewer Edit"},
            headers=auth_headers(bob_token),
        ).status_code
        == 403
    )

    # Alice cannot remove herself as the sole owner
    members = client.get(f"/api/v1/workspaces/{ws_id}/members", headers=auth_headers(alice_token)).json()["items"]
    alice_member = next(m for m in members if m["email"] == "alice.ws@nexora.example.com")
    rem_owner = client.delete(
        f"/api/v1/workspaces/{ws_id}/members/{alice_member['id']}",
        headers=auth_headers(alice_token),
    )
    assert rem_owner.status_code == 400
    assert rem_owner.json()["error"]["code"] == "LAST_OWNER"
