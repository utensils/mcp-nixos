"""Utility functions for MCP-NixOS server."""

import os
import re
from contextlib import suppress
from datetime import UTC, datetime
from http.cookiejar import DefaultCookiePolicy
from types import TracebackType
from typing import Any, TypedDict

import requests
from bs4 import BeautifulSoup
from bs4.element import CData, NavigableString, PageElement, Tag
from requests.adapters import HTTPAdapter
from urllib3.exceptions import ProtocolError, ReadTimeoutError
from urllib3.util.retry import Retry

from .config import DocumentParseError

_ERROR_BODY_CHUNK_SIZE = 65_536
_ERROR_BODY_DRAIN_LIMIT = 262_144  # 256 KiB cap before discarding the socket
_HTTP_ALLOWED_METHODS = frozenset({"GET", "HEAD", "POST"})


class _Retry(Retry):
    """Status/keep-alive retry policy that propagates read timeouts and bounds error-body draining."""

    def increment(
        self,
        method: str | None = None,
        url: str | None = None,
        response: Any = None,
        error: Exception | None = None,
        _pool: Any = None,
        _stacktrace: TracebackType | None = None,
    ) -> Retry:
        # Never retry read timeouts; re-raise directly so requests maps them to requests.Timeout.
        if isinstance(error, ReadTimeoutError):
            raise error.with_traceback(_stacktrace)
        # Drain retryable error bodies here so a stalled body raises ReadTimeoutError instead of
        # being swallowed by urllib3's drain_conn(), while capping bytes so huge/trickling bodies
        # cannot hold a worker thread indefinitely.
        if response is not None and response.status in self.status_forcelist and self.total:
            drained = 0
            with suppress(ProtocolError):  # a cut-off body is still retried
                while chunk := response.read(_ERROR_BODY_CHUNK_SIZE, decode_content=False):
                    drained += len(chunk)
                    if drained >= _ERROR_BODY_DRAIN_LIMIT:
                        response.close()
                        response.release_conn()
                        break
        return super().increment(method, url, response, error, _pool, _stacktrace)


# One stateless session for all requests: reuses connections and retries transient 502/503/504
# plus a single stale keep-alive ProtocolError (e.g. RemoteDisconnected).
# - Cookie persistence is disabled so HTTP remains stateless and thread-safe across workers.
# - connect=0, other=0: unreachable hosts and TLS errors fail fast without tripling timeouts.
# - read=1: allows one retry on stale keep-alive disconnects; ReadTimeoutError is re-raised above.
# - raise_on_status=False: callers get the last response so raise_for_status() still decides.
# - respect_retry_after_header=False: a long Retry-After must not hold up a worker thread.
HTTP = requests.Session()
HTTP.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))
_adapter = HTTPAdapter(
    pool_connections=16,
    max_retries=_Retry(
        total=2,
        connect=0,
        read=1,
        other=0,
        backoff_factor=0.3,
        status_forcelist=(502, 503, 504),
        allowed_methods=_HTTP_ALLOWED_METHODS,
        raise_on_status=False,
        respect_retry_after_header=False,
    ),
)
HTTP.mount("https://", _adapter)
HTTP.mount("http://", _adapter)


def strip_html(html: str | None) -> str:
    """Strip HTML tags and clean up text for plain text output."""
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(separator=" ")
    # Clean up whitespace
    text = " ".join(text.split())
    return text.strip()


def error(msg: str, code: str = "ERROR") -> str:
    msg = str(msg) if msg is not None else ""
    return f"Error ({code}): {msg}"


def _option_matches(name: str, query: str, prefix: str) -> bool:
    """Return whether an option name matches the requested filters."""
    if query and query.lower() not in name.lower():
        return False
    if not prefix or name == prefix:
        return True
    prefix_dot = prefix if prefix.endswith(".") else prefix + "."
    return name.startswith(prefix_dot)


def score_option_match(name: str, description: str, query: str) -> int:
    """Score how well an option matches a query, prioritizing path matches.

    Tiers: exact path (100), leading path prefix (80), complete dot-separated
    path segment(s) (70 minus the segment position, floored at 62), name
    substring (60), description substring (20). The segment tier ranks
    ``programs.git.enable`` above ``programs.bun.enableGitIntegration`` for
    the query ``git``, and the position penalty ranks it above deeper segment
    matches such as ``programs.difftastic.git.enable``.
    """
    query_cf = query.casefold()
    if not query_cf:
        return 0
    name_cf = name.casefold()

    if name_cf == query_cf:
        return 100
    if name_cf.startswith(query_cf + "."):
        return 80

    name_parts = name_cf.split(".")
    query_parts = query_cf.split(".")
    for start in range(len(name_parts) - len(query_parts) + 1):
        if name_parts[start : start + len(query_parts)] == query_parts:
            return 70 - min(start, 8)

    if query_cf in name_cf:
        return 60
    if query_cf in description.casefold():
        return 20
    return 0


