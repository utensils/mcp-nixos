{
  lib,
  buildPythonPackage,
  fetchPypi,
  beartype,
  typing-extensions,
  # optional-dependencies
  aiofile,
  anyio,
  cachetools,
  cryptography ? null,
  diskcache ? null,
  keyring ? null,
  pathvalidate ? null,
  pydantic ? null,
  redis ? null,
}:

buildPythonPackage rec {
  pname = "py-key-value-aio";
  version = "0.4.6";
  format = "wheel";

  src = fetchPypi {
    pname = "py_key_value_aio";
    inherit version format;
    dist = "py3";
    python = "py3";
    hash = "sha256-ggswx5WfxzjqPQAWDNsQzSWPUeOHN7Kt1TDe/uod7Xc=";
  };

  dependencies = [
    beartype
    typing-extensions
  ];

  # Extras fastmcp-slim[client] asks for (filetree, memory) plus common extras
  # referenced by nixpkgs packages like pydocket (redis) when overlays.fastmcp4
  # is applied set-wide.
  optional-dependencies = {
    disk = lib.filter (p: p != null) [
      diskcache
      pathvalidate
    ];
    filetree = [
      aiofile
      anyio
    ];
    keyring = lib.optional (keyring != null) keyring;
    memory = [ cachetools ];
    pydantic = lib.optional (pydantic != null) pydantic;
    redis = lib.optional (redis != null) redis;
    wrappers-encryption = lib.optional (cryptography != null) cryptography;
  };

  pythonRelaxDeps = true;
  pythonImportsCheck = [ "key_value.aio" ];
  doCheck = false;

  meta = {
    description = "Async key-value store abstraction with pluggable backends";
    homepage = "https://github.com/strawgate/py-key-value";
    license = lib.licenses.asl20;
  };
}
