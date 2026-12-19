# Python package-set extension that provides the FastMCP 4 / MCP SDK 2 stack
# (protocol revision 2026-07-28) on nixpkgs revisions that do not ship it.
# As of December 2026 nixos-unstable and nixos-26.11 ship mcp 2.3.0 and
# mcp-types 2.3.0, but fastmcp is still 3.4.7 (nixpkgs PR #563493). Older pins
# (nixos-26.05, nixos-25.11, and pre-mid-2026 unstable) also lack mcp 2.3+,
# mcp-types, httpx2 >= 2.10, py-key-value-aio >= 0.4.6, uncalled-for >= 0.6.1,
# griffelib >= 2.0, or a starlette meeting the 1.0.1 security floor
# (CVE-2026-48710, replaced together with sse-starlette).
#
# Every package here is built from its pure-Python wheel. mcp-types,
# fastmcp-slim, httpx2 and httpcore2 build with uv-dynamic-versioning, and
# newer httpx2/httpcore2 releases need a uv-dynamic-versioning newer than older
# nixpkgs channels ship, so building from source would not evaluate uniformly
# across pins. Each package sets `pythonRelaxDeps` so minor version drift in the
# consumer's nixpkgs (uvicorn, anyio, pydantic, opentelemetry-api, ...) does not
# fail the runtime dependency check; the floors that matter are enforced here
# instead, and tests/test_fastmcp_version.py re-checks them inside the build.
#
# The extension keeps the consumer's package whenever it already satisfies
# the bounds FastMCP 4 needs, so it only replaces what is missing, too old or
# too new, and becomes a no-op once nixpkgs itself ships fastmcp >= 4. See
# flake.nix for how it is used both scoped (for `nix build`) and as the
# exported `overlays.fastmcp4`.
{ lib }:
pyFinal: pyPrev:
let
  own = name: pyFinal.callPackage (./. + "/${name}.nix") { };
  # True when the consumer's set has `name` within [floor, ceiling). A null
  # ceiling means no upper bound. Bounds mirror the wheel METADATA of
  # fastmcp-slim 4.2.8 and mcp 2.3.0.
  satisfies =
    name: floor: ceiling:
    builtins.hasAttr name pyPrev
    && (
      let
        v = (builtins.getAttr name pyPrev).version;
      in
      lib.versionAtLeast v floor && (ceiling == null || lib.versionOlder v ceiling)
    );
  # Attribute *names* of an overlay must not depend on package contents or
  # the package-set fixpoint recurses, so every attribute below is always
  # defined and only its *value* is conditional.
  pick =
    name: floor: ceiling:
    if keepFastmcp || satisfies name floor ceiling then (pyPrev.${name} or (own name)) else own name;
  # starlette and sse-starlette are kept or replaced together, so both must
  # meet their floors (fastmcp-slim: starlette >= 1.0.1 for CVE-2026-48710;
  # mcp: sse-starlette >= 3.0.0) for the consumer's pair to be kept.
  keepStarlette = satisfies "starlette" "1.0.1" null && satisfies "sse-starlette" "3.0.0" null;
  # Once the consumer's nixpkgs ships fastmcp >= 4.2 (with SEP-2640 skills
  # support) alongside a safe starlette pair, pass the whole stack through
  # untouched so this extension becomes a true no-op. Gating on 4.2 prevents
  # nixpkgs PR #563493 (fastmcp 4.0.10) from silently disabling bundled MCP
  # skills in flake/Docker builds; gating on keepStarlette avoids replacing
  # starlette underneath a source-built fastmcp whose test suite pulls fastapi.
  keepFastmcp = satisfies "fastmcp" "4.2.0" null && keepStarlette;
  # Packages released in lockstep (mcp pins mcp-types to its exact version,
  # httpx2 and httpcore2 share one tag) are kept or replaced as a pair so a
  # vendored wheel is never combined with the consumer's copy of its twin.
  #
  # `mcp-types` and `httpcore2` must NOT have their `.version` probed via
  # `satisfies`: nixpkgs derives `mcp-types` from `mcp` (`inherit (mcp) version
  # src;`), and `httpcore2` shares a repo/tag with `httpx2` and could do the
  # same. Reading `pyPrev.<twin>.version` re-enters the fixpoint and fails with
  # "infinite recursion encountered". Checking `hasAttr` on the twin does not
  # force `.version` and keeps each lockstep decision cycle-free.
  keepMcp = keepFastmcp || (satisfies "mcp" "2.3.0" "3.0.0" && builtins.hasAttr "mcp-types" pyPrev);
  keepHttpx2 =
    keepFastmcp || (satisfies "httpx2" "2.10.0" null && builtins.hasAttr "httpcore2" pyPrev);
  pair = keep: name: if keep then (pyPrev.${name} or (own name)) else own name;
in
{
  mcp-types = pair keepMcp "mcp-types";
  mcp = pair keepMcp "mcp";
  httpcore2 = pair keepHttpx2 "httpcore2";
  httpx2 = pair keepHttpx2 "httpx2";
  # fastmcp-slim[client,server] bounds. Stable channels either lack these
  # attributes entirely (issue #135) or carry versions outside the bounds.
  griffelib = pick "griffelib" "2.0.0" null;
  uncalled-for = pick "uncalled-for" "0.6.1" null;
  py-key-value-aio = pick "py-key-value-aio" "0.4.6" "0.6.0";
  # Security floor from fastmcp-slim (CVE-2026-48710); see nix/starlette.nix.
  # nixpkgs' sse-starlette lists fastapi among its build inputs, and fastapi's
  # test suite does not survive a starlette major bump, so whenever starlette
  # is replaced sse-starlette is vendored with it (mcp needs >= 3.0.0).
  starlette = pair keepStarlette "starlette";
  sse-starlette = pair keepStarlette "sse-starlette";
  # nixpkgs derives fastmcp-slim's version and source from `fastmcp` in the
  # *final* set, so its version cannot be inspected independently: decide
  # both from the consumer's fastmcp and replace them together.
  fastmcp-slim =
    if keepFastmcp then (pyPrev.fastmcp-slim or (own "fastmcp-slim")) else own "fastmcp-slim";
  fastmcp = if keepFastmcp then pyPrev.fastmcp else own "fastmcp";
}
