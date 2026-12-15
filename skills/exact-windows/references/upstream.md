# Upstream and isolated work

Check expo/exact3, including issue #1040, the newest open and recently merged PRs, and searches for the affected component. Use GitHub PR search with an explicit repository. The thread’s default repository may be the fork. Preserve errors and pagination. Use the issue connector's repository_full_name for issue reads and repo_full_name for comments when those are the published argument names.

Check `git remote -v` and the upstream main SHA. For read-only requests use pinned objects and `git show`, or hosted source reads. For development, from F:\Code\exact3 in PowerShell:

```powershell
$win = 'F:\Code\.exact-dev\bin\exact-win.cmd'
git fetch --no-tags upstream main
git rev-parse upstream/main
& $win checkout my-topic --ref upstream/main
```

Replace my-topic with a new lowercase name. Check each exit before continuing. The helper creates F:\Code\.exact-dev\scratch\my-topic on windows/my-topic with its own local Git configuration. Use the printed absolute path for every subsequent command and edit. Never switch the user's primary checkout. The clone's origin is diegoag64/exact3 and upstream is expo/exact3. Refresh remote refs in the clone before relying on them.

For an open PR fetch `git fetch --no-tags upstream refs/pull/NUMBER/head` in the primary checkout and pass the verified full SHA to checkout. Check merge bases and the files touched. Keep verification-only merges on a separate local branch, preserving the PR branch. Record every additional PR head, conflict choice, combined commit and tree. A stamped combination is evidence for that combination only.

When the user authorized publication, push the named contributor branch to origin and open against expo/exact3 on main or the explicitly intended upstream parent. Check the creation tool’s destination first. If it cannot select upstream, use a connector that can. Follow host PR linking instructions immediately. Verify repository, head SHA, base and draft state. Follow user requirements for ready status. If the parent lands while work is running, inspect main for squashes, integrations and merge edits before taking further action. A closed PR alone does not tell whether its code shipped. Confirm by ancestry or by comparing the resulting implementation and tests. Recheck landed behavior when material code differs.
