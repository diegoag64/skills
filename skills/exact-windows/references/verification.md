# Record a qualification

Start in the clean isolated checkout after doctor. Review unfamiliar code and build scripts before executing them. A cache lane does not isolate untrusted code. Pin the base to the actual merge base for the candidate. Check each exit before proceeding.

```powershell
$win = 'F:\Code\.exact-dev\bin\exact-win.cmd'
git fetch --no-tags upstream main
$base = git merge-base upstream/main HEAD
& $win run --base $base --label native-api --scope "MSVC toolchain API unit tests" -- cargo test --locked -p exact-toolchain-api --lib
& $win gate --base $base --label linux-selected --scope "Linux selected gate"
```

Adapt the native command to the touched property. Use separate labels for a failing seed, a fix, and any repeat. Keep deliberate source mutations local to a private test branch. Never publish a broken mutation. For a combined revision add --stack SHA once per additional ancestor before the command separator. Document any cherry-pick mapping separately. Never pass secrets on the command line.

Each run creates a unique folder under F:\Code\.exact-dev\evidence. Inspect manifest.json and output.log. Confirm the base, head, tree, scope, arguments, tool versions, exit status, test count and log hashes. A zero-test filter proves nothing. An incomplete record means the wrapper could not finish. An unchanged Git status cannot detect every transient change or ignored input. Record material inputs such as package hashes, compiler choices and offline fixture versions separately. Clean-machine claims require a clean host.

The gate helper imports the pinned revision into the Linux checkout, invokes scripts/gate with a 20-minute budget, checks the JSON tree and verdict and restores the previous detached revision on normal completion or a gate failure. Read linux.json, gate.json and output.log for reused, skipped and failed units. Check the recorded starting SHA manually after an interruption. If the checkout changed, preserve it for inspection. Report Linux and MSVC results separately. Keep logs local and redact paths and sensitive details before sharing any authorized summary.
