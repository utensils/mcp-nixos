---
allowed-tools: mcp__nixos__nix, mcp__nixos__nix_versions, Task
description: Test MCP NixOS Tools (project)
---

# Test MCP NixOS Tools

**CRITICAL INSTRUCTIONS:**
1. You MUST dispatch ALL test groups below to subagents running IN PARALLEL
2. Each subagent MUST run EVERY test in its assigned group - no skipping
3. After ALL subagents complete, compile a SINGLE summary table with pass/fail for EVERY test
4. Do NOT stop early - all 8 test groups must be executed

## Dispatch Strategy

Launch these 8 subagents IN PARALLEL (single message with multiple Task tool calls):

---

### Group 1: Core NixOS Source Tests
**Subagent prompt:**
```
Test the mcp__nixos__nix tool for the core NixOS source. Run EVERY test below and record pass/fail:

SEARCH:
- action=search, source=nixos, type=packages, query=firefox
- action=search, source=nixos, type=options, query=nginx (expect services.nginx.enable and other services.nginx.* options in the TOP results, ranked above third-party services.*.nginx options)
- action=search, source=nixos, type=programs, query=vim, limit=3 (expect packages providing exact `vim` binary)
- action=search, source=nixos, type=programs, query=rg, limit=3 (expect `ripgrep`)
- action=search, source=nixos, type=programs, query=python3, limit=5 (expect 5 results with distinct package attribute names like python313/python312, not identical `python3` rows)
- action=search, source=nixos, channel=stable, query=firefox, limit=3
- action=search, source=nixos, query=xyznonexistent12345 (expect "No packages found")

DOTTED/NAMESPACED PACKAGE SEARCH (issue #118 regression):
- action=search, source=nixos, type=packages, query=kdePackages.qt6ct (expect results containing qt6ct)
- action=search, source=nixos, type=packages, query=python314Packages.matplotlib (expect results containing matplotlib)
- action=search, source=nixos, type=packages, query=rocmPackages.clang (expect results containing clang)
- action=search, source=nixos, type=packages, query=llvmPackages_22.systemLibcxxClang (expect results; may match clang variants)
- action=search, source=nixos, type=packages, query=flang (expect exact match - control test)

INFO:
- action=info, source=nixos, type=package, query=firefox
- action=info, source=nixos, type=option, query=services.nginx.enable
- action=info, source=nixos, query=nonexistentpkg123 (expect NOT_FOUND)
- action=info, source=nixos, type=package, query=kdePackages.qt6ct (issue #118: should find qt6ct via attr path)
- action=info, source=nixos, type=package, query=qt6ct (should show attribute path in output)

STATS:
- action=stats, source=nixos

CHANNELS:
- action=channels (expect "Revision (indexed):" with 40-char commit SHA for live channels)

Return a markdown table with Test | Expected | Actual | Status (PASS/FAIL) for each test.
```

---

### Group 2: Home Manager & Darwin Tests
**Subagent prompt:**
```
Test the mcp__nixos__nix tool for Home Manager and Darwin sources. Run EVERY test below:

HOME-MANAGER SEARCH:
- action=search, source=home-manager, query=git (expect programs.git.* in the TOP results, ranked above *.enableGitIntegration substring matches - ranking regression, issue #190)
- action=search, source=home-manager, query=programs.git.enable (expect exact match ranked first)

HOME-MANAGER INFO:
- action=info, source=home-manager, query=programs.git.enable (expect full Description, Type, Default, and Example)
- action=info, source=home-manager, query=programs.nvchecker.settings.__config__ (expect canonical `__config__` name and full non-truncated Description > 200 chars)

HOME-MANAGER STATS:
- action=stats, source=home-manager (expect Total options > 5,000)

HOME-MANAGER OPTIONS:
- action=options, source=home-manager, query=programs.git
- action=options, source=home-manager (no query - list all categories)

DARWIN SEARCH:
- action=search, source=darwin, query=dock (expect system.defaults.dock.* in the TOP results - ranking regression, issue #190)

DARWIN INFO:
- action=info, source=darwin, query=system.defaults.dock.autohide (expect Description, Type, and Default)
- action=info, source=darwin, query=homebrew.brews (expect multi-paragraph Description, Default, and Example)

DARWIN STATS:
- action=stats, source=darwin (expect valid option count without nested description values like Background/Standard)

DARWIN OPTIONS:
- action=options, source=darwin, query=system

Return a markdown table with Test | Expected | Actual | Status (PASS/FAIL) for each test.
```

