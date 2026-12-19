---
name: nix-version-pinning
description: >-
  Find and pin a specific or older package version in a Nix flake, devShell, or
  overlay using mcp-nixos. Use ONLY when asked for an exact historical package
  version (e.g., nodejs 20.11.0, python 3.11, postgresql 15, terraform 1.5),
  which nixpkgs commit shipped version X, or whether a pinned version is cached
  on cache.nixos.org. For module options, use nixos-option-verification instead.
license: MIT
metadata:
  server: mcp-nixos
---

# Pinning Specific Package Versions with `mcp-nixos`

In Nix, nixpkgs channels move forward and usually carry only one or a few versioned attributes per package. Never guess a nixpkgs commit hash, never invent versioned attribute names like `pkgs.foo_1_2` without checking, and never clone or `gh api` nixpkgs to hunt for commits.

## Workflow

### 1. Check Whether Current Channels Already Ship the Version via `nix`

Before adding a second nixpkgs pin, check with the `nix` tool if the requested version is already available directly on the user's channel (either as the default attribute or a versioned attribute like `nodejs_20`, `postgresql_16`, `python311`):

```json
{"action": "search", "query": "nodejs", "channel": "unstable"}
```

If an existing attribute matches, use it directly — no extra flake input needed.

### 2. Look Up the Exact Commit and Attribute Path via `nix_versions`

When the version is older or not in current channels, query NixHub via `nix_versions`:

```json
{"package": "nodejs", "version": "20.11.0"}
```

Or omit `version` to browse recent available versions and their dates:

```json
{"package": "nodejs", "limit": 20}
```

Record from the response:
- **Commit hash** (full 40-char nixpkgs revision)
- **Attribute path** (exact attribute to select from that revision — it may differ from the package name)
- **Platforms** (coarse OS support — Linux / macOS; confirm exact architecture support in Step 3)

### 3. Verify Binary Cache Availability (`cache.nixos.org`) via `nix`

Before recommending a historical pin, use the `nix` tool to confirm your exact target architecture (e.g. `x86_64-linux`, `aarch64-darwin`) and whether Hydra cached prebuilt binaries so the user won't be surprised by a multi-hour local source build:

```json
{"action": "cache", "query": "nodejs", "version": "20.11.0", "system": "x86_64-linux"}
```

Report the cache hit/miss status clearly alongside the pin.

### 4. Construct a Minimal, Scoped Pin

Use the verified commit hash and attribute path from Step 2 — never mix an older nixpkgs across the whole system when only one package needs pinning:

```nix
# flake.nix
{
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    nixpkgs-pinned.url = "github:NixOS/nixpkgs/<exact-commit-from-nix_versions>";
  };

  outputs = { nixpkgs, nixpkgs-pinned, ... }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs { inherit system; };
      pkgsPinned = import nixpkgs-pinned { inherit system; };
    in {
      # Select only the verified attribute path from pkgsPinned:
      # pkgsPinned.<verified-attribute-path>
    };
}
```

For quick one-off runs without editing a flake:

```bash
nix shell github:NixOS/nixpkgs/<exact-commit-from-nix_versions>#<verified-attribute-path>
```
