{
  description = "Build environment for the personal website";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = {nixpkgs, ...}: let
    systems = ["x86_64-linux" "aarch64-linux" "x86_64-darwin" "aarch64-darwin"];
    forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
  in {
    devShells = forAllSystems (pkgs: {
      default = pkgs.mkShell {
        packages = [
          pkgs.uv
          pkgs.python313
          pkgs.pandoc
          (pkgs.texlive.combine {
            inherit
              (pkgs.texlive)
              scheme-basic
              latexmk
              xcolor
              geometry
              enumitem
              hyperref
              bold-extra
              hanging
              fontawesome
              # bold-extra's bold small caps (cmbcsc10) only ship as METAFONT sources
              cm-mf-extra-bold
              metafont
              cm-super
              ;
          })
          pkgs.watchman
          pkgs.python313Packages.pywatchman
        ];

        # Make uv use the Nix Python
        env = {
          UV_PYTHON = "${pkgs.python313}/bin/python3";
          UV_PYTHON_DOWNLOADS = "never";
        };
      };
    });
  };
}
