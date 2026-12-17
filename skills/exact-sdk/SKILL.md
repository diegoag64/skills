---
name: exact-sdk
description: Upgrade the Exact SDK pin across all Exact apps, prototype an SDK fix on a local branch against an app, or find which SDK checkout an app builds with. Covers ~/.exact/sdk, EXACT_ROOT and EXACT_UNPINNED.
---

# Exact SDK

Every Exact app on the machine builds against **one pin**: the same expo/exact commit, checked out once at `~/.exact/sdk/<full sha>` with its release CLI at `target/release/exact`. `exact` on PATH links to the pinned CLI. `exact-sdk` manages the store; install it once by linking `scripts/exact-sdk` into a directory on PATH. Run `exact-sdk --help` and `exact-sdk status` before acting.

Each app resolves its SDK the same way: `EXACT_ROOT` when set, else `~/.exact/sdk/<its pin>`, else its own fetched copy (`.exact/…` or `.deps/…`), which keeps fresh clones working. A checkout off the pin is refused unless `EXACT_UNPINNED=1`. Leave `EXACT_ROOT` unset in shell profiles: the Exact CLI reads it too, so a global value would point SDK development in the source clone at the pinned files. Set it per command.

The machine's apps live in two local files. `~/.exact/projects.tsv` holds each app's checkout, pin file and pin pattern; start it from [`projects.example.tsv`](projects.example.tsv) and add a row when an app joins. `~/.exact/projects.md` holds each app's verify commands, the per-app copies an old pin leaves behind, and notes on apps that depend on each other. The store is made of worktrees of the source clone, `$EXACT_SOURCE` (default `~/Documents/Code/exact`); app checkouts sit under `$EXACT_PROJECTS` (default `~/Documents/Code`).

## Upgrade across all apps

Run this when asked to upgrade the SDK. Move every app to the same commit in one round; one app alone off the pin is the drift this setup prevents.

1. **Choose the commit.** Fetch `upstream` in the source clone and take `upstream/main` unless the user names a commit. Report how many commits it moves. Done when you have a full SHA.
2. **Add it to the store.** `exact-sdk add <sha>` creates the checkout and builds its CLI. Done when `exact-sdk status` lists it as `built`.
3. **Branch each app.** For each row of `~/.exact/projects.tsv`, add a worktree from `origin/main` on branch `sdk/<sha10>` under your scratchpad, run `exact-sdk repin <worktree> <sha>`, and commit `build(sdk): pin Exact to <sha10>`. `repin` rewrites the pin and every full or abbreviated mention of the old commit, including documentation links. Check each rewritten link's file and anchor at the new commit. Leave the user's checkouts and their uncommitted work untouched. Done when every app has one pin commit and `git grep <old sha7>` finds nothing.
4. **Verify each app** with its commands in `~/.exact/projects.md`, run with `EXACT_ROOT` unset so each one finds the store, in parallel. Seed each worktree's build folder with `cp -cR` from the main checkout so it does not rebuild from nothing, and follow that file's notes on seeded folders. Done when every command passes or each failure is understood.
5. **Fix what the new SDK refuses.** Find the upstream commit behind a new refusal (`git log -S<diagnostic id> <old>..<new>`). Fix the app in a separate commit that names that commit, preferring a change that keeps behaviour on every host (for example, a staging rewrite for one host over deleting a web landmark). Add or extend a test that fails without the fix. Rerun the failing check. Done when step 4 is green.
6. **Open one PR per app**, titled `build(sdk): pin Exact to <sha10>`. The body lists what changed, each command run and its result, and the suites not run. Done when every PR is open and linked.
7. **After the PRs merge** (on the user's word): fast-forward each main checkout, run each app's setup, then `exact-sdk use <sha>`, then remove the previous pin's per-app copies listed in `~/.exact/projects.md` and `exact-sdk remove <old sha>`. Follow that file's notes on apps that depend on each other. Remove your scratch worktrees and branches. Done when `exact-sdk status` shows every pin `ok` and one pinned entry.

## Prototype an SDK change

For an upstream fix or experiment an app needs before the next pin:

1. `exact-sdk branch <label> [--from <rev>] [--build]` adds `~/.exact/sdk/<label>` on branch `sdk-proto/<label>`, based on the current pin by default.
2. Edit and commit there. It is a worktree of the source clone, so that repository's `AGENTS.md` governs the change and how it lands upstream.
3. Run the app with `EXACT_ROOT=~/.exact/sdk/<label> EXACT_UNPINNED=1` before its usual command. Apps build an unpinned SDK into separate folders (`…-unpinned…`), so the pinned builds stay intact.
4. When the fix lands upstream, take it in the next upgrade and run `exact-sdk remove <label>`. It refuses while work is uncommitted or unpushed.
