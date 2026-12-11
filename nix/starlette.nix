{
  lib,
  buildPythonPackage,
  fetchPypi,
  anyio,
  typing-extensions,
  # optional-dependencies (full)
  httpx ? null,
  httpx2 ? null,
  itsdangerous ? null,
  jinja2 ? null,
  python-multipart ? null,
  pyyaml ? null,
}:

buildPythonPackage rec {
  pname = "starlette";
  # fastmcp-slim 4 floors starlette at 1.0.1 for CVE-2026-48710 (GHSA-86qp-5c8j-p5mr,
  # malformed Host headers bypassing URL-based checks). nixpkgs pins older than
  # mid-2026 ship 0.4x/0.5x, so vendor the fixed release for them.
  version = "1.10.0";
  format = "wheel";

  src = fetchPypi {
    inherit pname version format;
    dist = "py3";
    python = "py3";
    hash = "sha256-R4wKs7TO1ugnGYScEY+kBvAnijSZwaiYzRXNMb3DjOQ=";
  };

  dependencies = [
    anyio
    typing-extensions
  ];

  # Preserve the `full` extra nixpkgs' starlette exposes so set-wide consumers
  # (e.g. authlib tests referencing starlette.optional-dependencies.full) still
  # evaluate cleanly when starlette is vendored.
  optional-dependencies.full = lib.filter (p: p != null) [
    httpx
    httpx2
    itsdangerous
    jinja2
    python-multipart
    pyyaml
  ];

  pythonRelaxDeps = true;
  pythonImportsCheck = [ "starlette" ];
  doCheck = false;

  meta = {
    description = "The little ASGI framework that shines";
    homepage = "https://github.com/Kludex/starlette";
    changelog = "https://github.com/Kludex/starlette/releases/tag/${version}";
    license = lib.licenses.bsd3;
  };
}
