# Automated Windows 11 fixture tests

Use this path for routine offline checks. For pristine release qualification see [the clean baseline](vm.md). Keep 00-clean intact. This runner is installed only in the automated guest user's Startup folder. It requires no network, VMware Tools, shared folder, admin session or PowerShell policy change.

From the root of a trusted, committed Exact3 checkout in PowerShell run

```powershell
$win = 'F:\Code\.exact-dev\bin\exact-win.cmd'
& $win vm status
& $win vm test --suite signed-cache
```

The first command checks the VM configuration and local pipe presence. The signed-cache command builds a release fixture for the current HEAD using an explicit static MSVC runtime. It runs both tests on the host, delivers the bootstrap and fixture and waits for a matching result. The native and VM manifests include the exact source revision and tree. The VM manifest links the native evidence. A pass proves the test-key fixture ran. It cannot establish how a release was packed or qualify an actual production release, Bun, the managed compiler or the CLI.

### DVD delivery and fallback

`vm test` defaults to `--transport auto`. It tries the second virtual DVD first for both signed-cache and web. Use `--transport iso` to require the DVD or `--transport serial` to keep the entire exchange on COM2. Run one suite at a time.

```powershell
& $win vm bench --transport iso --size 256
& $win vm report --suite bench
& $win vm test --suite signed-cache --transport iso --replay msvc-crt
& $win vm test --suite web --transport auto --replay msvc-crt
```

The benchmark defaults to the original 64 KiB serial check. The optional size is in MiB, from 1 to 512 for ISO and up to 32 for serial. A benchmark measures random file delivery. It does not qualify a compiler or an app.

DVD delivery requires the enrolled VMware credentials, the original connected runner.iso on sata0:1 and fixture.iso on sata0:2. It uses the existing guest runner. The host signs a small loader containing the run manifest using the existing COM2 challenge. The loader finds EXACT_DVD, checks RUN.JSON against that manifest, copies fixed files to the runner's temporary directory and checks size and SHA-256 before execution. The launcher checks the real bootstrap target and runs the selected suite. Only the loader and results cross COM2. The managed-rust suite also verifies the three pinned archive files on the DVD.

The host reconnects the original disc and checks drive state and both original ISO hashes before deleting delivery.iso. If restoration fails, stop and inspect the second drive. Leave the generated image in place until fixture.iso is connected again. Never change the live VMX. Automatic fallback applies only before dispatch when the drive is untouched or restored. A guest failure, hash mismatch or unconfirmed restore fails the run. Serial fallback still requires a serial-sized fixture.

For DVD runs, dvd.json identifies the actual files. The signed loader hash and COM2 bundle hash are separate from the file hashes. The receipt binds the run ID and manifest digest. transfer.total_s includes DVD preparation, guest execution and restoration, excluding host fixture preparation. copy_ms and verify_ms are measured inside Windows.

### Hello and Shop on Windows

From a clean, trusted Exact3 checkout with LF web scripts, use the following commands.

```powershell
& $win vm test --start --suite web
& $win vm report --suite web
```

The first command starts the offline guest if needed and waits for the signed probe. It builds the CLI and bootstrap for x86_64-pc-windows-msvc with explicit static runtime flags, using an isolated temporary Cargo output directory. It takes the app Contract and JSON files from the recorded Git revision. Both apps run on the host before the host sends the signed test executable and bootstrap to the guest. The V1 runner calls the two-file transport signed-cache. The web fixture uses that same format and a distinct web-v1 result. It does not claim a signed-cache test pass.

For a reproducible run without rebuilding, use `& $win vm test --start --suite web --replay msvc-crt` inside a checkout containing commit 525aadb06. This reuses the saved release binaries after checking their hashes and reads both apps at that commit. The new harness is compiled locally. The replay tests the saved revision regardless of the current branch.

Each app publishes with `exact --static-web build` to a new directory. The checks verify the JSON verdict and expected page content. Host and guest must match the CLI and each app's index.html SHA-256. The dev servers run separately on ephemeral IPv4 loopback ports. They must serve HTTP 200 and app-specific HTML. Shop must also publish and serve its cart. A change to Hello's temporary Contract source must reach the running server. The test kills only its own server processes and removes its working copy. No browser, external network, Bun, guest compiler or guest Rust installation is required.

Inspect manifest.json, native-web.json and guest.json in the web evidence folder. The report refuses a stale or incomplete result. A failure before transfer is a host failure. A server or publication failure in the guest appears in transport-error.txt. A fresh checkout build also has a vm-web-native log. A full CLI bundle is about 21 MB and takes about four minutes over serial. This covers publication and HTTP, not rendered browser interaction, managed Wasm compilation, installation of a production distribution or a native Windows desktop host.

### Managed Rust and Wasm

Use a clean LF checkout with x86_64-pc-windows-msvc Rust, the wasm32-unknown-unknown standard library, clang-cl, Bun, MSVC Build Tools and the Windows SDK on the host. Run doctor first. The packer uses the checkout's target directory. For a clean measurement use a disposable checkout and clean it after retaining the evidence.

