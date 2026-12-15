"""Prepare an isolated checkout from local commits. Python 3.9+ and Git 2.38+."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys


def git(repo, *args, allow_conflict=False, env=None):
    result = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(repo), *args],
        capture_output=True, env=env, encoding="utf-8", errors="replace",
    )
    if result.returncode and not (allow_conflict and result.returncode == 1):
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or args[0])
    return result.returncode, result.stdout.rstrip("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True, help="current target branch tip")
    parser.add_argument("--head", required=True, help="reviewed commit")
    parser.add_argument("--also", action="append", default=[], help="merge next, repeat in order")
    parser.add_argument("--mode", choices=["base", "head", "merge"], default="merge")
    parser.add_argument("--out", type=Path, required=True, help="new directory outside repo")
    args = parser.parse_args()
    if args.also and args.mode != "merge":
        parser.error("--also requires --mode merge")
    if any(k in os.environ for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                                      "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES")):
        parser.error("run outside an overridden Git environment")

    def source(*cmd):
        return git(args.repo, *cmd)[1]

    root = Path(source("rev-parse", "--show-toplevel")).resolve()
    out = args.out.resolve()
    if out == root or root in out.parents:
        parser.error("choose a new output directory outside the source checkout")
    if source("rev-parse", "--is-shallow-repository") == "true":
        parser.error("use a complete local history to determine merge bases")
    refs = [args.base, args.head, *args.also]
    pins = [source("rev-parse", "--verify", "--end-of-options", ref + "^{commit}") for ref in refs]
    base, head = pins[:2]
    merge_base = source("merge-base", base, head)
    objects = source("rev-parse", "--path-format=absolute", "--git-path", "objects")
    manifest = dict(
        schema=1, mode=args.mode, base=base, head=head, merge_base=merge_base,
        additional_heads=pins[2:], platform=platform.system(), arch=platform.machine(),
        git=source("--version"), steps=[], status="incomplete",
        source_dirty=bool(source("status", "--porcelain", "--untracked-files=normal")),
    )
    out.mkdir()
    repo = out / "src"
    repo.mkdir()
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_AUTHOR_NAME="Ibex Review", GIT_COMMITTER_NAME="Ibex Review",
               GIT_AUTHOR_EMAIL="review@example.invalid", GIT_COMMITTER_EMAIL="review@example.invalid",
               GIT_AUTHOR_DATE="2000-01-01T00:00:00Z", GIT_COMMITTER_DATE="2000-01-01T00:00:00Z")

    def local(*cmd, **kwargs):
        return git(repo, *cmd, env=env, **kwargs)

    def save():
        data = json.dumps(manifest, indent=2, ensure_ascii=True)
        (out / "manifest.json").write_text(data + "\n", encoding="utf-8")
        print(data)

    local("init", "-q", "--template=", "--object-format=" + source("rev-parse", "--show-object-format"))
    (repo / ".git/objects/info/alternates").write_bytes((Path(objects).as_posix() + "\n").encode())
    local("config", "core.autocrlf", "false")
    local("config", "core.hooksPath", str(out / "disabled-hooks"))
    current = head if args.mode == "head" else base
    if args.mode == "merge":
        for tip in pins[1:]:
            code, output = local("merge-tree", "--write-tree", current, tip, allow_conflict=True)
            tree, _, details = output.partition("\n")
            if code:
                manifest.update(status="conflict", conflicting_head=tip, diagnostics=details)
                save()
                return 1
            manifest["steps"].append(dict(left=current, right=tip, tree=tree))
            current = local("commit-tree", tree, "-p", current, "-p", tip, "-m", "Local review merge")[1]
    local("checkout", "--quiet", "--detach", current)
    tree = local("rev-parse", "HEAD^{tree}")[1]
    if local("status", "--porcelain")[1]:
        raise RuntimeError("prepared checkout is dirty")
    lock = repo / "Cargo.lock"
    workflows = local("ls-files", "--", ".github/workflows")[1].splitlines()
    manifest.update(status="prepared", tree=tree, checkout=current, workflows=workflows,
                    lock_sha256=hashlib.sha256(lock.read_bytes()).hexdigest()
                    if lock.is_file() and not lock.is_symlink() else None)
    save()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
