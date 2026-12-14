# exact3 diaries

exact3 diaries are structured notes recorded with the exact3 CLI, not Markdown files. The agent records and stages the diary. The user sends it from their own terminal. exact3 has no `docs/diary.md`, so the skill's step 3 alone decides what to keep.

## The CLI

Use the exact3 CLI: `exact3` if the user installed it under that name, otherwise `cargo run -q --manifest-path <exact3 checkout>/Cargo.toml -p exact-cli --bin exact --`. The `exact` on PATH may be the older Exact CLI, which has a different `feedback` verb. Confirm with `<cli> feedback status --json` from the app's folder: its `result.data.product` must be `exact3`. Run every command below from the app's folder, since the diary lives in its `.exact3/feedback/`.

## Drafts

Save drafts in `.exact3/retro-drafts/<YYYY-MM-DD>-<topic>.md`, outside `.exact3/feedback/`, which `exact feedback clear` deletes. Write each item as the fields of the command that will record it:

- **`note`**: `--kind workaround|rough|win`, `--summary` (one factual line), and when known `--area`, `--code` (a documented diagnostic id), `--expected`, `--observed`, `--workaround`, `--cost-min`, `--seam snapback6|exact3|ibex3`.
- **`need`**: `--capability <name>`, `--status provided|by-hand|missing`, `--summary`, `--area`.

Put the retrospective header in each item's `--detail`: `retrospective: <thread date>; agent: <name>; checked on exact3 <revision>`, or `unchecked` with the reason. Label guesses there too.

## Send

The user's yes covers the batch you showed them. One diary holds one approved batch for one app.

1. **Check the settings.** `<cli> feedback status --json` shows `mode`. `never` (also forced by `EXACT3_FEEDBACK=0`) blocks recording. `local` blocks the user's send. If one applies, ask in the same question whether the user will lift it (`<cli> feedback ask`).
2. **Ask.** Show the items and say that the diary goes to Expo's exact3 collector with the exact3 version, platform, a hashed workspace ID, and the agent label. It carries no CLI command log, because the retro gets its own session.
3. **Record.** After the yes, mint a session for this batch with `SID=$(uuidgen | tr '[:upper:]' '[:lower:]')`, and prefix every command in this step and the next with `EXACT3_FEEDBACK_SESSION=$SID`. That keeps the user's active diary untouched. Record each item with `note` or `need`. Run reproductions without the prefix, so their command log stays out of this diary.
4. **Stage.** Run `preview --agent agent` and compare its `items` with the approved batch. Notes can't be edited once recorded, so if they differ, start over with a new `SID` and tell the user the abandoned session is in `.exact3/feedback/sessions/`. Then run `stage --agent agent`. It prints `Staged session <SID>` and seals the session. Stage Tier 1 only: add `--surface` only when the user asks for the structural summary.
5. **Hand off.** Give the user the app's folder, the `SID`, and this command to run there in their own terminal:

   ```sh
   EXACT3_FEEDBACK_ENDPOINT=https://expo-authoring-diaries-v2.ccheever-0f6.workers.dev exact3 feedback send --staged <SID>
   ```

   The endpoint is required: the CLI's built-in default is another product's collector. The exact3 README's "Submitting an authoring diary" section is the source for it, so check there if the collector rejects the send. Run `send` only through the user: in an agent shell it stages again, or under `always` it sends without the user's approval.

Done when the staged file `.exact3/feedback/staged/<SID>.json` exists and the user has the folder, `SID`, and command. If they share the output, `Sent feedback diary <id>` is the receipt. A `staged` or `queued` result means the diary is still local. To delete a sent diary, they run `exact3 feedback delete --id <id>` from the same folder.
