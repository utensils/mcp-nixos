---
title: Usage
description: How to run MCP-NixOS in your MCP client of choice.
---

# Usage

## Pick Your Poison

Pick whichever option matches the tools you already have.

::: tip No Nix Required
It's just querying web APIs, so it runs on Windows, macOS, and Linux.
:::

### Option 1: uvx {#option-1-uvx}

<UsageOption title="Recommended for most humans" note="Pro tip: this installs nothing permanently. It's like a one-night stand with software.">

```json
{
  "mcpServers": {
    "nixos": {
      "command": "uvx",
      "args": ["mcp-nixos"]
    }
  }
}
```

</UsageOption>

### Option 2: Nix {#option-2-nix}

<UsageOption title="For the enlightened" alt note="Bonus: this method makes you feel superior at developer meetups.">

```json
{
  "mcpServers": {
    "nixos": {
      "command": "nix",
      "args": ["run", "github:utensils/mcp-nixos", "--"]
    }
  }
}
```

</UsageOption>

### Option 2b: Declarative Nix {#option-2b-declarative-nix}

<UsageOption title="The true Nix way" alt note="Finally, a package that slots into your 3,000-line flake.nix without drama.">

`mcp-nixos` ships in [nixpkgs](https://search.nixos.org/packages?channel=unstable&show=mcp-nixos&query=mcp-nixos):

```nix
# NixOS (configuration.nix)
environment.systemPackages = [ pkgs.mcp-nixos ];

# Home Manager (home.nix)
home.packages = [ pkgs.mcp-nixos ];

# nix-darwin (darwin-configuration.nix)
environment.systemPackages = [ pkgs.mcp-nixos ];
```

To track this repo instead, use the flake overlay:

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

</UsageOption>

### Option 3: Docker {#option-3-docker}

<UsageOption title="Container enthusiasts unite" note="May consume 500MB of disk for a 10MB Python script. But hey, it's &quot;isolated&quot;!">

```json
{
  "mcpServers": {
    "nixos": {
      "command": "docker",
      "args": ["run", "--rm", "-i", "ghcr.io/utensils/mcp-nixos"]
    }
  }
}
```

Multi-arch (amd64 + arm64) images: `ghcr.io/utensils/mcp-nixos` and `utensils/mcp-nixos` (Docker Hub).

</UsageOption>

### Option 4: HTTP Transport (Remote MCP) {#option-4-http-transport}

<UsageOption title="For grown-up deployments" alt note="Defaults to 127.0.0.1:8000/mcp. Works with any MCP client that speaks HTTP.">

Serves Streamable HTTP, so one instance can serve remote hosts or several clients. Settings are in [Environment Variables](#environment-variables).

```bash
# Start with defaults: http://127.0.0.1:8000/mcp
MCP_NIXOS_TRANSPORT=http mcp-nixos

# Custom host, port, and path
MCP_NIXOS_TRANSPORT=http \
  MCP_NIXOS_HOST=0.0.0.0 \
  MCP_NIXOS_PORT=9090 \
  MCP_NIXOS_PATH=/api/mcp \
  mcp-nixos

# Stateless mode — no per-client sessions
MCP_NIXOS_TRANSPORT=http MCP_NIXOS_STATELESS_HTTP=1 mcp-nixos
```

</UsageOption>

### Option 5: Pi Coding Agent {#option-5-pi-coding-agent}

<UsageOption title="For Pi users" note="Pi doesn't speak MCP natively, so we meet it halfway.">

Two ways to use it with [Pi](https://www.npmjs.com/package/@mariozechner/pi-coding-agent):

**A. pi-mcp-adapter** (recommended — single source of truth):

```bash
pi install npm:pi-mcp-adapter
```

Then add to `~/.pi/agent/mcp.json`:

```json
{
  "mcpServers": {
    "nixos": {
      "command": "uvx",
      "args": ["mcp-nixos"],
      "lifecycle": "lazy"
    }
  }
}
```

**B. Project-local extension:** the repo ships `.pi/extensions/mcp-nixos.ts`, auto-loaded
when you run `pi` inside the cloned repo. Optional: `cd .pi && npm install` for editor
type resolution. Pi runs it either way.

</UsageOption>

## Client Setup {#client-setup}

CLI one-liners and config file locations per client. Most other clients accept the `mcpServers` JSON from Options 1–3; check your client's docs for its config format.

### Claude Code & Claude Desktop {#client-claude}

<UsageOption title="For Claude users" note="Works identically in Claude Code (CLI) and Claude Desktop.">

```bash
# uvx (recommended)
claude mcp add nixos -- uvx mcp-nixos

# Or with Nix
claude mcp add nixos -- nix run github:utensils/mcp-nixos --
```

Config files: `.mcp.json` (project) or `claude_desktop_config.json` (Claude Desktop).

</UsageOption>

### Google Antigravity {#client-antigravity}

<UsageOption title="For Antigravity users" alt note="Speaks both STDIO and Streamable HTTP (/mcp) out of the box.">

```bash
# uvx (recommended)
agy mcp add nixos uvx mcp-nixos

# Or with Nix
agy mcp add nixos -- nix run github:utensils/mcp-nixos --

# Or Streamable HTTP
agy mcp add nixos http://127.0.0.1:8000/mcp
```

Config files: `~/.gemini/config/mcp_config.json` (global) or `.agents/mcp_config.json` (workspace).

</UsageOption>

### OpenAI Codex {#client-codex}

<UsageOption title="For Codex users" note="CLI and IDE extensions share ~/.codex/config.toml, so set it once.">

```bash
# uvx (recommended)
codex mcp add nixos -- uvx mcp-nixos

# Or with Nix
codex mcp add nixos -- nix run github:utensils/mcp-nixos --
```

Or in `~/.codex/config.toml`:

```toml
[mcp_servers.nixos]
command = "uvx"
args = ["mcp-nixos"]
```

</UsageOption>

## The Tools {#the-tools}

Just two, because your AI's context window isn't infinite.

### `nix` — Unified Query Tool {#the-nix-tool}

```text
nix(action, query, source, type, channel, limit, version, system)
```

`version` and `system` are only used by `action="cache"`.

| Action | What it does |
|--------|-------------|
| `search` | Search packages, options, programs, flakes, wiki, docs |
| `info` | Get detailed info about a package, option, or function |
| `stats` | Counts and categories |
| `browse` | Browse Home Manager, Darwin, Nixvim, NVF, or Noogle by prefix (alias: `options`) |
| `channels` | List available NixOS channels |
| `flake-inputs` | Explore local flake inputs from the Nix store |
| `cache` | Binary cache status: download size, compression, per-platform availability |
| `store` | List or read files under an explicit `/nix/store` path |

| Source | What it queries |
|--------|-----------------|
| `nixos` | Packages, options, programs (search.nixos.org) |
| `home-manager` | Home Manager options |
| `darwin` | nix-darwin options |
| `flakes` | Community flakes (search.nixos.org) |
| `flakehub` | FlakeHub registry (flakehub.com) |
| `nixvim` | Nixvim Neovim configuration options |
| `nvf` | NVF Neovim configuration options (latest unstable docs) |
| `noogle` | Nix function signatures & docs (noogle.dev) |
| `wiki` | NixOS Wiki articles (wiki.nixos.org) |
| `nix-dev` | Official Nix docs (nix.dev) |
| `nixhub` | Package metadata & store paths (nixhub.io) |

NVF returns canonical `vim.*` paths and also accepts `programs.nvf.vim.*` and `programs.nvf.settings.vim.*`.

#### Examples

```python
nix(action="search", query="firefox", type="packages")
nix(action="info", query="firefox", type="package")
nix(action="search", query="git", source="home-manager")
nix(action="browse", query="system.defaults", source="darwin")
nix(action="info", query="programs.nvf.settings.vim.languages.nix.enable", source="nvf")
nix(action="info", query="lib.attrsets.mapAttrs", source="noogle")
nix(action="search", query="packaging tutorial", source="nix-dev")
nix(action="info", query="python", source="nixhub")  # license, homepage, store paths
nix(action="cache", query="python", version="3.12.0", system="x86_64-linux")
nix(action="stats", channel="stable")

# flake-inputs needs the nix CLI; store needs a local /nix/store
nix(action="flake-inputs", type="list")
nix(action="flake-inputs", type="read", query="nixpkgs:flake.nix")
nix(action="store", type="ls", query="/nix/store/<hash>-<name>")
```

### `nix_versions` — Package Version History {#the-nix-versions-tool}

Historical versions with nixpkgs commit hashes, attribute paths, platforms, and package metadata.

```python
nix_versions(package="python", limit=5)
nix_versions(package="nodejs", version="20.0.0")
```

## Bundled Agent Skills {#agent-skills}

On FastMCP >= 4.2 (included in the Nix flake, Docker images, and PyPI installs with current FastMCP), MCP-NixOS exposes three scoped Agent Skills via the MCP skills extension (`io.modelcontextprotocol/skills` / SEP-2640):

| Skill | When clients use it |
|-------|---------------------|
| `mcp-nixos` | Multi-step Nix research and routing (binary-to-package lookup, channels, Noogle, FlakeHub, Wiki, nix.dev, local flake inputs, `/nix/store`) without falling back to `nix search` or `nix eval` |
| `nixos-option-verification` | Verifying current, non-deprecated option paths, types, and defaults before editing NixOS, Home Manager, nix-darwin, Nixvim, or NVF modules |
| `nix-version-pinning` | Finding exact or historical package versions via `nix_versions` and checking binary cache availability on `cache.nixos.org` |

Compatible MCP clients (such as Claude Code) discover these automatically over MCP — no extra configuration required. Older FastMCP 4.0/4.1 installs degrade gracefully and continue serving both tools.

## Environment Variables {#environment-variables}

| Variable | Purpose | Default |
|----------|---------|---------|
| `MCP_NIXOS_TRANSPORT` | `stdio` or `http` | `stdio` |
| `MCP_NIXOS_HOST` | HTTP bind address | `127.0.0.1` |
| `MCP_NIXOS_PORT` | HTTP bind port | `8000` |
| `MCP_NIXOS_PATH` | HTTP MCP endpoint path | `/mcp` |
| `MCP_NIXOS_STATELESS_HTTP` | Set to `1` to disable per-client session state | unset |

::: info Still confused?
Good news: that's what the AI is for. Just ask it.
:::
