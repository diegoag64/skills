"""One managed pack per host, serialized by the VM automation lock."""
import hashlib, json, os, re, shutil, sys, tempfile, time, zipfile
from pathlib import Path


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def pack_adapter():
    # Only the preparation through unpacking affects the pack. Preserve the v1
    # key for the unchanged preparation that originally included the harness.
    source = Path(__file__).with_name('vm_managed.py').read_bytes()
    prefix = source.split(b"        harness=work/'harness'")[0]
    value = hashlib.sha256(prefix).hexdigest()
    if value == '89427f0f0f7cff547c36f1087c71c0c938957e1666d681b28b40e948fe19dc8d':
        return '978bf957d3ce7eae5590fea091f7d01dab17063f398e2a433ca450926c3512e5'
    return value


def identity(meta, expected, env):
    tools = {name: digest(Path(shutil.which(name))) for name in
             ('bun.exe', 'clang-cl.exe', 'cargo.exe', 'rustc.exe')}
    home = Path(env.get('CARGO_HOME', Path.home()/'.cargo'))
    configs = [p/name for p in [home, *(parent/'.cargo' for parent in
               (Path.cwd(), *Path.cwd().parents))] for name in ('config.toml','config')]
    inputs = dict(version=1, head=meta['head'], tree=meta['tree'], rustc=meta['rustc'],
                  compiler=expected, tools=tools, python=sys.version,
                  adapter=pack_adapter(),
                  configs=[digest(p) for p in configs if p.is_file()],
                  environment={k:v for k,v in env.items() if k.startswith(
                      ('CARGO_', 'RUST', 'CC', 'CXX', 'LIB', 'INCLUDE', 'VCTools', 'WindowsSDK', 'EXACT_'))})
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def restore(runner, slot, key, pub, head):
    with slot.open('rb') as f:
        source = f.readline(100).decode('ascii').strip()
        if not re.fullmatch(r'\d{8}T\d{6}Z-vm-managed-rust-[a-f0-9]{8}', source):
            raise ValueError('invalid cache source')
        receipt = runner.contained(runner.ROOT/'evidence'/source/'pack-receipt.json')
        info = json.loads(receipt.read_bytes())
        if info['key'] != key:
            return 'miss'
        f.seek(0)
        if hashlib.file_digest(f, 'sha256').hexdigest() != info['sha256']:
            raise ValueError('cache digest mismatch')
        with zipfile.ZipFile(f) as z:
            record = z.read('pack.json')
            for name in z.namelist():
                if not re.fullmatch(r'pack\.json|exact-bootstrap\.exe|[0-9a-f]{64}\.tar\.gz', name):
                    raise ValueError('unexpected cached file')
                z.extract(name, pub)
            (pub/'commits').mkdir()
            (pub/'commits'/(head+'.json')).write_bytes(record)
    return source


def save(runner, slot, key, evidence, record, files, parts):
    # Publish the receipt first. A crash before replace leaves the old slot usable.
    with tempfile.TemporaryDirectory(dir=slot.parent) as td:
        pending = Path(td)/'pack'
        with pending.open('wb') as f:
            f.write((evidence.name+'\n').encode('ascii'))
            with zipfile.ZipFile(f, 'w') as z:
                z.writestr('pack.json', record)
                z.writestr('exact-bootstrap.exe', files['boot'])
                record_data = json.loads(record)
                for name, alias in parts.items():
                    item = record_data
                    if name != 'core':
                        item = record_data['parts'][name]
                    z.writestr(item['hash']+'.tar.gz', files[alias])
        runner.write(evidence/'pack-receipt.json', dict(key=key, sha256=digest(pending)))
        os.replace(pending, slot)


def lookup(runner, meta, expected, env, pub, refresh):
    if env.get('EXACT_TOOLCHAIN_EXTERNAL_PARTS'):
        raise ValueError('Unset EXACT_TOOLCHAIN_EXTERNAL_PARTS for managed qualification')
    start = time.monotonic()
    slot = runner.contained(runner.ROOT/'managed-rust-v1.pack')
    key = identity(meta, expected, env)
    cache = meta['artifact_cache'] = dict(key=key, status='refresh' if refresh else 'miss')
    if not refresh and slot.exists():
        try:
            source = restore(runner, slot, key, pub, meta['head'])
            if source != 'miss':
                cache.update(status='hit', source=source)
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
            cache['status'] = 'invalid'
            if pub.exists():
                shutil.rmtree(pub)
    cache['lookup_s'] = round(time.monotonic()-start, 3)
    print('Managed pack', cache['status'], key[:12], flush=True)
    return slot, cache

