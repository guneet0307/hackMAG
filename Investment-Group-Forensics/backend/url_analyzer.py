"""Safe webpage fetching and evidence extraction for URL analysis."""

from __future__ import annotations

import ipaddress
import re
import socket
from html.parser import HTMLParser
from typing import Callable, Iterable
from urllib.parse import urljoin, urlsplit

import httpx

from claim_checker import check_claims
from link_checker import check_links
from risk_scoring import assess_risk
from text_analyzer import extract_amounts, extract_percentages, extract_upi_ids


DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 5


class URLAnalysisError(ValueError):
    pass


class HTTPStatusError(URLAnalysisError):
    def __init__(self, status_code: int, reason: str, response_url: str) -> None:
        self.status_code = status_code
        self.reason = reason
        self.response_url = response_url
        reason_text = f" {reason}" if reason else ""
        super().__init__(
            f"Website returned HTTP {status_code}{reason_text} for {response_url}. "
            "The response was not analyzed."
        )


class _HTMLExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.meta_description = ""
        self.visible_parts: list[str] = []
        self.links: list[str] = []
        self._in_title = False
        self._hidden_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attributes = dict(attrs)
        if tag == "title":
            self._in_title = True
        if tag in {"script", "style", "noscript"}:
            self._hidden_depth += 1
        if tag == "meta":
            name = (attributes.get("name") or attributes.get("property") or "").lower()
            content = attributes.get("content") or ""
            if name in {"description", "og:description"} and not self.meta_description:
                self.meta_description = content.strip()
        if tag == "a" and attributes.get("href"):
            self.links.append(attributes["href"].strip())

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self._in_title = False
        if tag in {"script", "style", "noscript"} and self._hidden_depth:
            self._hidden_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        elif not self._hidden_depth:
            if data.strip():
                self.visible_parts.append(data)


Resolver = Callable[[str], Iterable[tuple]]


def _default_resolver(hostname: str) -> Iterable[tuple]:
    return socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)


def validate_url(url: str) -> tuple[str, str]:
    if not isinstance(url, str) or not url.strip():
        raise URLAnalysisError("URL is required.")
    url = url.strip()
    parts = urlsplit(url)
    if parts.scheme.lower() not in {"http", "https"}:
        raise URLAnalysisError("Only HTTP and HTTPS URLs are allowed.")
    if not parts.hostname:
        raise URLAnalysisError("URL must contain a valid hostname.")
    if parts.username or parts.password:
        raise URLAnalysisError("URLs with embedded credentials are not allowed.")
    try:
        parts.port
    except ValueError as exc:
        raise URLAnalysisError("URL contains an invalid port.") from exc
    return url, parts.hostname.lower()


def _is_public_ip(ip_value: ipaddress._BaseAddress) -> bool:
    return (
        ip_value.is_global
        and not ip_value.is_loopback
        and not ip_value.is_link_local
        and not ip_value.is_private
        and not ip_value.is_multicast
        and not ip_value.is_reserved
        and not ip_value.is_unspecified
    )


def validate_host(hostname: str, resolver: Resolver = _default_resolver) -> None:
    try:
        literal = ipaddress.ip_address(hostname.strip("[]"))
        addresses = [literal]
    except ValueError:
        try:
            records = resolver(hostname)
        except (socket.gaierror, OSError) as exc:
            raise URLAnalysisError(f"DNS lookup failed for '{hostname}'.") from exc
        addresses = []
        for record in records:
            try:
                addresses.append(ipaddress.ip_address(record[4][0].split("%", 1)[0]))
            except (ValueError, IndexError, TypeError):
                continue
        if not addresses:
            raise URLAnalysisError(f"DNS lookup returned no usable addresses for '{hostname}'.")

    unsafe = [str(address) for address in addresses if not _is_public_ip(address)]
    if unsafe:
        raise URLAnalysisError(
            f"URL host resolves to a blocked private/internal address: {', '.join(unsafe)}"
        )


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _extract_contact_details(text: str) -> list[str]:
    emails = re.findall(r"(?<![\w.+-])[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}(?![\w.-])", text, re.IGNORECASE)
    phones = re.findall(r"(?<!\d)(?:\+?\d[\d\s().-]{7,}\d)(?!\d)", text)
    return list(dict.fromkeys([*emails, *(phone.strip() for phone in phones)]))


