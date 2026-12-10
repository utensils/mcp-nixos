"""NixOS Wiki source (wiki.nixos.org)."""

import html as html_lib
import re
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from ..config import WIKI_API
from ..utils import error

# Language codes used by MediaWiki's Translate extension for `/<lang>` subpages
# (e.g. `Flakes/zh`, `Flakes/fr`, `Flakes/en`). Filtering these out prevents a
# single translated article from consuming all search result slots.
_WIKI_TRANSLATED_LANGS: frozenset[str] = frozenset(
    {
        "ar",
        "bg",
        "bn",
        "ca",
        "cs",
        "da",
        "de",
        "el",
        "en",
        "eo",
        "es",
        "et",
        "eu",
        "fa",
        "fi",
        "fr",
        "gl",
        "he",
        "hi",
        "hr",
        "hu",
        "id",
        "it",
        "ja",
        "ko",
        "lt",
        "lv",
        "nb",
        "nl",
        "no",
        "pl",
        "pt",
        "pt-br",
        "ro",
        "ru",
        "sk",
        "sl",
        "sr",
        "sv",
        "th",
        "tr",
        "uk",
        "vi",
        "zh",
        "zh-cn",
        "zh-hans",
        "zh-hant",
        "zh-tw",
    }
)

# The wiki's Translate markup is not rendered, so `<translate>`, `<tvar ...>`,
# and `<!--T:123-->` unit markers survive into page text and search snippets.
_WIKI_TRANSLATE_MARKUP = re.compile(r"</?(?:translate|tvar\b[^>]*)>|<!--T:\d+-->")
_WIKI_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.;:!?)\]])")
_WIKI_TEMPLATE_RE = re.compile(r"\{\{[^{}]*\}\}")
_WIKI_LINK_RE = re.compile(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]")
_WIKI_LEADING_LINK_FRAGMENT_RE = re.compile(r"^(\.{3})?[^\[\]]*\|([^|\[\]]+)\]\]")
_WIKI_TRAILING_OPEN_LINK_RE = re.compile(r"\[\[(?:[^|\]]*\|)?([^|\]]*)$")
_WIKI_EXT_LINK_RE = re.compile(r"\[https?://\S+(?:\s+([^\]]+))?\]")
_WIKI_HEADING_RE = re.compile(r"={2,}\s*([^=]+?)\s*={2,}")
_WIKI_EMPHASIS_RE = re.compile(r"'{2,}")
_WIKI_TEMPLATE_PARAM_RE = re.compile(r"(?:^|\|)\s*[a-zA-Z0-9_-]+\s*=")


def _is_translated_subpage(title: str) -> bool:
    """Return True if a wiki title is a Translate-extension language subpage."""
    if "/" not in title:
        return False
    suffix = title.rsplit("/", 1)[-1].lower()
    return suffix in _WIKI_TRANSLATED_LANGS


def _clean_wiki_snippet(raw_snippet: str) -> str:
    """Strip HTML, Translate markup, and raw wikitext artifacts from a search snippet."""
    if not raw_snippet:
        return ""
    # Use empty separator so `<span class="searchmatch">` inside words/URLs
    # does not split tokens, then unescape double-encoded entities such as
    # `&amp;mdash;` and `&lt;!--T:4--&gt;`.
    text = BeautifulSoup(raw_snippet, "html.parser").get_text("")
    text = html_lib.unescape(text)
    text = _WIKI_TRANSLATE_MARKUP.sub(" ", text)
    if "<" in text:
        text = BeautifulSoup(text, "html.parser").get_text(" ")
    # Strip simple template invocations (loop once for shallow nesting)
    for _ in range(2):
        updated = _WIKI_TEMPLATE_RE.sub(" ", text)
        if updated == text:
            break
        text = updated
    text = _WIKI_LINK_RE.sub(r"\1", text)
    text = _WIKI_LEADING_LINK_FRAGMENT_RE.sub(lambda m: f"{m.group(1) or ''}{m.group(2)}", text)
    text = _WIKI_TRAILING_OPEN_LINK_RE.sub(r"\1", text)
    text = _WIKI_EXT_LINK_RE.sub(lambda m: m.group(1) or "", text)
    text = _WIKI_HEADING_RE.sub(r"\1", text)
    text = _WIKI_EMPHASIS_RE.sub("", text)
    text = " ".join(text.split())
    text = _WIKI_SPACE_BEFORE_PUNCT.sub(r"\1", text)
    # MediaWiki search snippets sometimes slice into the middle of an unclosed
    # template call (`...ber=13.8|title=...|subsection=...`). Drop those rather
    # than surfacing broken template syntax.
    if len(_WIKI_TEMPLATE_PARAM_RE.findall(text)) >= 2 and "|" in text:
        return ""
    return text


def _is_redirect_snippet(snippet: str) -> bool:
    """Return True if a cleaned snippet is just a MediaWiki `#REDIRECT` stub."""
    return snippet.lstrip().lower().startswith("#redirect")