def _extract_heading_option_name(node: Tag) -> str:
    """Extract an option name from an mdBook heading without corrupting `__x__`.

    mdBook renders markdown emphasis inside option names (turning `__config__`
    into `<strong>config</strong>` and `_foo_` into `<em>foo</em>`). Rebuilding
    those wrappers recovers the canonical option name while keeping rendered
    `<name>` placeholders intact.
    """
    parts: list[str] = []
    for child in node.children:
        if isinstance(child, Tag):
            inner = _extract_heading_option_name(child)
            if child.name == "strong":
                parts.append(f"__{inner}__")
            elif child.name == "em":
                parts.append(f"_{inner}_")
            else:
                parts.append(inner)
        else:
            parts.append(str(child))
    return "".join(parts).strip()


_INLINE_BREAK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "br",
        "caption",
        "dd",
        "details",
        "div",
        "dl",
        "dt",
        "figcaption",
        "figure",
        "footer",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "summary",
        "table",
        "tbody",
        "td",
        "tfoot",
        "th",
        "thead",
        "tr",
        "ul",
    }
)
_INLINE_SKIP_TAGS = frozenset({"script", "style", "template"})
_INLINE_TEXT_TYPES = (NavigableString, CData)


def _extract_inline_text(tag: Tag) -> str:
    """Extract readable text without splitting inline tags like <code>."""
    parts: list[str] = []
    stack: list[PageElement | None] = list(reversed(tag.contents))
    while stack:
        node = stack.pop()
        if node is None:
            parts.append(" ")
        elif isinstance(node, Tag):
            if node.name in _INLINE_SKIP_TAGS:
                continue
            if node.name in _INLINE_BREAK_TAGS:
                parts.append(" ")
                stack.append(None)
            stack.extend(reversed(node.contents))
        elif type(node) in _INLINE_TEXT_TYPES:
            parts.append(str(node))
    return " ".join("".join(parts).split())


def _extract_code_block_text(tag: Tag) -> str:
    """Extract code block text preserving newlines and indentation."""
    raw = tag.get_text("").replace("\xa0", " ")
    return "\n".join(line.rstrip() for line in raw.splitlines()).strip("\n")


def _extract_option_fields(elements: list[Tag]) -> dict[str, str]:
    """Extract full description, type, default, and example from option body elements."""
    description_parts: list[str] = []
    type_info = ""
    default_info = ""
    example_info = ""
    section = "description"

    for elem in elements:
        if elem.name == "p":
            label_tag = elem.find("em")
            label_text = label_tag.get_text(" ", strip=True) if isinstance(label_tag, Tag) else ""
            full_text = _extract_inline_text(elem)

            if label_text == "Type:" or full_text.startswith("Type:"):
                section = "type"
                type_info = full_text.removeprefix("Type:").strip()
            elif label_text == "Default:" or full_text.startswith("Default:"):
                section = "default"
                inline = full_text.removeprefix("Default:").strip()
                if inline:
                    default_info = inline
            elif label_text == "Example:" or full_text.startswith("Example:"):
                section = "example"
                inline = full_text.removeprefix("Example:").strip()
                if inline:
                    example_info = inline
            elif label_text in {"Declared by:", "Defined by:"} or full_text.startswith(("Declared by:", "Defined by:")):
                section = "declared"
            elif section == "description" and full_text:
                description_parts.append(full_text)
        elif elem.name == "pre":
            code_text = _extract_code_block_text(elem)
            if not code_text:
                continue
            if section == "default" and not default_info:
                default_info = code_text
            elif section == "example" and not example_info:
                example_info = code_text
            elif section == "description":
                description_parts.append(code_text)
        elif elem.name == "dl" and section == "description":
            items: list[str] = []
            for dt in elem.find_all("dt", recursive=False):
                term = _extract_inline_text(dt)
                dd = dt.find_next_sibling("dd")
                detail = _extract_inline_text(dd) if isinstance(dd, Tag) else ""
                if term and detail:
                    items.append(f"- {term}: {detail}")
                elif term:
                    items.append(f"- {term}")
            if items:
                description_parts.append("\n".join(items))
        elif elem.name in {"ul", "ol"} and section == "description":
            items = [f"- {text}" for li in elem.find_all("li", recursive=False) if (text := _extract_inline_text(li))]
            if items:
                description_parts.append("\n".join(items))
        elif elem.name == "span" and "term" in (elem.get("class") or []) and "Type:" in elem.get_text():
            section = "type"
            type_info = _extract_inline_text(elem).removeprefix("Type:").strip()

    fields: dict[str, str] = {
        "description": "\n\n".join(description_parts),
        "type": type_info,
    }
    if default_info:
        fields["default"] = default_info
    if example_info:
        fields["example"] = example_info
    return fields


