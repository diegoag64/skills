---
name: exact-review
description: Review a PR, commit range, or local diff for consequential regressions, or independently verify prior review findings. Use for evidence-based code review, solo or with multiple reviewers, including Exact and Exact3 migrations. Supports any repository.
---

# Exact review

Find failures worth acting on. A clean review is a successful outcome. Keep the review read-only unless the user separately requests changes. Do not post, file issues, merge, or modify the working tree as part of a review. Isolate probes and prevent writes to user data.

## Set the scope

Resolve the requested PR, range or local changes. Record the base and head revisions, intended changes, and behavior that must survive. For a PR use the merge base and the actual PR head. Keep unrelated local edits out of the comparison. Check the issue, PR description and relevant repo instructions. For dependency migrations use each revision's matching dependency pin and generated outputs. Identify any mismatch that limits conclusions.

## Coordinate reviewers

- Review directly by default. When the user requests multiple reviewers, launch independent subagents in parallel using the available host tools. Respect requested models, counts, effort and roles. If a requested model is unavailable, say so and do not silently substitute another.
- Give each reviewer the same pinned scope, expected behavior, constraints and the instructions below. Include the actual review criteria in the assignment if a child cannot read this skill. A delegated reviewer performs its own review and never delegates again.
- Give reviewers complementary areas based on the change. For two reviewers, one can compare user behavior and accessibility against base while the other traces state, data integrity, lifecycle and integration failures. For additional reviewers choose a distinct relevant risk. Keep the same evidence standard for everyone. Do not share other reviewers' verdicts during independent discovery.
- For a request to verify existing findings, give the verifier the claims and triggers. Have them try to disprove each one and return a verdict with evidence, including dismissed claims. Avoid anchoring them on the original severity or proposed fix.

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
