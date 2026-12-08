"""API endpoints for Calculator, Web Search, PDF/Document Reader, and RAG."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import require_owner
from app.database.session import get_db
from app.models.entities import DocumentChunk, KnowledgeDocument
from app.schemas.tools import (
    CalculateRequest,
    CalculateResponse,
    DocumentAskRequest,
    DocumentAskResponse,
    DocumentOut,
    RAGPassageOut,
    RAGQueryRequest,
    RAGQueryResponse,
    WebSearchItemOut,
    WebSearchRequest,
    WebSearchResponseOut,
)
from app.services.audit import record_audit_log
from app.services.tools import (
    CalculatorError,
    CalculatorService,
    DocumentParseError,
    DocumentReaderService,
    DocumentValidationError,
    RAGService,
    RAGValidationError,
    WebSearchService,
    WebSearchValidationError,
)

router = APIRouter(tags=["Assistant Tools & RAG"])


def get_web_search_service(settings: Settings = Depends(get_settings)) -> WebSearchService:
    """Dependency constructing WebSearchService from .env settings."""
    return WebSearchService.from_settings(settings)


@router.post("/api/tools/calculate", response_model=CalculateResponse, summary="Safe calculator tool")
def calculate_expression(payload: CalculateRequest) -> CalculateResponse:
    """Evaluate arithmetic, percentages, powers, and square roots safely."""
    try:
        res = CalculatorService.calculate(payload.expression)
    except CalculatorError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return CalculateResponse(
        original_expression=res.original_expression,
        normalized_expression=res.normalized_expression,
        result=res.result,
        formatted_result=res.formatted_result,
    )


@router.post("/api/tools/search", response_model=WebSearchResponseOut, summary="Web search tool")
async def search_web_tool(
    payload: WebSearchRequest,
    search_service: WebSearchService = Depends(get_web_search_service),
) -> WebSearchResponseOut:
    """Search the web and return verified source links (never invents citations)."""
    try:
        res = await search_service.search(payload.query, max_results=payload.max_results)
    except WebSearchValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    return WebSearchResponseOut(
        success=res.success,
        provider=res.provider,
        query=res.query,
        results=[
            WebSearchItemOut(title=item.title, url=item.url, snippet=item.snippet)
            for item in res.results
        ],
        summary_text=res.summary_text,
        error=res.error,
    )


@router.post(
    "/api/admin/documents/upload",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and index PDF/text document for reading & RAG",
)
async def upload_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    contact_id: int | None = Form(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    owner_id: str = Depends(require_owner),
) -> DocumentOut:
    """Validate file type/size, extract text, chunk, embed, and store document."""
    # Guard against oversized uploads before reading arbitrarily huge streams
    max_bytes = settings.max_upload_file_bytes
    raw_bytes = await file.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Uploaded file exceeds the {max_bytes}-byte limit.",
        )

    try:
        doc = RAGService.ingest_document(
            db,
            title=title or (file.filename or "Untitled Document"),
            filename=file.filename or "upload.txt",
            raw_bytes=raw_bytes,
            contact_id=contact_id,
            max_bytes=max_bytes,
        )
    except (DocumentValidationError, DocumentParseError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    chunk_count = (
        db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == doc.id)) or 0
    )
    record_audit_log(
        db,
        owner_id=owner_id,
        action="document_uploaded",
        target_type="knowledge_document",
        target_id=doc.id,
        metadata={"filename": doc.filename, "contact_id": contact_id, "chunks": chunk_count},
    )

    return DocumentOut(
        id=doc.id,
        contact_id=doc.contact_id,
        title=doc.title,
        filename=doc.filename,
        file_type=doc.file_type,
        file_size_bytes=doc.file_size_bytes,
        created_at=doc.created_at,
        chunk_count=chunk_count,
        summary_preview=DocumentReaderService.summarize_text(doc.extracted_text, max_sentences=2),
    )


@router.get("/api/admin/documents", response_model=list[DocumentOut], summary="List indexed documents")
def list_documents(
    contact_id: int | None = None,
    db: Session = Depends(get_db),
    _owner_id: str = Depends(require_owner),
) -> list[DocumentOut]:
    """List indexed documents (all if contact_id omitted, or scoped to contact_id + shared)."""
    docs = RAGService.list_documents(
        db,
        contact_id=contact_id,
        owner_scope=(contact_id is None),
    )
    results: list[DocumentOut] = []
    for doc in docs:
        chunk_count = (
            db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == doc.id))
            or 0
        )
        results.append(
            DocumentOut(
                id=doc.id,
                contact_id=doc.contact_id,
                title=doc.title,
                filename=doc.filename,
                file_type=doc.file_type,
                file_size_bytes=doc.file_size_bytes,
                created_at=doc.created_at,
                chunk_count=chunk_count,
                summary_preview=DocumentReaderService.summarize_text(
                    doc.extracted_text, max_sentences=2
                ),
            )
        )
    return results


@router.post(
    "/api/admin/documents/{document_id}/ask",
    response_model=DocumentAskResponse,
    summary="Summarize or answer a question on a specific uploaded document",
)
def ask_document(
    document_id: int,
    payload: DocumentAskRequest,
    db: Session = Depends(get_db),
    _owner_id: str = Depends(require_owner),
) -> DocumentAskResponse:
    """Summarize a document or answer a question strictly from its extracted text."""
    doc = db.get(KnowledgeDocument, document_id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    if not payload.question or not payload.question.strip():
        summary = DocumentReaderService.summarize_text(doc.extracted_text, max_sentences=4)
        return DocumentAskResponse(
            document_id=doc.id,
            title=doc.title,
            answered=True,
            answer=summary,
            supporting_excerpts=[summary],
        )

    res = DocumentReaderService.answer_question(doc.extracted_text, payload.question)
    return DocumentAskResponse(
        document_id=doc.id,
        title=doc.title,
        answered=res.answered,
        answer=res.answer,
        supporting_excerpts=res.supporting_excerpts,
    )


@router.delete(
    "/api/admin/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an uploaded document and its RAG chunks",
)
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    owner_id: str = Depends(require_owner),
) -> Response:
    """Delete an uploaded document and record an audit log."""
    deleted = RAGService.delete_document(db, document_id=document_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    record_audit_log(
        db,
        owner_id=owner_id,
        action="document_deleted",
        target_type="knowledge_document",
        target_id=document_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/api/admin/rag/query", response_model=RAGQueryResponse, summary="Query RAG knowledge base")
def query_rag(
    payload: RAGQueryRequest,
    db: Session = Depends(get_db),
    _owner_id: str = Depends(require_owner),
) -> RAGQueryResponse:
    """Retrieve top-k passages and answer using retrieved evidence only."""
    try:
        res = RAGService.answer_with_evidence(
            db,
            query=payload.query,
            contact_id=payload.contact_id,
            owner_scope=(payload.contact_id is None),
            top_k=payload.top_k,
        )
    except RAGValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    return RAGQueryResponse(
        has_evidence=res.has_evidence,
        answer=res.answer,
        passages=[
            RAGPassageOut(
                document_id=p.document_id,
                document_title=p.document_title,
                chunk_index=p.chunk_index,
                score=p.score,
                content=p.content,
            )
            for p in res.passages
        ],
    )
