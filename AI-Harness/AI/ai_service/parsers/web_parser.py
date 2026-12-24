"""Fetch public HTTP(S) pages and extract their HTML text."""

import logging
import socket
from datetime import datetime, timezone
from ipaddress import ip_address
from urllib.parse import SplitResult, urljoin, urlsplit, urlunsplit

import requests
from bs4 import UnicodeDammit
from langchain_core.documents import Document

from ai_service.parsers.base import FetchError, ParseError, base_metadata, log_parse_done
from ai_service.parsers.html_parser import html_document


log = logging.getLogger("ai.parsers")
USER_AGENT = "AI-Harness-Parser/0.1"
TIMEOUT_S = 15
MAX_REDIRECTS = 5
MAX_HTML_BYTES = 5 * 1024 * 1024
REDIRECT_CODES = {301, 302, 303, 307, 308}
HTML_TYPES = {"text/html", "application/xhtml+xml"}


def _split_http_url(url: str) -> SplitResult:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise ParseError("invalid HTTP(S) URL") from exc
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username is not None
        or port not in {None, 80, 443}
    ):
        raise ParseError("use an HTTP(S) URL with a host, no credentials and a standard port")
    return parts


def _check_public_host(host: str, port: int) -> None:
    try:
        addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise FetchError("could not resolve the website host") from exc
    if not addresses:
        raise FetchError("could not resolve the website host")
    for address in addresses:
        ip = ip_address(address[4][0])
        if not ip.is_global or ip.is_multicast:
            raise FetchError("website must resolve to a public address")


def _log_url(parts: SplitResult) -> str:
    return urlunsplit(parts._replace(query="", fragment=""))


def _read_html(response: requests.Response) -> str:
    content_type = response.headers.get("Content-Type", "")
    media_type = content_type.partition(";")[0].strip().lower()
    if media_type and media_type not in HTML_TYPES:
        raise FetchError("website response is not HTML")
    body = bytearray()
    for chunk in response.iter_content(chunk_size=65536):
        body.extend(chunk)
        if len(body) > MAX_HTML_BYTES:
            raise FetchError("website HTML exceeds the size limit")
    encodings = [response.encoding] if response.encoding and "charset=" in content_type.lower() else []
    decoded = UnicodeDammit(bytes(body), known_definite_encodings=encodings, is_html=True)
    return decoded.unicode_markup or ""


def fetch_html(url: str) -> str:
    current = url
    try:
        for _ in range(MAX_REDIRECTS + 1):
            parts = _split_http_url(current)
            _check_public_host(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))
            with requests.request(
                "GET", current, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_S,
                allow_redirects=False, stream=True,
            ) as response:
                if response.status_code in REDIRECT_CODES:
                    location = response.headers.get("Location")
                    if not location:
                        raise FetchError("website returned a redirect without a location")
                    current = urljoin(current, location)
                    continue
                response.raise_for_status()
                markup = _read_html(response)
                log.info(
                    "event=web.fetched url=%s status=%d html_chars=%d",
                    _log_url(parts), response.status_code, len(markup),
                )
                return markup
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "unknown"
        raise FetchError(f"website returned HTTP {status}") from exc
    except requests.Timeout as exc:
        raise FetchError("website request timed out") from exc
    except requests.RequestException as exc:
        raise FetchError("website request failed") from exc
    except FetchError:
        raise
    except ParseError as exc:
        raise FetchError("website redirected to an invalid URL") from exc
    raise FetchError("website returned too many redirects")


def parse_website(url: str) -> list[Document]:
    parts = _split_http_url(url)
    markup = fetch_html(url)
    metadata = base_metadata(url, "web")
    metadata.update(
        url=url,
        domain=parts.hostname,
        fetch_date=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    return log_parse_done([html_document(markup, metadata)], _log_url(parts), "web")
