"""Tests for the fixed agent registry and workspace-scoped task/result history."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.orchestrator.task_service import finish_task, start_task
from app.provider_gateway.response_validation import ValidationResult
from app.provider_gateway.result_broker import store_result


def test_agent_registry_is_authenticated_and_does_not_expose_prompts(
    client: TestClient, app
) -> None:
    response = client.get("/api/v1/agents")
    assert response.status_code == 200
    items = response.json()["items"]
    assert {item["name"] for item in items} == {
        "architecture_analysis",
        "security_analysis",
    }
    assert all("system_prompt" not in item for item in items)

    with TestClient(app) as unauthenticated:
        assert unauthenticated.get("/api/v1/agents").status_code == 401


def test_task_history_is_workspace_scoped_and_metadata_only(
    client: TestClient, app, workspace: dict
) -> None:
    session = app.state.db.session_factory()
    run = start_task(
        session,
        workspace_id=workspace["id"],
        approval_id="approval-example",
        agent="security_analysis",
        task="security review",
        provider="groq",
        model="test-model",
        payload_hash="a" * 64,
    )
    finish_task(session, run, status="blocked", error_code="external_egress_disabled")
    session.commit()
    session.close()

    response = client.get(f"/api/v1/workspaces/{workspace['id']}/tasks")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["status"] == "blocked"
    assert body["items"][0]["error_code"] == "external_egress_disabled"
    assert "text" not in body["items"][0]

    missing = client.get("/api/v1/workspaces/00000000-0000-0000-0000-000000000000/tasks")
    assert missing.status_code == 404


def test_result_index_lists_metadata_without_content(
    client: TestClient, app, workspace: dict
) -> None:
    session = app.state.db.session_factory()
    run = start_task(
        session,
        workspace_id=workspace["id"],
        approval_id="approval-result",
        agent="architecture_analysis",
        task="architecture review",
        provider="groq",
        model="test-model",
        payload_hash="b" * 64,
    )
    validation = ValidationResult(status="suggested", notes=("requires_local_review",))
    result_id = store_result(
        blobs=app.state.blobs,
        workspace_id=workspace["id"],
        task="architecture review",
        agent="architecture_analysis",
        provider="groq",
        model="test-model",
        payload_hash="b" * 64,
        text="Synthetic response stored only in the encrypted blob.",
        validation=validation,
        source_refs=[],
    )
    finish_task(
        session,
        run,
        status="completed",
        result_id=result_id,
        result_status="suggested",
    )
    session.commit()
    session.close()

    response = client.get(f"/api/v1/workspaces/{workspace['id']}/results")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["result_id"] == result_id
    assert item["task"] == "architecture review"
    assert item["status"] == "suggested"
    assert "text" not in item
    assert "Synthetic response stored only in the encrypted blob." not in response.text


def test_result_restore_only_payload_tokens_and_unsupported_stays_masked(
    client: TestClient, app, workspace: dict
) -> None:
    from app.privacy_engine.contracts import Category
    from app.privacy_engine.tokenmap import TokenVault

    token_vault = TokenVault.open(workspace["id"], blobs=app.state.blobs)
    with token_vault.transaction():
        email_token = token_vault.token_for(Category.EMAIL, "alice@example.test")
        not_in_payload = token_vault.token_for(Category.PERSON, "Asha Verma")
        token_vault.save()

    result_id = store_result(
        blobs=app.state.blobs,
        workspace_id=workspace["id"],
        task="review",
        agent="architecture_analysis",
        provider="groq",
        model="test-model",
        payload_hash="c" * 64,
        text=f"Contact {email_token}; unrelated {not_in_payload}.",
        validation=ValidationResult(status="suggested", notes=("requires_local_review",)),
        source_refs=[],
        payload_tokens=[email_token],
    )
    restored = client.get(
        f"/api/v1/workspaces/{workspace['id']}/results/{result_id}?restore=true"
    )
    assert restored.status_code == 200, restored.text
    body = restored.json()
    assert body["restored_text"] == f"Contact alice@example.test; unrelated {not_in_payload}."
    assert body["restored_count"] == 1
    assert body["unresolved_count"] == 1
    # Restoration exists only in this authenticated response; encrypted result
    # storage continues to hold the tokenized text and audit remains metadata-only.
    from app.provider_gateway.result_broker import read_result

    stored = read_result(blobs=app.state.blobs, workspace_id=workspace["id"], result_id=result_id)
    assert "alice@example.test" not in stored["text"]
    db_bytes = app.state.settings.database_path.read_bytes()
    assert b"alice@example.test" not in db_bytes
    audit = client.get("/api/v1/audit/events").text
    assert "alice@example.test" not in audit

    unsupported_id = store_result(
        blobs=app.state.blobs,
        workspace_id=workspace["id"],
        task="review",
        agent="architecture_analysis",
        provider="groq",
        model="test-model",
        payload_hash="d" * 64,
        text=f"Contact {email_token}.",
        validation=ValidationResult(status="unsupported", leak_categories=("api_key",)),
        source_refs=[],
        payload_tokens=[email_token],
    )
    unsupported = client.get(
        f"/api/v1/workspaces/{workspace['id']}/results/{unsupported_id}?restore=true"
    )
    assert unsupported.status_code == 200
    assert unsupported.json()["restored_text"] is None
    assert unsupported.json()["text"] == f"Contact {email_token}."
    assert unsupported.json()["restored_count"] == 0


def test_result_restore_leaves_altered_and_unknown_tokens_as_is(
    client: TestClient, app, workspace: dict
) -> None:
    from app.privacy_engine.contracts import Category
    from app.privacy_engine.tokenmap import TokenVault

    token_vault = TokenVault.open(workspace["id"], blobs=app.state.blobs)
    with token_vault.transaction():
        email_token = token_vault.token_for(Category.EMAIL, "alice@example.test")
        token_vault.save()
    # An altered token (same shape, different hex) and an unknown one stay as-is.
    altered = "[[AEGIS:TOKEN:" + "b" * 32 + "]]"
    result_id = store_result(
        blobs=app.state.blobs,
        workspace_id=workspace["id"],
        task="review",
        agent="architecture_analysis",
        provider="groq",
        model="test-model",
        payload_hash="e" * 64,
        text=f"Contact {email_token}; altered {altered}.",
        validation=ValidationResult(status="suggested", notes=("requires_local_review",)),
        source_refs=[],
        payload_tokens=[email_token, altered],
    )
    body = client.get(
        f"/api/v1/workspaces/{workspace['id']}/results/{result_id}?restore=true"
    ).json()
    assert body["restored_text"] == f"Contact alice@example.test; altered {altered}."
    assert body["restored_count"] == 1
    assert body["unresolved_count"] == 1


def test_result_restore_requires_the_access_token(app, workspace) -> None:
    with TestClient(app) as unauthenticated:
        response = unauthenticated.get(
            f"/api/v1/workspaces/{workspace['id']}/results/does-not-matter?restore=true"
        )
    assert response.status_code == 401


def test_task_and_result_routes_require_token(app, workspace) -> None:
    with TestClient(app) as unauthenticated:
        assert (
            unauthenticated.get(f"/api/v1/workspaces/{workspace['id']}/tasks").status_code
            == 401
        )
        assert (
            unauthenticated.get(f"/api/v1/workspaces/{workspace['id']}/results").status_code
            == 401
        )
