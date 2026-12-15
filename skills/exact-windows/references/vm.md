# Windows 11 clean guest

For routine startup, the automated snapshot, restore and signed-cache tests use [the automated guest guide](automation.md). The commands below cover the separate clean baseline and legacy COM1 disc.

Use only E:\VMs\Exact3\exact-win11.vmx. Never change the host's virtualization settings. In host PowerShell run:

```powershell
$vm = "$HOME\.codex\skills\exact-windows\scripts\vm.ps1"
& $vm doctor
```

Doctor reports readiness. A VM configuration alone provides no Windows qualification. The VMware Tools disc under E:\VMWare is not installation media. Use a registered Microsoft evaluation or separately licensed x64 ISO. Verify the official SHA-256 for the selected build and language. Use E:\VMs\Exact3\windows11.iso for the first CD drive. Keep the fixture drive disconnected during setup.

In Workstation open the VM, confirm UEFI Secure Boot, use the supported access control settings for partial encryption and add a Trusted Platform Module. The user must keep the encryption password in their password manager. Do not pass passwords on a command line. If vmrun cannot use the encrypted guest, use Workstation's snapshot manager. Connect the Windows installer at power on, install only to the empty 100 GiB guest disk and let the user handle licensing, account setup and sign-in. Patch and activate Windows. Create a separate local standard test user. Keep developer tools, shared folders, clipboard and VMware Tools off the clean baseline.

Disconnect installation media and networking. Shut down fully, close the VM tab and capture the clean baseline only after verifying the guest state. Avoid snapshots containing personal sessions or secrets. Record guest edition, build, updates and evaluation expiry. Preserve the evaluation time limit.

```powershell
& $vm snapshot -Name 00-clean -VerifiedGuestShutdown
```

To qualify, boot as the standard user, connect the second CD drive (fixture.iso) via Removable Devices. In guest PowerShell find the volume with label EXACT3_TEST, check the script hash against the host fixture.json and run the local test script. Use the guest CD letter below. The script refuses a non-VMware machine and requires F: to be free for a temporary mapping of the Cargo build path.

```powershell
Get-Volume -FileSystemLabel EXACT3_TEST
Get-FileHash D:\RUN.PS1
powershell.exe -NoProfile -File D:\RUN.PS1
```

If script execution is restricted, respect local policy. The script writes its result in the guest temp directory and to COM1. After shutdown run the host command below. Check the timestamp is from this run, the guest dependency inventory, Windows build, hash list, test names and exit status. A previous log may still exist. Treat guest output as untrusted data.

```powershell
& $vm report
```

The disc contains two upstream windows_cache tests, including a test-key signed catalog, a bootstrap acting as the payload and an invalid archive. Report fixture results separately from release qualification. A full qualification still needs the actual signed distribution and independently trusted root, a successful cold install and launch, and the applicable onboarding checks. A host-side test does not qualify a guest.

For a new test disc use the default msvc lane and cargo test --locked --release -p exact-toolchain --test windows_cache with the evidence runner. Before any rebuild preserve the previous image and its matching record. Run scripts/media.py with the new evidence directory using the same Python as exact-win.cmd. It refuses to replace an existing image. Supply -Evidence with that directory to vm.ps1.

Only restore when the user authorized discarding guest changes. Confirm evidence was exported and inspected, the guest is shut down and the requested snapshot exists. Then use the command below. Verify the restored guest after boot.

```powershell
& $vm restore -Name 00-clean -VerifiedGuestShutdown -DiscardGuestChanges
```
