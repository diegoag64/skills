# skills

Agent skills by Diego Arias.

## Install

```bash
npx skills add diegoag64/skills
```

To install just one skill, choose the corresponding command.

```bash
npx skills add diegoag64/skills --skill exact-retro
npx skills add diegoag64/skills --skill exact-review
npx skills add diegoag64/skills --skill exact-sdk
npx skills add diegoag64/skills --skill exact-windows
npx skills add diegoag64/skills --skill ibex-review
```

## Skills

- **[exact-retro](skills/exact-retro/SKILL.md)** turns past agent threads into feedback notes for the [Exact SDK](https://github.com/expo/exact) and [exact3](https://github.com/expo/exact3) teams. Use it if you keep Exact's feedback reminders off and want to report problems from a long thread afterward. It reads the thread and its subagents, drops problems that the current SDK has fixed, and saves the rest as drafts in your app. It sends nothing to Expo until you approve the notes. For exact3 it stages the diary, and you send it from your terminal.
- **[exact-review](skills/exact-review/SKILL.md)** reviews a PR, commit range, or local diff for regressions. It checks each claim against reachable behavior, separates defects from gaps in test coverage, and can verify earlier findings. Use it solo or ask for independent reviewers. Each reviewer gets the same neutral brief and chooses their own investigation. Reviewers can reuse verified build artifacts and test results.
- **[exact-sdk](skills/exact-sdk/SKILL.md)** keeps every Exact app on a machine on one SDK pin, checked out once in `~/.exact/sdk` with its CLI. Ask it to upgrade the SDK across all apps and it moves every pin in one round, verifies each app and opens the PRs. It can also prototype an SDK fix on a local branch and run an app against it. List your apps in `~/.exact/projects.tsv` first.
- **[exact-windows](skills/exact-windows/SKILL.md)** checks Exact3 builds on Windows x64 with MSVC and WSL. It can also compare host and offline VMware guest results for signed toolchains, web publishing and managed Rust. Review the [local setup](skills/exact-windows/references/environment.md) before running it.
- **[ibex-review](skills/ibex-review/SKILL.md)** checks [Ibex](https://github.com/expo/ibex) changes against current upstream and related PRs in isolated local checkouts. It uses the repository's CI workflows and budgets to guide verification on Windows, macOS and Linux. Install [exact-review](skills/exact-review/SKILL.md) for code reviews and [exact-windows](skills/exact-windows/SKILL.md) for Windows VM verification.

## Review examples

In Codex, try `$exact-review PR #42 with two independent reviewers`. In Claude Code, try `/exact-review verify the findings on PR #42`.
