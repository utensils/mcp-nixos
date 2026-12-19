---
name: nixos-option-verification
description: >-
  REQUIRED before writing or editing NixOS, Home Manager, nix-darwin, Nixvim,
  or NVF module configurations (`configuration.nix`, `home.nix`, darwin/Neovim
  modules). Always call mcp-nixos to verify current, non-deprecated option
  paths (such as migrated `settings = {}` attrsets), value types, and defaults
  instead of guessing from memory. Do not use for plain package derivations,
  historical version pinning (use nix-version-pinning), or general non-config
  lookups (use mcp-nixos).
license: MIT
metadata:
  server: mcp-nixos
---

# Verifying Nix Module Options Before Editing

Never guess a NixOS, Home Manager, nix-darwin, Nixvim, or NVF option path, value type, or default from memory. Options are frequently renamed, split across submodules, or moved between NixOS and Home Manager. Verify every option through `mcp-nixos` before writing `.nix` code.

## Step 1: Match the Module System & Normalize Prefixes

Pick the right `mcp-nixos` `source` and strip host-wrapper prefixes before querying:

| Module system | Typical config context | `source` | Query prefix rule | Lookup actions |
|---|---|---|---|---|
| **NixOS** | `configuration.nix`, `nixosConfigurations`, system services, boot, networking, hardware | `"nixos"` | Use full path (`services.caddy.enable`) | `search` (`type="options"`), `info` (`type="option"`) |
| **Home Manager** | `home.nix`, `home-manager.users.<name>`, user dotfiles & user services | `"home-manager"` | Strip `home-manager.users.<name>.` (query `programs.git.*`; exact case-sensitive `info`) | `search`, `info`, `browse` |
| **nix-darwin** | `darwinConfigurations`, macOS defaults, Homebrew, launchd | `"darwin"` | Use full darwin path (`system.defaults.*`; exact case-sensitive `info`) | `search`, `info`, `browse` |
| **Nixvim** | `programs.nixvim.*`, standalone Nixvim flake | `"nixvim"` | **Strip `programs.nixvim.`** — Nixvim does not auto-normalize (query `plugins.telescope.enable`) | `search`, `info`, `browse` |
| **NVF** | `programs.nvf.settings.vim.*` or standalone NVF config | `"nvf"` | `programs.nvf.[settings.]vim.*` auto-normalizes to `vim.*` (wrapper options like `programs.nvf.enable` are outside NVF's catalogue) | `search`, `info`, `browse` |

Do not mix module systems: an option that exists in Home Manager (e.g., `programs.git.settings`) may not exist under the same path in NixOS, and system-level services (`services.postgresql.*`, `networking.firewall.*`) live in NixOS, not Home Manager.

## Step 2: Verify Every Option Path, Type, and Default

1. **Discover candidates or walk the option tree:**
   - NixOS: `nix {"action": "search", "query": "postgresql", "type": "options", "channel": "<channel>"}` (never `action="browse"` on `source="nixos"`).
   - Home Manager / darwin / Nixvim / NVF: `nix {"action": "browse", "source": "home-manager", "query": "programs.git"}` (omit `query` to list top-level categories, or use `action="search"` if the prefix is unknown).
2. **Confirm exact type and default before writing values:**
   - NixOS: `nix {"action": "info", "query": "<exact.option.path>", "type": "option", "channel": "<channel>"}`
   - HM / darwin / Nixvim / NVF: `nix {"action": "info", "source": "<source>", "query": "<exact.option.path>"}`
   - Check the reported **Type** carefully (e.g., `list of string` vs. `attribute set of ...` vs. `package` vs. `null or path` vs. freeform `settings` attrset). Many NixOS/Home Manager modules migrated dedicated options into `settings = { ... }` or standalone modules (e.g., `programs.delta.enableGitIntegration`).
   - Check whether the option is **deprecated** or superseded in its description before recommending it.
3. **Verify referenced packages and `lib` helpers:**
   - Any `pkgs.<attr>` written into `environment.systemPackages`, `home.packages`, or `*.package = pkgs.<attr>` should be verified with `nix {"action": "info", "query": "<attr>", "channel": "<channel>"}`.
   - Any non-trivial `lib.*` helper (argument order, return type) should be checked via Noogle with `nix {"action": "search", "source": "noogle", "query": "<name>"}` followed by `nix {"action": "info", "source": "noogle", "query": "lib.<module>.<name>"}`.

## Step 3: Match the User's Channel (and Know Channel Scope)

- If the repo pins a stable nixpkgs release (e.g., `nixos-26.05` or `nixos-26.11` in `flake.nix`), check `nix {"action": "channels"}` and pass the bare release string **without** `nixos-` (e.g., `"channel": "26.05"`, not `"nixos-26.05"`).
- `channel` applies **only** to `source="nixos"`. `home-manager`, `darwin`, `nixvim`, and `nvf` always query their latest upstream option docs; if a repo pins an older Home Manager / darwin flake input and you need the exact locked module definitions, inspect it with `nix {"action": "flake-inputs", ...}`.
