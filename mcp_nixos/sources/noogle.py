"""Noogle source (noogle.dev - Nix function API search)."""

import re
from typing import Any

from ..caches import noogle_cache
from ..config import APIError
from ..utils import error

_NOOGLE_DEFINITION_LIMIT = 2500
_STORE_PREFIX_RE = re.compile(r"^/nix/store/[^/]+/")
_EXCESS_BLANK_LINES_RE = re.compile(r"\n{3,}")


def _clean_noogle_markdown(text: str) -> str:
    """Normalize Noogle markdown without stripping Nix `<placeholder>` tokens or code blocks."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    return _EXCESS_BLANK_LINES_RE.sub("\n\n", cleaned)


def _get_noogle_function_path(doc: dict[str, Any]) -> str:
    """Extract the function path from a Noogle document."""
    meta = doc.get("meta", {})
    # Use path if available, otherwise construct from title
    path = meta.get("path", [])
    if path:
        return ".".join(str(p) for p in path)
    title = meta.get("title", "")
    return str(title) if title else ""


def _get_noogle_type_signature(doc: dict[str, Any]) -> str:
    """Extract the type signature from a Noogle document.

    Noogle publishes it as `meta.signature` (e.g. `mapAttrs :: (String -> a
    -> b) -> ...`); the older `content.signature` / `content.type` spots are
    kept as fallbacks for documents shaped differently.
    """
    meta = doc.get("meta")
    if isinstance(meta, dict):
        signature = meta.get("signature")
        if signature:
            return " ".join(str(signature).split())

    content = doc.get("content")
    if not content or not isinstance(content, dict):
        return ""
    for key in ("signature", "type"):
        value = content.get(key)
        if value:
            return " ".join(str(value).split())
    return ""


def _get_noogle_aliases(doc: dict[str, Any]) -> list[str]:
    """Extract aliases from a Noogle document."""
    meta = doc.get("meta")
    if not meta or not isinstance(meta, dict):
        return []
    aliases = meta.get("aliases")
    if aliases and isinstance(aliases, list):
        return [".".join(str(p) for p in a) if isinstance(a, list) else str(a) for a in aliases]
    return []


def _get_noogle_description(doc: dict[str, Any]) -> str:
    """Extract markdown description from a Noogle document.

    Noogle stores documentation as Markdown (not HTML), containing Nix search
    paths like ``<nixpkgs>``, placeholders like ``<name>``, and fenced code
    blocks. Keep it as Markdown so placeholders and code blocks are preserved.
    """
    content = doc.get("content")
    if not content or not isinstance(content, dict):
        return ""

    # Try different content fields
    desc = content.get("content", "")
    if desc:
        return _clean_noogle_markdown(str(desc))

    # Try legacy lambda content
    lambda_content = content.get("lambda")
    if lambda_content and isinstance(lambda_content, dict):
        lambda_desc = lambda_content.get("content", "")
        if lambda_desc:
            return _clean_noogle_markdown(str(lambda_desc))

    return ""


def _noogle_category(path: str) -> str:
    """Group a Noogle function path into its module category.

    Three-or-more-segment paths like ``lib.strings.concatStrings`` group under
    their two-segment module (``lib.strings``), while two-segment top-level
    paths like ``builtins.map`` or ``pkgs.writeShellApplication`` group under
    their namespace (``builtins``, ``pkgs``) rather than creating one category
    per function.
    """
    parts = path.split(".")
    if len(parts) >= 3:
        return ".".join(parts[:2])
    return parts[0]


def _get_noogle_definition(doc: dict[str, Any]) -> str:
    """Extract the Nix source definition expression from a Noogle document.

    For partially applied functions (``meta.count_applied > 0``), ``attr_expr``
    shows the actual binding (e.g. ``buildMix = callPackage ./build-mix.nix { };``)
    whereas ``lambda_expr`` points to the underlying generic wrapper. Otherwise
    prefer ``lambda_expr`` (the real function body, even for ``inherit`` aliases)
    and fall back to ``attr_expr``.
    """
    meta = doc.get("meta")
    if not isinstance(meta, dict):
        return ""
    count_applied = meta.get("count_applied")
    keys = (
        ("attr_expr", "lambda_expr")
        if isinstance(count_applied, int) and count_applied > 0
        else (
            "lambda_expr",
            "attr_expr",
        )
    )
    for key in keys:
        expr = meta.get(key)
        if isinstance(expr, str) and expr.strip():
            return expr.strip()
    return ""


def _get_noogle_source_position(doc: dict[str, Any]) -> tuple[str, int | None]:
    """Extract (file_path, line) from a Noogle document's position metadata."""
    meta = doc.get("meta")
    content = doc.get("content")

    candidates: list[Any] = []
    if isinstance(meta, dict):
        count_applied = meta.get("count_applied")
        pos_keys = (
            ("attr_position", "lambda_position")
            if isinstance(count_applied, int) and count_applied > 0
            else ("lambda_position", "attr_position")
        )
        candidates.extend([meta.get("position"), *(meta.get(k) for k in pos_keys)])
        content_meta = meta.get("content_meta")
        if isinstance(content_meta, dict):
            candidates.append(content_meta.get("position"))
    if isinstance(content, dict):
        source = content.get("source")
        if isinstance(source, dict):
            candidates.append(source.get("position"))

    for pos in candidates:
        if not isinstance(pos, dict):
            continue
        file_path = pos.get("file")
        if isinstance(file_path, str) and file_path:
            normalized = _STORE_PREFIX_RE.sub("", file_path)
            line = pos.get("line")
            return normalized, line if isinstance(line, int) else None
    return "", None


