"""Run an isolated CherryTree portable installation on Windows."""

import argparse
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tempfile
import time
import zipfile

if os.name == "nt":
    import msvcrt


FIXTURE = Path(__file__).parent / "fixtures" / "desktop-smoke.ctd"
PROFILE = FIXTURE.with_name("config.cfg")
EXECUTABLE = Path("ucrt64/bin/cherrytree.exe")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe_lane_name(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", name) or os.path.isreserved(name):
        raise argparse.ArgumentTypeError("use 1–31 lowercase letters, numbers or hyphens")
    return name


@contextmanager
def lane_lock(root, lane):
    with (root / f".{lane}.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise ValueError(f"another lifecycle command is operating on lane {lane}") from error
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def write_json(path, data):
    pending = path.with_suffix(".pending")
    pending.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    pending.replace(path)


def validate_members(bundle):
    seen = set()
    for entry in bundle.infolist():
        path = PurePosixPath(entry.filename)
        if (
            not path.parts
            or path.is_absolute()
            or any(p == ".." or os.path.isreserved(p) for p in path.parts)
            or "\\" in entry.filename
            or stat.S_ISLNK(entry.external_attr >> 16)
        ):
            raise ValueError(f"unsafe archive entry: {entry.filename}")
        normalized = path.as_posix().casefold()
        if normalized in seen:
            raise ValueError(f"duplicate archive entry: {entry.filename}")
        seen.add(normalized)


def expand_installation(stage, archive, expected_hash, revision):
    if digest(archive) != expected_hash:
        raise ValueError("archive SHA-256 does not match")
    with zipfile.ZipFile(archive) as bundle:
        validate_members(bundle)
        manifest = json.loads(bundle.read("build-manifest.json"))
        if manifest.get("revision") != revision or manifest.get("architecture") != "x64":
            raise ValueError("archive build revision or architecture does not match")
        bundle.extractall(stage)
    if digest(stage / EXECUTABLE) != manifest.get("executable_sha256"):
        raise ValueError("executable SHA-256 does not match the manifest")
    shutil.copyfile(PROFILE, stage / "config.cfg")
    (stage / "work").mkdir()
    (stage / "runtime").mkdir()
    shutil.copyfile(FIXTURE, stage / "work" / FIXTURE.name)
    write_json(stage / "installation.json", {
        "archive": str(archive),
        "archive_sha256": expected_hash,
        "origin": manifest["origin"],
        "revision": revision,
        "executable_sha256": manifest["executable_sha256"],
    })


def windows_process(pid, stamp=None, close=False):
    close_flag = "$true" if close else "$false"
    command = f"""
        $ErrorActionPreference = 'Stop'
        $process = Get-Process -Id {pid} -ErrorAction SilentlyContinue
        if (!$process) {{ exit 0 }}
        if ($null -eq $process.Path) {{ throw 'Unable to inspect the application process' }}
        $created = $process.StartTime.ToUniversalTime().ToFileTimeUtc().ToString()
        if ({close_flag} -and $created -eq '{stamp or ""}') {{
            if (!$process.CloseMainWindow() -or !$process.WaitForExit(10000)) {{
                throw 'CherryTree did not close; dismiss any prompts and retry'
            }}
            exit 0
        }}
        [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
        @{{ path = $process.Path; stamp = $created; window = ($process.MainWindowHandle -ne 0) }} |
            ConvertTo-Json -Compress
    """
    encoded = base64.b64encode(command.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        capture_output=True, encoding="utf-8", errors="replace", timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or "unable to inspect or stop CherryTree")
    return json.loads(result.stdout) if result.stdout.strip() else None


class Installation:
    def __init__(self, root, lane):
        self.path = root / lane
        if self.path.is_symlink() or self.path.is_junction():
            raise ValueError("lane directory must be local to the selected root")
        self.executable = self.path / EXECUTABLE
        self.fixture = self.path / "work" / FIXTURE.name
        self.receipt = self.path / "installation.json"
        self.pid_file = self.path / "runtime" / "process.json"
        self.log = self.path / "runtime" / "console.log"

    def installation_record(self):
        if not self.receipt.is_file():
            raise ValueError("lane is not a managed installation")
        record = json.loads(self.receipt.read_text(encoding="utf-8"))
        if digest(self.executable) != record["executable_sha256"]:
            raise ValueError("installed executable does not match the receipt")
        return record

    def install(self, archive, checksum, revision, reset=False):
        if self.path.exists() and not reset:
            record = self.installation_record()
            if record["archive_sha256"] != checksum or record["revision"] != revision:
                raise ValueError("lane already contains a different build")
            if digest(archive) != checksum:
                raise ValueError("archive SHA-256 does not match")
            print(f"Already installed {revision} at {self.path}; state preserved")
            return

        with tempfile.TemporaryDirectory(prefix=".install-", dir=self.path.parent) as temporary:
            staged = Path(temporary) / "lane"
            staged.mkdir()
            expand_installation(staged, archive, checksum, revision)
            previous = None
            if reset:
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                previous = self.path.with_name(f".{self.path.name}.reset-{stamp}")
                self.path.rename(previous)
            try:
                staged.rename(self.path)
            except OSError:
                if previous:
                    previous.rename(self.path)
                raise
        print(f"Installed {revision} at {self.path}")
        if previous:
            print(f"Previous state retained at {previous}")

    def active_process(self):
        if not self.pid_file.is_file():
            return None
        record = json.loads(self.pid_file.read_text(encoding="utf-8"))
        pid = int(record["pid"])
        process = windows_process(pid)
        if (
            not process
            or process["stamp"] != record["stamp"]
            or Path(process["path"]) != self.executable
        ):
            return None
        return pid, process

    def environment(self):
        runtime = self.path / "runtime"
        windows = Path(os.environ["SystemRoot"])
        env = {**os.environ, "PATH": os.pathsep.join(
            str(path) for path in (self.executable.parent, windows / "System32", windows)
        )}
        for variable in ("TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "XDG_CACHE_HOME",
                         "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
            directory = runtime / variable.lower()
            directory.mkdir(exist_ok=True)
            env[variable] = str(directory)
        for variable in ("GSETTINGS_SCHEMA_DIR", "GTK_PATH", "GDK_PIXBUF_MODULE_FILE",
                         "GDK_PIXBUF_MODULEDIR", "GIO_EXTRA_MODULES"):
            env.pop(variable, None)
        env["GSETTINGS_BACKEND"] = "memory"
        loader_tool = self.executable.with_name("gdk-pixbuf-query-loaders.exe")
        loaders = sorted((self.path / "ucrt64/lib/gdk-pixbuf-2.0").glob("*/loaders/*.dll"))
        if loader_tool.is_file() and loaders:
            cache = runtime / "loaders.cache"
            if not cache.is_file():
                result = subprocess.run(
                    [str(loader_tool), *(str(loader) for loader in loaders)],
                    env=env, capture_output=True, check=True, timeout=15,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                cache.write_bytes(result.stdout)
            env["GDK_PIXBUF_MODULE_FILE"] = str(cache)
        return env

    def start(self):
        active = self.active_process()
        if active:
            print(f"Already running, PID {active[0]}")
            return
        self.pid_file.unlink(missing_ok=True)
        with self.log.open("ab") as log:
            process = subprocess.Popen(
                [str(self.executable), "--secondary_session", str(self.fixture)],
                cwd=self.path, env=self.environment(), stdout=log, stderr=subprocess.STDOUT,
            )
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and process.poll() is None:
                info = windows_process(process.pid)
                if info and info["window"] and Path(info["path"]) == self.executable:
                    write_json(self.pid_file, {"pid": process.pid, "stamp": info["stamp"]})
                    print(f"Windows application window ready, PID {process.pid}")
                    return
                time.sleep(0.25)
        finally:
            if not self.pid_file.is_file() and process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
        raise ValueError(f"CherryTree startup failed or timed out; see {self.log}")

    def stop(self):
        active = self.active_process()
        if active:
            pid, info = active
            if windows_process(pid, stamp=info["stamp"], close=True) is not None:
                raise ValueError("application process changed while stopping")
            print(f"Stopped PID {pid}")
        else:
            print("Already stopped")
        self.pid_file.unlink(missing_ok=True)

    def probe(self):
        if self.active_process():
            raise ValueError("stop the lane before running the offline export probe")
        with tempfile.TemporaryDirectory(prefix="probe-", dir=self.path / "runtime") as output:
            result = subprocess.run(
                [str(self.executable), "--secondary_session", "--export_to_txt_dir", output,
                 str(self.fixture)], cwd=self.path, env=self.environment(), capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW, timeout=30,
            )
            probe_log = self.path / "runtime" / "probe.log"
            probe_log.write_bytes(result.stdout + result.stderr)
            contents = "\n".join(
                item.read_text(encoding="utf-8") for item in Path(output).rglob("*.txt")
            )
            if result.returncode or not all(
                body in contents for body in ("Parent fixture body.", "Child fixture body.")
            ):
                raise ValueError(f"offline export probe failed; see {probe_log}")
        print("Offline readiness passed: exit 0, both synthetic note bodies exported")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="local managed installation directory")
    parser.add_argument("--lane", required=True, type=safe_lane_name)
    commands = parser.add_subparsers(dest="command", required=True)
    install = commands.add_parser("install")
    install.add_argument("--archive", required=True, type=Path)
    install.add_argument("--sha256", required=True)
    install.add_argument("--revision", required=True)
    for name in ("start", "stop", "status", "logs", "probe", "restart", "reset"):
        commands.add_parser(name)
    if os.name != "nt":
        parser.error("Windows is required")
    args = parser.parse_args()
    try:
        root = args.root.resolve()
        root.mkdir(parents=True, exist_ok=True)
        with lane_lock(root, args.lane):
            lane = Installation(root, args.lane)
            if args.command == "install":
                if not re.fullmatch(r"[0-9a-f]{40}", args.revision):
                    raise ValueError("expected a full lowercase Git SHA")
                if not re.fullmatch(r"[0-9a-fA-F]{64}", args.sha256):
                    raise ValueError("expected a SHA-256 archive digest")
                lane.install(args.archive.resolve(), args.sha256.lower(), args.revision)
                return
            record = lane.installation_record()
            if args.command == "status":
                active = lane.active_process()
                status = f"running PID {active[0]}" if active else "stopped"
                print(f"{args.lane}: {status}, {record['origin']} revision {record['revision']}, path {lane.path}")
            elif args.command == "logs":
                for path in (lane.log, lane.path / "runtime" / "probe.log"):
                    if path.is_file():
                        print(path)
                        print("\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-30:]))
            elif args.command == "reset":
                if lane.active_process():
                    raise ValueError("stop the lane before resetting it")
                archive = Path(record["archive"])
                if archive.is_relative_to(lane.path):
                    raise ValueError("keep the source archive outside the lane")
                lane.install(archive, record["archive_sha256"], record["revision"], reset=True)
            elif args.command == "restart":
                lane.stop()
                lane.start()
            else:
                getattr(lane, args.command)()
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        parser.exit(1, f"CherryTree lifecycle failed: {error}\n")


if __name__ == "__main__":
    main()
