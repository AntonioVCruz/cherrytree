# CherryTree Windows desktop harness

The local harness installs CherryTree's Windows x64 portable layout. It uses
one writable portable profile and synthetic document directory per lane.
The application has no HTTP service, external database, or test account.

The [desktop regression cases](TESTRIGOR.md) cover saving notes, undo/redo and
read-only protection. That guide describes their synthetic fixtures, execution
prerequisites and verification evidence.

The [opt-in CI draft](CI.md) separates package preparation from execution
against the existing operator-installed desktop profile. Hosted CI and the
deployment of a newly built package remain pending verification.

## Build and package

Use a clean source checkout at the intended revision with initialized
submodules. Install the Windows MSYS2 UCRT64 dependencies from
[BUILDING.md](../BUILDING.md). Run the following from that source checkout
in the UCRT64 shell. Supply the checkout and build paths explicitly when
running the packaging helper from a different checkout.

```bash
revision="$(git rev-parse HEAD)"
git submodule update --init --recursive
python_exe="$(cygpath -m "$(command -v python)")"
cmake -S . -B build-e2e -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_COMPILER=gcc -DCMAKE_CXX_COMPILER=g++ \
  -DWITH_GTK4=OFF -DWITH_LIBXMLPP5=ON -DBUILD_TESTING=ON \
  -DAUTO_RUN_TESTING=OFF -DINSTALL_GTEST=OFF "-DPYTHON_EXEC=$python_exe"
cmake --build build-e2e --parallel 8
ctest --test-dir build-e2e --output-on-failure
pacman -Q > build-e2e/toolchain-packages.txt
python e2e/package-windows.py --source . --build build-e2e \
  --ucrt64 "$(cygpath -m /ucrt64)" --revision "$revision" \
  --packages build-e2e/toolchain-packages.txt \
  --output "build-e2e/cherrytree-$revision-windows-x64.zip"
```

The ZIP has the upstream portable directory structure, GTK runtime and
CherryTree resources. It includes the source revision of the build, a
package manifest, a portable profile and a synthetic two-node document.
The packaging script omits the optional TeX utilities. On a Windows x64
desktop, extract the entire ZIP and open `Start-CherryTree.cmd`. The
executable is `ucrt64/bin/cherrytree.exe`.

## Install and exercise a lane

Use Git Bash or MSYS2 with Windows Python 3.13 or later. Set
`CHERRYTREE_PYTHON` if the Windows Python executable is outside the shell
path. Use a local writable root for the harness and keep the input ZIP
outside the lane directory. Use the digest printed by the packaging script.

```bash
bash e2e/install-cherrytree.sh --root 'C:/path/to/desktop-lanes' --lane primary \
  install --archive 'C:/path/to/source-built.zip' \
  --sha256 '<archive-sha256>' --revision '<source-sha>'
bash e2e/install-cherrytree.sh --root 'C:/path/to/desktop-lanes' --lane primary probe
bash e2e/install-cherrytree.sh --root 'C:/path/to/desktop-lanes' --lane primary start
```

- Repeating `install` for the same archive and revision preserves the
  current profile and documents.
- `status` shows the installed revision and tracked process. `logs` prints
  the latest process and probe logs. `probe` runs a local CLI export of the
  synthetic document with the lane stopped and checks both note bodies.
- `stop` requests that the tracked app window close. Resolve any save prompt
  before retrying. `restart` closes and launches the app with the same state.
  Window readiness confirms that Windows can launch Cherrytree and discover
  its app window. The editor save/reopen test needs a separate GUI run.
- `reset` requires the lane to be stopped and the original archive available.
  It reinstalls the pinned archive with clean configuration and fixture
  state. It retains the prior directory, logs, app data, and documents under
  a sibling `.<lane>.reset-<UTC timestamp>`.
- Use a distinct lane name for a separate profile, documents, scratch paths
  and caches. This installer does not provision RDP sessions. Multiple
  lanes on a single interactive session share Windows focus and input.
  Verify GUI isolation on separate approved sessions or devices before
  attempting concurrent testing.