def selftest():
    signer_selftest()
    from types import SimpleNamespace
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        runner = SimpleNamespace(ROOT=root, contained=lambda p:p,
                                 write=lambda p,v:p.write_text(json.dumps(v)))
        source = root/'evidence'/'20260101T000000Z-vm-managed-rust-01234567'
        source.mkdir(parents=True)
        slot = root/'managed-rust-v1.pack'
        pub = root/'publish'
        head = 'a'*40
        meta = dict(head=head, tree='b'*40, rustc='test')
        with patch.object(shutil, 'which', return_value=__file__):
            key = identity(meta, {}, {})
            assert key != identity(dict(meta, head='c'*40), {}, {})
            assert key != identity(dict(meta, tree='d'*40), {}, {})
            assert key != identity(meta, {'file':'changed'}, {})
            assert key != identity(meta, {}, {'CARGO_PROFILE_RELEASE_LTO':'true'})
            record = json.dumps(dict(hash='1'*64, parts={'managed-rust':dict(hash='2'*64)})).encode()
            save(runner, slot, key, source, record, dict(boot=b'boot', core=b'core', rust=b'rust'),
                 {'core':'core','managed-rust':'rust'})
            def status(refresh=False):
                return lookup(runner, meta, {}, {}, pub, refresh)[1]['status']
            assert status(True)=='refresh' and not pub.exists()
            assert restore(runner,slot,'other',pub,head)=='miss' and not pub.exists()
            assert status()=='hit'
            assert (pub/'exact-bootstrap.exe').read_bytes()==b'boot'
            assert (pub/('2'*64+'.tar.gz')).read_bytes()==b'rust'
            assert (pub/'commits'/(head+'.json')).read_bytes()==record
            shutil.rmtree(pub)
            data = slot.read_bytes()
            slot.write_bytes(data.replace(b'core', b'fake'))
            assert status()=='invalid' and not pub.exists()
            slot.write_bytes(data)
            (source/'pack-receipt.json').unlink()
            assert status()=='invalid' and not pub.exists()
    print('PASS managed pack reuse, refresh, changed inputs, corruption and missing evidence')

def signer_selftest():
    from types import SimpleNamespace
    import vm_signer as signer
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        runner = SimpleNamespace(ROOT=root, contained=lambda p:p,
                                 write=lambda p,v:p.write_text(json.dumps(v)))
        source = root/'evidence'/'20260101T000000Z-vm-managed-rust-01234567'
        source.mkdir(parents=True)
        (root/'src/bin').mkdir(parents=True)
        (root/'Cargo.lock').write_bytes(b'locked')
        src = root/'src/bin/sign.rs'
        src.write_bytes(b'original')
        key = signer.identity('pack',root)
        assert key != signer.identity('other',root)
        src.write_bytes(b'changed')
        assert key != signer.identity('pack',root)
        slot = root/'cache'
        (root/'deps').mkdir()
        lib = Path('deps/libsha2-0123.rlib')
        (root/lib).write_bytes(b'library')
        (root/'sign.exe').write_bytes(b'signer')
        signer.save(runner,slot,key,source,root)
        out = root/'output'
        assert signer.restore(runner,slot,'other',out) is None and not out.exists()
        assert signer.restore(runner,slot,key,out)==source.name
        assert (out/'sign.exe').read_bytes()==b'signer' and (out/lib).read_bytes()==b'library'
        original = slot.read_bytes()
        for data in (original.replace(b'library',b'mutated'),original.replace(b'signer',b'change')):
            slot.write_bytes(data)
            try:
                signer.restore(runner,slot,key,root/'invalid')
            except ValueError:
                assert not (root/'invalid').exists()
            else:
                raise AssertionError('accepted damaged signer cache')
    print('PASS signer and probe libraries reject changed inputs and damaged bytes')
