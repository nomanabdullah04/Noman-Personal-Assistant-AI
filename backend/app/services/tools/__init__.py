"""Phase 10 assistant tool services (Calculator, Web Search, PDF/Doc Reader, RAG)."""

from app.services.tools.calculator import CalculationResult, CalculatorError, CalculatorService
from app.services.tools.document_reader import (
    ALLOWED_EXTENSIONS,
    DEFAULT_MAX_FILE_BYTES,
    DocumentAnswerResult,
    DocumentParseError,
    DocumentReaderService,
    DocumentValidationError,
    ParsedDocument,
)
from app.services.tools.rag import (
    RAGAnswerResult,
    RAGService,
    RAGValidationError,
    RetrievedPassage,
    chunk_text,
    compute_local_embedding,
    cosine_similarity,
)
from app.services.tools.web_search import (
    WebSearchResponse,
    WebSearchResultItem,
    WebSearchService,
    WebSearchValidationError,
)

__all__ = [
    "ALLOWED_EXTENSIONS",
    "CalculationResult",
    "CalculatorError",
    "CalculatorService",
    "DEFAULT_MAX_FILE_BYTES",
    "DocumentAnswerResult",
    "DocumentParseError",
    "DocumentReaderService",
    "DocumentValidationError",
    "ParsedDocument",
    "RAGAnswerResult",
    "RAGService",
    "RAGValidationError",
    "RetrievedPassage",
    "WebSearchResponse",
    "WebSearchResultItem",
    "WebSearchService",
    "WebSearchValidationError",
    "chunk_text",
    "compute_local_embedding",
    "cosine_similarity",
]
