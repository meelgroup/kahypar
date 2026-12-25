{
  description = "KaHyPar hypergraph partitioner, the library only";
  inputs.nixpkgs.url = "github:nixos/nixpkgs/nixpkgs-unstable";

  # The sources are in submodules: use it as "git+https://github.com/meelgroup/kahypar?submodules=1"
  outputs =
    { self, nixpkgs }:
    let
      inherit (nixpkgs) lib;
      systems = [
        "x86_64-linux"
        "aarch64-linux"
        "x86_64-darwin"
        "aarch64-darwin"
      ];
    in
    {
      packages = lib.genAttrs systems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          kahypar = pkgs.stdenv.mkDerivation {
            pname = "kahypar";
            version = "1.4.0";
            src = self;
            nativeBuildInputs = [ pkgs.cmake ];
            cmakeFlags = [
              "-DKAHYPAR_LIBRARY_ONLY=ON"
              "-DBUILD_SHARED_LIBS=ON"
              "-DKAHYPAR_VERSION_GIT_SHA1=${self.rev or "dirty"}"
            ];
            doCheck = true;
          };
        in
        {
          inherit kahypar;
          default = kahypar;
        }
      );
    };
}