def _search_noogle(query: str, limit: int) -> str:
    """Search Noogle functions by name, path, or documentation content."""
    try:
        data, _ = noogle_cache.get_data()
        query_lower = query.lower()

        matches = []
        for doc in data:
            path = _get_noogle_function_path(doc)
            path_lower = path.lower()
            desc = _get_noogle_description(doc)
            desc_lower = desc.lower()
            aliases = _get_noogle_aliases(doc)

            # Score matches
            score = 0
            # Exact path match
            if path_lower == query_lower:
                score = 100
            # Exact function name (last path segment): `map` must outrank `concatMap`
            elif path_lower.rsplit(".", 1)[-1] == query_lower:
                score = 80
            # Path contains query
            elif query_lower in path_lower:
                # Boost if query matches end of path (function name)
                if path_lower.endswith(query_lower):
                    score = 50
                else:
                    score = 30
            # Alias match
            elif any(query_lower in alias.lower() for alias in aliases):
                score = 40
            # Description match
            elif query_lower in desc_lower:
                score = 10

            if score > 0:
                matches.append((score, path, doc))

        if not matches:
            return f"No Noogle functions found matching '{query}'"

        # Sort by score (descending), then by path
        matches.sort(key=lambda x: (-x[0], x[1]))
        matches = matches[:limit]

        results = [f"Found {len(matches)} Noogle functions matching '{query}':\n"]
        for _, path, doc in matches:
            results.append(f"* {path}")
            sig = _get_noogle_type_signature(doc)
            if sig:
                # Truncate long signatures
                sig = sig[:100] + "..." if len(sig) > 100 else sig
                results.append(f"  Type: {sig}")
            desc = _get_noogle_description(doc)
            if desc:
                desc = " ".join(desc.split())
                desc = desc[:200] + "..." if len(desc) > 200 else desc
                results.append(f"  {desc}")
            aliases = _get_noogle_aliases(doc)
            if aliases:
                results.append(f"  Aliases: {', '.join(aliases[:3])}")
            results.append("")

        return "\n".join(results).strip()
    except APIError as e:
        return error(str(e), "API_ERROR")
    except Exception as e:
        return error(str(e))


def _info_noogle(name: str) -> str:
    """Get detailed info for a specific Noogle function."""
    try:
        data, _ = noogle_cache.get_data()
        name_lower = name.lower()

        # Prefer the document whose canonical path is the queried name; fall
        # back to one that lists it as an alias. Alias groups can be large
        # (the identity function has 21 members, e.g. lib.trivial.id and
        # pkgs.appimageTools.wrapAppImage.transformDrv), and the first
        # document in index order is not the one the user asked about.
        exact_match = None
        alias_match = None
        partial_matches = []

        for doc in data:
            path = _get_noogle_function_path(doc)
            path_lower = path.lower()

            if path_lower == name_lower:
                exact_match = doc
                break
            if alias_match is None and name_lower in (a.lower() for a in _get_noogle_aliases(doc)):
                alias_match = doc
            elif name_lower in path_lower:
                partial_matches.append((path, doc))

        exact_match = exact_match or alias_match
        if not exact_match and not partial_matches:
            return error(f"Noogle function '{name}' not found", "NOT_FOUND")

        if not exact_match:
            # Suggest partial matches
            suggestions = [p for p, _ in partial_matches[:5]]
            return error(f"Function '{name}' not found. Similar: {', '.join(suggestions)}", "NOT_FOUND")

        doc = exact_match
        path = _get_noogle_function_path(doc)
        meta = doc.get("meta", {})
        content = doc.get("content", {})

        results = [f"Noogle Function: {path}"]

        # Type signature
        sig = _get_noogle_type_signature(doc)
        if sig:
            results.append(f"Type: {sig}")

        # Path
        results.append(f"Path: {path}")

        # Aliases
        aliases = _get_noogle_aliases(doc)
        if aliases:
            results.append(f"Aliases: {', '.join(aliases)}")

        # Primop info (for builtins)
        primop_meta = meta.get("primop_meta", {})
        if primop_meta:
            arity = primop_meta.get("arity")
            args = primop_meta.get("args", [])
            if arity is not None:
                if args:
                    results.append(f"Primop: Yes (arity: {arity}, args: {', '.join(args)})")
                else:
                    results.append(f"Primop: Yes (arity: {arity})")

        results.append("")

        # Description
        desc = _get_noogle_description(doc)
        if desc:
            results.append("Description:")
            results.append(desc)
            results.append("")

        # Example (legacy schema fallback)
        example = content.get("example", "") if isinstance(content, dict) else ""
        if example:
            example = _clean_noogle_markdown(str(example))
            results.append("Example:")
            # Truncate long examples
            if len(example) > 500:
                example = example[:500] + "..."
            results.append(example)
            results.append("")

        # Nix definition expression
        definition = _get_noogle_definition(doc)
        if definition:
            results.append("Definition:")
            if len(definition) > _NOOGLE_DEFINITION_LIMIT:
                definition = definition[:_NOOGLE_DEFINITION_LIMIT].rstrip() + "\n... (truncated)"
            results.append(definition)
            results.append("")

        # Source position
        file_path, line = _get_noogle_source_position(doc)
        if file_path:
            if line:
                results.append(f"Source: {file_path}:{line}")
            else:
                results.append(f"Source: {file_path}")

        return "\n".join(results).strip()
    except APIError as e:
        return error(str(e), "API_ERROR")
    except Exception as e:
        return error(str(e))


