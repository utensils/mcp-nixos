# AGENTS.md

Guidance for coding agents working in this repo. `CLAUDE.md` is a symlink to this file; edit this one.

## Project

MCP-NixOS is an MCP server (FastMCP 4.x on MCP SDK 2.x, Python 3.11+, async) that answers questions about nixpkgs, NixOS / Home Manager / nix-darwin / Nixvim / NVF options, flakes, and Nix docs from live sources, so assistants stop hallucinating package and option names.

It exposes two tools:

- `nix` — search/info/stats/browse/channels/flake-inputs/cache/store across all sources (`options` is a legacy alias for `browse`).
- `nix_versions` — package version history from NixHub.

## Layout

| Path | Purpose |
|------|---------|
| `mcp_nixos/server.py` | Tool definitions, routing, `main()` entry point, transport setup |
| `mcp_nixos/config.py` | API URLs, limits, `KNOWN_SOURCES` |
| `mcp_nixos/caches.py` | Process-local caches (channels, HTML options, Nixvim, NVF, Noogle, nix.dev) |
| `mcp_nixos/utils.py` | HTML parsing, formatting, `_validate_store_path` |
| `mcp_nixos/sources/` | One module per source (see below) |
| `mcp_nixos/skills/` | Bundled Agent Skills exposed over MCP (`io.modelcontextprotocol/skills` / SEP-2640) on FastMCP >= 4.2 |
| `tests/` | pytest; markers in `pyproject.toml` and `tests/conftest.py` |
| `website/` | VitePress site; builds to `website/out/`, deployed by `deploy-website.yml` |
| `.pi/` | Pi Coding Agent extension (Pi has no MCP); calls tool functions in a Python subprocess |
| `flake.nix`, `nix/` | Dev shell, package, checks; `nix/` vendors the FastMCP 4 stack for older nixpkgs (`overlays.fastmcp4`) |

`dist/`, `htmlcov/`, and `result/` are generated; don't edit them.

### Sources

| Module | Backend |
|--------|---------|
| `base.py`, `nixos.py` | search.nixos.org Elasticsearch (packages, options, programs, channels) |
| `flakes.py` | search.nixos.org flake index |
| `home_manager.py`, `darwin.py` | HTML from the official option docs |
| `nvf.py` | HTML from NVF's latest unstable options page; `programs.nvf.vim.*` and `programs.nvf.settings.vim.*` normalize to `vim.*` |
| `nixvim.py` | NuschtOS search JSON chunks (`NIXVIM_OPTIONS_CHUNKS_BASE`) |
| `noogle.py` | noogle.dev function data |
| `wiki.py`, `nixdev.py` | wiki.nixos.org, nix.dev |
| `flakehub.py` | FlakeHub API |
| `nixhub.py` | NixHub (search.devbox.sh) metadata, versions; cache.nixos.org narinfo for `cache` |
| `flake_inputs.py` | Local flake inputs via `nix flake archive --json`; needs the `nix` CLI |
| `store.py` | Reads `/nix/store` paths directly; needs a local store, not the CLI |

## Rules

- **Plain text output only.** Tool responses are formatted for LLMs; never return raw JSON or XML.
- **Async everywhere.** Tools are async; wrap blocking HTTP (`requests`) and file I/O in `asyncio.to_thread()`.
- **No persistent state.** Catalogue sources are cached in process memory only; everything else hits live APIs.
- **Store paths must stay in `/nix/store/`.** Validate with `_validate_store_path`.
- **Never bypass linting.** No `# noqa`, `# type: ignore`, or similar. Fix the code, or change the ruff/mypy config in `pyproject.toml`.
- Ruff, line length 120. `snake_case` functions, `PascalCase` classes.

## Development

`nix develop` (or direnv) enters the dev shell. Its commands:

```bash
run / run-http        # start the server (STDIO / HTTP)
run-tests             # all tests; test-unit / test-integration for subsets
lint / format / typecheck
ci-local              # lint + typecheck + tests, as CI runs them
build / build-nix / build-docker
docs-dev / docs-build # website
```

Without Nix: `uv sync --extra dev`, then `uv run mcp-nixos`.

### Testing

- pytest-asyncio in auto mode; mark tests `@pytest.mark.unit` or `@pytest.mark.integration`.
- Integration tests hit real APIs, no mocks; use `@pytest.mark.flaky(reruns=3)` for network flakiness.
- `pytest --unit` / `pytest --integration` filter by marker. Coverage is on by default.

### Configuration

| Variable | Default | Purpose |
|----------|---------|---------|
| `MCP_NIXOS_TRANSPORT` | `stdio` | `stdio` or `http` |
| `MCP_NIXOS_HOST` | `127.0.0.1` | HTTP bind address |
| `MCP_NIXOS_PORT` | `8000` | HTTP port |
| `MCP_NIXOS_PATH` | `/mcp` | HTTP endpoint path (absolute) |
| `MCP_NIXOS_STATELESS_HTTP` | unset | `1` disables per-client session state |
| `ELASTICSEARCH_URL` | `https://search.nixos.org/backend` | NixOS search backend |

## Commits and releases

- Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`).
- CI (`ci.yml`) runs on PRs to `main` (docs-only changes skipped via `paths-ignore`): flake check, Nix build, dist build + twine, pip install test, Docker build, lint, typecheck, tests.
- Release Please opens a `release: vX.Y.Z` PR; merging it tags and publishes to PyPI, GHCR, Docker Hub, and FlakeHub. Use `/release`. Never bump versions or create tags by hand.
