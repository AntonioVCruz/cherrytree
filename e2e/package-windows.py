"""Package a pinned UCRT64 build in CherryTree's portable Windows layout."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
from zipfile import ZIP_DEFLATED, ZipFile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--ucrt64", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.revision):
        parser.error("expected a full lowercase Git SHA")
    cache = (args.build / "CMakeCache.txt").read_text(encoding="utf-8")
    source_entry = next(
        line.partition("=")[2] for line in cache.splitlines()
        if line.startswith("CMAKE_HOME_DIRECTORY:INTERNAL=")
    )
    if Path(source_entry).resolve() != args.source.resolve():
        parser.error("build directory belongs to a different source tree")

    exe = args.build / "cherrytree.exe"
    binary = exe.read_bytes()
    (pe_offset,) = struct.unpack_from("<I", binary, 0x3C)
    if binary[:2] != b"MZ" or binary[pe_offset:pe_offset + 6] != b"PE\x00\x00\x64\x86":
        parser.error("expected a Windows x64 executable")
    manifest = {
        "origin": "source-built",
        "revision": args.revision,
        "architecture": "x64",
        "executable_sha256": hashlib.sha256(binary).hexdigest(),
        "package_versions_sha256": hashlib.sha256(args.packages.read_bytes()).hexdigest(),
    }

    fixtures = Path(__file__).parent / "fixtures"
    files = {
        "ucrt64/bin/cherrytree.exe": exe,
        "license.txt": args.source / "license.txt",
        "config.cfg": fixtures / "config.cfg",
        "fixtures/desktop-smoke.ctd": fixtures / "desktop-smoke.ctd",
    }

    def add_tree(source, destination):
        for item in source.rglob("*"):
            if item.is_file() and item.suffix != ".cache":
                path = item.relative_to(source).as_posix()
                files[f"{destination}/{path}"] = item

    for item in (args.ucrt64 / "bin").glob("*.dll"):
        files[f"ucrt64/bin/{item.name}"] = item
    loader_tool = args.ucrt64 / "bin/gdk-pixbuf-query-loaders.exe"
    files["ucrt64/bin/gdk-pixbuf-query-loaders.exe"] = loader_tool
    for directory in ("lib/gdk-pixbuf-2.0", "share/gtksourceview-4", "share/glib-2.0/schemas",
                      "share/icons", "share/themes", "share/mime", "share/licenses", "etc/ssl"):
        add_tree(args.ucrt64 / directory, f"ucrt64/{directory}")

    resources = "ucrt64/usr/share/cherrytree"
    for directory in ("language-specs", "styles", "icons/Breeze_Dark_icons", "icons/Breeze_Light_icons"):
        add_tree(args.source / directory, f"{resources}/{directory}")
    for path in ("data/script3.js", "data/styles4.css", "data/user-style.xml", "icons/ct_home.svg"):
        files[f"{resources}/{path}"] = args.source / path
    for item in (args.source / "hunspell").glob("*"):
        if item.suffix in {".aff", ".dic", ".txt"}:
            files[f"ucrt64/share/hunspell/{item.name}"] = item
    for item in (args.source / "po").glob("*/LC_MESSAGES/cherrytree.mo"):
        files[f"ucrt64/share/locale/{item.relative_to(args.source / 'po').as_posix()}"] = item

    with ZipFile(args.output, "x", compression=ZIP_DEFLATED, compresslevel=1) as bundle:
        bundle.writestr("build-manifest.json", json.dumps(manifest, indent=2) + "\n")
        bundle.write(args.packages, "toolchain-packages.txt")
        bundle.writestr("etc/gtk-3.0/settings.ini", "[Settings]\ngtk-theme-name=win32\n")
        bundle.writestr(
            "Start-CherryTree.cmd",
            '@echo off\r\nstart "" "%~dp0ucrt64\\bin\\cherrytree.exe" '
            '--secondary_session "%~dp0fixtures\\desktop-smoke.ctd"\r\n',
        )
        for path, item in sorted(files.items()):
            bundle.write(item, path)
    with ZipFile(args.output) as bundle:
        problem = bundle.testzip()
        if problem:
            raise ValueError(f"archive CRC failed: {problem}")
    with args.output.open("rb") as stream:
        print(f"{hashlib.file_digest(stream, 'sha256').hexdigest()}  {args.output}")


if __name__ == "__main__":
    main()
