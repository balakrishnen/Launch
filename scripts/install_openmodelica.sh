#!/usr/bin/env bash
# Install OpenModelica (omc + the C toolchain it compiles models with) and the Modelica Standard Library,
# from conda-forge and GitHub only, so it works on servers where the OpenModelica apt repository is blocked.
#   PREFIX=/opt/om   OM_VERSION=1.27.2   MSL_VERSION=4.0.0   bash scripts/install_openmodelica.sh
# Launch finds omc at $LAUNCH_OMC, on the PATH, or at /opt/om/bin/omc, and the library next to it.
set -euo pipefail
PREFIX=${PREFIX:-/opt/om}; OM_VERSION=${OM_VERSION:-1.27.2}; MSL_VERSION=${MSL_VERSION:-4.0.0}
if ! command -v micromamba >/dev/null; then
  curl -fsSL -o /usr/local/bin/micromamba https://github.com/mamba-org/micromamba-releases/releases/latest/download/micromamba-linux-64
  chmod +x /usr/local/bin/micromamba
fi
micromamba create -y -q -p "$PREFIX" -c conda-forge "openmodelica=$OM_VERSION"
LIB="$PREFIX/lib/omlibrary"; mkdir -p "$LIB"
tmp=$(mktemp -d)
curl -fsSL -o "$tmp/msl.zip" "https://github.com/modelica/ModelicaStandardLibrary/archive/refs/tags/v$MSL_VERSION.zip"
unzip -q "$tmp/msl.zip" -d "$tmp"
src="$tmp/ModelicaStandardLibrary-$MSL_VERSION"
rm -rf "$LIB/Modelica $MSL_VERSION" "$LIB/ModelicaServices $MSL_VERSION"
cp -r "$src/Modelica" "$LIB/Modelica $MSL_VERSION"
cp -r "$src/ModelicaServices" "$LIB/ModelicaServices $MSL_VERSION"
cp "$src/Complex.mo" "$LIB/Complex $MSL_VERSION.mo"
rm -rf "$tmp"
"$PREFIX/bin/omc" --version
echo "OpenModelica in $PREFIX, MSL $MSL_VERSION in $LIB. Check with: launch modelica --status"
