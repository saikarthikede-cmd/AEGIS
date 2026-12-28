"""Local semantic search and context assembly endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.dependencies import BlobFactoryDep, SessionDep, SettingsDep, require_token
from app.core.exceptions import AegisError
from app.document_engine.schemas import (
    ContextRequest,
    ContextResponse,
    IndexBuildOut,
    ModelStatusOut,
    SearchHitOut,
    SearchRequest,
    SearchResponse,
)
from app.local_intelligence.context import assemble_context
from app.local_intelligence.contracts import IndexIntegrityError, ModelUnavailableError
from app.local_intelligence.embeddings import (
    DEFAULT_DIMENSION,
    DEFAULT_MODEL,
    FastEmbedProvider,
    get_cached_embedder,
)
from app.local_intelligence.model_provisioning import verify_model_snapshot
from app.local_intelligence.service import build_workspace_index, search_workspace
from app.workspace import service as workspace_service

router = APIRouter(
    prefix="/workspaces/{workspace_id}/intelligence",
    tags=["local-intelligence"],
    dependencies=[Depends(require_token)],
)


def _service_unavailable(code: str, message: str) -> AegisError:
    error = AegisError(message)
    error.code = code
    error.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return error


def _embedder(settings: SettingsDep) -> FastEmbedProvider:
    try:
        if settings.mock_embeddings:
            from app.local_intelligence.test_embeddings import DeterministicTestEmbedder

            return DeterministicTestEmbedder()  # type: ignore[return-value]
        return get_cached_embedder(
            settings.effective_embedding_cache,
            model_name=settings.embedding_model,
        )
    except ModelUnavailableError as exc:
        raise _service_unavailable(
            "embedding_model_unavailable",
            "Local embedding model is not available. Provision it explicitly to enable search.",
        ) from exc
    except ValueError as exc:
        raise _service_unavailable(
            "embedding_model_unavailable",
            "Local embedding model is missing or failed integrity checks. Re-provision it.",
        ) from exc


@router.get("/model", response_model=ModelStatusOut)
def model_status(settings: SettingsDep) -> ModelStatusOut:
    try:
        verify_model_snapshot(settings.effective_embedding_cache)
        available = settings.embedding_model == DEFAULT_MODEL
    except ValueError:
        available = False
    return ModelStatusOut(
        available=available,
        model_name=settings.embedding_model,
        dimension=DEFAULT_DIMENSION if settings.embedding_model == DEFAULT_MODEL else 0,
    )


@router.post("/index", response_model=IndexBuildOut)
def index_workspace(
    workspace_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
    settings: SettingsDep,
) -> IndexBuildOut:
    # Resolve the workspace first: an unknown/invalid id is a 404, and no blob
    # path is ever constructed from an unvalidated path parameter.
    workspace_service.get_workspace(session, workspace_id)
    embedder = _embedder(settings)
    result = build_workspace_index(
        session,
        workspace_id,
        blobs=blobs,
        embedder=embedder,
    )
    return IndexBuildOut.model_validate(result)


def _index_conflict(exc: IndexIntegrityError) -> AegisError:
    error = AegisError("Workspace index is unavailable or out of date; rebuild it.")
    error.code = "workspace_index_unavailable"
    error.status_code = status.HTTP_409_CONFLICT
    return error


@router.post("/search", response_model=SearchResponse)
def semantic_search(
    workspace_id: str,
    payload: SearchRequest,
    session: SessionDep,
    blobs: BlobFactoryDep,
    settings: SettingsDep,
) -> SearchResponse:
    workspace_service.get_workspace(session, workspace_id)
    embedder = _embedder(settings)
    try:
        hits = search_workspace(
            session,
            workspace_id,
            payload.query,
            blobs=blobs,
            embedder=embedder,
            limit=payload.limit,
        )
    except IndexIntegrityError as exc:
        raise _index_conflict(exc) from exc
    return SearchResponse(
        query=payload.query,
        hits=[SearchHitOut.model_validate(hit.__dict__) for hit in hits],
    )


@router.post("/context", response_model=ContextResponse)
def build_context(
    workspace_id: str,
    payload: ContextRequest,
    session: SessionDep,
    blobs: BlobFactoryDep,
    settings: SettingsDep,
) -> ContextResponse:
    workspace_service.get_workspace(session, workspace_id)
    embedder = _embedder(settings)
    try:
        hits = search_workspace(
            session,
            workspace_id,
            payload.query,
            blobs=blobs,
            embedder=embedder,
            limit=payload.limit,
        )
    except IndexIntegrityError as exc:
        raise _index_conflict(exc) from exc
    package = assemble_context(hits, embedder=embedder, max_tokens=payload.max_tokens)
    return ContextResponse(
        query=payload.query,
        text=package.text,
        estimated_tokens=package.estimated_tokens,
        source_refs=list(package.source_refs),
        included_chunk_ids=list(package.included_chunk_ids),
        excluded_chunk_ids=list(package.excluded_chunk_ids),
    )
