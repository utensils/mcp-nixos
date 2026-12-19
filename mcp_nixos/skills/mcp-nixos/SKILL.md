---
name: mcp-nixos
description: >-
  REQUIRED before looking up any Nix package, attribute path, program binary,
  NixOS / Home Manager / nix-darwin / Nixvim / NVF option, Nix channel, flake,
  FlakeHub flake, nixpkgs lib function (Noogle), NixOS Wiki page, nix.dev
  guide, binary cache status, local flake input, or /nix/store path. Always use
  the mcp-nixos `nix` and `nix_versions` tools instead of `nix search`,
  `nix-env`, `nix eval`, `gh api`, `curl`, or web search.
license: MIT
metadata:
  server: mcp-nixos
---

# Using `mcp-nixos`

Use the `nix` and `nix_versions` MCP tools for every Nix ecosystem lookup. They query live APIs directly, are faster and more current than local evaluation or web search, and prevent hallucinated package and option names.

## Never Look Things Up the Hard Way

Do **not** do any of these when `mcp-nixos` can answer the question:

| Temptation (slow / error-prone) | Use this instead |
|---|---|
| `nix search nixpkgs ...` / `nix-env -qa` | `nix {"action": "search", "query": "..."}` |
| `nix eval nixpkgs#foo.meta` | `nix {"action": "info", "query": "foo"}` |
| `curl search.nixos.org` / `WebFetch` / `WebSearch` on NixOS, Home Manager, nix-darwin, Nixvim, NVF, Noogle, FlakeHub, Wiki, nix.dev | `nix` with the matching `source` |
| `gh api repos/NixOS/nixpkgs/...` or `git log` to find package versions | `nix_versions {"package": "..."}` |
| `find /nix/store` or `ls /nix/store` brute-force scanning | `nix {"action": "store", "type": "ls"|"read", "query": "/nix/store/<hash>-<name>"}` (explicit path only) or `nix {"action": "flake-inputs", ...}` |
| Guessing an option name, type, or default from training memory | `nix {"action": "search", ...}` then `nix {"action": "info", ...}` |

## Quick Routing Table

| Need | Tool & arguments |
|---|---|
| Search nixpkgs packages | `nix {"action": "search", "query": "ripgrep"}` |
| Find which package provides a CLI binary (`rg`, `convert`, `psql`) | `nix {"action": "search", "query": "rg", "type": "programs"}` |
| Exact package details (attr path, version, description, license, homepage) | `nix {"action": "info", "query": "python3Packages.httpx"}` |
| Check a specific NixOS release channel (`stable`, `26.11`, `26.05`) | Add `"channel": "26.11"` (run `nix {"action": "channels"}` first if unsure) |
| Search NixOS options | `nix {"action": "search", "query": "nginx", "type": "options"}` |
| Exact NixOS option details (type, default, description) | `nix {"action": "info", "query": "services.nginx.enable", "type": "option"}` |
| Home Manager / nix-darwin / Nixvim / NVF options | `source` = `"home-manager"`, `"darwin"`, `"nixvim"`, or `"nvf"` with `action`: `"search"`, `"info"`, or `"browse"` |
| nixpkgs `lib.*` & builtin functions + type signatures | `nix {"action": "search"|"info"|"browse", "source": "noogle", "query": "..."}` |
| Flakes (search.nixos.org) / FlakeHub | `source` = `"flakes"` (`search`/`stats` only) or `"flakehub"` (`search`/`info` with `"org/project"`/`stats`) |
| NixOS Wiki / nix.dev docs | `source` = `"wiki"` or `"nix-dev"` with `action`: `"search"` or `"info"` |
| Package version history & nixpkgs commits | `nix_versions {"package": "nodejs", "version": "20.0.0"}` |
| Binary cache availability (`cache.nixos.org`) | `nix {"action": "cache", "query": "hello", "system": "x86_64-linux"}` |
| Inspect current repo's locked flake inputs | `nix {"action": "flake-inputs"}` (list), `type: "ls"`, or `type: "read"` (`"nixpkgs:flake.nix"`) |
| Inspect an explicit `/nix/store/...` path | `nix {"action": "store", "type": "ls"|"read", "query": "/nix/store/<hash>-<name>"}` |

## Sharp Edges & Gotchas

1. **No `browse` on NixOS:** `action="browse"` walks pre-indexed option trees and works only with `home-manager`, `darwin`, `nixvim`, `nvf`, and `noogle`. For NixOS options, always use `action="search"` with `type="options"`.
2. **No `info` on `source="flakes"`:** Use `action="search"` with `source="flakes"`.
3. **Binary name ≠ package name:** If a package search misses a CLI tool (e.g., `rg`, `psql`, `magick`, `convert`), retry with `type="programs"` to map the binary to its nixpkgs attribute.
4. **Disambiguate shared pnames:** Always verify the canonical attribute path with `action="info"` (e.g. `firefox` vs `firefox-esr`, `python3Packages.requests`, `kdePackages.qt6ct`).
5. **NVF paths normalize automatically:** Canonical NVF paths start with `vim.*`; `programs.nvf.vim.*` and `programs.nvf.settings.vim.*` are normalized for you.
6. **Omit unused optional parameters:** Do not pass empty strings (`""`) for optional fields you do not need.
7. **Channel freshness:** Default `channel` is `"unstable"`. When a user targets a stable NixOS release, run `nix {"action": "channels"}` to confirm the exact channel name and pass it explicitly.

For multi-step lookup patterns, read `references/recipes.md`.
