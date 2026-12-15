---
name: ibex-review
description: Review expo/ibex changes before a PR, assess an existing PR or local diff, or recheck feedback. Verify prospective merges, repository budgets, CI coverage and runtime compatibility on the available local Windows, macOS or Linux host. Use for Ibex readiness decisions and Windows VM verification planning.
---

# Ibex review

Use the user's requested scope. Work locally and read-only by default. Keep changes, build output and evidence outside active checkouts. Do not post, push, merge upstream, modify another session's branch, create remote jobs or change machine settings as part of a review. Never stash. This skill does not authorize running untrusted code.

## Choose the review

- **pre-pr** — verify the candidate and its prospective merge with the latest target. Check relevant pending PRs together when their interactions could change the verdict.
- **review** — inspect the requested PR, range or local changes. Prioritize changed behavior, maintainer requests and failed checks. Respect narrower requests such as reading comments only.
- **recheck** — pin the updated head, reproduce each prior trigger, try to disprove it, and review the full range for regressions. Recheck affected merges when the base or another dependency moves.

## Establish what is being tested

1. Locate the actual Ibex repository even when the session starts in another project. Verify the upstream URL and fork. Read the target revision's AGENTS.md, scoped instructions, rules and relevant LLP sections. Follow its orientation process. Check the PR, issue, reviews and CI logs when applicable.
2. Record immutable head, current target tip and merge base. Review the merge-base-to-head diff. Inspect upstream drift separately. Verify refs against the forge before claiming freshness. Respect offline requests and label stale or unavailable data. For local edits, include the requested staged, unstaged and untracked content only. Never claim a committed checkout covers uncommitted changes.
3. Use [local preparation](references/local.md) to isolate checks and prepare prospective merges. Inspect related PRs for overlapping behavior, dependencies, shared tests and files near their budgets. A clean textual merge can still break a contract. Run applicable checks on the actual **merged tree**, including any relevant combination. Record conflicts without silently resolving them. Keep the individual PR verdict separate from the combined result.

## Verify

- Derive the checks from the current tree and its CI workflows. Read [the verification guide](references/verify.md) for command selection, platform coverage and Ibex-specific failure modes. Compare failures against an equivalent baseline. Preserve logs even when a step fails.
- For Windows runtime, packaging or clean-machine claims, explicitly assess VM value. Follow [Windows qualification](references/windows.md) and the installed **$exact-windows** skill when VM work is in scope. Do not equate a host test or a successful runner replay with Ibex guest coverage.
- Use **$exact-review** for the code review. Resolve it from the local skill catalog or sibling skills directory. Follow its evidence, isolation, reviewer and recheck instructions. Default to direct review. When the user requests reviewers, honor named models, give each the same immutable inputs and neutral brief, and verify their claims independently. Include known claims in rechecks. If unavailable, disclose the limitation, continue the checks you can perform and do not claim the missing review.
- Reconcile repository checks, reviewer findings and runtime evidence. Test the interaction among changes separately even when each reviewer approves. Check base and head again before reporting readiness. Identify any evidence invalidated by drift.

## Report

Lead with the decision and the highest-impact reason. Distinguish **ready to open**, **needs changes**, **waiting on CI or maintainers**, and **insufficient verification** as appropriate. Reserve merge readiness for a current, conflict-free candidate with required checks and approvals accounted for. Local reviewer recommendations do not count as forge approvals.

Give each material issue a source location, reachable trigger, expected and observed outcome, attribution and minimal remedy. Map rechecks to the original requests. Separate pre-existing failures, unresolved risks and optional follow-ups. Summarize coverage by tree and platform, distinguishing tests run now, reused results and missing checks. Link local evidence privately and omit sensitive data from any authorized public report.
