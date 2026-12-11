{
  lib,
  buildPythonPackage,
  fetchPypi,
}:

buildPythonPackage rec {
  pname = "uncalled-for";
  version = "0.6.4";
  format = "wheel";

  src = fetchPypi {
    pname = "uncalled_for";
    inherit version format;
    dist = "py3";
    python = "py3";
    hash = "sha256-QZZ8m1HWf1DpgzH+E3/k19YUNJjA2mZsS3bh8akP3NQ=";
  };

  pythonImportsCheck = [ "uncalled_for" ];
  doCheck = false;

  meta = {
    description = "Async dependency injection for Python functions";
    homepage = "https://github.com/chrisguidry/uncalled-for";
    license = lib.licenses.mit;
  };
}
