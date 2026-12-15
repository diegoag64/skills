"""Run inside Ubuntu. Use the existing Linux checkout only while exclusively held."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

home = Path.home()
tools = home / ".local/share/exact-windows"
node = tools / "node-v22.22.2-linux-x64/bin"
repo = home / "exact3-gate-cee836b73"
os.environ["PATH"] = f"{node}:{home}/.bun/bin:{home}/.cargo/bin:/usr/local/bin:/usr/bin:/bin"
for name in ("CARGO_TARGET_DIR", "CARGO_BUILD_TARGET_DIR", "RUSTFLAGS", "CARGO_ENCODED_RUSTFLAGS",
             "RUSTC_WRAPPER", "RUSTC_WORKSPACE_WRAPPER", "CC", "CXX", "CARGO_BUILD_TARGET"):
    os.environ.pop(name, None)
os.environ.update(CARGO_BUILD_JOBS="5", TMPDIR="/dev/shm")
os.chdir(repo)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def check():
    versions = {}
    for exe in ("git", "node", "bun", "cargo", "rustc", "python3"):
        path = shutil.which(exe)
        if not path or Path(path).resolve().is_relative_to("/mnt"):
            raise SystemExit(f"Missing Linux-native {exe}")
        versions[exe] = subprocess.check_output([exe, "--version"], text=True).splitlines()[0]
    if versions["node"] != "v22.22.2":
        raise SystemExit("Expected the pinned Node v22.22.2")
    if not (repo / "scripts/gate").is_file() or not os.access("/dev/shm", os.W_OK):
        raise SystemExit("Check Linux gate checkout and TMPDIR")
    versions["checkout"] = str(repo)
    versions["free_gib"] = shutil.disk_usage(repo).free >> 30
    return versions


def gate(source, base, head, tree, dest):
    if git("status", "--porcelain") or git("branch", "--show-current"):
        raise SystemExit("Linux checkout must be clean and detached")
    old = git("rev-parse", "HEAD")
    if subprocess.call(["git", "cat-file", "-e", head + "^{commit}"], stderr=subprocess.DEVNULL):
        subprocess.run(["git", "fetch", "--no-tags", "--no-write-fetch-head", source, "HEAD"], check=True)
    if git("rev-parse", head + "^{tree}") != tree or git("rev-parse", base + "^{commit}") != base:
        raise SystemExit("Linux objects differ from the requested revisions")
    print("Linux start", old, "candidate", head, flush=True)
    subprocess.run(["git", "switch", "--quiet", "--detach", head], check=True)
    try:
        versions = check()
        (dest / "linux.json").write_text(json.dumps(versions, indent=2))
        if versions["free_gib"] < 15:
            raise SystemExit("Linux volume below 15 GiB free")
        args = ["scripts/gate", "--base", base, "--budget-ms", "1200000"]
        print(args, flush=True)
        with (dest / "gate.json").open("wb") as file:
            result = subprocess.run(args, stdout=file)
        data = json.loads((dest / "gate.json").read_bytes())
        print({k: data.get(k) for k in ("passed", "tree", "wall_ms")})
        if result.returncode or not data.get("passed") or data.get("failures") or data.get("not_started") or data.get("tree") != tree:
            raise SystemExit("Gate failed, incomplete or wrong tree. See gate.json")
    finally:
        if git("rev-parse", "HEAD") != head or git("branch", "--show-current") or git("status", "--porcelain"):
            raise SystemExit(f"Linux checkout changed, inspect before restoring {old}")
        subprocess.run(["git", "switch", "--quiet", "--detach", old], check=True)
        if git("rev-parse", "HEAD") != old or git("status", "--porcelain"):
            raise SystemExit("Verify restored Linux checkout")
        print("Linux restored", old)


with (tools / "gate.lock").open("a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if sys.argv[1] == "doctor":
        print(json.dumps(check()))
    elif sys.argv[1] == "gate":
        gate(*sys.argv[2:6], Path(sys.argv[6]))
    else:
        raise SystemExit("Expected doctor or gate")
