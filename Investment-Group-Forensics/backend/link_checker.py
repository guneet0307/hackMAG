"""Offline Suspicious Link Checker for Investment Group Forensics.

Takes parsed WhatsApp chat records (matching the output format of `chat_parser.py`:
`list[dict]` with keys `"timestamp"`, `"sender"`, and `"message"`), extracts URLs
with regular expressions, and performs offline heuristic checks for:

- URL shorteners (e.g., bit.ly, tinyurl.com, t.co)
- Raw IP addresses used instead of domain names
- Suspicious or commonly abused domain extensions (TLDs)
- Misleading phishing/scam words (login, verify, claim, bonus, wallet, etc.)
- Unencrypted HTTP links instead of HTTPS
- Links repeated across multiple senders
- Domains appearing repeatedly throughout the chat

Safety note:
This module NEVER opens URLs, resolves DNS, or calls external APIs. All checks
run strictly offline on the extracted text. Zero third-party packages required;
Pandas DataFrames are also supported via duck typing.

Run directly (`python3 link_checker.py`) to run the built-in tests on a
fictional Investment Group Forensics dataset and print a readable summary.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
import ipaddress
import re
from typing import Any
from urllib.parse import urlsplit

# Known URL shortening domains (checked against exact domain or subdomains).
SHORTENER_DOMAINS: frozenset[str] = frozenset(
    {
        "bit.ly",
        "tinyurl.com",
        "t.co",
        "goo.gl",
        "ow.ly",
        "is.gd",
        "buff.ly",
        "cutt.ly",
        "rb.gy",
        "shorturl.at",
        "rebrand.ly",
        "tiny.cc",
        "bl.ink",
        "s.id",
        "t.ly",
        "v.gd",
        "adf.ly",
    }
)
TRUSTED_DOMAINS = ("sebi.gov.in", "rbi.org.in", "nseindia.com", "bseindia.com")
# Domain extensions frequently seen in throwaway phishing or scam links.
SUSPICIOUS_TLDS: frozenset[str] = frozenset(
    {
        ".xyz",
        ".top",
        ".click",
        ".zip",
        ".tk",
        ".ml",
        ".ga",
        ".cf",
        ".gq",
        ".work",
        ".support",
        ".buzz",
        ".rest",
        ".quest",
        ".monster",
        ".loan",
        ".win",
        ".vip",
        ".icu",
        ".cam",
        ".sbs",
        ".cfd",
    }
)

# Misleading keywords commonly used in phishing/impersonation URLs.
MISLEADING_KEYWORDS: tuple[str, ...] = (
    "login",
    "log-in",
    "signin",
    "sign-in",
    "verify",
    "verification",
    "claim",
    "bonus",
    "wallet",
    "kyc",
    "reward",
    "airdrop",
    "withdraw",
    "payout",
    "otp",
    "password",
    "unlock",
)

# Match full URLs (http://, https://), www.* links, or bare known shortener links.
_SHORTENER_ALT = "|".join(re.escape(domain) for domain in sorted(SHORTENER_DOMAINS, key=len, reverse=True))
_URL_RE = re.compile(
    rf"(?<![\w@])("
    rf"https?://[^\s<>\"'`]+|"
    rf"www\.[^\s<>\"'`]+|"
    rf"(?:{_SHORTENER_ALT})/[^\s<>\"'`]+"
    rf")",
    re.IGNORECASE,
)

# Trailing chat punctuation that should not be treated as part of an extracted URL.
_TRAILING_PUNCTUATION = ".,;:!?)]}\"'"


def _normalize_records(messages: Any) -> list[dict[str, Any]]:
    """Accept a list of chat dicts (or a Pandas DataFrame) as a list of dicts.

    Matches the output of `chat_parser.parse_chat_file()` /
    `chat_parser.parse_chat_text()`:
        {"timestamp": datetime, "sender": str, "message": str}
    """
    # Support Pandas DataFrames without requiring pandas to be installed.
    if hasattr(messages, "to_dict") and callable(messages.to_dict):
        records = messages.to_dict(orient="records")
    elif isinstance(messages, list):
        records = messages
    elif isinstance(messages, tuple):
        records = list(messages)
    else:
        raise TypeError(
            "messages must be a list of dicts (from chat_parser.py) or a Pandas DataFrame, "
            f"got {type(messages).__name__}."
        )

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(
                f"Message at index {index} must be a dict, got {type(record).__name__}."
            )
        if "message" not in record:
            raise ValueError(
                f"Message at index {index} is missing the required 'message' key."
            )

    return records


def extract_urls(text: str) -> list[str]:
    """Extract all URLs from a message string using regular expressions."""
    if not isinstance(text, str) or not text.strip():
        return []

    found: list[str] = []
    for match in _URL_RE.finditer(text):
        url = match.group(1).rstrip(_TRAILING_PUNCTUATION)
        if url:
            found.append(url)
    return found


def _parse_url_parts(original_url: str) -> tuple[str, str, str, bool]:
    """Parse URL offline into ``(normalized_url, domain, full_path_query, has_explicit_http)``.

    Uses a temporary scheme only when calling `urlsplit` on bare URLs like
    `bit.ly/abc` or `www.example.com`, without reporting them as insecure HTTP.
    """
    lowered = original_url.lower()
    has_explicit_http = lowered.startswith("http://")
    has_scheme = lowered.startswith(("http://", "https://"))

    parse_target = original_url if has_scheme else f"https://{original_url}"
    parts = urlsplit(parse_target)

    # Extract hostname (handles ports and bracketed IPv6 automatically).
    hostname = (parts.hostname or "").lower()
    if hostname.startswith("www."):
        hostname = hostname[4:]

    # Normalized form strips scheme, lowercases host, and trims trailing slash
    # so "bit.ly/xyz", "http://bit.ly/xyz", and "https://bit.ly/xyz/" match as the same link.
    path = parts.path.rstrip("/")
    query = f"?{parts.query}" if parts.query else ""
    normalized_url = f"{hostname}{path}{query}"

    searchable_text = f"{hostname}{parts.path}{query}".lower()
    return normalized_url, hostname, searchable_text, has_explicit_http


def _is_ip_address(host: str) -> bool:
    """Return True if the host string is a literal IPv4 or IPv6 address."""
    if not host:
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _is_shortener(domain: str) -> bool:
    """Return True if the domain matches a known URL shortener service."""
    return any(domain == short or domain.endswith(f".{short}") for short in SHORTENER_DOMAINS)


def _find_suspicious_tld(domain: str) -> str | None:
    """Return the matched suspicious TLD suffix if present, else None."""
    for tld in SUSPICIOUS_TLDS:
        if domain.endswith(tld):
            return tld
    return None


def _find_misleading_keywords(searchable_url_text: str) -> list[str]:
    """Find misleading phishing/scam words inside the domain, path, or query."""
    hits: list[str] = []
    for keyword in MISLEADING_KEYWORDS:
        if keyword in searchable_url_text:
            hits.append(keyword)
    return hits


def _calculate_risk_level(risk_score: int) -> str:
    """Convert a numeric score into Low, Medium, or High risk."""
    if risk_score >= 4:
        return "High"
    if risk_score >= 2:
        return "Medium"
    return "Low"


def _analyze_single_url(
    original_url: str,
    timestamp: Any,
    sender: str,
) -> dict[str, Any]:
    """Run offline heuristic checks on one extracted URL."""
    normalized_url, domain, searchable_text, has_explicit_http = _parse_url_parts(original_url)

    indicators: list[str] = []
    reasons: list[str] = []
    risk_score = 0

    # Check 1: Raw IP address used instead of a domain name (strong red flag).
    is_ip = _is_ip_address(domain)
    if is_ip:
        indicators.append("ip_address_host")
        reasons.append(f"Uses a raw IP address ('{domain}') instead of a domain name.")
        risk_score += 4

    # Check 2: Known URL shortener hiding the real destination.
    if not is_ip and _is_shortener(domain):
        indicators.append("url_shortener")
        reasons.append(f"Uses URL shortener '{domain}', which hides the true destination.")
        risk_score += 2

    # Check 3: Suspicious/unusual domain extension (TLD).
    if not is_ip:
        matched_tld = _find_suspicious_tld(domain)
        if matched_tld:
            indicators.append("suspicious_tld")
            reasons.append(f"Uses an unusual/commonly abused domain extension ('{matched_tld}').")
            risk_score += 2

    # Check 4: Misleading phishing words inside the URL.
    keyword_hits = _find_misleading_keywords(searchable_text)
    if keyword_hits:
        indicators.append("misleading_keyword")
        hits_str = ", ".join(keyword_hits)
        reasons.append(f"Contains misleading/sensitive keyword(s): {hits_str}.")
        risk_score += 2

    # Check 5: Unencrypted HTTP link instead of HTTPS.
    if has_explicit_http:
        indicators.append("insecure_http")
        reasons.append("Uses unencrypted HTTP instead of HTTPS.")
        risk_score += 1

    return {
        "original_url": original_url,
        "normalized_url": normalized_url,
        "domain": domain,
        "timestamp": timestamp,
        "sender": sender,
        "suspicious_indicators": indicators,
        "reasons": reasons,
        "reason": " | ".join(reasons) if reasons else "No suspicious patterns detected.",
        "risk_score": risk_score,
        "risk_level": _calculate_risk_level(risk_score),
        "is_suspicious": bool(indicators),
        "shared_by_senders": 1,
    }


def check_links(
    messages: Any,
    repeated_domain_min_count: int = 2,
) -> dict[str, Any]:
    """Extract and analyze all URLs across parsed chat messages (offline only).

    Args:
        messages: Parsed chat records from `chat_parser.py` (list of dicts with
            `"timestamp"`, `"sender"`, and `"message"`), or a Pandas DataFrame.
        repeated_domain_min_count: Minimum occurrences for a domain to appear in
            `repeated_domains` (default: 2).

    Returns:
        Dictionary containing:
        - `total_messages_scanned`
        - `total_links_found`
        - `suspicious_link_count`
        - `links`: Every extracted link record, sorted highest risk first.
        - `suspicious_links`: Subset of `links` with at least one indicator.
        - `repeated_links`: URLs shared by 2 or more distinct senders.
        - `repeated_domains`: Domains appearing at least `repeated_domain_min_count` times.
    """
    if (
        isinstance(repeated_domain_min_count, bool)
        or not isinstance(repeated_domain_min_count, int)
        or repeated_domain_min_count < 1
    ):
        raise ValueError(
            "repeated_domain_min_count must be an integer >= 1, "
            f"got {repeated_domain_min_count!r}."
        )

    records = _normalize_records(messages)
    if not records:
        return {
            "total_messages_scanned": 0,
            "total_links_found": 0,
            "suspicious_link_count": 0,
            "links": [],
            "suspicious_links": [],
            "repeated_links": [],
            "repeated_domains": [],
        }

    # Step 1: Extract every URL and run per-link offline heuristic checks.
    extracted_links: list[dict[str, Any]] = []
    for record in records:
        raw_message = record.get("message")
        if not isinstance(raw_message, str):
            continue

        urls = extract_urls(raw_message)
        if not urls:
            continue

        timestamp = record.get("timestamp")
        sender = str(record.get("sender") or "Unknown").strip() or "Unknown"

        for url in urls:
            extracted_links.append(_analyze_single_url(url, timestamp, sender))

    if not extracted_links:
        return {
            "total_messages_scanned": len(records),
            "total_links_found": 0,
            "suspicious_link_count": 0,
            "links": [],
            "suspicious_links": [],
            "repeated_links": [],
            "repeated_domains": [],
        }

    # Step 2: Detect repeated URLs shared by multiple distinct senders.
    url_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in extracted_links:
        url_groups[item["normalized_url"]].append(item)

    repeated_links: list[dict[str, Any]] = []
    for norm_url, group in url_groups.items():
        unique_senders = sorted({entry["sender"] for entry in group})
        sender_count = len(unique_senders)

        for entry in group:
            entry["shared_by_senders"] = sender_count

        domain = group[0]["domain"]
        trusted = any(domain == d or domain.endswith("." + d) for d in TRUSTED_DOMAINS)
        if sender_count >= 2 and not trusted:
            # Flag every copy of a link coordinated across multiple senders.
            for entry in group:
                entry["suspicious_indicators"].append("repeated_across_senders")
                entry["reasons"].append(
                    f"Same link was shared by {sender_count} different senders."
                )
                entry["risk_score"] += 2
                entry["risk_level"] = _calculate_risk_level(entry["risk_score"])
                entry["reason"] = " | ".join(entry["reasons"])
                entry["is_suspicious"] = True

            repeated_links.append(
                {
                    "url": group[0]["original_url"],
                    "normalized_url": norm_url,
                    "domain": group[0]["domain"],
                    "count": len(group),
                    "unique_senders": sender_count,
                    "senders": unique_senders,
                    "timestamps": [entry["timestamp"] for entry in group],
                }
            )

    repeated_links.sort(key=lambda item: (-item["unique_senders"], -item["count"], item["normalized_url"]))

    # Step 3: Identify domains appearing repeatedly across the chat.
    domain_counts: Counter[str] = Counter()
    domain_senders: dict[str, set[str]] = defaultdict(set)
    domain_urls: dict[str, set[str]] = defaultdict(set)

    for item in extracted_links:
        domain = item["domain"]
        if not domain:
            continue
        domain_counts[domain] += 1
        domain_senders[domain].add(item["sender"])
        domain_urls[domain].add(item["normalized_url"])

    repeated_domains: list[dict[str, Any]] = []
    for domain, count in domain_counts.most_common():
        if count >= repeated_domain_min_count:
            repeated_domains.append(
                {
                    "domain": domain,
                    "count": count,
                    "unique_senders": len(domain_senders[domain]),
                    "senders": sorted(domain_senders[domain]),
                    "unique_urls": len(domain_urls[domain]),
                }
            )

    # Sort extracted links by risk score descending, then chronologically.
    extracted_links.sort(
        key=lambda item: (
            -item["risk_score"],
            item["timestamp"] if isinstance(item["timestamp"], datetime) else datetime.max,
        )
    )
    suspicious_links = [item for item in extracted_links if item["is_suspicious"]]

    return {
        "total_messages_scanned": len(records),
        "total_links_found": len(extracted_links),
        "suspicious_link_count": len(suspicious_links),
        "links": extracted_links,
        "suspicious_links": suspicious_links,
        "repeated_links": repeated_links,
        "repeated_domains": repeated_domains,
    }


# ---------------------------------------------------------------------------
# Fictional Test Data & Automated Tests
# ---------------------------------------------------------------------------

def _build_fictional_messages() -> list[dict[str, Any]]:
    """Create fictional parsed messages with safe RFC-reserved/example URLs."""
    return [
        {
            "timestamp": datetime(2026, 1, 14, 9, 0, 0),
            "sender": "Rohan Mehta",
            "message": "Good morning! Check official filings at https://www.sebi.gov.in/filings.html before investing.",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 5, 0),
            "sender": "Priya Nair",
            "message": "No links in this message, just reminding everyone to stay cautious.",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 10, 0),
            "sender": "+91 ******3210",
            "message": "VIP pool is open! Join via bit.ly/alpha-demo-vip right now!",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 14, 0),
            "sender": "+91 ******7788",
            "message": "Same link worked for me: https://bit.ly/alpha-demo-vip and see https://bit.ly/alpha-results.",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 20, 0),
            "sender": "VIP Admin (+1 ******0199)",
            "message": "Claim your signup bonus here: http://alpha-bonus-portal.xyz/login?verify=1",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 25, 0),
            "sender": "+91 ******4455",
            "message": "Direct wallet dashboard: http://192.0.2.45:8080/wallet/connect",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 30, 0),
            "sender": "+91 ******3210",
            "message": "Also check our mirror: https://alpha-bonus-portal.xyz/claim-reward",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 35, 0),
            "sender": "******9901",
            "message": "   ",  # Blank message should be ignored safely.
        },
    ]


def _format_summary(report: dict[str, Any]) -> str:
    """Format link analysis results as a readable terminal summary."""
    lines = [
        f"Summary: messages={report['total_messages_scanned']}, "
        f"links={report['total_links_found']}, "
        f"suspicious={report['suspicious_link_count']}, "
        f"repeated_links={len(report['repeated_links'])}, "
        f"repeated_domains={len(report['repeated_domains'])}",
        "",
        "EXTRACTED LINKS:",
    ]

    if not report["links"]:
        lines.append("  (no links found)")
    else:
        for idx, link in enumerate(report["links"], start=1):
            ts = (
                link["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
                if isinstance(link["timestamp"], datetime)
                else str(link["timestamp"])
            )
            indicators = ", ".join(link["suspicious_indicators"]) or "none"
            lines.append(
                f"  [{idx}] {link['risk_level']} (score={link['risk_score']}) | {link['original_url']}\n"
                f"      Domain    : {link['domain']}\n"
                f"      Time      : {ts}\n"
                f"      Sender    : {link['sender']}\n"
                f"      Indicators: {indicators}\n"
                f"      Reason    : {link['reason']}"
            )

    lines.append("")
    lines.append("REPEATED LINKS (SHARED BY MULTIPLE SENDERS):")
    if not report["repeated_links"]:
        lines.append("  (none)")
    else:
        for item in report["repeated_links"]:
            lines.append(
                f"  - {item['normalized_url']} | count={item['count']} | "
                f"unique_senders={item['unique_senders']} | senders={item['senders']}"
            )

    lines.append("")
    lines.append("REPEATED DOMAINS:")
    if not report["repeated_domains"]:
        lines.append("  (none)")
    else:
        for item in report["repeated_domains"]:
            lines.append(
                f"  - {item['domain']} | count={item['count']} | "
                f"unique_urls={item['unique_urls']} | unique_senders={item['unique_senders']}"
            )

    return "\n".join(lines)


def _run_tests() -> dict[str, Any]:
    """Run offline unit and integration tests for link_checker.py."""
    messages = _build_fictional_messages()
    report = check_links(messages)

    # 1. Verify total counts (7 URLs across the fictional messages; 1 clean, 6 suspicious).
    assert report["total_messages_scanned"] == 8
    assert report["total_links_found"] == 7, f"Expected 7 links, got {report['total_links_found']}"
    assert report["suspicious_link_count"] == 6

    # 2. Verify required keys on every extracted link.
    required_keys = {
        "original_url",
        "domain",
        "timestamp",
        "sender",
        "suspicious_indicators",
        "risk_level",
        "reason",
    }
    for link in report["links"]:
        assert required_keys.issubset(link.keys())
        assert link["risk_level"] in {"Low", "Medium", "High"}

    # 3. Verify specific detections.
    by_url = {link["original_url"]: link for link in report["links"]}

    clean = by_url["https://www.sebi.gov.in/filings.html"]
    assert clean["domain"] == "sebi.gov.in"
    assert clean["is_suspicious"] is False
    assert clean["risk_level"] == "Low"

    short_bare = by_url["bit.ly/alpha-demo-vip"]
    assert short_bare["domain"] == "bit.ly"
    assert "url_shortener" in short_bare["suspicious_indicators"]
    assert "repeated_across_senders" in short_bare["suspicious_indicators"]
    assert "insecure_http" not in short_bare["suspicious_indicators"]  # No explicit http://

    short_https = by_url["https://bit.ly/alpha-demo-vip"]
    assert "url_shortener" in short_https["suspicious_indicators"]
    assert "repeated_across_senders" in short_https["suspicious_indicators"]
    assert len(report["repeated_links"]) == 1
    assert report["repeated_links"][0]["normalized_url"] == "bit.ly/alpha-demo-vip"
    assert report["repeated_links"][0]["unique_senders"] == 2

    phishing = by_url["http://alpha-bonus-portal.xyz/login?verify=1"]
    assert phishing["risk_level"] == "High"
    for ind in ("suspicious_tld", "misleading_keyword", "insecure_http"):
        assert ind in phishing["suspicious_indicators"]

    ip_link = by_url["http://192.0.2.45:8080/wallet/connect"]
    assert ip_link["domain"] == "192.0.2.45"
    assert ip_link["risk_level"] == "High"
    assert "ip_address_host" in ip_link["suspicious_indicators"]
    assert "misleading_keyword" in ip_link["suspicious_indicators"]
    assert "insecure_http" in ip_link["suspicious_indicators"]

    # 4. Repeated domains check (bit.ly appears 3x, alpha-bonus-portal.xyz appears 2x).
    repeated_dom_map = {item["domain"]: item for item in report["repeated_domains"]}
    assert repeated_dom_map["bit.ly"]["count"] == 3
    assert repeated_dom_map["alpha-bonus-portal.xyz"]["count"] == 2

    # 5. Repeated link shared across multiple senders (identical scheme+host+path).
    coord_msgs = [
        {"timestamp": datetime(2026, 1, 15, 10, 0), "sender": "A", "message": "Join https://tinyurl.com/demo-vip!"},
        {"timestamp": datetime(2026, 1, 15, 10, 2), "sender": "B", "message": "Hurry: https://tinyurl.com/demo-vip/"},
    ]
    coord_report = check_links(coord_msgs)
    assert len(coord_report["repeated_links"]) == 1
    assert coord_report["repeated_links"][0]["unique_senders"] == 2
    assert coord_report["repeated_links"][0]["count"] == 2
    for link in coord_report["links"]:
        assert "repeated_across_senders" in link["suspicious_indicators"]
        assert link["risk_level"] == "High"

    # 6. Empty input and messages with no links handled safely.
    empty = check_links([])
    assert empty["total_messages_scanned"] == 0
    assert empty["total_links_found"] == 0
    assert empty["links"] == []

    no_links = check_links([messages[1], messages[7], {"timestamp": None, "sender": "X", "message": None}])
    assert no_links["total_messages_scanned"] == 3
    assert no_links["total_links_found"] == 0

    # 7. Validation checks.
    for exc_type, action in [
        (TypeError, lambda: check_links("not a list")),
        (ValueError, lambda: check_links(messages, repeated_domain_min_count=0)),
        (ValueError, lambda: check_links(messages, repeated_domain_min_count=True)),  # type: ignore[arg-type]
        (ValueError, lambda: check_links([{"sender": "A"}])),
    ]:
        try:
            action()
        except exc_type:
            pass
        else:
            raise AssertionError(f"Expected {exc_type.__name__} to be raised.")

    # 8. Direct integration test with chat_parser.py output format.
    from chat_parser import parse_chat_text

    sample_export = "\n".join(
        [
            "14/01/2026, 09:00 - Messages and calls are end-to-end encrypted.",
            "14/01/2026, 09:05 - +91 98765 43210: Verify wallet now: http://vip-claim.top/login",
            "14/01/2026, 09:06 - +91 91234 56789: Verify wallet now: http://vip-claim.top/login",
        ]
    )
    parsed = parse_chat_text(sample_export)
    integrated = check_links(parsed)
    assert integrated["total_links_found"] == 2
    assert len(integrated["repeated_links"]) == 1
    assert integrated["links"][0]["sender"] in {"+91 ******3210", "+91 ******6789"}
    assert integrated["links"][0]["risk_level"] == "High"

    return report


if __name__ == "__main__":
    analysis = _run_tests()
    print("ALL TESTS PASSED\n")
    print(_format_summary(analysis))