---

### Group 3: Flakes & FlakeHub Tests
**Subagent prompt:**
```
Test the mcp__nixos__nix tool for Flakes and FlakeHub sources. Run EVERY test below:

FLAKES SEARCH:
- action=search, source=flakes, query=atuin

FLAKES STATS:
- action=stats, source=flakes

FLAKES INFO (expect error):
- action=info, source=flakes, query=test (expect "flakes don't support info")

FLAKEHUB SEARCH:
- action=search, source=flakehub, query=nixpkgs

FLAKEHUB INFO:
- action=info, source=flakehub, query=NixOS/nixpkgs

FLAKEHUB STATS:
- action=stats, source=flakehub

FLAKE-INPUTS (requires nix installed):
- action=flake-inputs, type=list
- action=flake-inputs, type=ls, query=nixpkgs
- action=flake-inputs, type=ls, query=nixpkgs:pkgs/by-name
- action=flake-inputs, type=read, query=nixpkgs:flake.nix
- action=flake-inputs, type=read, query=flake-parts:flake.nix, limit=50
- action=flake-inputs, type=ls (missing query - expect error)
- action=flake-inputs, type=read, query=nixpkgs (missing file path - expect error)
- action=flake-inputs, type=ls, query=nonexistent-input (expect NOT_FOUND)

Return a markdown table with Test | Expected | Actual | Status (PASS/FAIL) for each test.
```

---