def _search_wiki(query: str, limit: int) -> str:
    """Search NixOS Wiki via MediaWiki API."""
    try:
        # Normalize query: replace hyphens with spaces for better MediaWiki search matching
        # e.g., "home-manager" -> "home manager" finds "Home Manager" page
        normalized_query = query.replace("-", " ")
        # Over-fetch so filtering out translated subpages and redirect stubs
        # still leaves up to `limit` primary articles. Pair `list=search` with
        # `generator=search&prop=info` in one request so redirects whose snippet
        # is empty (e.g. `Package installation`) are still detected via page info.
        fetch_limit = min(max(limit * 4, limit + 10), 50)
        params: dict[str, str | int] = {
            "action": "query",
            "list": "search",
            "srsearch": normalized_query,
            "srlimit": fetch_limit,
            "generator": "search",
            "gsrsearch": normalized_query,
            "gsrlimit": fetch_limit,
            "prop": "info",
            "format": "json",
            "utf8": "1",
        }
        resp = requests.get(WIKI_API, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        query_data = data.get("query", {})
        raw_results = query_data.get("search", [])
        if not raw_results:
            return f"No wiki articles found matching '{query}'"

        pages = query_data.get("pages", {})
        redirect_titles = {
            str(page.get("title", "")) for page in pages.values() if isinstance(page, dict) and "redirect" in page
        }

        filtered: list[tuple[dict[str, object], str]] = []
        fallback: list[tuple[dict[str, object], str]] = []
        for item in raw_results:
            title = str(item.get("title", ""))
            cleaned_snippet = _clean_wiki_snippet(str(item.get("snippet", "")))
            fallback.append((item, cleaned_snippet))
            if title in redirect_titles or _is_translated_subpage(title) or _is_redirect_snippet(cleaned_snippet):
                continue
            filtered.append((item, cleaned_snippet))

        chosen = (filtered or fallback)[:limit]

        results = [f"Found {len(chosen)} wiki articles matching '{query}':\n"]
        for item, snippet in chosen:
            title = str(item.get("title", ""))
            wordcount = item.get("wordcount", 0)

            results.append(f"* {title}")
            results.append(f"  https://wiki.nixos.org/wiki/{quote(title.replace(' ', '_'), safe='')}")
            if snippet:
                # Truncate long snippets
                snippet = snippet[:200] + "..." if len(snippet) > 200 else snippet
                results.append(f"  {snippet}")
            if isinstance(wordcount, int) and wordcount:
                results.append(f"  ({wordcount:,} words)")
            results.append("")

        return "\n".join(results).strip()
    except requests.Timeout:
        return error("Wiki API timed out", "TIMEOUT")
    except requests.RequestException as e:
        return error(f"Wiki API error: {e}", "API_ERROR")
    except Exception as e:
        return error(str(e))


# Rendered-page chrome that carries no article content: the language bar,
# maintenance notices (cleanup/stub boxes), citation markers and the
# references list, and edit-section links.
_WIKI_CHROME_SELECTORS = (
    ".mw-pt-languages",
    ".noprint",
    ".box",
    ".mw-references-wrap",
    "sup.reference",
    ".mw-editsection",
)
_WIKI_NOT_FOUND_CODES = {"missingtitle", "invalidtitle", "nosuchsection"}
_WIKI_EXTRACT_LIMIT = 1500


def _wiki_html_to_text(html: str) -> str:
    """Flatten the rendered intro section to plain text, dropping page chrome."""
    soup = BeautifulSoup(html, "html.parser")
    for selector in _WIKI_CHROME_SELECTORS:
        for node in soup.select(selector):
            node.decompose()
    text = _WIKI_TRANSLATE_MARKUP.sub(" ", soup.get_text(" "))
    text = " ".join(text.split())
    return _WIKI_SPACE_BEFORE_PUNCT.sub(r"\1", text)


def _info_wiki(title: str) -> str:
    """Get the intro section of a wiki page as plain text.

    wiki.nixos.org does not install MediaWiki's TextExtracts extension, so the
    `prop=extracts` query this used to make was silently ignored (it came back
    as an API *warning*, not an error) and every page degraded to title + URL.
    `action=parse` on section 0 is available on every MediaWiki, so render the
    intro and strip it to text instead.
    """
    try:
        params = {
            "action": "parse",
            "page": title,
            "prop": "text",
            "section": "0",
            "redirects": "1",
            "disabletoc": "1",
            "disablelimitreport": "1",
            "disableeditsection": "1",
            "format": "json",
        }
        resp = requests.get(WIKI_API, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        if "error" in data:
            code = str(data["error"].get("code", ""))
            if code in _WIKI_NOT_FOUND_CODES:
                return error(f"Wiki page '{title}' not found", "NOT_FOUND")
            return error(f"Wiki API error: {data['error'].get('info', code)}", "API_ERROR")

        parsed = data.get("parse", {})
        page_title = parsed.get("title", title)
        extract = _wiki_html_to_text(parsed.get("text", {}).get("*", ""))

        results = [
            f"Wiki: {page_title}",
            f"URL: https://wiki.nixos.org/wiki/{quote(page_title.replace(' ', '_'), safe='')}",
            "",
        ]

        if extract:
            if len(extract) > _WIKI_EXTRACT_LIMIT:
                extract = extract[:_WIKI_EXTRACT_LIMIT] + "..."
            results.append(extract)

        return "\n".join(results)
    except requests.Timeout:
        return error("Wiki API timed out", "TIMEOUT")
    except requests.RequestException as e:
        return error(f"Wiki API error: {e}", "API_ERROR")
    except Exception as e:
        return error(str(e))