```powershell
& $win vm test --start --suite managed-rust
& $win vm report --suite managed-rust
```

This suite qualifies the current revision. For a packer check, run `& $win vm test --start --suite managed-rust --refresh-pack`. For a cold build, also use a fresh LF checkout.

The host keeps one pack at `F:/Code/.exact-dev/managed-rust-v1.pack`. The key covers the commit, tree, staged compiler file hashes, Rust version, Python version, Bun, clang-cl, Cargo and rustc executables, Cargo configuration, selected build variables and preparation script. Refresh after SDK or Visual Studio changes. A hit requires a matching SHA-256 receipt in the original evidence folder. A missing receipt, damaged pack or different key triggers packing again. Keep the host and its evidence trusted. The checksum detects damage and does not authenticate a compromised host.

The release pack contains the bootstrap, pack record and three archives. A separate `managed-signer-v1.pack` holds the host signer and compiled Rust libraries. Its key includes the pack key, signer source, build helper, Cargo template and checkout lockfile. The helper verifies the bundle against the source run's SHA-256 receipt before extracting it. A missing receipt or mismatched digest triggers a rebuild. Use `--refresh-pack` to rebuild both caches.

The signer runs every time. Rustc builds a fresh static-runtime probe against the compiled dependencies with the new signed catalog embedded. Each run checks the archived compiler against the staged inputs, links native code, signs fresh metadata, builds a probe and tests fresh host and guest installations. The report shows each cache status and its source run on a hit. Each cache keeps one slot and replaces it after host checks pass. Guest results always belong to the current run.

After signing and building the probe, the host runs it while the main thread prepares the DVD and runs the offline guest. One VM lock covers both jobs. Cleanup waits for the host and DVD restoration. A pass requires both probes to succeed and their publication results to match. The report's `parallel_s` shows guest dispatch including DVD handling, the combined wall time and the overlap. The host time in `preparation_s` overlaps dispatch, so the two durations do not add.

Delivery uses the DVD. Use auto or iso. Serial-only delivery and saved fixture replay are unavailable because the compiler exceeds the V1 serial limit. Keep both virtual DVD drives in their original state. The guest stays offline and needs no runner upgrade.

The host stages the compiler, Cargo, driver DLL, linker and both standard libraries without debug symbols. It runs the checkout's packer on a miss or refresh, checks the hashes and placement of the prepared files and uses the extracted host compiler to link and execute a build script and procedural macro. A test signer checks rejection of an invalid catalog signature and creates short-lived fixture metadata. Production trust and enrollment are outside this check.

One DVD carries the bootstrap, test probe, core, managed-rust and web-bake archives. The loader verifies each local file before execution. The probe checks the signed listing, installs the pinned parts from an airgapped origin and requires zero fetched bytes on subsequent publications. It compares cold, warm, relocated, edited and two concurrent apps sharing a warm compiler cache. The guest also emits x64 objects for a build script and a procedural macro. Native linking is exercised only on the host with the SDK. The guest checks the default Rust user installation locations and the PATH visible to the fixture.

Inspect record.json, compiler-inputs.json, host.json and guest-report.json alongside the signed transport records. Windows ChangeTime counts can differ. The other marker fields must remain stable within each run. The report compares host and guest output and verifies the archived receipts again. preparation_s lists publisher and host subprocess times. transfer.total_s covers DVD creation through restoration. transfer.guest_ms measures the probe, and transfer.delivery_s subtracts that time. It includes disc and COM2 overhead. Use the manifest timestamps for the whole command, including preparation.

### Power and snapshots

Use `& $win vm test --start --suite signed-cache` for a routine run. Add `--replay msvc-crt` for the saved fixture. The start step leaves an already running VM alone. For a cold start, close the powered-off tab first. Workstation opens the guest. Sign in to the standard Windows account if asked. The host waits for the serial pipe, checks the power state and requires a signed benchmark exchange before building or testing. The VM stays on. The ordinary test command without --start still works on an already running guest.

- `& $win vm start` starts or checks the guest without building.
- `& $win vm snapshots` reads the power state and snapshot IDs. The clean snapshot is 00-clean. The runner snapshot is 01-automated.
- `& $win vm snapshot` is a one-time capture of the powered-off automated guest. It refuses duplicates. Preserve the identity record in F:\Code\.exact-dev\bin\automated-snapshot.json.
- `& $win vm restore --discard-guest-changes` reverts to the recorded 01-automated ID only and leaves the VM off. This loses later guest changes. Obtain explicit permission for each restore, export evidence, shut down Windows normally, and close the Workstation tab first. Never infer restore permission from a request to start, test, or check status. The restore command cannot select 00-clean. Verify the result with vm snapshots and a signed replay. A mismatch, unclean shutdown, open VM or missing ID requires inspection. Never delete VM lock files.
- `& $win vm selftest` includes local restore refusal checks without changing snapshots.

