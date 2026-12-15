"""Verified signer and Rust libraries for a freshly compiled managed probe."""
import hashlib, json, os, re, tempfile, time, zipfile
from pathlib import Path
from vm_pack_cache import digest


def identity(pack_key, harness):
    paths = [Path(__file__), harness/'Cargo.lock', harness/'src/bin/sign.rs',
             Path(__file__).parent/'managed/Cargo.in']
    return hashlib.sha256((pack_key + ''.join(map(digest, paths))).encode()).hexdigest()


def restore(runner, slot, key, exe):
    with slot.open('rb') as f:
        source = f.readline(100).decode('ascii').strip()
        if not re.fullmatch(r'\d{8}T\d{6}Z-vm-managed-rust-[a-f0-9]{8}', source):
            raise ValueError('invalid signer source')
        receipt = runner.contained(runner.ROOT/'evidence'/source/'signer-receipt.json')
        info = json.loads(receipt.read_bytes())
        if info['key'] != key:
            return None
        f.seek(0)
        if hashlib.file_digest(f, 'sha256').hexdigest() != info['sha256']:
            raise ValueError('signer digest mismatch')
        with zipfile.ZipFile(f) as z:
            if 'sign.exe' not in z.namelist() or not all(re.fullmatch(
                    r'sign\.exe|deps/lib[a-zA-Z0-9_]+-[0-9a-f]+\.rlib', n) for n in z.namelist()):
                raise ValueError('invalid signer contents')
            z.extractall(exe)
    return source


def save(runner, slot, key, evidence, exe):
    with tempfile.TemporaryDirectory(dir=slot.parent) as td:
        pending = Path(td)/'signer'
        with pending.open('wb') as f:
            f.write((evidence.name+'\n').encode('ascii'))
            with zipfile.ZipFile(f, 'w') as z:
                z.write(exe/'sign.exe', 'sign.exe')
                for lib in (exe/'deps').glob('*.rlib'):
                    z.write(lib, 'deps/'+lib.name)
        runner.write(evidence/'signer-receipt.json', dict(key=key, sha256=digest(pending)))
        os.replace(pending, slot)


def prepare(runner, meta, harness, exe, run, static, target, refresh):
    start = time.monotonic()
    key = identity(meta['artifact_cache']['key'], harness)
    slot = runner.contained(runner.ROOT/'managed-signer-v1.pack')
    info = meta['signer_cache'] = dict(key=key, status='refresh' if refresh else 'miss')
    if not refresh and slot.exists():
        try:
            source = restore(runner, slot, key, exe)
            if source:
                info.update(status='hit', source=source)
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
            if exe.exists():
                raise
            info['status'] = 'invalid'
    info['lookup_s'] = round(time.monotonic()-start, 3)
    print('Managed signer', info['status'], key[:12], flush=True)
    if info['status'] != 'hit':
        run('build-signer', ['cargo','build','--offline','--release','--target',target,
                             '--bin','sign'], harness, static)
    info['signer_sha256'] = digest(exe/'sign.exe')
    return slot, info


def probe(run, harness, exe, target):
    # Cargo would rebuild the entire signer dependency graph in a new workspace.
    deps = exe/'deps'
    cmd = ['rustc','--edition=2021','--target',target,'-C','target-feature=+crt-static',
           '-O','-C','strip=symbols','-L','dependency='+str(deps)]
    for name in ('serde_json','sha2'):
        lib, = deps.glob('lib'+name+'-*.rlib')
        cmd.extend(['--extern',name+'='+str(lib)])
    run('build-probe', cmd+['src/bin/probe.rs','-o',exe/'probe.exe'], harness)
