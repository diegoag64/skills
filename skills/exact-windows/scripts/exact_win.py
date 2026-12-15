"""Local Exact3 runner. No changes to the caller's shell or system settings."""
import argparse
import contextlib
import datetime
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid

ROOT = Path("F:/Code/.exact-dev")
SOURCE = Path("F:/Code/exact3")
UPSTREAM = "https://github.com/expo/exact3.git"
FORK = "https://github.com/diegoag64/exact3.git"
CLANG = Path("C:/Program Files/LLVM/bin/clang-cl.exe")
SCRIPTS = Path(__file__).resolve().parent
WSL = ["wsl.exe", "-d", "Ubuntu-24.04", "--exec", "/usr/bin/python3"]
GIB = 1 << 30
BUDGET = 40 * GIB
HOST = "x86_64-pc-windows-msvc"


def wslpath(p):
    return "/mnt/" + p.drive[0].lower() + p.as_posix()[2:]


def capture(*cmd, cwd=None):
    result = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace", timeout=120)
    if result.returncode:
        raise RuntimeError(f"{cmd[0]} exited {result.returncode}: {result.stderr[-900:]}")
    return result.stdout.strip()


def git(*args, cwd=None):
    return capture("git", *args, cwd=cwd)


def revision(ref):
    return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}")


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def safe_name(name):
    if not re.fullmatch("[a-z][a-z0-9-]{0,39}", name) or os.path.isreserved(name):
        raise ValueError("Use a short lowercase name with letters, digits and hyphens")
    return name


def contained(p):
    if p.resolve() != p or not p.is_relative_to(ROOT):
        raise ValueError(f"Unexpected path {p}")
    return p


@contextlib.contextmanager
def hold(tag):
    with contained(ROOT / (tag + ".lock")).open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        yield


def checkout(name, ref):
    if Path.cwd().resolve() != SOURCE:
        raise ValueError(f"Start from {SOURCE}")
    name = safe_name(name)
    sha = revision(ref)
    dest = contained(ROOT / "scratch" / name)
    with hold("scratch-" + name):
        if dest.exists():
            raise ValueError("Choose an unused scratch name")
        subprocess.run(["git", "clone", "--quiet", "--local", "--no-checkout", str(SOURCE), str(dest)], check=True)
        def local(*args):
            return git(*args, cwd=dest)
        local("config", "core.autocrlf", "false")
        local("config", "core.eol", "lf")
        local("remote", "set-url", "origin", FORK)
        local("remote", "add", "upstream", UPSTREAM)
        local("switch", "-c", "windows/" + name, sha)
        if local("rev-parse", "HEAD") != sha or local("status", "--porcelain"):
            raise RuntimeError("Check scratch checkout")
        write(dest / ".git/exact-win.json", {"name": name, "base": sha, "source": str(SOURCE)})
        print(dest, sha)


def native():
    versions = {"python": sys.version.split()[0], "python_path": sys.executable}
    for exe in ("git", "rustc", "cargo", "rustfmt", "bun", "rg", "clang-cl"):
        versions[exe] = capture(exe, "--version").splitlines()[0]
    versions["host"] = capture("rustc", "-vV").split("host: ")[1].splitlines()[0]
    versions["targets"] = capture("rustup", "target", "list", "--installed").splitlines()
    versions["compiler"] = os.environ["CC_x86_64_pc_windows_msvc"]
    versions["free_gib"] = shutil.disk_usage(ROOT).free // GIB
    versions["vc_runtime_present"] = (Path(os.environ["SystemRoot"]) / "System32/vcruntime140.dll").exists()
    if versions["host"] != HOST or "wasm32-unknown-unknown" not in versions["targets"]:
        raise RuntimeError("Check Rust host and wasm32-unknown-unknown target")
    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    versions["msvc"] = capture(str(vswhere), "-latest", "-products", "*", "-requires",
                               "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath")
    if not versions["msvc"] or not CLANG.is_file():
        raise RuntimeError("Missing MSVC tools or clang-cl")
    return versions


def cache_bytes():
    total = 0
    for folder, dirs, files in os.walk(contained(ROOT / "cache")):
        dirs[:] = [d for d in dirs if not (Path(folder) / d).is_junction() and not (Path(folder) / d).is_symlink()]
        for f in files:
            try:
                total += (Path(folder) / f).lstat().st_size
            except FileNotFoundError:
                pass
    return total


def doctor(only):
    print(json.dumps(native(), indent=2), flush=True)
    for remote, url in (("origin", FORK), ("upstream", UPSTREAM)):
        if git("remote", "get-url", remote) != url:
            raise RuntimeError(f"Check {remote} URL")
    print("Git core.autocrlf", git("config", "--get", "--default", "false", "core.autocrlf"))
    if not only:
        print(capture(*WSL, wslpath(SCRIPTS / "linux.py"), "doctor"))
    size = cache_bytes()
    print(f"Native cache {size/GIB:.2f} / {BUDGET/GIB:g} GiB (soft budget)")
    if size >= BUDGET or shutil.disk_usage(ROOT).free < 15 * GIB:
        raise RuntimeError("Review disk use before building")
    print("PASS. A developer host cannot certify a clean VM.")