The signed VMware CLI handles snapshot queries, capture and restore through a private console. Startup uses VMware's VIX library and Workstation. It needs neither administrator rights nor the VMware local group. Windows Credential Manager stores the VM unlock secret as Exact3/VMware/exact-win11 for this host account. Programs running under this account can retrieve it. Use `& $win vm forget` to remove this tool's saved credential or `& $win vm enroll` in an interactive host terminal to enroll after verifying access. Do not put secrets in command arguments, logs or chat. No guest sign-in password is stored. Keep the VM password in your password manager.

### Other commands

- `& $win vm report` checks the latest automated signed-cache evidence without connecting to VMware. It refuses an incomplete or failed run. The separate vm.ps1 report command reads only the legacy COM1 fixture.
- `& $win vm bench` sends 64 KiB of random bytes with a fresh challenge. It measures throughput after setup, with no test execution.
- `& $win vm test --suite signed-cache --replay msvc-crt` reuses the saved pair from the MSVC runtime fix. It names the original commit in evidence even if the active checkout differs. Only the two fixture executables are sent.
- `& $win vm selftest` runs a local pipe double, corruption and signature checks and result mutations without the VM. Simulated results never count as Windows guest evidence.

The evidence folder under F:\Code\.exact-dev\evidence contains manifest.json, guest.json on a completed exchange, or transport-error.txt on a transport failure. Inspect status, hashes, head, tree, guest build, runtime list and the two named tests. Never execute guest output. Use a single client. Host builds have a 20 minute timeout. The serial transfer allows 10 minutes in the guest and the host stops the worker after 13 minutes. Each frame is checked and corrupt frames can be retried three times. An interrupted exchange fails closed. Wait at least 20 seconds after a broken transfer before retrying. If the fixture started, allow its 90 second deadline first. Use --chunk 1024 on a noisy link. Keep the VM awake. Do not count host or loopback results as guest results.

### Serial transfer speed

Run `& $win vm status` to check COM2 character time. The tuned value is 2 percent. The receiver stays at 115200 baud. VMware changes how quickly it delivers bytes from the host pipe. Keep receive loss prevention enabled. The default 6144-byte payload fits the guest's line limit after Base64 encoding. Use `--chunk 3072` to compare with the original frame size.

To change timing, first shut down the guest and close its tab. Run `& $win vm speed --percent 2` to apply the tuned value or `& $win vm speed --percent 100` to restore normal timing. The command backs up the powered-off VM configuration. Keep those backups private. After sign-in, use `vm bench` and replay the same fixture twice. Compare the SHA-256, bytes, frame size, transfer time and retry count in the evidence. The recorded character time comes from the VM configuration. The measured rate comes from the transfer itself.

### Installation and recovery

COM1 is now disconnected at boot. If a snapshot brings back VMware's Append question, after a normal guest shutdown and closing its tab, run `& $win vm quiet-boot` once. It saves a VMX backup, then changes only COM1 to disconnected at boot. COM2 remains available. Reconnect COM1 manually for the legacy ISO workflow. Do not shut down a running test to do this.

The powered-off hardware configuration has COM1 for legacy logging and COM2 as a server named `\\.\pipe\exact3-win11-v1` with input loss prevention. Network connection at boot stays off. The first drive contains E:\VMs\Exact3\runner.iso with label EXACT3_RUN. An encrypted VM may need the owner to unlock it. Choose Append if VMware asks about the existing COM1 log. Sign in as the standard test user. Once installed, the runner starts at sign-in. Leave it running. To start manually when absent use the installed ExactVM.exe in shell:startup. Do not start a second copy. If COM2 is busy, close just the duplicate runner. An interrupted guest shutdown may leave a temporary directory or F: mapping. Confirm ownership before removing anything. The runner refuses an occupied F: and only unmaps the drive it created.

After restoring a pristine snapshot, use VMware's hardware settings while powered off to confirm COM2, the offline network setting and the runner disc before reinstalling. The standard user can double-click INSTALL.CMD on EXACT3_RUN once, or run EXACTVM.EXE directly for a single session. For uninstall, close the runner and remove only ExactVM.exe from that guest user's shell:startup. Keep guest sign-in manual. Only create 01-automated from a verified, powered-off automated guest. Never overwrite 00-clean.

The host signs the request, a guest nonce and payload hash with a nonexportable per-user RSA key named Exact3-Offline-VM-v1. Only the public key goes into the disc. Preserve the host profile. The guest accepts only a benchmark or the fixed fixture layout and runs it as the test user. Use trusted code only. The guest is a test environment, not a trusted attestation service. Keep unrelated accounts and documents out of it. The script vm_media.py builds the disc and loopback executable and refuses to replace an existing ISO. Archive the matching image and runner.json before rebuilding. Updating the guest requires reinstalling its binary. Never edit live VM configuration or store a VM password in the scripts.
