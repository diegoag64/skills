# Windows and Linux preflight

## Local setup

This skill follows one workstation layout. Installation copies the skill files only. Review the paths and fork in [the runner](../scripts/exact_win.py) before using it. The defaults expect Exact3 at `F:\Code\exact3`, a separate `F:\Code\.exact-dev` working directory, and the skill under `%USERPROFILE%\.codex\skills\exact-windows`.

Copy [exact-win.cmd](../scripts/exact-win.cmd) to `F:\Code\.exact-dev\bin` and adjust its Python and skill paths if needed. Keep generated binaries, signing keys, credentials, caches and test evidence outside the skill directory. Run only trusted revisions. Builds and tests execute code from the selected checkout.

VM checks require a separately configured [offline guest](vm.md) and [automation setup](automation.md). The defaults use `E:\VMs\Exact3` and `E:\VMware\vmcli.exe`. The managed Rust signing seeds are public test fixtures. Never use them for production releases.

## Preflight

Run from F:\Code\exact3 in PowerShell.

```powershell
$win = 'F:\Code\.exact-dev\bin\exact-win.cmd'
& $win doctor
```

Use doctor --native-only if WSL is unavailable and say that Linux is unchecked. Check the exit code before continuing. Doctor inspects tools and disk space. A successful build still needs the selected project's dependencies.

The launcher uses Python 3.14 directly. It prepends the local ripgrep directory, Python and LLVM for its child commands. CC_x86_64_pc_windows_msvc points to clang-cl for native C dependencies including Ibex. Check the build log for the compiler actually used. Keep the repository's Ibex pin. Use a local Ibex checkout only for a separately labelled experiment. Verify the MSVC host, Wasm target, Visual Studio C++ tools and Bun before compiling. A VC runtime on this host means a clean install still needs separate testing.

Leave global Git settings and existing checkouts alone. New scratch clones set core.autocrlf=false and core.eol=lf before checkout. Check sensitive fixtures with git ls-files --eol. Use a separate explicit CRLF reproduction when investigating checkout behavior.

Ubuntu-24.04 uses Linux binaries only. Node v22.22.2 lives under ~/.local/share/exact-windows. The Linux helper uses ~/.cargo/bin and ~/.bun/bin and expects the existing clean detached ~/exact3-gate-cee836b73 checkout. If busy, wait for its owner. Do not reset it. Check free space on the Linux volume and /dev/shm when a gate fails to start.
