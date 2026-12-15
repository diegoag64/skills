$ErrorActionPreference = 'Stop'
$hostInfo = Get-CimInstance Win32_ComputerSystem
if ($hostInfo.Manufacturer -notlike 'VMware*' -or $hostInfo.Model -notlike 'VMware*') { throw 'Run only inside the Exact3 VMware guest' }
$disc = Get-Content -LiteralPath "$PSScriptRoot\BUILD.JSON" -Raw | ConvertFrom-Json
foreach ($file in 'BOOT.EXE','TEST.EXE') {
    if ((Get-FileHash -LiteralPath "$PSScriptRoot\$file").Hash -ne $disc.files.$file) { throw "Hash mismatch $file" }
}
$os = Get-CimInstance Win32_OperatingSystem
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($admin) { throw 'Use a standard user session' }
$tools = @(Get-Command cargo.exe,rustc.exe,git.exe,bun.exe,python.exe,cl.exe,exact.exe -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
$runtime = @('vcruntime140.dll','vcruntime140_1.dll','msvcp140.dll' | Where-Object { Test-Path "$env:SystemRoot\System32\$_" })
$result = [ordered]@{head=$disc.head; tree=$disc.tree; files=$disc.files; os=$os.Caption; build=$os.BuildNumber; utc=[datetime]::UtcNow.ToString('o'); elevated=$admin; onPath=$tools; runtime=$runtime; toolsInstalled=(Test-Path 'HKLM:\SOFTWARE\VMware, Inc.\VMware Tools'); status='incomplete'}
$run = Join-Path $env:TEMP ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run | Out-Null
$mapped = $false
try {
    if (Test-Path F:\) { throw 'F: must be free inside the guest' }
    subst.exe F: $run
    if ($LASTEXITCODE) { throw 'Cannot map temporary fixture' }
    $mapped = $true
    $folder = 'F:\Code\.exact-dev\cache\msvc\release'
    New-Item -ItemType Directory -Path $folder -Force | Out-Null
    Copy-Item -LiteralPath "$PSScriptRoot\BOOT.EXE" -Destination "$folder\exact-bootstrap.exe"
    $proc = Start-Process -FilePath "$PSScriptRoot\TEST.EXE" -ArgumentList '--test-threads=1' -Wait -PassThru -NoNewWindow -WorkingDirectory $run -RedirectStandardOutput "$run\out.txt" -RedirectStandardError "$run\err.txt"
    $result.exit = $proc.ExitCode
    $result.stdout = [string](Get-Content "$run\out.txt" -Raw)
    $result.stderr = [string](Get-Content "$run\err.txt" -Raw)
    $result.status = 'failed'
    if ($proc.ExitCode -eq 0 -and $result.stdout -match '2 passed; 0 failed' -and $result.stdout -match 'pinned_launch_reuses_and_restamps_the_installed_windows_tree \.\.\. ok' -and $result.stdout -match 'unsupported_update_leaves_the_pin_and_cache_alone \.\.\. ok') { $result.status = 'passed' }
} catch { $result.error = $_.Exception.Message } finally {
    if ($mapped) { subst.exe F: /D }
    $json = $result | ConvertTo-Json -Depth 5 -Compress
    $json | Set-Content -Encoding UTF8 "$run\result.json"
    Write-Output $json
    Write-Output "$run\result.json"
    $port = [IO.Ports.SerialPort]::new('COM1',115200)
    try { $port.WriteTimeout=5000; $port.Open(); $port.WriteLine('EXACT3 '+[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json))) } finally { $port.Dispose() }
}
if ($result.status -ne 'passed') { exit 1 }
