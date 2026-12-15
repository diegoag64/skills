[CmdletBinding()]
param(
    [ValidateSet('doctor','snapshot','restore','report')][string]$Action='doctor',
    [ValidateSet('00-clean','01-automated','02-exact-installed','03-developer')][string]$Name='00-clean',
    [switch]$DiscardGuestChanges,
    [switch]$VerifiedGuestShutdown,
    [string]$Evidence='F:\Code\.exact-dev\evidence\20261214T203207Z-vm-first-a9735403'
)
$ErrorActionPreference='Stop'
$v='E:\VMs\Exact3'
$x="$v\exact-win11.vmx"
$vm='E:\VMWare\vmrun.exe'
foreach ($p in 'E:\VMs',$v,$x,"$v\exact-win11.vmdk","$v\fixture.iso",$vm) {
    if ((Resolve-Path -LiteralPath $p).Path -ne $p -or ((Get-Item -LiteralPath $p).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "Unexpected path $p" }
}
if ((Get-AuthenticodeSignature $vm).Status -ne 'Valid') { throw 'Check vmrun signature' }
$ev=Get-Item -LiteralPath $Evidence
if ($ev.Parent.FullName -ne 'F:\Code\.exact-dev\evidence' -or ($ev.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected evidence folder' }
$info=Get-Content "$Evidence\fixture.json" -Raw | ConvertFrom-Json
if ((Get-FileHash "$v\fixture.iso").Hash -ne $info.iso_sha256) { throw 'Fixture ISO changed' }
if ($Action -eq 'report') {
    $log=Get-Item -LiteralPath "$v\guest.log"
    if ($log.Length -gt 8MB -or ($log.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Inspect guest log manually' }
    $line=Get-Content -LiteralPath $log.FullName | Where-Object { $_ -match '^EXACT3 [A-Za-z0-9+/=]+$' } | Select-Object -Last 1
    if (!$line) { throw 'No complete guest result' }
    $json=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($line.Substring(7)))
    $r=$json | ConvertFrom-Json
    if ($r.head -ne $info.head -or $r.tree -ne $info.tree) { throw 'Different guest revision' }
    foreach ($key in 'BOOT.EXE','TEST.EXE','RUN.PS1') {
        if ($r.files.$key -ne $info.files.$key) { throw 'Different guest inputs' }
    }
    $dest=Join-Path $ev.FullName ("guest-"+(Get-FileHash $log.FullName).Hash+".json")
    if (!(Test-Path -LiteralPath $dest)) { New-Item -Path $dest -ItemType File -Value $json | Out-Null }
    Write-Output $dest
    if ($r.status -ne 'passed' -or $null -eq $r.exit -or $r.exit -ne 0 -or $r.stdout -notmatch '2 passed; 0 failed' -or $r.elevated -ne $false) { throw 'Guest check failed or incomplete' }
    Write-Output "Fixture tests passed in guest at $($r.utc). Check time and inventory before attributing this result."
    return
}
function Invoke-ExactVm([string[]]$Arguments) {
    $lines = & $vm -T ws @Arguments
    if ($LASTEXITCODE) { throw "VMware command failed. Check the VM in Workstation. $lines" }
    $lines
}
$running=@(Invoke-ExactVm -Arguments @('list'))
$busy=($running -contains $x) -or [bool](Get-ChildItem $v -Filter '*.lck') -or [bool](Get-ChildItem $v -Filter '*.vmss')
if ($Action -ne 'doctor' -and ($busy -or !$VerifiedGuestShutdown)) { throw 'Confirm a full guest shutdown and close its Workstation tab first' }
$manager='vmrun'
try {
    $snaps=@(Invoke-ExactVm -Arguments @('listSnapshots',$x))
} catch {
    if ($_.Exception.Message -notmatch 'password is required') { throw }
    if ($Action -ne 'doctor') { throw 'Use Snapshot Manager in unlocked Workstation for this encrypted VM.' }
    $manager='Workstation Snapshot Manager (encrypted VM, CLI needs password)'
    $snaps=$null
}
if ($Action -eq 'doctor') {
    [ordered]@{vm=$x; busy=$busy; snapshotManager=$manager; snapshots=$snaps; installerAtBoot=[bool](Select-String -LiteralPath $x -Pattern '^sata0:1\.startConnected\s*=\s*"TRUE"'); fixtureAtBoot=[bool](Select-String -LiteralPath $x -Pattern '^sata0:2\.startConnected\s*=\s*"TRUE"'); installer=(Test-Path "$v\windows11.iso"); fixture=$info.head; serialLog=(Test-Path "$v\guest.log"); tpmConfigured=[bool](Select-String -LiteralPath $x -Pattern '^vtpm.present\s*=\s*"TRUE"'); freeGiB=[int]((Get-PSDrive E).Free/1GB)} | ConvertTo-Json
    return
}

if ($Action -eq 'snapshot') {
    if ($snaps -contains $Name -or (Get-PSDrive E).Free -lt 25GB) { throw 'Duplicate snapshot or low disk space' }
    Invoke-ExactVm -Arguments @('snapshot',$x,$Name)
    if (@(Invoke-ExactVm -Arguments @('listSnapshots',$x)) -notcontains $Name) { throw 'Snapshot missing' }
} else {
    if (!$DiscardGuestChanges -or @($snaps | Where-Object { $_ -eq $Name }).Count -ne 1) { throw 'Require unique snapshot and explicit discard permission' }
    Invoke-ExactVm -Arguments @('revertToSnapshot',$x,$Name)
}
Write-Output "$Action completed for $Name"
