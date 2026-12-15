# Ibex verification with $exact-windows

Read the installed **$exact-windows** SKILL.md and its linked offline fixture automation guide before operating the VM. Resolve it through the local skill catalog or the sibling `exact-windows` directory. Follow its current helper location, operating directory, authorization rules and recovery instructions. Use only its applicable VM procedures. Ibex source, checks and build profiles come from the pinned Ibex tree.

## Decide what a VM adds

Recommend clean Windows x64 verification for a release archive, packaging or runtime dependency change, or when host software could hide an error. A focused native test often suffices for a pure algorithm, documentation or test relocation. Explain the choice. If the user requests a VM run, honor that scope. If the skill, local VM, fixture or Windows host is unavailable, complete other checks and name the missing evidence. Do not launch a remote job.

## Preserve the guest boundary

- Inspect VM status, snapshot identity and existing activity. Never interrupt a running test. A review or request for a fresh test does not authorize discarding guest changes. Require explicit permission for each restore, preserving any permission already granted for this specific restore. Export host evidence first. Require normal shutdown and a closed Workstation tab. Stop on mismatched identities, unclean state or unexplained locks. Never delete locks or edit a live VM.
- Use the recorded automated snapshot only under the skill's procedure. Leave the clean baseline untouched. Verify the restore and signed replay. Label an already-running guest accurately. Never call a replay alone an Ibex pass.
- Use an approved, isolated Ibex fixture and the existing signed transport. Check the fixture and payload before signing. Keep networking, privileges, sharing and isolation consistent with the automation guide. Avoid printing secrets or sending a real host environment to a guest. If no suitable fixture exists, explain the gap instead of silently installing a runner or changing the VM.

## Tie results to the candidate

Match the guest receipt, run ID, executable and archive hashes, manifest, build, architecture, privilege and dependency inventory. Verify media restoration and preserve evidence outside the guest. A locally built combined archive, individual PR build and published tag are distinct inputs.

For packaging, verify the archive manifest, compile a small multi-file app with the CLI and relevant stubs, then run its executable without the source or build inputs. For snapshots, change a relevant runtime input and check the output. For console work, use isolated guest console tests and verify actual child test counts and mode restoration. State whether testing used injected events or a real terminal. Report native, guest and published-release coverage separately.
