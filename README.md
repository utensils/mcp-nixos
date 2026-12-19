# MCP-NixOS - Because Your AI Shouldn't Hallucinate Package Names

[![CI](https://github.com/utensils/mcp-nixos/actions/workflows/ci.yml/badge.svg)](https://github.com/utensils/mcp-nixos/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/utensils/mcp-nixos/graph/badge.svg?token=kdcbgvq4Bh)](https://codecov.io/gh/utensils/mcp-nixos)
[![PyPI](https://img.shields.io/pypi/v/mcp-nixos.svg)](https://pypi.org/project/mcp-nixos/)
[![FlakeHub](https://img.shields.io/endpoint?url=https://flakehub.com/f/utensils/mcp-nixos/badge)](https://flakehub.com/flake/utensils/mcp-nixos)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)

An MCP server that gives your AI real, current data about NixOS packages, options, Home Manager, nix-darwin, Nixvim, NVF, flakes, and Nix docs. **No Nix required** — it just queries APIs, so it runs anywhere Python or Docker does.

Full docs: [mcp-nixos.io](https://mcp-nixos.io/usage)

## Quick Start

Add one of these to your MCP client config:

```json
{ "mcpServers": { "nixos": { "command": "uvx", "args": ["mcp-nixos"] } } }
```

| Method | `command` | `args` |
|--------|-----------|--------|
| uvx (recommended) | `uvx` | `["mcp-nixos"]` |
| Nix | `nix` | `["run", "github:utensils/mcp-nixos", "--"]` |
| Docker | `docker` | `["run", "--rm", "-i", "ghcr.io/utensils/mcp-nixos"]` |

Or use your client's CLI:

```bash
claude mcp add nixos -- uvx mcp-nixos   # Claude Code
codex mcp add nixos -- uvx mcp-nixos    # OpenAI Codex
agy mcp add nixos uvx mcp-nixos         # Google Antigravity
```

Per-client config files, HTTP mode, and Pi setup: see [usage](https://mcp-nixos.io/usage).

### HTTP transport

```bash
MCP_NIXOS_TRANSPORT=http mcp-nixos   # Streamable HTTP at http://127.0.0.1:8000/mcp
```

Host, port, path, and stateless mode: see [environment variables](https://mcp-nixos.io/usage#environment-variables).

## What It Covers

- **NixOS** - 130K+ packages, 23K+ options ([search.nixos.org](https://search.nixos.org))
- **Home Manager** - 5K+ options
- **nix-darwin** - 1K+ options
- **Nixvim** - 18K+ options via [NuschtOS search](https://github.com/NuschtOS/search)
- **NVF** - 2.4K+ options from its [unstable docs](https://nvf.notashelf.dev/options.html)
- **FlakeHub** - 1K+ flakes from [flakehub.com](https://flakehub.com)
- **Noogle** - 2K+ Nix functions via [noogle.dev](https://noogle.dev)
- **NixOS Wiki** and **nix.dev** docs
- **Package versions** with nixpkgs commits via [NixHub.io](https://www.nixhub.io)
- **Binary cache status** from cache.nixos.org
- **Local flake inputs** (needs the `nix` CLI) and **`/nix/store` paths** (needs a local store)
- **Bundled Agent Skills** (`io.modelcontextprotocol/skills` / SEP-2640, FastMCP >= 4.2) — teaches MCP clients how to route lookups through `mcp-nixos`, verify module options before editing `.nix` files, and pin exact package versions via NixHub + binary cache checks

## The Tools

Two tools, to keep your context window small.

### `nix`

```text
nix(action, query, source, type, channel, limit, version, system)
```

| Action | What it does |
|--------|-------------|
| `search` | Search packages, options, programs, or flakes |
| `info` | Details for a package or option |
| `stats` | Counts and categories |
| `browse` | Browse Home Manager, darwin, Nixvim, NVF, or Noogle by prefix |
| `channels` | List NixOS channels |
| `flake-inputs` | List, browse, or read local flake inputs |
| `cache` | Binary cache status (`version`, `system` optional) |
| `store` | List or read an explicit `/nix/store` path |

Sources: `nixos` (default), `home-manager`, `darwin`, `flakes`, `flakehub`, `nixvim`, `nvf`, `noogle`, `wiki`, `nix-dev`, `nixhub`.

```python
nix(action="search", query="firefox", type="packages")
nix(action="info", query="services.nginx.enable", type="option")
nix(action="search", query="git", source="home-manager")
nix(action="browse", query="programs.nvf.vim.languages.nix", source="nvf")  # normalizes to vim.*
nix(action="cache", query="hello", system="x86_64-linux")
nix(action="flake-inputs", type="read", query="nixpkgs:flake.nix")
```

### `nix_versions`

Version history with nixpkgs commit hashes, attribute paths, and platforms.

```python
nix_versions(package="nodejs", version="20.0.0")
```

## Installing

```bash
uvx mcp-nixos                              # run without installing
pip install mcp-nixos
nix profile install github:utensils/mcp-nixos
```

It's in [nixpkgs](https://search.nixos.org/packages?channel=unstable&show=mcp-nixos&query=mcp-nixos) as `pkgs.mcp-nixos`. To track this repo instead, add the flake overlay:

```nix
# flake.nix
{
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  inputs.mcp-nixos.url = "github:utensils/mcp-nixos";

  outputs = { nixpkgs, mcp-nixos, ... }: {
    nixosConfigurations.myhost = nixpkgs.lib.nixosSystem {
      modules = [
        ./configuration.nix
        ({ pkgs, ... }: {
          nixpkgs.overlays = [ mcp-nixos.overlays.default ];
          environment.systemPackages = [ pkgs.mcp-nixos ];  # home.packages in Home Manager
        })
      ];
    };
  };
}
```

`overlays.default` adds only `pkgs.mcp-nixos`, which carries its own FastMCP 4 stack, so the rest of your Python package set is untouched. `overlays.fastmcp4` upgrades `python3Packages.fastmcp` set-wide, but it also replaces `python3Packages.mcp` 1.x with 2.x (a major API break), which can break other packages.

## Development

```bash
nix develop   # dev shell; run `menu` for commands
ci-local      # lint, typecheck, tests, as CI runs them
```

Contributor guide: [AGENTS.md](AGENTS.md).

## Acknowledgments

[NixHub.io](https://www.nixhub.io) and [Jetify](https://www.jetify.com), [search.nixos.org](https://search.nixos.org), [FlakeHub](https://flakehub.com), [Noogle](https://noogle.dev), [NuschtOS](https://github.com/NuschtOS/search), [Nixvim](https://github.com/nix-community/nixvim), [NVF](https://github.com/NotAShelf/nvf).

## License

MIT

---

*Created by James Brink. Maintained by mass̶o̶c̶h̶i̶s̶t̶s̶ enthusiasts who enjoy Nix.*