def run(a):
    repo = Path.cwd().resolve()
    if Path(git("rev-parse", "--show-toplevel")).resolve() != repo or git("remote", "get-url", "upstream") != UPSTREAM:
        raise ValueError("Start at an Exact3 checkout root with the expo/exact3 upstream")
    head, base = revision("HEAD"), revision(a.base)
    tree = git("rev-parse", "HEAD^{tree}")
    if git("status", "--porcelain"):
        raise ValueError("Commit the candidate on an isolated branch before recording evidence")
    lane, label = safe_name(a.lane), safe_name(a.label)
    cmd = a.argv
    if cmd[:1] == ["--"]:
        cmd = cmd[1:]
    if cmd and cmd[0] == "cargo" and any(x.split("=")[0] in ("--target-dir", "--artifact-dir", "--build-dir") for x in cmd):
        raise ValueError("Choose a lane instead of overriding the Cargo output directory")
    if a.action == "gate" and cmd:
        raise ValueError("gate accepts no extra command")
    if a.action != "gate" and not cmd:
        raise ValueError("Supply a command after --")
    stack = [revision(ref) for ref in a.stack]
    for sha in [base, *stack]:
        git("merge-base", "--is-ancestor", sha, head)
    now = datetime.datetime.now(datetime.timezone.utc)
    dest = contained(ROOT / "evidence" / (now.strftime("%Y%m%dT%H%M%SZ-") + label + "-" + uuid.uuid4().hex[:8]))
    dest.mkdir()
    a.evidence = dest
    print("Evidence", dest, flush=True)
    target = contained(ROOT / "cache" / lane)
    if a.action == "gate":
        cmd = [*WSL, wslpath(SCRIPTS / "linux.py"), "gate", wslpath(repo), base, head, tree, wslpath(dest)]
    info = dict(started=now.isoformat(), base=base, head=head, tree=tree, stack=stack, command=cmd,
                cwd=str(repo), lane=lane, scope=a.scope, status="incomplete", exit_code=None)
    write(dest / "manifest.json", info)
    with contextlib.ExitStack() as locks:
        if repo.parent == ROOT / "scratch":
            locks.enter_context(hold("scratch-" + safe_name(repo.name)))
        if a.action == "run":
            locks.enter_context(hold("cache-" + lane))
            if cache_bytes() >= BUDGET or shutil.disk_usage(ROOT).free < 15 * GIB:
                raise RuntimeError("Review native cache size and free space first")
            marker = target / ".exact-win-cache"
            if not target.exists():
                target.mkdir()
                marker.write_text(lane, encoding="ascii")
            if contained(marker).read_text(encoding="ascii") != lane:
                raise RuntimeError("Unrecognized native cache")
            for name in ("RUSTFLAGS", "CARGO_ENCODED_RUSTFLAGS", "CARGO_BUILD_TARGET", "CARGO_BUILD_BUILD_DIR",
                         "RUSTC_WRAPPER", "RUSTC_WORKSPACE_WRAPPER"):
                os.environ.pop(name, None)
            os.environ["CARGO_TARGET_DIR"] = str(target)
            info["target_dir"] = str(target)
        info["environment"] = native()
        write(dest / "manifest.json", info)
        start = time.monotonic()
        log = dest / "output.log"
        with log.open("wb") as file:
            result = subprocess.run(cmd, stdout=file, stderr=subprocess.STDOUT)
        info.update(duration_seconds=round(time.monotonic()-start, 2), exit_code=result.returncode)
        info["unchanged"] = git("rev-parse", "HEAD") == head and not git("status", "--porcelain")
        info["status"] = "passed" if result.returncode == 0 and info["unchanged"] else "failed"
        summaries = []
        from collections import deque
        tail = deque(maxlen=12)
        with log.open(encoding="utf-8", errors="replace") as file:
            for line in file:
                tail.append(line.rstrip()[:400])
                if line.startswith("test result:"):
                    summaries.append(line.strip())
        info["cargo_results"] = summaries
        for path in dest.glob("*"):
            if path.name != "manifest.json":
                with path.open("rb") as file:
                    info[path.name] = hashlib.file_digest(file, "sha256").hexdigest()
        write(dest / "manifest.json", info)
        print("\n".join(tail))
        print(info["status"], info["duration_seconds"], "s", dest)
        return result.returncode or int(not info["unchanged"])


def main():
    os.environ["PATH"] = os.pathsep.join([str(ROOT/"bin"), str(Path(sys.executable).parent),
                                          str(CLANG.parent), os.environ["PATH"]])
    os.environ["CC_x86_64_pc_windows_msvc"] = str(CLANG)
    if sys.argv[1:2] == ["vm"]:
        sys.path.insert(0, str(SCRIPTS))
        import vm_bridge
        return vm_bridge.main(sys.argv[2:], sys.modules[__name__])
    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("doctor").add_argument("--native-only", action="store_true")
    new = subs.add_parser("checkout")
    new.add_argument("name")
    new.add_argument("--ref", default="upstream/main")
    for action in ("run", "gate"):
        p = subs.add_parser(action)
        p.add_argument("--base", required=True)
        p.add_argument("--stack", action="append", default=[])
        p.add_argument("--label", required=True)
        p.add_argument("--lane", default="msvc")
        p.add_argument("--scope", required=True)
        p.add_argument("argv", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action == "doctor":
        doctor(args.native_only)
    elif args.action == "checkout":
        checkout(args.name, args.ref)
    else:
        return run(args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as e:
        sys.exit(str(e))
