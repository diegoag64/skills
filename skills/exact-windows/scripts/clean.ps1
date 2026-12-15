[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateSet("cache","scratch")][string]$Kind,
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-z][a-z0-9-]{0,39}$')][string]$Name,
    [switch]$Remove
)
$ErrorActionPreference = 'Stop'
$root = 'F:\Code\.exact-dev'
$parent = Join-Path $root $Kind
$path = Join-Path $parent $Name
$lock = Join-Path $root "$Kind-$Name.lock"
function Assert-PlainItem([string]$Literal) {
    $item = Get-Item -LiteralPath $Literal -Force
    if ($item.FullName -ne $Literal -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Unexpected path or link $Literal"
    }
}
foreach ($part in 'F:\Code',$root,$parent,$path,$lock) { Assert-PlainItem $part }
if ((Resolve-Path -LiteralPath $path).Path -ne $path -or (Get-Location).Path.StartsWith("$path\",[StringComparison]::OrdinalIgnoreCase) -or (Get-Location).Path -eq $path) {
    throw 'Run from outside the selected directory'
}
$guard = [IO.File]::Open($lock,'Open','ReadWrite','None')
try {
    $dirs = New-Object 'System.Collections.Generic.Stack[System.IO.DirectoryInfo]'
    $dirs.Push([IO.DirectoryInfo]::new($path))
    [long]$bytes = 0
    while ($dirs.Count) {
        foreach ($entry in $dirs.Pop().EnumerateFileSystemInfos()) {
            if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Link found at $($entry.FullName)" }
            if ($entry -is [IO.DirectoryInfo]) { $dirs.Push($entry) }
            else { $bytes += $entry.Length }
        }
    }
    if ($Kind -eq 'scratch') {
        $mark = Get-Content -LiteralPath "$path\.git\exact-win.json" -Raw | ConvertFrom-Json
        if ($mark.name -ne $Name -or $mark.source -ne 'F:\Code\exact3' -or $mark.base -notmatch '^[a-f0-9]{40}$') { throw 'Invalid checkout marker' }
        $trees = @(git -C $path worktree list --porcelain | Where-Object { $_ -like 'worktree *' })
        if ($LASTEXITCODE -ne 0 -or $trees.Count -ne 1) { throw 'Check linked worktrees' }
        foreach ($state in 'refs/stash','MERGE_HEAD','CHERRY_PICK_HEAD','REVERT_HEAD','rebase-merge','rebase-apply','sequencer','index.lock','BISECT_START') {
            if (Test-Path -LiteralPath "$path\.git\$state") { throw "Preserve Git state $state" }
        }
        $stash = git -C $path for-each-ref refs/stash
        if ($LASTEXITCODE -ne 0 -or $stash) { throw 'Preserve stash' }
        $status = git -C $path status --porcelain --ignored --untracked-files=all
        if ($LASTEXITCODE -ne 0 -or $status) { throw 'Checkout has changes or ignored files' }
        $branch = git -C $path branch --show-current
        if ($LASTEXITCODE -ne 0 -or $branch -ne "windows/$Name") { throw 'Unexpected checkout branch' }
        $local = git -C $path rev-list -1 HEAD --branches --tags --not --remotes=origin --remotes=upstream $mark.base
        if ($LASTEXITCODE -ne 0 -or $local) { throw 'Preserve unpublished commits' }
    } else {
        $mark = Get-Content -LiteralPath "$path\.exact-win-cache" -Raw
        if ($mark -ne $Name) { throw 'Invalid cache marker' }
    }
    Write-Output "$path ($bytes bytes)"
    if ($Remove) {
        Assert-PlainItem $path
        Remove-Item -LiteralPath $path -Recurse -Force
        if (Test-Path -LiteralPath $path) { throw 'Removal incomplete' }
        Write-Output 'Removed'
    } else { Write-Output 'Preview only' }
} finally { $guard.Dispose() }
