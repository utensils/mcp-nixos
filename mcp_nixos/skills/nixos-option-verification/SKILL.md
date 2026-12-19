---
name: nixos-option-verification
description: >-
  REQUIRED before writing or editing any NixOS, Home Manager, nix-darwin,
  Nixvim, or NVF configuration snippet or .nix file. Always call mcp-nixos to
  verify current, non-deprecated option paths (such as migrated settings = {}
  attrsets), value types, defaults, package names, and lib functions instead of
  writing options from memory.
license: MIT
metadata:
  server: mcp-nixos
---

# Verifying Nix Module Options Before Editing

Never guess a NixOS, Home Manager, nix-darwin, Nixvim, or NVF option path, value type, or default from memory. Options are frequently renamed, split across submodules, or moved between NixOS and Home Manager. Verify every option through `mcp-nixos` before writing `.nix` code.

## Step 1: Identify Which Module System Owns the File

Match the target file to the right `mcp-nixos` `source` before querying:

| Module system | Typical config context | `source` | Lookup actions |
|---|---|---|---|
| **NixOS** | `configuration.nix`, `nixosConfigurations`, system services, boot, networking, hardware | `"nixos"` | `search` (`type="options"`), `info` (`type="option"`) |
| **Home Manager** | `home.nix`, `home-manager.users.<name>`, user dotfiles & user services | `"home-manager"` | `search`, `info`, `browse` |
| **nix-darwin** | `darwinConfigurations`, macOS defaults, Homebrew, launchd | `"darwin"` | `search`, `info`, `browse` |
| **Nixvim** | `programs.nixvim.*`, standalone Nixvim flake | `"nixvim"` | `search`, `info`, `browse` |
| **NVF** | `programs.nvf.settings.vim.*` or standalone NVF config | `"nvf"` | `search`, `info`, `browse` |

Do not mix module systems: an option that exists in Home Manager (e.g. `programs.git.settings`) may not exist under the same path in NixOS, and system-level services (`services.postgresql.*`, `networking.firewall.*`) live in NixOS, not Home Manager.

## Step 2: Verify Every Option Path, Type, and Default

1. **Discover the prefix or candidates:**
   - NixOS: `nix {"action": "search", "query": "postgresql", "type": "options", "channel": "<channel>"}`
   - Home Manager / darwin / Nixvim / NVF: `nix {"action": "browse", "source": "home-manager", "query": "programs.git"}` (or `action="search"` if you don't know the prefix).
2. **Confirm exact type and default before writing values:**
   - Call `nix {"action": "info", "query": "<exact.option.path>", "type": "option"}` (for NixOS) or `nix {"action": "info", "source": "<source>", "query": "<exact.option.path>"}` (for HM/darwin/Nixvim/NVF).
   - Check the reported **Type** carefully (e.g. `list of string` vs `attribute set of ...` vs `package` vs `null or path` vs freeform `settings` attrset). Many NixOS/Home Manager modules recently migrated dedicated options into `settings = { ... }`.
   - Check whether the option is **deprecated** or superseded in its description before recommending it.
3. **Verify referenced packages and `lib` helpers:**
   - Any `pkgs.<attr>` written into `environment.systemPackages`, `home.packages`, or `*.package = pkgs.<attr>` should be verified with `nix {"action": "info", "query": "<attr>"}`.
   - Any non-trivial `lib.*` helper (argument order, return type) should be checked via Noogle with `nix {"action": "search", "source": "noogle", "query": "<name>"}` followed by `nix {"action": "info", "source": "noogle", "query": "lib.<module>.<name>"}`.

## Step 3: Match the User's Channel

If the repository pins a stable nixpkgs release (e.g. `nixos-26.05` or `nixos-26.11` in `flake.nix`), check `nix {"action": "channels"}` and pass `"channel": "<release>"` to NixOS option and package queries so you do not suggest unstable-only options that fail evaluation on the user's machine.
