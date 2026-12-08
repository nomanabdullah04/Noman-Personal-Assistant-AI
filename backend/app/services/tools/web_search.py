"""Web search tool retrieving current information with verified source links only."""

import html
import logging
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlparse

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)

_DDG_HTML_URL = "https://html.duckduckgo.com/html/"
_TAVILY_SEARCH_URL = "https://api.tavily.com/search"
_DDG_LINK_RE = re.compile(
    r'<a[^>]*class="[^"]*result__a[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_DDG_SNIPPET_RE = re.compile(
    r'<a[^>]*class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>|<div[^>]*class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</div>',
    re.IGNORECASE | re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]+>")


class WebSearchValidationError(ValueError):
    """Raised when a web search query fails input validation."""


@dataclass(frozen=True, slots=True)
class WebSearchResultItem:
    """Single verified search result with title, URL, and snippet."""

    title: str
    url: str
    snippet: str


@dataclass(frozen=True, slots=True)
class WebSearchResponse:
    """Normalized response returned by WebSearchService."""

    success: bool
    provider: str
    query: str
    results: list[WebSearchResultItem]
    summary_text: str
    error: str | None = None


def _is_valid_http_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _clean_html_text(raw: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub("", raw))).strip()


def _unwrap_ddg_redirect(href: str) -> str:
    cleaned = html.unescape(href.strip())
    if cleaned.startswith("//"):
        cleaned = "https:" + cleaned
    parsed = urlparse(cleaned)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = parse_qs(parsed.query)
        target = qs.get("uddg", [None])[0]
        if target:
            return unquote(target)
    return cleaned


class WebSearchService:
    """Searches the web via Tavily (if configured) or DuckDuckGo HTML without inventing citations."""

    def __init__(
        self,
        *,
        tavily_api_key: str | None = None,
        timeout_seconds: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._tavily_api_key = (tavily_api_key or "").strip()
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    @classmethod
    def from_settings(cls, settings: Settings) -> "WebSearchService":
        key = settings.tavily_api_key.get_secret_value() if settings.tavily_api_key else None
        return cls(
            tavily_api_key=key,
            timeout_seconds=settings.web_search_timeout_seconds,
        )

    async def search(self, query: str, *, max_results: int = 5) -> WebSearchResponse:
        """Retrieve search results with verified http(s) links; never fabricate citations."""
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            raise WebSearchValidationError("Search query must not be empty.")
        if len(cleaned_query) > 300:
            raise WebSearchValidationError("Search query must be 300 characters or fewer.")

        limit = min(max(1, max_results), 10)

        if self._tavily_api_key:
            return await self._search_tavily(cleaned_query, max_results=limit)
        return await self._search_duckduckgo(cleaned_query, max_results=limit)

    async def _search_tavily(self, query: str, *, max_results: int) -> WebSearchResponse:
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                resp = await client.post(
                    _TAVILY_SEARCH_URL,
                    json={
                        "api_key": self._tavily_api_key,
                        "query": query,
                        "max_results": max_results,
                        "search_depth": "basic",
                    },
                )
        except httpx.TimeoutException:
            return self._safe_empty_response("tavily", query, "Web search timed out.")
        except httpx.RequestError as exc:
            return self._safe_empty_response(
                "tavily", query, f"Web search connection error ({type(exc).__name__})."
            )

        if resp.status_code >= 400:
            return self._safe_empty_response(
                "tavily", query, f"Web search returned HTTP {resp.status_code}."
            )

        try:
            data = resp.json()
        except ValueError:
            return self._safe_empty_response("tavily", query, "Web search returned invalid JSON.")

        items: list[WebSearchResultItem] = []
        for entry in data.get("results", []) if isinstance(data, dict) else []:
            if not isinstance(entry, dict):
                continue
            url = str(entry.get("url") or "").strip()
            title = str(entry.get("title") or "").strip()
            snippet = str(entry.get("content") or "").strip()
            if _is_valid_http_url(url) and title:
                items.append(WebSearchResultItem(title=title, url=url, snippet=snippet))

        return self._format_response("tavily", query, items[:max_results])

    async def _search_duckduckgo(self, query: str, *, max_results: int) -> WebSearchResponse:
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
                follow_redirects=True,
            ) as client:
                resp = await client.post(
                    _DDG_HTML_URL,
                    data={"q": query},
                    headers={"User-Agent": "NomanPersonalAIAssistant/1.0"},
                )
        except httpx.TimeoutException:
            return self._safe_empty_response("duckduckgo", query, "Web search timed out.")
        except httpx.RequestError as exc:
            return self._safe_empty_response(
                "duckduckgo", query, f"Web search connection error ({type(exc).__name__})."
            )

        if resp.status_code >= 400:
            return self._safe_empty_response(
                "duckduckgo", query, f"Web search returned HTTP {resp.status_code}."
            )

        links = _DDG_LINK_RE.findall(resp.text)
        snippets = _DDG_SNIPPET_RE.findall(resp.text)

        items: list[WebSearchResultItem] = []
        for idx, (raw_href, raw_title) in enumerate(links):
            url = _unwrap_ddg_redirect(raw_href)
            title = _clean_html_text(raw_title)
            snippet_pair = snippets[idx] if idx < len(snippets) else ("", "")
            snippet = _clean_html_text(snippet_pair[0] or snippet_pair[1])
            if _is_valid_http_url(url) and title:
                items.append(WebSearchResultItem(title=title, url=url, snippet=snippet))
            if len(items) >= max_results:
                break

        return self._format_response("duckduckgo", query, items)

    @staticmethod
    def _format_response(
        provider: str, query: str, items: list[WebSearchResultItem]
    ) -> WebSearchResponse:
        if not items:
            return WebSearchResponse(
                success=False,
                provider=provider,
                query=query,
                results=[],
                summary_text=(
                    "No verified web search results were found for this query, "
                    "and I will not invent citations."
                ),
                error="No results returned.",
            )

        lines = [f"Verified web search results for '{query}':"]
        for idx, item in enumerate(items, start=1):
            snippet_part = f" — {item.snippet}" if item.snippet else ""
            lines.append(f"{idx}. {item.title}{snippet_part}\n   Source: {item.url}")

        return WebSearchResponse(
            success=True,
            provider=provider,
            query=query,
            results=items,
            summary_text="\n".join(lines),
            error=None,
        )

    @staticmethod
    def _safe_empty_response(provider: str, query: str, error: str) -> WebSearchResponse:
        logger.warning("Web search (%s) failed: %s", provider, error)
        return WebSearchResponse(
            success=False,
            provider=provider,
            query=query,
            results=[],
            summary_text=(
                "I could not retrieve live web sources right now, and I will not invent citations. "
                "Please try again shortly."
            ),
            error=error,
        )
