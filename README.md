# skills

Agent skills by Diego Arias.

## Install

```bash
npx skills add diegoag64/skills
```

Or install a single skill:

```bash
npx skills add diegoag64/skills --skill exact-retro
```

## Skills

- **[exact-retro](skills/exact-retro/SKILL.md)** turns past agent threads into feedback notes for the [Exact SDK](https://github.com/expo/exact) team. Use it if you keep Exact's feedback reminders off and want to report problems from a long thread afterward. It reads the thread and its subagents, drops problems that the current SDK has fixed, and saves the rest as drafts in your app. It sends nothing to Expo until you approve the notes.
