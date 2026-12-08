"""Tests for Phase 10: Calculator, Web Search, PDF/Document Reader, and Contact-Scoped RAG."""

import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.api.routes.tools import get_web_search_service
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.main import app
from app.models.entities import Contact
from app.services.tools import (
    CalculatorError,
    CalculatorService,
    DocumentReaderService,
    DocumentValidationError,
    RAGService,
    WebSearchService,
    chunk_text,
)


def _admin_settings() -> Settings:
    return Settings(
        admin_username="noman_owner",
        admin_password_hash=SecretStr(hash_password("ToolsPass123!")),
        admin_jwt_secret=SecretStr("phase10-tools-jwt-secret"),
        max_upload_file_bytes=2048,
    )


def _owner_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/admin/auth/login",
        json={"username": "noman_owner", "password": "ToolsPass123!"},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _build_minimal_pdf_bytes(text: str) -> bytes:
    """Create a valid single-page PDF containing readable ASCII text for pypdf tests."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT\n/F1 12 Tf\n72 720 Td\n({escaped}) Tj\nET\n".encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1")
            + stream
            + b"endstream\nendobj\n"
        ),
    ]

    buffer = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buffer))
        buffer.extend(obj)

    xref_pos = len(buffer)
    buffer.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    buffer.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buffer.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    buffer.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return bytes(buffer)


def test_calculator_arithmetic_percentages_powers_sqrt_and_safety(client: TestClient) -> None:
    """Calculator evaluates safe math and rejects unsafe code, division by zero, or huge powers."""
    assert CalculatorService.calculate("2 + 3 * 4").formatted_result == "14"
    assert CalculatorService.calculate("15% of 200 + sqrt(144)").formatted_result == "42"
    assert CalculatorService.calculate("2^10").formatted_result == "1024"
    assert CalculatorService.calculate("200 + 10%").formatted_result == "220"

    for bad_expr in (
        "__import__('os').system('echo hi')",
        "10 / 0",
        "sqrt(-9)",
        "2^5000",
        "",
    ):
        with pytest.raises(CalculatorError):
            CalculatorService.calculate(bad_expr)

    api_ok = client.post("/api/tools/calculate", json={"expression": "sqrt(81) + 25% of 40"})
    assert api_ok.status_code == 200
    assert api_ok.json()["formatted_result"] == "19"

    api_bad = client.post("/api/tools/calculate", json={"expression": "open('secret.txt').read()"})
    assert api_bad.status_code == 400


def test_web_search_returns_verified_links_and_never_invents_citations(client: TestClient) -> None:
    """WebSearchService returns real URLs on success and never fabricates links on failure."""
    html_body = (
        '<a class="result__a" href="https://docs.python.org/3/">Python 3 Documentation</a>'
        '<a class="result__snippet">Official Python programming docs.</a>'
    )
    ddg_service = WebSearchService(
        tavily_api_key=None,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text=html_body)),
    )
    app.dependency_overrides[get_web_search_service] = lambda: ddg_service

    ok_resp = client.post("/api/tools/search", json={"query": "Python 3 docs", "max_results": 3})
    assert ok_resp.status_code == 200
    ok_data = ok_resp.json()
    assert ok_data["success"] is True
    assert ok_data["results"][0]["url"] == "https://docs.python.org/3/"
    assert "https://docs.python.org/3/" in ok_data["summary_text"]

    # Simulated search outage -> returns empty results and refuses to invent citations
    failing_service = WebSearchService(
        tavily_api_key="tvly_secret_key",
        transport=httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("timeout", request=req))),
    )
    fail_res = asyncio.run(failing_service.search("latest AI benchmarks"))
    assert fail_res.success is False
    assert fail_res.results == []
    assert "will not invent citations" in fail_res.summary_text.lower()
    assert "tvly_secret_key" not in fail_res.summary_text


def test_pdf_and_text_reader_validates_type_size_and_extracts_content() -> None:
    """DocumentReaderService enforces extension/size/magic-byte rules and extracts PDF text."""
    pdf_bytes = _build_minimal_pdf_bytes(
        "CSE Algorithms Syllabus: Merge sort runs in O(n log n) time. Dijkstra finds shortest paths."
    )
    parsed = DocumentReaderService.validate_and_extract(filename="syllabus.pdf", raw_bytes=pdf_bytes)
    assert parsed.file_type == "pdf"
    assert "Merge sort" in parsed.text

    qa = DocumentReaderService.answer_question(parsed.text, "What is the time complexity of Merge sort?")
    assert qa.answered is True
    assert "O(n log n)" in qa.answer

    no_ans = DocumentReaderService.answer_question(parsed.text, "What is the capital of Brazil?")
    assert no_ans.answered is False

    # Reject unsupported file extension
    with pytest.raises(DocumentValidationError):
        DocumentReaderService.validate_and_extract(filename="malware.exe", raw_bytes=b"MZ123")

    # Reject fake PDF missing %PDF- header
    with pytest.raises(DocumentValidationError):
        DocumentReaderService.validate_and_extract(filename="fake.pdf", raw_bytes=b"NOT A PDF")

    # Reject oversized file
    with pytest.raises(DocumentValidationError):
        DocumentReaderService.validate_and_extract(
            filename="notes.txt", raw_bytes=b"x" * 100, max_bytes=50
        )


def test_rag_chunking_evidence_grounding_and_contact_isolation(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """RAG chunks, embeds, retrieves grounded passages, says when unsure, and isolates contacts."""
    app.dependency_overrides[get_settings] = _admin_settings
    headers = _owner_headers(client)

    assert len(chunk_text("word " * 160, chunk_size=250, chunk_overlap=40)) >= 3

    contact_a = Contact(whatsapp_number="+8801710000001", name="ContactA")
    contact_b = Contact(whatsapp_number="+8801710000002", name="ContactB")
    test_db_session.add_all([contact_a, contact_b])
    test_db_session.commit()
    test_db_session.refresh(contact_a)
    test_db_session.refresh(contact_b)

    # Unauthenticated upload fails closed
    assert (
        client.post(
            "/api/admin/documents/upload",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        ).status_code
        == 401
    )

    # Upload a real PDF scoped to Contact A
    pdf_a = _build_minimal_pdf_bytes(
        "Gradient descent updates neural network weights using the learning rate hyperparameter."
    )
    up_a = client.post(
        "/api/admin/documents/upload",
        headers=headers,
        data={"title": "DL Notes A", "contact_id": str(contact_a.id)},
        files={"file": ("dl_notes.pdf", pdf_a, "application/pdf")},
    )
    assert up_a.status_code == 201
    doc_a_id = up_a.json()["id"]
    assert up_a.json()["chunk_count"] >= 1

    # Ask document endpoint works on uploaded PDF
    ask_resp = client.post(
        f"/api/admin/documents/{doc_a_id}/ask",
        headers=headers,
        json={"question": "How does gradient descent update weights?"},
    )
    assert ask_resp.status_code == 200
    assert ask_resp.json()["answered"] is True
    assert "learning rate" in ask_resp.json()["answer"].lower()

    # RAG query for Contact A finds the passage
    rag_a = client.post(
        "/api/admin/rag/query",
        headers=headers,
        json={"query": "neural network gradient descent learning rate", "contact_id": contact_a.id},
    )
    assert rag_a.status_code == 200
    assert rag_a.json()["has_evidence"] is True
    assert rag_a.json()["passages"][0]["document_id"] == doc_a_id

    # Contact B MUST NOT retrieve Contact A's document
    rag_b = client.post(
        "/api/admin/rag/query",
        headers=headers,
        json={"query": "neural network gradient descent learning rate", "contact_id": contact_b.id},
    )
    assert rag_b.status_code == 200
    assert rag_b.json()["has_evidence"] is False
    assert rag_b.json()["passages"] == []

    # Unrelated question says clearly there is not enough evidence
    rag_unrelated = RAGService.answer_with_evidence(
        test_db_session,
        query="recipe for chocolate cake baking temperature",
        contact_id=contact_a.id,
    )
    assert rag_unrelated.has_evidence is False
    assert "could not find enough supporting evidence" in rag_unrelated.answer.lower()

    # Oversized upload rejected (settings max_upload_file_bytes=2048)
    too_big = client.post(
        "/api/admin/documents/upload",
        headers=headers,
        files={"file": ("big.txt", b"a" * 3000, "text/plain")},
    )
    assert too_big.status_code == 413
