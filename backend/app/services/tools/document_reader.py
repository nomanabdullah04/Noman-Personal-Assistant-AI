"""PDF and text document reader with type/size validation and grounded QA."""

import io
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

ALLOWED_EXTENSIONS = frozenset({".pdf", ".txt", ".md"})
DEFAULT_MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+|\n+")
_WORD_RE = re.compile(r"[a-zA-Z0-9\u0980-\u09FF]+")
_STOPWORDS = frozenset(
    {
        "the",
        "is",
        "are",
        "was",
        "were",
        "a",
        "an",
        "of",
        "in",
        "on",
        "at",
        "to",
        "for",
        "and",
        "or",
        "what",
        "which",
        "who",
        "how",
        "why",
        "when",
        "where",
        "this",
        "that",
        "about",
        "does",
        "do",
        "can",
        "tell",
        "me",
    }
)


class DocumentValidationError(ValueError):
    """Raised when an uploaded file violates type, name, or size limits."""


class DocumentParseError(ValueError):
    """Raised when a document cannot be parsed or yields no readable text."""


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    """Extracted text and metadata from a validated upload."""

    filename: str
    file_type: str
    file_size_bytes: int
    text: str
    page_count: int


@dataclass(frozen=True, slots=True)
class DocumentAnswerResult:
    """Grounded answer or summary derived strictly from document contents."""

    answered: bool
    answer: str
    supporting_excerpts: list[str]


class DocumentReaderService:
    """Safely validates, extracts text from, summarizes, and answers questions on PDF/text files."""

    @staticmethod
    def validate_and_extract(
        *,
        filename: str,
        raw_bytes: bytes,
        max_bytes: int = DEFAULT_MAX_FILE_BYTES,
    ) -> ParsedDocument:
        """Validate filename, extension, size, and magic bytes before extracting text."""
        safe_name = Path(filename or "").name.strip()
        if not safe_name:
            raise DocumentValidationError("Filename must not be empty.")

        ext = Path(safe_name).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
            raise DocumentValidationError(f"Unsupported file type '{ext}'. Allowed: {allowed}.")

        size = len(raw_bytes)
        if size == 0:
            raise DocumentValidationError("Uploaded file is empty.")
        if size > max_bytes:
            raise DocumentValidationError(
                f"File size ({size} bytes) exceeds the {max_bytes}-byte limit."
            )

        if ext == ".pdf":
            text, page_count = DocumentReaderService._extract_pdf(raw_bytes)
            file_type = "pdf"
        else:
            text = DocumentReaderService._extract_plain_text(raw_bytes)
            page_count = 1
            file_type = ext.lstrip(".")

        cleaned = text.strip()
        if not cleaned:
            raise DocumentParseError("Document contains no extractable readable text.")

        return ParsedDocument(
            filename=safe_name,
            file_type=file_type,
            file_size_bytes=size,
            text=cleaned,
            page_count=page_count,
        )

    @staticmethod
    def _extract_pdf(raw_bytes: bytes) -> tuple[str, int]:
        if not raw_bytes.lstrip().startswith(b"%PDF-"):
            raise DocumentValidationError("Invalid PDF file header.")

        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            if reader.is_encrypted:
                raise DocumentParseError("Encrypted PDFs are not supported.")
            pages: list[str] = []
            for page in reader.pages:
                extracted = page.extract_text() or ""
                if extracted.strip():
                    pages.append(extracted.strip())
            return "\n\n".join(pages), len(reader.pages)
        except DocumentParseError:
            raise
        except (PdfReadError, Exception) as exc:
            raise DocumentParseError(f"Could not parse PDF file ({type(exc).__name__}).") from exc

    @staticmethod
    def _extract_plain_text(raw_bytes: bytes) -> str:
        if b"\x00" in raw_bytes:
            raise DocumentValidationError("Binary content is not allowed in text uploads.")
        try:
            return raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            try:
                return raw_bytes.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise DocumentParseError("Could not decode text file.") from exc

    @staticmethod
    def summarize_text(text: str, *, max_sentences: int = 4) -> str:
        """Produce a concise extractive summary from document text."""
        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(text or "") if s.strip()]
        if not sentences:
            return "The document has no readable content to summarize."
        chosen = sentences[: max(1, max_sentences)]
        return " ".join(chosen)

    @staticmethod
    def answer_question(text: str, question: str) -> DocumentAnswerResult:
        """Answer a question strictly using sentences matched from the document text."""
        cleaned_q = (question or "").strip()
        if not cleaned_q:
            raise ValueError("Question must not be empty.")

        q_tokens = {
            t.lower() for t in _WORD_RE.findall(cleaned_q) if t.lower() not in _STOPWORDS and len(t) > 1
        }
        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(text or "") if s.strip()]

        if not sentences or not q_tokens:
            return DocumentAnswerResult(
                answered=False,
                answer="The uploaded document does not contain enough information to answer that question.",
                supporting_excerpts=[],
            )

        scored: list[tuple[int, str]] = []
        for sentence in sentences:
            s_tokens = {t.lower() for t in _WORD_RE.findall(sentence)}
            overlap = len(q_tokens & s_tokens)
            if overlap > 0:
                scored.append((overlap, sentence))

        scored.sort(key=lambda item: item[0], reverse=True)
        top = [s for _, s in scored[:3]]
        if not top:
            return DocumentAnswerResult(
                answered=False,
                answer="The uploaded document does not contain supporting information for that question.",
                supporting_excerpts=[],
            )

        return DocumentAnswerResult(
            answered=True,
            answer="Based on the document: " + " ".join(top),
            supporting_excerpts=top,
        )
