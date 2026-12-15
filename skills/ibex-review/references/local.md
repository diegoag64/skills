# Prepare local review inputs

Use Python 3.9+ and Git 2.38+ with a complete local history. Resolve the helper relative to this skill. Use the available Python launcher, such as `python3` on macOS or `py -3` on Windows. The helper needs only the standard library. Use a short, private scratch path with an existing parent outside all project checkouts. Choose a new output directory for each command.

The following examples use placeholders. Pass quoted absolute paths and verified full SHAs. If commits are missing, obtain them through authorized repository access in private scratch or report the missing input. The helper does not fetch.

```text
python "<skill>/scripts/prepare.py" --repo "<ibex>" --base <target> --head <candidate> --mode head --out "<run>/head"
python "<skill>/scripts/prepare.py" --repo "<ibex>" --base <target> --head <candidate> --out "<run>/merge"
python "<skill>/scripts/prepare.py" --repo "<ibex>" --base <target> --head <candidate> --also <related> --out "<run>/combined"
```

- Default mode merges the head into the current target. Repeat `--also` in the expected landing order after the first head. Use `--mode base` for a target-tip control. For the original branch baseline, supply the merge base as the base argument. Select only needed comparisons.
- Exit 0 prepares `src/` and `manifest.json`. Run checks in that isolated Git checkout. Exit 1 records the first merge conflict. Do not test the partial result. Exit 2 means preparation failed. Never reuse an incomplete output. The manifest records preparation, not a test pass.
- The detached checkout borrows local Git objects through alternates, has its own index and nested Git metadata, and disables automatic CRLF conversion. Keep the source object store available. Synthetic commits model merge ancestry only. Use tree IDs for comparisons. No upstream ref, shared cache or active worktree should be modified. The helper ignores working changes, even when the manifest flags a dirty source. For uncommitted review use a separate copy with just the intended diff and files applied, record their hashes and verify its contents.
- Use a separate Cargo target and temporary directory per writable run. Keep logs outside `src/`. Avoid sharing live outputs with other sessions. The checkout isolates files, not execution privileges. Inspect changed workflows, build scripts and fixtures before execution. Do not expose credentials, sign untrusted payloads or run release publishing steps.
- Preserve evidence and follow applicable cleanup rules. Only remove confirmed disposable paths owned by this run after all consumers finish.

## Evidence

Keep a small local record alongside the manifest. Record the source PR or range, timestamp, host OS and architecture, Git, Rust, Clippy, Node and relevant compiler versions, actual command, features, working tree ID, lockfile digest, exit code, test counts, log path and artifact SHA-256 when applicable. Include the tested merge order and any manual resolution diff. Capture the real command exit status before piping or formatting output.

Use the same identifiers for reused evidence. Reject stale results when revision, dependencies, features, target, toolchain or relevant execution environment differ. Redact secrets, environment dumps and private paths before external sharing.
