# `mcp-nixos` Multi-Step Recipes

All JSON payloads below call the **`nix`** tool unless noted otherwise.

## 1. Map a CLI Binary to Its Package and Verify Versions

```json
{"action": "search", "query": "rg", "type": "programs"}
{"action": "info", "query": "ripgrep", "channel": "unstable"}
```

## 2. Compare a Package Across Stable vs. Unstable Channels

```json
{"action": "channels"}
{"action": "info", "query": "ghostty", "channel": "stable"}
{"action": "info", "query": "ghostty", "channel": "unstable"}
```

## 3. Look Up a `nixpkgs.lib` Function Signature & Source Location (Noogle)

```json
{"action": "search", "source": "noogle", "query": "filterAttrs"}
{"action": "info", "source": "noogle", "query": "lib.attrsets.filterAttrs"}
```

## 4. Explore Top-Level Categories (`darwin`, `nixvim`, `home-manager`, `nvf`, `noogle`)

Omit `query` to list top-level categories with counts, then drill in:

```json
{"action": "browse", "source": "darwin"}
{"action": "browse", "source": "darwin", "query": "system.defaults"}
```

```json
{"action": "search", "source": "nixvim", "query": "telescope"}
{"action": "info", "source": "nixvim", "query": "plugins.telescope.enable"}
```

## 5. Inspect Package Metadata, Programs, and Flake Refs via NixHub

```json
{"action": "search", "source": "nixhub", "query": "ripgrep"}
{"action": "info", "source": "nixhub", "query": "ripgrep"}
```

## 6. Read Documentation from `nix.dev` or the NixOS Wiki

`nix-dev` `info` returns the full page markdown; `wiki` `info` returns the page intro summary (section 0).

```json
{"action": "search", "source": "nix-dev", "query": "packaging python"}
{"action": "info", "source": "nix-dev", "query": "guides/recipes/python-environment"}
```

```json
{"action": "search", "source": "wiki", "query": "nvidia prime"}
{"action": "info", "source": "wiki", "query": "NVIDIA"}
```

## 7. Inspect Locked Flake Inputs & Explicit `/nix/store` Paths

```json
{"action": "flake-inputs"}
{"action": "flake-inputs", "type": "ls", "query": "nixpkgs:pkgs/by-name/mc"}
{"action": "flake-inputs", "type": "read", "query": "nixpkgs:pkgs/by-name/mc/mcp-nixos/package.nix", "limit": 200}
```

Pass `source` as a directory path (e.g., `"/path/to/flake"`) when inspecting a flake outside the current working directory. Transitive inputs use dot-flattened names like `"flake-parts.nixpkgs-lib:flake.nix"`.

When you already have a `/nix/store/<hash>-<name>` path (from `flake-inputs`, `nixhub`, or `cache`), inspect it directly without needing the `nix` CLI:

```json
{"action": "store", "type": "ls", "query": "/nix/store/<hash>-<name>"}
{"action": "store", "type": "read", "query": "/nix/store/<hash>-<name>/bin/script", "limit": 200}
```

## 8. Check Binary Cache Coverage (`cache.nixos.org`)

```json
{"action": "cache", "query": "hello", "system": "x86_64-linux"}
```

Omit `"system"` to check all supported architectures concurrently, and omit `"version"` to check the latest version indexed by NixHub.