### Group 4: Nixvim, NVF & Wiki Tests
**Subagent prompt:**
```
Test the mcp__nixos__nix tool for Nixvim, NVF, and Wiki sources. Run EVERY test below:

NIXVIM SEARCH:
- action=search, source=nixvim, query=telescope (expect plugins.telescope.* options in the TOP results, ranked above description-only or deep integration matches)

NIXVIM INFO:
- action=info, source=nixvim, query=plugins.telescope.enable

NIXVIM STATS:
- action=stats, source=nixvim

NIXVIM OPTIONS:
- action=options, source=nixvim, query=plugins

NVF SEARCH:
- action=search, source=nvf, query=languages.nix (expect vim.languages.nix.* options)
- action=search, source=nvf, query=programs.nvf.vim.languages.nix.enable (wrapper path - expect results using canonical vim.* form)
- action=search, source=nvf, query=xyznonexistent12345 (expect "No NVF options found")

NVF INFO:
- action=info, source=nvf, query=vim.languages.nix.enable (canonical path)
- action=info, source=nvf, query=vim.package (expect "Default: pkgs.neovim-unwrapped" with no stray spaces around dots such as "pkgs . neovim-unwrapped")
- action=info, source=nvf, query=programs.nvf.settings.vim.languages.nix.enable (module wrapper path - expect "NVF Option: vim.languages.nix.enable" with Documentation link)
- action=info, source=nvf, query=vim.nonexistent.xyz (expect NOT_FOUND)

NVF STATS:
- action=stats, source=nvf (expect "Documentation track: unstable" and Total options > 2,000)

NVF BROWSE:
- action=browse, source=nvf (no query - expect categories including vim.languages)
- action=browse, source=nvf, query=programs.nvf.vim.languages.nix (wrapped prefix - expect "NVF options with prefix 'vim.languages.nix'")

WIKI SEARCH:
- action=search, source=wiki, query=nvidia (expect primary "NVIDIA" article with clean prose snippet, NOT "#REDIRECT [[NVIDIA]]" stubs)
- action=search, source=wiki, query=installation, limit=5 (expect no redirect stubs like "Package installation" and no literal `<!--T:4-->` markers)
- action=search, source=wiki, query=flakes, limit=10 (expect "Flakes" without translated "/zh", "/fr", "/en" subpages and without raw template-param wikitext like "subsection=")
- action=search, source=wiki, query=home-manager, limit=5
- action=search, source=wiki, query=gaming, limit=5
- action=search, source=wiki, query=xyznonexistent12345, limit=5 (expect "No wiki articles found")
- action=search, source=wiki, query=NixOS, limit=1 (expect clean snippet with no broken `[[` link fragments or literal `&mdash;`)

WIKI INFO:
- action=info, source=wiki, query=Flakes
- action=info, source=wiki, query=Nvidia
- action=info, source=wiki, query=NixOS (expect clean intro with no literal `<tvar` or `</tvar>` tags)
- action=info, source=wiki, query=Home Manager
- action=info, source=wiki, query=NonExistentPageXYZ123 (expect NOT_FOUND)

WIKI ERRORS:
- action=stats, source=wiki (expect "Stats not available")
- action=options, source=wiki, query=test (expect error)

Return a markdown table with Test | Expected | Actual | Status (PASS/FAIL) for each test.
```

---

### Group 5: Noogle Tests
**Subagent prompt:**
```
Test the mcp__nixos__nix tool for Noogle source (noogle.dev). Run EVERY test below:

SEARCH:
- action=search, source=noogle, query=mapAttrs, limit=5
- action=search, source=noogle, query=concatStrings, limit=5
- action=search, source=noogle, query=filter, limit=10
- action=search, source=noogle, query=hasAttr, limit=5
- action=search, source=noogle, query=builtins.map, limit=5
- action=search, source=noogle, query=mkDerivation, limit=5
- action=search, source=noogle, query=xyznonexistent12345, limit=5 (expect "No Noogle functions found")
- action=search, source=noogle, query=map, limit=1
- action=search, source=noogle, query=AttrSet, limit=5

INFO:
- action=info, source=noogle, query=lib.attrsets.mapAttrs (expect Type signature, multi-line Description preserving fenced code blocks, Definition, and "Source: lib/attrsets.nix:..." without "/nix/store/" prefix)
- action=info, source=noogle, query=pkgs.writeShellApplication (issue #223 regression: expect full Nix "Definition:" body and "Source: pkgs/build-support/trivial-builders/default.nix:...", not only a manual URL)
- action=info, source=noogle, query=lib.strings.cmakeFeature (expect angle-bracket placeholders like <feature> and <value> and fenced code blocks preserved verbatim, plus Definition and Source)
- action=info, source=noogle, query=builtins.map
- action=info, source=noogle, query=lib.strings.concatStrings
- action=info, source=noogle, query=lib.lists.filter
- action=info, source=noogle, query=lib.trivial.id
- action=info, source=noogle, query=nonexistent.function.xyz (expect NOT_FOUND)
- action=info, source=noogle, query=builtins.mapAttrs (alias lookup)
- action=info, source=noogle, query=lib.mapAttrs (alias lookup)

STATS:
- action=stats, source=noogle (expect real module category count < 150, NOT ~900 single-function categories)

OPTIONS:
- action=options, source=noogle (list all categories; expect grouped namespaces like `builtins`, `pkgs`, `lib.strings`, NOT individual functions like `builtins.map`)
- action=options, source=noogle, query=lib.strings
- action=options, source=noogle, query=lib.attrsets
- action=options, source=noogle, query=lib.lists
- action=options, source=noogle, query=builtins
- action=options, source=noogle, query=nonexistent.category (expect "No Noogle functions found")

ERRORS:
- action=info, source=noogle, query= (empty query - expect error)
- action=search, source=noogle, query= (empty query - expect error)

Return a markdown table with Test | Expected | Actual | Status (PASS/FAIL) for each test.
```

---

### Group 6: nix-dev & NixHub Tests
**Subagent prompt:**
```
Test the mcp__nixos__nix tool for nix-dev and NixHub sources. Run EVERY test below:

NIX-DEV SEARCH:
- action=search, source=nix-dev, query=flakes, limit=5
- action=search, source=nix-dev, query=tutorial, limit=10
- action=search, source=nix-dev, query=packaging, limit=5
- action=search, source=nix-dev, query=derivation, limit=5
- action=search, source=nix-dev, query=language, limit=5
- action=search, source=nix-dev, query=best practices, limit=5
- action=search, source=nix-dev, query=xyznonexistent12345, limit=5 (expect "No nix.dev documentation found")
- action=search, source=nix-dev, query=nonsensezz, limit=5 (expect "No nix.dev documentation found" — short 3-char stem "non" must not match)
- action=search, source=nix-dev, query=nix, limit=1
- action=search, source=nix-dev, query=getting started, limit=20

NIX-DEV INFO:
- action=info, source=nix-dev, query=tutorials/nix-language (expect Title, Source URL, and page markdown)

NIX-DEV ERRORS:
- action=info, source=nix-dev, query=test (expect NOT_FOUND error: `nix.dev page not found: test`)
- action=stats, source=nix-dev (expect "Stats not available")
- action=options, source=nix-dev, query=test (expect error)

NIXHUB SEARCH:
- action=search, source=nixhub, query=python, limit=5
- action=search, source=nixhub, query=nodejs, limit=5
- action=search, source=nixhub, query=ripgrep, limit=5
- action=search, source=nixhub, query=firefox, limit=5
- action=search, source=nixhub, query=rust, limit=10
- action=search, source=nixhub, query=xyznonexistent12345, limit=5 (expect "No packages found")
- action=search, source=nixhub, query=go, limit=1

NIXHUB INFO:
- action=info, source=nixhub, query=ripgrep (expect license, homepage, programs, store paths)
- action=info, source=nixhub, query=python
- action=info, source=nixhub, query=nodejs
- action=info, source=nixhub, query=hello (expect Platforms list consistent with every system shown in Store Paths)
- action=info, source=nixhub, query=git
- action=info, source=nixhub, query=nonexistent-package-xyz (expect NOT_FOUND)

NIXHUB ERRORS:
- action=stats, source=nixhub (expect "Stats not available")
- action=search, source=nixhub, query= (empty query - expect error)
- action=info, source=nixhub, query= (empty query - expect error)
- action=options, source=nixhub, query=test (expect error)

Return a markdown table with Test | Expected | Actual | Status (PASS/FAIL) for each test.
```

---

### Group 7: Cache Action Tests
**Subagent prompt:**
```
Test the mcp__nixos__nix tool cache action (binary cache status). Run EVERY test below:

BASIC:
- action=cache, query=hello
- action=cache, query=ripgrep
- action=cache, query=firefox
- action=cache, query=python
- action=cache, query=nodejs

VERSION-SPECIFIC:
- action=cache, query=hello, version=latest
- action=cache, query=python, version=3.12.0
- action=cache, query=nodejs, version=20.0.0

SYSTEM-SPECIFIC:
- action=cache, query=hello, system=x86_64-linux
- action=cache, query=hello, system=aarch64-linux
- action=cache, query=hello, system=x86_64-darwin
- action=cache, query=hello, system=aarch64-darwin
- action=cache, query=hello, system=invalid-system (expect NOT_FOUND)

COMBINED:
- action=cache, query=ripgrep, version=latest, system=x86_64-linux
- action=cache, query=git, system=aarch64-darwin

ERRORS:
- action=cache, query= (expect "Package name required")
- action=cache, query=hello, version=99.99.99 (expect NOT_FOUND mentioning version '99.99.99', not claiming package 'hello' does not exist)
- action=cache, query=nonexistent-package-xyz-123 (expect NOT_FOUND)

OUTPUT VERIFICATION:
- Verify cached packages show: Store path, Status (CACHED), Download size, Unpacked size, Compression

Return a markdown table with Test | Expected | Actual | Status (PASS/FAIL) for each test.
```

---

### Group 8: nix_versions Tool Tests
**Subagent prompt:**
```
Test the mcp__nixos__nix_versions tool. Run EVERY test below:

BASIC:
- package=python, limit=3
- package=nodejs, limit=3
- package=ripgrep, limit=3
- package=git, limit=3
- package=hello, limit=3

SPECIFIC VERSION:
- package=nodejs, version=20.0.0
- package=python, version=3.12.0

NOT FOUND:
- package=nonexistent-xyz-123 (expect NOT_FOUND)

PLATFORM SUMMARY:
- package=hello, limit=1 (verify shows "Platforms: Linux and macOS" or similar)
- package=ripgrep, limit=1

OUTPUT VERIFICATION:
- Verify output includes: Package name, License (if available), Homepage (if available)
- Verify output includes: Programs list (if available), Total versions count
- Verify each version shows: Version number, Updated date, Platform summary, Commit hash

Return a markdown table with Test | Expected | Actual | Status (PASS/FAIL) for each test.
```

---

## Subagent Output Format (REQUIRED)

Each subagent MUST return results in this EXACT format:

```markdown
## [Group Name] Test Results

### Summary
- Total Tests: X
- Passed: X
- Failed: X

### Detailed Results

| # | Test | Expected | Actual | Status |
|---|------|----------|--------|--------|
| 1 | `action=search, source=X, query=Y` | Results found | Found N results | PASS |
| 2 | `action=info, source=X, query=Y` | Package info | Package: name... | PASS |
| 3 | `action=X, query=nonexistent` | NOT_FOUND error | Error (NOT_FOUND) | PASS |
| 4 | `action=X, source=invalid` | Error message | Unexpected result | FAIL |

### Failed Tests Detail (if any)
- Test #4: Expected "Error message" but got "Unexpected result"
```

---

## Final Summary Requirements

After ALL 8 subagents complete, compile a FINAL SUMMARY in this EXACT format:

```markdown
# MCP NixOS Tools Test Report

## Test Execution Summary

| Group | Total | Passed | Failed | Pass Rate |
|-------|-------|--------|--------|-----------|
| 1. Core NixOS | X | X | X | X% |
| 2. Home Manager & Darwin | X | X | X | X% |
| 3. Flakes & FlakeHub | X | X | X | X% |
| 4. Nixvim, NVF & Wiki | X | X | X | X% |
| 5. Noogle | X | X | X | X% |
| 6. nix-dev & NixHub | X | X | X | X% |
| 7. Cache Action | X | X | X | X% |
| 8. nix_versions | X | X | X | X% |
| **TOTAL** | **X** | **X** | **X** | **X%** |

## Failed Tests (if any)

| Group | Test | Expected | Actual |
|-------|------|----------|--------|
| Group N | `test description` | expected result | actual result |

## Issues Discovered (if any)

1. **Issue Title**: Description of the bug or unexpected behavior
   - Affected tests: list tests
   - Severity: Critical/High/Medium/Low

## Recommendations (if any)

- List any suggested fixes or improvements
```

---

## Execution Checklist

Before completing, verify:
- [ ] All 8 subagents were launched in parallel
- [ ] Each subagent ran ALL tests in its group
- [ ] Each subagent returned a properly formatted results table
- [ ] Final summary includes counts from ALL 8 groups
- [ ] All failed tests are documented with expected vs actual

**DO NOT SKIP ANY TESTS. ALL 8 GROUPS MUST BE EXECUTED.**
