{
  lib,
  buildPythonPackage,
  fetchPypi,
}:

buildPythonPackage rec {
  pname = "griffelib";
  version = "2.4.1";
  format = "wheel";

  src = fetchPypi {
    inherit pname version format;
    dist = "py3";
    python = "py3";
    hash = "sha256-drxWL5Nq0c4ZjSz20HMb1ckqfZNLae+CjvIu4P/bYs4=";
  };

  pythonImportsCheck = [ "griffe" ];
  doCheck = false;

  meta = {
    description = "Signatures for entire Python programs";
    homepage = "https://github.com/mkdocstrings/griffe";
    license = lib.licenses.isc;
  };
}
