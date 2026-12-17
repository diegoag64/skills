# Private review builds on macOS

Install once by linking `scripts/exact-review-cache` from this skill into a directory on PATH. It manages runs for any Exact app. It uses Python 3.9+, macOS lsof and ps. Every build a review makes lives in a run's exports, so the project checkout's `target/` and session scratch hold none.

## Open a run only when a build is needed

Check whether a verified publication, test log or static trace already settles the question. Record the source commit, engine or SDK pin, toolchain, flags and command with shared evidence. If any differ, or independent reproduction matters, use a fresh private build. Give each reviewer a separate run. Keep shared inputs read-only.

From the repository root, set `base` to the merge base, `head` to the reviewed commit, and `owner` to the reviewer or thread identifier. Use a short label such as `pr-148`. For example, with those variables set, run the following in a shell that stops on errors.

```sh
repo=exact-engine-vfx  # the app's repository name
run=$(exact-review-cache start "$repo" pr-148 --owner "$owner" --base "$base" --head "$head")
printf '%s\n' "$run"
git archive "$base" | tar -x -C "$run/base"
git archive "$head" | tar -x -C "$run/head"
```

For a recheck or fix round, pass `--seed "$previous_run"` to `start` (a completed run of the same repository) instead of exporting from scratch. The new run starts as an APFS clone of the previous exports, builds included. Extract the new revision over the seeded side with `git archive "$head" | tar -x -C "$run/head"` and delete the files it removed (`git diff --name-only --diff-filter=D "$old_head" "$head"`), so Cargo rebuilds only what changed.

Export only the sides needed. For local changes, reproduce the intended diff in the export and identify it in the manifest arguments. Do not copy a checkout's Git metadata or unrelated changes. Verify the exported revisions, including any needed submodules or large files. Follow each project's setup instructions inside the exports. A clean export is not a Git worktree. Use the normal T3 or Worktrunk flow for actual worktrees.

Build with `CARGO_INCREMENTAL=0`: a review build compiles once, and incremental caches can be half its size. Each app finds the shared SDK checkout of its pin at `~/.exact/sdk/<pin>` (the `exact-sdk` skill) with `EXACT_ROOT` unset. A side pinned to a commit missing from the store fetches its own copy inside the export, which cleanup removes with the run.

- **VFX** — Prefer serving a verified matching publication directly when possible. Even `--no-build` publishes Studio. When compilation is needed, follow the project's private copy-on-write seed instructions. Use the correct engine for each side.
- **Design** — Verify the pin in `exact3/sdk.mjs` for each side. Use the repository's setup script for private compiler and adapter output. Avoid moving generated tool symlinks between exports.

## Run probes without editing cache files

Run a one-off check from the appropriate private export using the interpreter’s standard input. For example, to check the packaged module without creating a script file, run this after a VFX development build.

```sh
(
  cd "$run/head" || exit 1
  node --input-type=module <<'JS'
import { readFileSync } from 'node:fs'
import { deepStrictEqual } from 'node:assert'
deepStrictEqual(readFileSync('web/play.mjs'), readFileSync('web/dist/web/play.mjs'))
JS
)
```

For longer probes, create and edit the script in the provider’s private scratchpad only if that location is already writable. Pass the private export as the working directory or an explicit path. Never edit probe scripts under `$run/evidence`, in either export, or in the project. Keep logs, screenshots and results in `$run/evidence`. If no writable scratchpad is available, use an existing check or a source trace. Respect approvals and denials. Skip optional checks that would interrupt the user, and report any material limit. For an essential blocked check, tell the lead what is needed once.

## Finish the run

Keep evidence in `$run/evidence`. Never put evidence in Cargo profiles. Do not share writable targets. Stop only servers and watchers started for this run. Wait for all consumers to finish and leave the export before running the following command.

```sh
exact-review-cache finish "$run"
```

Finish records the completion time, directory fingerprints and sizes. Report the run path and sizes. If interrupted, keep the run open. Find it with `status` and finish it only after its owner confirms it is done. Use a new run for further builds. An open run cannot be cleaned. If the command or cache root is unavailable, use read-only evidence when sufficient. Otherwise report the limitation and any unmanaged temporary build paths.

## Post-merge cleanup

Keep the profiles available while the PR is open, including between review rounds. The lead records each managed run path with the repository, PR and reviewed revisions in the handoff. Include preparation and fix runs that used different labels. A review ends with a handoff if the PR is still open. Never merge or schedule a job to trigger cleanup.

When handling a merge or starting the next review, check for previously merged PRs with retained profiles. Confirm the merge on the forge, match each run to the handoff and manifest, and verify that all reviewers and consumers have finished. Leave open, unidentified and unrelated runs alone. For a review without a PR, wait for an explicit cleanup request.

From outside the exports, use the following commands for each confirmed run. Set `run` to its exact absolute path. Check the dry run before applying it. Proceed only with explicit user authorization covering that run, including a standing post-merge instruction. If authorization is missing, report the dry run and retain the profiles.

```sh
exact-review-cache status
exact-review-cache clean --dry-run --run "$run"
# After a successful dry run and with authorization
exact-review-cache clean --completed --run "$run"
exact-review-cache status
```

`start` warns when completed runs hold 50 GiB or more. Then run the post-merge cleanup above for each merged PR before building more. Reserve `exact-review-cache clean --completed` without a run filter for an explicit request to purge all completed reviews. First inspect `exact-review-cache clean --dry-run`. Report cleaned runs, any skips and remaining usage. Leave changed or busy profiles for manual inspection. Never override safety checks or remove directories by hand.

The manifest lives under `~/.cache/exact-reviews/<repo>/<label>/<run-id>/`. Status shows the last completed measurement. The 15 GiB warning uses allocated bytes, which can overstate recovery on APFS. Private bytes exclude shared blocks and multiply linked files. Actual free space can differ. Open runs have no final measurement.

Cleanup checks for changes, open files and command lines referencing the run. It skips unsafe or busy runs and fails closed if process inspection is unavailable. Run it outside the review directories. Never resume a completed run during cleanup. Review skipped runs manually. Cleanup removes the run's whole `base` and `head` exports, every build folder in them included, and keeps the evidence and manifest. It never scans old /tmp reviews or working checkouts for deletion. No cleanup is scheduled.
