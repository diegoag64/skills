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
npx skills add diegoag64/skills --skill exact-windows
```

## Skills

- **[exact-retro](skills/exact-retro/SKILL.md)** turns past agent threads into feedback notes for the [Exact SDK](https://github.com/expo/exact) and [exact3](https://github.com/expo/exact3) teams. Use it if you keep Exact's feedback reminders off and want to report problems from a long thread afterward. It reads the thread and its subagents, drops problems that the current SDK has fixed, and saves the rest as drafts in your app. It sends nothing to Expo until you approve the notes. For exact3 it stages the diary, and you send it from your terminal.
- **[exact-review](skills/exact-review/SKILL.md)** reviews a PR, commit range, or local diff for regressions. It checks each claim against reachable behavior, separates defects from gaps in test coverage, and can verify earlier findings. Use it solo or ask for independent reviewers. Each reviewer gets the same neutral brief and chooses their own investigation. Reviewers can reuse verified build artifacts and test results.
- **[exact-windows](skills/exact-windows/SKILL.md)** checks Exact3 builds on Windows x64 with MSVC and WSL. It can also compare host and offline VMware guest results for signed toolchains, web publishing and managed Rust. Review the [local setup](skills/exact-windows/references/environment.md) before running it.

## Review examples

In Codex, try `$exact-review PR #42 with two independent reviewers`. In Claude Code, try `/exact-review verify the findings on PR #42`.
