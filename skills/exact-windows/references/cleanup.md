# Manage local storage

Use the default msvc lane for sequential runs on trusted changes. Use --lane NAME for a distinct build cache when needed. The runner checks the total native cache before each run against a 40 GiB soft budget. A build can exceed it. Native builds and Linux gates each require 15 GiB free on their volume. The shared Linux target has no automatic eviction. Keep the warm cache unless space is needed.

From outside the selected directory, preview one owned item in PowerShell.

```powershell
$clean = "$HOME\.codex\skills\exact-windows\scripts\clean.ps1"
& $clean -Kind scratch -Name my-topic
& $clean -Kind cache -Name my-topic
```

Use the actual checkout or lane name. Check the path and size, verify consumers are finished and confirm all wanted work is preserved. Add -Remove only for authorized cleanup. The lock protects cooperating helpers only. Do not remove a lane used by an editor, Cargo or another process. A missing marker, link, busy lock, unexpected branch, unpublished work or even ignored files can stop cleanup. Inspect the cause. Never override a refusal by force, stash work or delete the parent directory. Preserve evidence, the primary repository and the Linux checkout.