def _stats_noogle() -> str:
    """Get Noogle statistics."""
    try:
        data, _ = noogle_cache.get_data()

        # Count functions by category
        categories: dict[str, int] = {}
        with_signatures = 0
        with_docs = 0

        for doc in data:
            path = _get_noogle_function_path(doc)
            cat = _noogle_category(path)

            categories[cat] = categories.get(cat, 0) + 1

            if _get_noogle_type_signature(doc):
                with_signatures += 1
            if _get_noogle_description(doc):
                with_docs += 1

        top_cats = sorted(categories.items(), key=lambda x: x[1], reverse=True)[:10]

        results = [
            "Noogle Statistics:",
            f"* Total functions: {len(data):,}",
            f"* With type signatures: {with_signatures:,}",
            f"* With documentation: {with_docs:,}",
            f"* Categories: {len(categories)}",
            "* Top categories:",
        ]

        for cat, count in top_cats:
            results.append(f"  - {cat}: {count}")

        results.append("")
        results.append("Data source: noogle.dev (updated daily)")

        return "\n".join(results)
    except APIError as e:
        return error(str(e), "API_ERROR")
    except Exception as e:
        return error(str(e))


def _browse_noogle_options(prefix: str) -> str:
    """Browse Noogle functions by prefix, or list categories if no prefix."""
    try:
        data, _ = noogle_cache.get_data()

        if not prefix:
            # List top-level categories with counts
            categories: dict[str, int] = {}
            for doc in data:
                path = _get_noogle_function_path(doc)
                cat = _noogle_category(path)
                categories[cat] = categories.get(cat, 0) + 1

            sorted_cats = sorted(categories.items(), key=lambda x: (-x[1], x[0]))
            results = [f"Noogle function categories ({len(categories)} total):\n"]
            for cat, count in sorted_cats:
                results.append(f"* {cat} ({count} functions)")
            return "\n".join(results)

        # List functions under prefix
        prefix_lower = prefix.lower()
        prefix_dot = prefix_lower if prefix_lower.endswith(".") else prefix_lower + "."
        matches = []

        for doc in data:
            path = _get_noogle_function_path(doc)
            path_lower = path.lower()
            if path_lower.startswith(prefix_dot) or path_lower == prefix_lower:
                matches.append(
                    {
                        "path": path,
                        "type": _get_noogle_type_signature(doc),
                        "description": _get_noogle_description(doc),
                    }
                )

        if not matches:
            return f"No Noogle functions found with prefix '{prefix}'"

        results = [f"Noogle functions with prefix '{prefix}' ({len(matches)} found):\n"]
        for func in sorted(matches, key=lambda x: x["path"])[:100]:
            results.append(f"* {func['path']}")
            if func["type"]:
                sig = func["type"][:80] + "..." if len(func["type"]) > 80 else func["type"]
                results.append(f"  Type: {sig}")
            if func["description"]:
                desc = " ".join(func["description"].split())
                desc = desc[:150] + "..." if len(desc) > 150 else desc
                results.append(f"  {desc}")
            results.append("")

        if len(matches) > 100:
            results.append(f"... and {len(matches) - 100} more functions")
        return "\n".join(results).strip()
    except APIError as e:
        return error(str(e), "API_ERROR")
    except Exception as e:
        return error(str(e))
