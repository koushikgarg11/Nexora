from datetime import timedelta
from uuid import UUID

from sqlalchemy.orm import sessionmaker

from app.core.security import utc_now
from app.db.models import AutomationProposal
from conftest import auth_headers, register_and_login


def _seed_proposal(test_engine, ws_id: str, *, idem: str, expired: bool = False, action_type: str = "internal.create_notification") -> str:
    Session = sessionmaker(bind=test_engine)
    with Session() as db:
        prop = AutomationProposal(
            workspace_id=UUID(ws_id),
            title="Reorder alert SKU-1001",
            action_type=action_type,
            payload_json={"severity": "warning", "title": "Low stock SKU-1001", "body": "Stock 45 < threshold 60"},
            business_reason="Safety threshold breached.",
            expected_outcome="Notifies ops team.",
            required_permission="approver",
            risk_level="low",
            status="pending_approval",
            expires_at=utc_now() + (timedelta(days=-1) if expired else timedelta(days=5)),
            idempotency_key=idem,
        )
        db.add(prop)
        db.commit()
        return str(prop.id)


def test_hitl_approval_rejection_expiry_duplicate_and_rbac(client, test_engine):
    _, owner_tok = register_and_login(client, "owner.auto@nexora.example.com", "Owner Auto")
    viewer, viewer_tok = register_and_login(client, "viewer.auto@nexora.example.com", "Viewer Auto")
    _, eve_tok = register_and_login(client, "eve.auto@nexora.example.com", "Eve Auto")

    ws_id = client.post("/api/v1/workspaces", json={"name": "HITL WS"}, headers=auth_headers(owner_tok)).json()["id"]
    client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"email": viewer["email"], "role": "viewer"},
        headers=auth_headers(owner_tok),
    )

    p_approve = _seed_proposal(test_engine, ws_id, idem="idem-approve-1")
    p_reject = _seed_proposal(test_engine, ws_id, idem="idem-reject-2")
    p_expired = _seed_proposal(test_engine, ws_id, idem="idem-expired-3", expired=True)

    # Viewer cannot approve or reject (403); outsider gets 404
    assert client.post(f"/api/v1/proposals/{p_approve}/approve", json={}, headers=auth_headers(viewer_tok)).status_code == 403
    assert client.post(f"/api/v1/proposals/{p_approve}/approve", json={}, headers=auth_headers(eve_tok)).status_code == 404
    assert client.get(f"/api/v1/workspaces/{ws_id}/audit-logs", headers=auth_headers(viewer_tok)).status_code == 403

    # Owner approves -> executes exactly once & creates notification
    app_res = client.post(
        f"/api/v1/proposals/{p_approve}/approve",
        json={"rationale": "Verified inventory counts."},
        headers=auth_headers(owner_tok),
    )
    assert app_res.status_code == 200, app_res.text
    assert app_res.json()["status"] == "executed"
    assert app_res.json()["decision"]["decision"] == "approved"
    assert len(app_res.json()["executions"]) == 1
    assert app_res.json()["executions"][0]["status"] == "succeeded"

    # Duplicate approval/execution blocked (409)
    dup = client.post(f"/api/v1/proposals/{p_approve}/approve", json={}, headers=auth_headers(owner_tok))
    assert dup.status_code == 409

    # Notification exists and can be marked read
    notifs = client.get(f"/api/v1/workspaces/{ws_id}/notifications", headers=auth_headers(owner_tok)).json()["items"]
    assert len(notifs) == 1
    assert notifs[0]["title"] == "Low stock SKU-1001"
    assert client.post(f"/api/v1/notifications/{notifs[0]['id']}/read", headers=auth_headers(owner_tok)).status_code == 204

    # Rejection requires rationale and records immutable rejection without executing
    rej = client.post(
        f"/api/v1/proposals/{p_reject}/reject",
        json={"rationale": "Already ordered manually."},
        headers=auth_headers(owner_tok),
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"
    assert rej.json()["executions"] == []

    # Expired proposal cannot be approved
    exp = client.post(f"/api/v1/proposals/{p_expired}/approve", json={}, headers=auth_headers(owner_tok))
    assert exp.status_code == 400
    assert exp.json()["error"]["code"] == "PROPOSAL_EXPIRED"

    # Audit log captures approval, execution, rejection, and expiry
    logs = client.get(f"/api/v1/workspaces/{ws_id}/audit-logs", headers=auth_headers(owner_tok)).json()["items"]
    actions = {l["action"] for l in logs}
    assert {"proposal.approved", "execution.succeeded", "proposal.rejected", "proposal.expired"}.issubset(actions)
