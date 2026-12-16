#!/usr/bin/env bash
set -euo pipefail

# Run in the UCRT64 shell, from the checked-out repository root.
revision="$(git rev-parse HEAD)"
python_exe="$(cygpath -m "$(command -v python)")"
cmake -S . -B build-e2e -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_COMPILER=gcc -DCMAKE_CXX_COMPILER=g++ \
  -DWITH_GTK4=OFF -DWITH_LIBXMLPP5=ON -DBUILD_TESTING=ON \
  -DAUTO_RUN_TESTING=OFF -DINSTALL_GTEST=OFF "-DPYTHON_EXEC=$python_exe"
cmake --build build-e2e --parallel 4
pacman -Q > build-e2e/toolchain-packages.txt
python e2e/package-windows.py --source . --build build-e2e \
  --ucrt64 "$(cygpath -m /ucrt64)" --revision "$revision" \
  --packages build-e2e/toolchain-packages.txt --output build-e2e/cherrytree-windows-x64.zip
checksum="$(sha256sum build-e2e/cherrytree-windows-x64.zip | cut -d ' ' -f 1)"
export CHERRYTREE_PYTHON
CHERRYTREE_PYTHON="$(command -v python)"
bash e2e/install-cherrytree.sh --root "$(cygpath -m "$RUNNER_TEMP")/cherrytree-lanes" \
  --lane ci install --archive "$(cygpath -m "$PWD/build-e2e/cherrytree-windows-x64.zip")" \
  --sha256 "$checksum" --revision "$revision"
bash e2e/install-cherrytree.sh --root "$(cygpath -m "$RUNNER_TEMP")/cherrytree-lanes" --lane ci probe
ctest --test-dir build-e2e --output-on-failure --no-tests=error