def analyze_url(
    submitted_url: str,
    *,
    resolver: Resolver = _default_resolver,
    client: httpx.Client | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
) -> dict:
    url, hostname = validate_url(submitted_url)
    validate_host(hostname, resolver)

    owns_client = client is None
    if owns_client:
        client = httpx.Client(
            follow_redirects=False,
            timeout=httpx.Timeout(timeout_seconds),
            headers={"User-Agent": "Crowd-Xray-URL-Analyzer/1.0"},
        )

    warnings: list[str] = []
    redirects = 0
    try:
        while True:
            validate_host(urlsplit(url).hostname or "", resolver)
            try:
                response = client.send(
                    client.build_request("GET", url, headers={"Accept": "text/html,application/xhtml+xml"}),
                    stream=True,
                )
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                raise URLAnalysisError(f"Website request failed or timed out: {exc}") from exc
            except httpx.HTTPError as exc:
                raise URLAnalysisError(f"Website request failed: {exc}") from exc

            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location:
                    raise URLAnalysisError("Redirect response did not contain a Location header.")
                redirects += 1
                if redirects > MAX_REDIRECTS:
                    raise URLAnalysisError("Too many redirects.")
                url = urljoin(str(response.url), location)
                try:
                    url, redirect_host = validate_url(url)
                except URLAnalysisError:
                    raise
                validate_host(redirect_host, resolver)
                response.close()
                continue

            status_code = response.status_code
            if status_code != 200 and not 200 <= status_code < 300:
                response_url = str(response.url)
                response.close()
                raise HTTPStatusError(
                    status_code,
                    str(response.reason_phrase or ""),
                    response_url,
                )

            content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if content_type not in {"text/html", "application/xhtml+xml"}:
                raise URLAnalysisError(
                    f"Unsupported response content type '{content_type or '<none>'}'. "
                    "Only HTML responses can be analyzed."
                )

            body = bytearray()
            try:
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > max_response_bytes:
                        raise URLAnalysisError(
                            f"Response exceeds the {max_response_bytes} byte size limit."
                        )
            except URLAnalysisError:
                raise
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                raise URLAnalysisError(f"Website response failed or timed out: {exc}") from exc
            charset = "utf-8"
            content_type_header = response.headers.get("content-type", "")
            if "charset=" in content_type_header.lower():
                charset = content_type_header.lower().split("charset=", 1)[1].split(";", 1)[0].strip() or "utf-8"
            html = bytes(body).decode(charset, errors="replace")
            status_code = response.status_code
            final_url = str(response.url)
            break
    finally:
        if owns_client:
            client.close()

    parser = _HTMLExtractor()
    parser.feed(html)
    title = _clean_text(" ".join(parser.title_parts))
    description = _clean_text(parser.meta_description)
    visible_text = _clean_text(" ".join(parser.visible_parts))
    outgoing_links = list(dict.fromkeys(
        urljoin(final_url, link)
        for link in parser.links
        if link and not link.lower().startswith(("javascript:", "mailto:", "tel:", "data:"))
    ))

    evidence_text = "\n".join(part for part in (title, description, visible_text) if part)
    record = {"timestamp": None, "sender": "Webpage", "message": evidence_text}
    claim_results = check_claims([record])

    link_messages = [{"timestamp": None, "sender": "Webpage", "message": link} for link in outgoing_links]
    link_results = check_links(link_messages) if link_messages else check_links([])

    report = assess_risk(
        parsed_messages=[record],
        similarity_results=None,
        burst_results=None,
        claim_results=claim_results,
        link_results=link_results,
    )
    reasons = [
        reason
        for claim in claim_results
        for reason in claim.get("reasons", [])
    ]
    for link in link_results.get("suspicious_links", []):
        reasons.extend(link.get("reasons", []))

    if not evidence_text:
        warnings.append("No readable page text could be extracted.")

    claim_detector_assessment = {
        "status": "analyzed" if claim_results else "no_claims_detected",
        "raw_score": max(
            (int(claim.get("risk_score", 0)) for claim in claim_results),
            default=0,
        ),
        "risk_level": (
            max(
                claim_results,
                key=lambda claim: (
                    {"Low": 1, "Medium": 2, "High": 3}.get(
                        str(claim.get("risk_level", "Low")),
                        1,
                    )
                ),
            ).get("risk_level", "Low")
            if claim_results
            else "Low"
        ),
        "flagged_message_count": len(claim_results),
        "detected_categories": sorted({
            category
            for claim in claim_results
            for category in (claim.get("detected_claims", []) or [])
        }),
    }

    return {
        "url_submitted": submitted_url,
        "final_url": final_url,
        "status_code": status_code,
        "page_title": title,
        "meta_description": description,
        "visible_text": visible_text,
        "outgoing_links": outgoing_links,
        "extracted_evidence": {
            "percentages": extract_percentages(evidence_text),
            "amounts": extract_amounts(evidence_text),
            "upi_ids": extract_upi_ids(evidence_text),
            "contact_details": _extract_contact_details(evidence_text),
            "claims": claim_results,
        },
        "detected_claims": claim_results,
        "suspicious_links": link_results.get("suspicious_links", []),
        "claim_detector_assessment": claim_detector_assessment,
        "unified_claim_category": report["categories"]["claims"],
        "overall_assessment": {
            "score": report["overall_score"],
            "max_possible_score": report["max_possible_score"],
            "risk_level": report["risk_level"],
            "thresholds_used": report["thresholds_used"],
        },
        "assessment_explanation": (
            "claim_detector_assessment is the individual webpage claim detector's "
            "raw score and severity. unified_claim_category uses the existing "
            "unified category weights. overall_assessment combines the existing "
            "categories and uses the overall risk thresholds."
        ),
        "risk_score": report["overall_score"],
        "risk_level": report["risk_level"],
        "reasons": reasons,
        "warnings": warnings + [
            "Automated page evidence is not proof of fraud and external claims could not be independently verified.",
        ],
        "missing_categories": report["missing_categories"],
    }
