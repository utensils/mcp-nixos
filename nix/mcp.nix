{
  lib,
  buildPythonPackage,
  fetchPypi,
  anyio,
  httpx2,
  jsonschema,
  mcp-types,
  opentelemetry-api,
  pydantic,
  pyjwt,
  python-multipart,
  sse-starlette,
  starlette,
  typing-extensions,
  typing-inspection,
  uvicorn,
}:

buildPythonPackage rec {
  pname = "mcp";
  # mcp pins mcp-types to the exact same version: keep this in sync with
  # nix/mcp-types.nix. Pinned here (rather than inherited) so the hash below
  # can never be paired with a different version.
  version = "2.3.0";
  format = "wheel";

  src = fetchPypi {
    inherit pname version format;
    dist = "py3";
    python = "py3";
    hash = "sha256-3QxEwInRZFPorjGjh3oAVNeiMUyqqB9eBUG5sXNLI3c=";
  };

  dependencies = [
    anyio
    httpx2
    jsonschema
    mcp-types
    opentelemetry-api
    pydantic
    pyjwt
    python-multipart
    sse-starlette
    starlette
    typing-extensions
    typing-inspection
    uvicorn
  ]
  ++ pyjwt.optional-dependencies.crypto;

  pythonRelaxDeps = true;
  pythonImportsCheck = [ "mcp" ];
  doCheck = false;

  meta = {
    description = "Official Python SDK for the Model Context Protocol (2.x, spec 2026-07-28)";
    homepage = "https://github.com/modelcontextprotocol/python-sdk";
    license = lib.licenses.mit;
  };
}
