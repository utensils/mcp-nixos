# Copilot Instructions

[AGENTS.md](../AGENTS.md) is the single source of truth for this repo's layout, rules, and workflow. Read it first.

The rules that matter most in review:

- MCP tool responses are plain text, never raw JSON or XML.
- Tools are async; blocking HTTP and file I/O go through `asyncio.to_thread()`.
- Store paths are validated with `_validate_store_path` and must stay in `/nix/store/`.
- Never suppress lint or type errors (`# noqa`, `# type: ignore`); fix the code or the config in `pyproject.toml`.
- Integration tests hit real APIs; no mocks.
