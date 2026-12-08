"""Document chunking, local embeddings, and contact-scoped RAG retrieval."""

import hashlib
import math
import re
from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import DocumentChunk, KnowledgeDocument
from app.services.tools.document_reader import DocumentReaderService

_TOKEN_RE = re.compile(r"[a-zA-Z0-9\u0980-\u09FF]+")
_EMBEDDING_DIM = 256


class RAGValidationError(ValueError):
    """Raised when RAG input parameters fail validation."""


@dataclass(frozen=True, slots=True)
class RetrievedPassage:
    """Single retrieved document passage with relevance score and citation."""

    document_id: int
    document_title: str
    chunk_index: int
    score: float
    content: str


@dataclass(frozen=True, slots=True)
class RAGAnswerResult:
    """Grounded answer produced strictly from retrieved passages."""

    has_evidence: bool
    answer: str
    passages: list[RetrievedPassage]


def chunk_text(text: str, *, chunk_size: int = 500, chunk_overlap: int = 80) -> list[str]:
    """Split text into overlapping chunks preserving word boundaries where possible."""
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if not cleaned:
        return []

    size = max(100, chunk_size)
    overlap = max(0, min(chunk_overlap, size // 2))

    if len(cleaned) <= size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    total = len(cleaned)
    while start < total:
        end = min(total, start + size)
        if end < total:
            space_idx = cleaned.rfind(" ", start + size // 2, end)
            if space_idx > start:
                end = space_idx
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= total:
            break
        start = max(start + 1, end - overlap)
    return chunks


def compute_local_embedding(text: str, *, dim: int = _EMBEDDING_DIM) -> list[float]:
    """Deterministic local feature-hashed embedding vector (L2-normalized, offline-safe)."""
    tokens = [t.lower() for t in _TOKEN_RE.findall(text or "")]
    if not tokens:
        return [0.0] * dim

    vec = [0.0] * dim
    features = list(tokens)
    # Add word bigrams for stronger phrase matching
    features.extend(f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1))

    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[bucket] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [round(v / norm, 6) for v in vec]


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two equal-length embedding vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    return sum(a * b for a, b in zip(vec_a, vec_b))


class RAGService:
    """Chunks documents, stores embeddings, and retrieves contact-scoped evidence."""

    @staticmethod
    def ingest_document(
        db: Session,
        *,
        title: str,
        filename: str,
        raw_bytes: bytes,
        contact_id: int | None = None,
        max_bytes: int | None = None,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ) -> KnowledgeDocument:
        """Validate, extract, chunk, embed, and persist a document and its chunks."""
        settings = get_settings()
        cleaned_title = (title or "").strip() or filename
        parsed = DocumentReaderService.validate_and_extract(
            filename=filename,
            raw_bytes=raw_bytes,
            max_bytes=max_bytes if max_bytes is not None else settings.max_upload_file_bytes,
        )

        doc = KnowledgeDocument(
            contact_id=contact_id,
            title=cleaned_title[:200],
            filename=parsed.filename,
            file_type=parsed.file_type,
            file_size_bytes=parsed.file_size_bytes,
            extracted_text=parsed.text,
        )
        db.add(doc)
        db.flush()

        pieces = chunk_text(
            parsed.text,
            chunk_size=chunk_size if chunk_size is not None else settings.rag_chunk_size,
            chunk_overlap=chunk_overlap if chunk_overlap is not None else settings.rag_chunk_overlap,
        )
        chunk_rows = [
            DocumentChunk(
                document_id=doc.id,
                contact_id=contact_id,
                chunk_index=idx,
                content=piece,
                embedding_json=compute_local_embedding(piece),
            )
            for idx, piece in enumerate(pieces)
        ]
        db.add_all(chunk_rows)
        db.commit()
        db.refresh(doc)
        return doc

    @staticmethod
    def list_documents(
        db: Session,
        *,
        contact_id: int | None = None,
        owner_scope: bool = False,
    ) -> list[KnowledgeDocument]:
        """List documents with strict contact isolation unless owner_scope=True."""
        stmt = select(KnowledgeDocument).order_by(KnowledgeDocument.created_at.desc(), KnowledgeDocument.id.desc())
        if not owner_scope:
            if contact_id is None:
                stmt = stmt.where(KnowledgeDocument.contact_id.is_(None))
            else:
                stmt = stmt.where(
                    or_(
                        KnowledgeDocument.contact_id == contact_id,
                        KnowledgeDocument.contact_id.is_(None),
                    )
                )
        return list(db.scalars(stmt).all())

    @staticmethod
    def delete_document(db: Session, *, document_id: int) -> bool:
        """Delete a KnowledgeDocument and cascade its chunks."""
        doc = db.get(KnowledgeDocument, document_id)
        if doc is None:
            return False
        db.delete(doc)
        db.commit()
        return True

    @staticmethod
    def retrieve(
        db: Session,
        *,
        query: str,
        contact_id: int | None = None,
        owner_scope: bool = False,
        top_k: int = 3,
        min_score: float = 0.15,
    ) -> list[RetrievedPassage]:
        """Retrieve top-k relevant passages strictly within allowed contact/shared scope."""
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            raise RAGValidationError("RAG query must not be empty.")
        if len(cleaned_query) > 500:
            raise RAGValidationError("RAG query must be 500 characters or fewer.")

        stmt = (
            select(DocumentChunk, KnowledgeDocument.title)
            .join(KnowledgeDocument, DocumentChunk.document_id == KnowledgeDocument.id)
        )
        if not owner_scope:
            if contact_id is None:
                stmt = stmt.where(DocumentChunk.contact_id.is_(None))
            else:
                stmt = stmt.where(
                    or_(
                        DocumentChunk.contact_id == contact_id,
                        DocumentChunk.contact_id.is_(None),
                    )
                )

        rows = db.execute(stmt).all()
        if not rows:
            return []

        query_vec = compute_local_embedding(cleaned_query)
        query_tokens = {t.lower() for t in _TOKEN_RE.findall(cleaned_query) if len(t) > 1}

        scored: list[RetrievedPassage] = []
        for chunk, doc_title in rows:
            sim = cosine_similarity(query_vec, chunk.embedding_json)
            chunk_tokens = {t.lower() for t in _TOKEN_RE.findall(chunk.content)}
            lexical_overlap = (
                len(query_tokens & chunk_tokens) / len(query_tokens) if query_tokens else 0.0
            )
            combined_score = round(0.7 * sim + 0.3 * lexical_overlap, 4)
            if combined_score >= min_score:
                scored.append(
                    RetrievedPassage(
                        document_id=chunk.document_id,
                        document_title=doc_title,
                        chunk_index=chunk.chunk_index,
                        score=combined_score,
                        content=chunk.content,
                    )
                )

        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[: min(max(1, top_k), 10)]

    @staticmethod
    def answer_with_evidence(
        db: Session,
        *,
        query: str,
        contact_id: int | None = None,
        owner_scope: bool = False,
        top_k: int = 3,
    ) -> RAGAnswerResult:
        """Answer strictly using retrieved passages or clearly say evidence was not found."""
        passages = RAGService.retrieve(
            db,
            query=query,
            contact_id=contact_id,
            owner_scope=owner_scope,
            top_k=top_k,
        )
        if not passages:
            return RAGAnswerResult(
                has_evidence=False,
                answer=(
                    "I could not find enough supporting evidence in the uploaded documents to answer "
                    "this question reliably."
                ),
                passages=[],
            )

        evidence_lines = [
            f"[{p.document_title} | chunk #{p.chunk_index}] {p.content}"
            for p in passages
        ]
        return RAGAnswerResult(
            has_evidence=True,
            answer="Based on the retrieved document passages:\n\n" + "\n\n".join(evidence_lines),
            passages=passages,
        )
