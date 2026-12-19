# `mcp-nixos` Multi-Step Recipes

## 1. Find Which Package Provides a Binary and Verify It

```json
{"action": "search", "query": "rg", "type": "programs"}
```
Then confirm the exact attribute path and version on the target channel:
```json
{"action": "info", "query": "ripgrep", "channel": "unstable"}
```

## 2. Check Whether a Package Exists on a Stable Release vs. Unstable

```json
{"action": "channels"}
{"action": "info", "query": "ghostty", "channel": "stable"}
{"action": "info", "query": "ghostty", "channel": "unstable"}
```

## 3. Look Up a `nixpkgs.lib` Function Signature Before Using It

```json
{"action": "search", "source": "noogle", "query": "filterAttrs"}
{"action": "info", "source": "noogle", "query": "lib.attrsets.filterAttrs"}
```

## 4. Read Documentation from `nix.dev` or the NixOS Wiki

`nix-dev` `info` returns the full page markdown; `wiki` `info` returns the page intro summary (section 0).

```json
{"action": "search", "source": "nix-dev", "query": "packaging python"}
{"action": "info", "source": "nix-dev", "query": "guides/recipes/python-environment"}
```

```json
{"action": "search", "source": "wiki", "query": "nvidia prime"}
{"action": "info", "source": "wiki", "query": "NVIDIA"}
```

## 5. Inspect a Locked Flake Input Without Cloning Upstream

```json
{"action": "flake-inputs"}
{"action": "flake-inputs", "type": "ls", "query": "nixpkgs:pkgs/by-name/mc"}
{"action": "flake-inputs", "type": "read", "query": "nixpkgs:pkgs/by-name/mc/mcp-nixos/package.nix", "limit": 200}
```
Pass `source` as a directory path (e.g. `"/path/to/flake"`) when inspecting a flake outside the current working directory.

## 6. Check Binary Cache Coverage Before Triggering a Local Build

```json
{"action": "cache", "query": "firefox", "system": "aarch64-linux"}
```
Pass `"version"` when checking a specific historical version from `nix_versions`.
