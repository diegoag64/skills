---
name: exact-review
description: Review a PR, commit range, or local diff for consequential regressions, or independently verify prior review findings. Use for evidence-based code review, solo or with multiple reviewers, including Exact and Exact3 migrations. Supports any repository.
---

# Exact review

Find failures worth acting on. A clean review is a successful outcome. Keep the review read-only unless the user separately requests changes. Do not post, file issues, merge, or modify the working tree as part of a review. Isolate probes and prevent writes to user data.

## Set the scope

Resolve the requested PR, range or local changes. Record the base and head revisions, intended changes, and behavior that must survive. For a PR use the merge base and the actual PR head. Keep unrelated local edits out of the comparison. Check the issue, PR description and relevant repo instructions. For dependency migrations use each revision's matching dependency pin and generated outputs. Identify any mismatch that limits conclusions.

## Know when to stop

- Default to **one full review and, after material fixes, one targeted recheck**. Count rounds across the same PR or change, even as the head advances. Parallel reviewers count as one round. Honor explicit requests for a fresh full review or a different scope.
- For a recheck, compare the last reviewed revision with the fixed head. Retest the original triggers, inspect the fixes and check directly affected behavior. A new commit alone does not restart the full review.
- Stop when there are no material fixes to verify or the recheck is complete. Report any unresolved blockers. Extend the review on your own only for demonstrated data loss, a broken primary workflow or a substantial architectural change that invalidates earlier conclusions. Explain what warrants more work and limit it to the affected behavior. Stop once the evidence settles that question.
- Keep minor defects and unusual, low-impact edge cases as follow-ups in the report. Avoid starting another fix or review cycle for them. A rare trigger can still warrant action when the consequences are severe.

## Coordinate reviewers

- Review directly by default. When the user requests multiple reviewers, launch independent subagents in parallel using the available host tools. Respect requested models, counts, effort and roles. If a requested model is unavailable, say so and do not silently substitute another. Keep findings private until independent reviews finish. A delegated reviewer never delegates again.
- Before launching reviewers, prepare reusable inputs once when practical. Identify clean base and head snapshots, matching build artifacts, and existing test logs with their revisions, commands and environment. Share read-only inputs. Give each reviewer private scratch space, writable caches and ports as needed. Skip speculative builds.
- Give every reviewer the same neutral brief. Include the review target, pinned revisions, original requirements, repository instructions, safety constraints, available inputs and this skill. Include the review criteria directly if the child cannot read the skill. Use fresh context where supported.
- Include this instruction verbatim in every reviewer brief, including Neon and other ACP reviewers. “Run short probes in memory. For a longer script use your provider’s private scratchpad. Keep scripts out of the project and the review cache. Build only inside your run’s exports from `exact-review-cache`. Save only results in the run’s evidence directory. If an optional probe needs approval, skip it and report the limit. Never retry a permission prompt through another tool.”
- For a full review, let each reviewer choose what to investigate and how. Unless the user explicitly requests direction, do not divide the diff, assign specialties, suggest risks or pass along earlier conclusions. Overlap is fine.
- For a targeted recheck or a request to verify existing findings, give each verifier the same claims, triggers and relevant revisions. Ask them to try to disprove each claim and give a verdict with evidence, including dismissed claims. Omit the original severity and proposed fix where practical.

## Choose verification independently

Use the least expensive evidence that reliably settles the question. A deterministic trace with concrete supported inputs and observable outcomes can suffice. Use focused builds, browser comparisons or mutation tests when they resolve a specific uncertainty. Follow required repository checks.

Prioritize the main user workflow before exploring increasingly rare failure combinations. For interactive changes, exercise the real interaction when feasible and authorized. If only a simulation or background probe is available, state what remains unverified. Repeat broad suites, packaging or screenshot capture only when required or when the change could affect what they verify.

Check existing artifacts and test results against the revision, dependency pins, build options and environment before relying on them. Distinguish reused results from checks you ran. Repeat a check when its provenance, coverage or result is in doubt, or independent reproduction matters.

Before an expensive clean build or broad suite, identify what it would establish and why a smaller check cannot settle it. Run independent checks concurrently when they will not compete for resources or distort timing. Continue other investigation while necessary builds run. Never use stale artifacts to support a verdict.

## Manage Exact review builds

For any Exact app, use [the private build workflow](cache.md) before creating temporary build outputs, and seed each later round from the previous run. The lead shares verified read-only inputs once and includes the workflow in each reviewer brief. Reuse a matching publication or test result where sufficient. Never share a writable target.

Each reviewer who needs builds runs `exact-review-cache start` and uses its private base and head exports. Keep evidence outside Cargo profiles. Stop only your own temporary processes, wait for consumers, then run `exact-review-cache finish "$run"` from outside the export. Report the path, sizes and any 15 GiB warning to the lead. Include incomplete runs and unmanaged caches in the handoff. Never mark a live run complete. Reviewers leave cleanup to the lead.

Keep completed runs through review, fixes and rechecks. Record the run paths in the PR handoff. After confirming the PR merged and all consumers finished, the lead follows [post-merge cleanup](cache.md#post-merge-cleanup) for that PR only. Honor explicit user authorization, including an existing instruction covering post-merge cleanup. Without it, report the dry run and leave the runs intact. Preserve evidence and project caches. Never schedule cleanup.

## Evidence standard for every reviewer

1. Start with the highest-impact behavior changed or removed. Prioritize correctness, data loss, broken workflows, accessibility, compatibility, lifecycle and any explicit requirements such as deterministic replay.
2. Establish a reachable trigger using supported inputs and identify who is affected. Synthetic probes can expose a mechanism. Show how real data, events or supported callers can produce it.
3. Establish expected and actual outcomes. Compare equivalent base and head runs when practical. A complete deterministic code path with concrete inputs and outputs also qualifies. Trace the failure to a changed line, or cite the explicit requirement the change leaves unmet.
4. Try to falsify each candidate. Check guards, other handlers, compiled output when relevant, intentional changes, and behavior on base. Check the observable result. For example, confirm wheel input moves the camera, a save survives reload, or a failed build retains its cause after reconnect.
5. Separate impact from certainty. Estimate frequency, severity and recovery cost. Look for a smaller remedy and consider whether the proposed fix could break working behavior.

Raise a **test gap** separately only for a consequential failure that existing checks would miss. Search the relevant suite, including tests outside the diff. Prefer demonstrating that a deliberately broken variant in an isolated copy still passes, or identify a lost assertion and the exact failure it guarded. A missing permutation alone is insufficient.

Omit hypothetical future edits, stylistic preferences, speculative refactors, unmeasured performance concerns, and unrelated pre-existing behavior. Flag urgent pre-existing risks separately. Report untested platforms as limitations. If a plausible high-impact concern cannot be resolved, state what evidence is missing and the smallest check that would settle it. Do not present it as confirmed.

## Decide and report

The lead checks the evidence before recommending action. Merge duplicates by root cause and credit discovery and independent verification separately. Agreement between reviewers is not proof. Challenge disputed or costly recommendations before expanding scope.

Lead with the merge recommendation and the reason. For each confirmed issue, give severity, file and line, trigger, expected and observed outcome, evidence linking it to the change, practical impact and smallest useful remedy. Order by impact. Separate proven test gaps from defects. End with checks actually run and material limitations.

Recommend changes before merge for material regressions or unmet requirements. Weigh minor verified issues against fix risk. Reserve a request for further verification for concrete consequential uncertainty. If nothing qualifies, say so briefly. Avoid padding the report with nits or a checklist of passing cases.