def _parse_home_manager_mdbook(soup: BeautifulSoup, query: str, prefix: str, limit: int | None) -> list[dict[str, str]]:
    """Parse options from an mdBook-style document (Home Manager docs)."""
    options: list[dict[str, str]] = []

    for heading in soup.select('h2[id^="opt-"]'):
        anchor = heading.find("a", class_="header")
        target = anchor if isinstance(anchor, Tag) else heading
        name = _extract_heading_option_name(target)
        if not name or not _option_matches(name, query, prefix):
            continue

        body_elements: list[Tag] = []
        for sibling in heading.next_siblings:
            if not isinstance(sibling, Tag):
                continue
            if sibling.name in {"h1", "h2"}:
                break
            body_elements.append(sibling)

        option: dict[str, str] = {"name": name, **_extract_option_fields(body_elements)}
        options.append(option)
        if limit is not None and len(options) >= limit:
            break

    return options


def parse_html_options(url: str, query: str = "", prefix: str = "", limit: int | None = 100) -> list[dict[str, str]]:
    try:
        resp = HTTP.get(url, timeout=30)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.content, "html.parser")

        # Dispatch on document structure, not URL: mdBook option docs (Home
        # Manager) mark each option with an h2 "opt-" heading, while DocBook
        # manuals (nix-darwin) use dt/dd definition lists.
        if soup.select_one('h2[id^="opt-"]') is not None:
            return _parse_home_manager_mdbook(soup, query, prefix, limit)

        options: list[dict[str, str]] = []
        has_opt_anchors = soup.select_one('dt a[id^="opt-"]') is not None
        dts = soup.find_all("dt")

        for dt in dts:
            # Skip nested <dl>/<dt> lists inside an option's <dd> description
            # (e.g. nix-darwin enum value descriptions like Background/Standard).
            if dt.find_parent("dd") is not None:
                continue

            opt_anchor = dt.find("a", id=re.compile(r"^opt-"))
            if has_opt_anchors and opt_anchor is None:
                continue

            name = ""
            if "home-manager" in url:
                anchor = dt.find("a", id=True)
                if anchor:
                    anchor_id = str(anchor.get("id", ""))
                    if anchor_id.startswith("opt-"):
                        name = anchor_id[4:]
                        name = name.replace("_name_", "<name>")
                else:
                    name_elem = dt.find(string=True, recursive=False)
                    if name_elem:
                        name = name_elem.strip()
                    else:
                        name = dt.get_text(strip=True)
            else:
                name = dt.get_text(strip=True)

            if "." not in name and len(name.split()) > 1:
                continue
            if not _option_matches(name, query, prefix):
                continue

            dd = dt.find_next_sibling("dd")
            if dd:
                direct_tags = [child for child in dd.children if isinstance(child, Tag)]
                fields = _extract_option_fields(direct_tags)
                if not fields["description"]:
                    text = dd.get_text(strip=True)
                    fields["description"] = text.split("\n")[0] if text else ""
                if not fields["type"]:
                    type_elem = dd.find("span", class_="term")
                    if type_elem and "Type:" in type_elem.get_text():
                        fields["type"] = _extract_inline_text(type_elem).removeprefix("Type:").strip()

                options.append({"name": name, **fields})
                if limit is not None and len(options) >= limit:
                    break
        return options
    except Exception as exc:
        raise DocumentParseError(f"Failed to fetch docs: {str(exc)}") from exc


# =============================================================================
# Version helpers
# =============================================================================


def _version_key(version_str: str) -> tuple[int, int, int]:
    try:
        parts = version_str.split(".")
        numeric_parts = []
        for part in parts[:3]:
            numeric = ""
            for char in part:
                if char.isdigit():
                    numeric += char
                else:
                    break
            numeric_parts.append(int(numeric) if numeric else 0)
        while len(numeric_parts) < 3:
            numeric_parts.append(0)
        return (numeric_parts[0], numeric_parts[1], numeric_parts[2])
    except Exception:
        return (0, 0, 0)


