---
name: exact-windows
description: Qualify Windows x64 MSVC work for expo/exact3, check the pre-v1 LLP backlog, review PR stacks, and manage isolated local builds and evidence.
---

# Exact3 Windows

Use this from the local Exact3 checkout. Default to a read-only status if no action is specified. First check the user’s requested scope and any active work in the same checkout. The helper lives outside the repository.

- **vm start**, **vm snapshots**, **vm snapshot**, **vm restore**, **vm report**, **vm status**, **vm bench**, **vm test**, **vm selftest** — use [offline fixture automation](references/automation.md). Use the signed-cache suite by default. Web and signed-cache tests use automatic DVD delivery with a pre-dispatch serial fallback. For a full compiler pack and six Rust web builds on host and guest, run vm test --start --suite managed-rust and vm report --suite managed-rust from a clean LF checkout. Managed Rust requires the DVD. The host probe runs alongside guest delivery and execution. Both results must match. Matching runs reuse the verified host pack, signer and compiled probe dependencies. Add `--refresh-pack` to rebuild both caches. Use vm bench --transport iso --size 256 to measure bulk delivery. From an LF checkout, use `vm test --start --suite web` and `vm report --suite web` to check Hello and Shop publication, live HTTP and a Hello rebuild. Use vm test --start for a cold boot. Restore only with explicit permission to discard guest changes. Report the tested revision and distinguish guest results from native builds and loopback tests.
- **vm doctor**, **vm qualify**, **legacy COM1 report** — follow [the VMware guide](references/vm.md). Confirm the guest state and preserve evidence before any authorized restore.
- **doctor** — run `& 'F:\Code\.exact-dev\bin\exact-win.cmd' doctor`. On failure use [the environment guide](references/environment.md). Report what is missing and which checks it blocks.
- **status** — read [upstream](references/upstream.md). Match the current implementation to the relevant LLP and separate merged code, tested revisions and remaining qualification. Cite the upstream commit and evidence. No branch, PR or comment.
- **stack** — use [upstream](references/upstream.md) to map current base and head SHAs, dependencies, duplicate fixes, conflicts and consolidated merges. Distinguish branch changes from work present on main.
- **qualify NUMBER** — read [verification](references/verification.md). Test the actual PR head first where possible. Separate additional patches and give reproduction instructions. Report findings locally unless the user requested a public result.
- **next** — check status and stack before choosing unclaimed work. Follow the implementation and review sequence below when the user has asked to implement a change.
- **clean** — use [cleanup](references/cleanup.md). Preview by default. Keep evidence and preserve all other workspaces.

## Implementation and review

1. Select a reproducible gap. Prioritize the Windows developer host under LLP 1209.002. Treat the Windows desktop host under 1197 and 1209.010 as a separate conditional track. Read the target revision’s repository instructions, local rules and governing LLP sections.
2. Run doctor. Prepare an LF checkout as in [upstream](references/upstream.md). Record a failing case, implement the narrow change and keep the seed. Update the governing design and applicable line budget together.
3. Commit locally and record native checks and the selected Linux gate with [verification](references/verification.md). Complete the local checks even if the upstream PR lands during testing.
4. When the user requests the established reviewer workflow, use the installed exact-review skill with independent Astra 6.3 and Opus 5.5 reviewers. Follow the host's model discovery and delegation rules. Give both the same brief, pinned base and head, exact tree, requirements and read-only logs. Never silently substitute models. Verify findings and fix material regressions. For material revisions repeat the affected checks and request fresh reviews as authorized.
5. For authorized PR work follow [upstream](references/upstream.md). Report the URL, check counts by platform, test limitations and evidence directory. Confirm cleanup after all consumers finish. No standing permission to merge, post comments, install system dependencies or change a user's working files is implied by this skill.
