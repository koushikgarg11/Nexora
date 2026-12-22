from conftest import auth_headers, register_and_login


def test_dataset_metadata_rbac_and_tenant_isolation(client):
    _, alice_token = register_and_login(client, "alice.ds@nexora.example.com", "Alice DS")
    bob, bob_token = register_and_login(client, "bob.ds@nexora.example.com", "Bob DS")
    _, eve_token = register_and_login(client, "eve.ds@nexora.example.com", "Eve Outsider")

    ws_id = client.post(
        "/api/v1/workspaces",
        json={"name": "Alice Analytics"},
        headers=auth_headers(alice_token),
    ).json()["id"]

    # Add Bob as viewer
    client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"email": bob["email"], "role": "viewer"},
        headers=auth_headers(alice_token),
    )

    # Viewer Bob cannot create dataset metadata
    bob_create = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets",
        json={"name": "Sales", "original_filename": "sales.csv", "file_format": "csv"},
        headers=auth_headers(bob_token),
    )
    assert bob_create.status_code == 403

    # Owner Alice creates dataset metadata
    created = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets",
        json={"name": "Q4 Sales", "original_filename": "q4_sales.csv", "file_format": "csv"},
        headers=auth_headers(alice_token),
    )
    assert created.status_code == 201
    ds_id = created.json()["id"]

    # Viewer Bob can read it, cannot delete it
    assert client.get(f"/api/v1/datasets/{ds_id}", headers=auth_headers(bob_token)).status_code == 200
    assert client.delete(f"/api/v1/datasets/{ds_id}", headers=auth_headers(bob_token)).status_code == 403

    # Outsider Eve cannot list, read, or delete it
    assert client.get(f"/api/v1/workspaces/{ws_id}/datasets", headers=auth_headers(eve_token)).status_code == 404
    assert client.get(f"/api/v1/datasets/{ds_id}", headers=auth_headers(eve_token)).status_code == 404
    assert client.delete(f"/api/v1/datasets/{ds_id}", headers=auth_headers(eve_token)).status_code == 404

    # Owner Alice deletes dataset (soft delete hides it)
    assert client.delete(f"/api/v1/datasets/{ds_id}", headers=auth_headers(alice_token)).status_code == 204
    assert client.get(f"/api/v1/datasets/{ds_id}", headers=auth_headers(alice_token)).status_code == 404
    assert client.get(f"/api/v1/workspaces/{ws_id}/datasets", headers=auth_headers(alice_token)).json()["total"] == 0