def _format_release(release: dict[str, Any], package_name: str | None = None) -> list[str]:
    """Format a single release entry with version, date, platforms, and commit info.

    Handles v1/pkg format where:
    - platforms is an array of system names ["x86_64-linux", ...]
    - commit_hash is at the release level
    - systems is a dict with system info including attr_paths
    - last_updated is an epoch timestamp (int)
    """
    results: list[str] = []
    version = release.get("version", "unknown")

    results.append(f"* {version}")

    # Handle last_updated as either ISO string or epoch timestamp
    last_updated = release.get("last_updated")
    if last_updated:
        try:
            if isinstance(last_updated, int | float):
                # Epoch timestamp - use UTC to match NixHub's timezone
                dt = datetime.fromtimestamp(last_updated, tz=UTC)
            else:
                # ISO string
                dt = datetime.fromisoformat(str(last_updated).replace("Z", "+00:00"))
            results.append(f"  Updated: {dt.strftime('%Y-%m-%d')}")
        except Exception:
            pass  # Skip malformed timestamps; omit Updated line rather than failing

    # Platforms can be either:
    # 1. Array of system names: ["x86_64-linux", "aarch64-darwin", ...]
    # 2. Array of dicts with "system" key (old format)
    platforms = release.get("platforms", [])
    if platforms:
        platform_systems: set[str] = set()
        for p in platforms:
            if isinstance(p, str):
                # Direct system name
                platform_systems.add(p)
            elif isinstance(p, dict):
                # Dict with "system" key
                sys = p.get("system", "")
                if sys:
                    platform_systems.add(sys)

        if platform_systems:
            # Simplify platform display
            has_linux = any("linux" in s for s in platform_systems)
            has_darwin = any("darwin" in s for s in platform_systems)
            if has_linux and has_darwin:
                results.append("  Platforms: Linux and macOS")
            elif has_linux:
                results.append("  Platforms: Linux")
            elif has_darwin:
                results.append("  Platforms: macOS")
            else:
                results.append(f"  Platforms: {', '.join(sorted(platform_systems))}")

    # Show commit info - in v1/pkg format, commit_hash is at release level
    commit = release.get("commit_hash", "")
    if commit and re.match(r"^[a-fA-F0-9]{40}$", commit):
        results.append(f"  Nixpkgs commit: {commit}")

        # Get attribute path from systems dict
        systems_dict = release.get("systems", {})
        if isinstance(systems_dict, dict):
            for sys_info in systems_dict.values():
                if isinstance(sys_info, dict):
                    attr_paths = sys_info.get("attr_paths", [])
                    if attr_paths:
                        results.append(f"  Attribute: {attr_paths[0]}")
                        break
    return results


def _format_size(size: int) -> str:
    """Format file size in human-readable form."""
    if size < 1024:
        return f"{size} B"
    elif size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    elif size < 1024 * 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    else:
        return f"{size / (1024 * 1024 * 1024):.1f} GB"


# =============================================================================
# NarInfo parsing
# =============================================================================


class NarInfo(TypedDict, total=False):
    """Typed dictionary for parsed narinfo data."""

    file_size: int
    nar_size: int
    compression: str
    store_path: str
    url: str


def _parse_narinfo(text: str) -> NarInfo:
    """Parse a narinfo file and return key fields."""
    result: NarInfo = {}
    for line in text.split("\n"):
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        value = value.strip()

        if key == "filesize":
            try:
                result["file_size"] = int(value)
            except ValueError:
                pass  # Skip malformed values; omit field rather than failing parse
        elif key == "narsize":
            try:
                result["nar_size"] = int(value)
            except ValueError:
                pass  # Skip malformed values; omit field rather than failing parse
        elif key == "compression":
            result["compression"] = value
        elif key == "storepath":
            result["store_path"] = value
        elif key == "url":
            result["url"] = value

    return result


# =============================================================================
# Path validation and file utilities
# =============================================================================


def _validate_store_path(path: str) -> bool:
    """Validate that a path is within /nix/store/ and doesn't escape."""
    try:
        # Resolve the path to handle symlinks and relative components
        real_path = os.path.realpath(path)
        # Must be under /nix/store/
        return real_path.startswith("/nix/store/")
    except (OSError, ValueError):
        return False


def _is_binary_file(file_path: str, sample_size: int = 8192) -> bool:
    """Check if a file appears to be binary by looking for null bytes."""
    try:
        with open(file_path, "rb") as f:
            chunk = f.read(sample_size)
            return b"\x00" in chunk
    except OSError:
        return True  # Assume binary if we can't read it


def _read_file_with_limit(file_path: str, limit: int) -> tuple[list[str], int]:
    """Read a file with line limit (runs in thread pool).

    Returns (lines, total_lines) tuple.
    """
    with open(file_path, encoding="utf-8", errors="replace") as f:
        lines = []
        total_lines = 0
        for i, line in enumerate(f):
            total_lines += 1
            if i < limit:
                lines.append(line.rstrip("\n\r"))
    return lines, total_lines
