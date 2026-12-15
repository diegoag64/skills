"""Read-only delivery through the second DVD of the offline exact-win11 VM."""
import hashlib, io, json, os, subprocess, sys, time
from pathlib import Path
import vm_lifecycle as vm
from vm_media import ROOT, VM, SYS

DEVICE = 'sata0:2'
HERE = Path(__file__).resolve().parent

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def fingerprint(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def encoded(record):
    return json.dumps(record, sort_keys=True, separators=(',', ':')).encode('ascii')

class Drive:
    def __init__(self):
        vm.trusted()
        vm.profile(vm.VMX.read_text(encoding='utf-8'))
        self.pw = vm.saved()
        require(self.pw, 'VM unlock unavailable')
        self.before = self.query()
        require(self.before['backingPathName']=='fixture.iso' and
                self.before['backingType']=='cdrom_image' and
                self.before['connectionStatus']=='connected' and
                not self.before['clientDevice'], 'Expected the connected fixture.iso drive')
        self.originals = self.hashes()

    def hashes(self):
        return {name:fingerprint(VM/name) for name in ('fixture.iso','runner.iso')}

    def query(self):
        discs = {d['label']:d for d in vm.query(self.pw,'Disk')['cdroms']}
        runner = discs.get('sata0:1',{})
        require(DEVICE in discs and runner.get('backingPathName')=='runner.iso' and
                runner.get('connectionStatus')=='connected','Unexpected DVD layout')
        return discs[DEVICE]

    def connect(self, action):
        vm.cli(self.pw,'Disk','ConnectionControl',DEVICE,action)

    def backing(self, path):
        vm.cli(self.pw,'Disk','SetBackingInfo',DEVICE,'cdrom_image',str(path),'false')

    def mount(self, path):
        self.connect('disconnect')
        state = self.query()
        require(state['connectionStatus']=='not_connected' and state['backingPathName']=='fixture.iso',
                'Could not disconnect fixture.iso')
        self.backing(path)
        state = self.query()
        require(Path(state['backingPathName'])==path and state['backingType']=='cdrom_image',
                'Unexpected DVD after swap')
        self.connect('connect')
        state = self.query()
        require(state['connectionStatus']=='connected' and Path(state['backingPathName'])==path,
                'DVD did not connect')

    def restore(self, path):
        state = self.query()
        if state['backingPathName']!=self.before['backingPathName']:
            require(Path(state['backingPathName'])==path,'Unrelated DVD inserted. Inspect the second drive.')
            if state['connectionStatus']=='connected':
                self.connect('disconnect')
            self.backing(self.before['backingPathName'])
        if self.query()['connectionStatus']!='connected':
            self.connect('connect')
        require(self.query()==self.before and self.hashes()==self.originals,'DVD restoration failed')
        vm.profile(vm.VMX.read_text(encoding='utf-8'))

def build(tmp, meta, files):
    sys.path.insert(0,str(ROOT/'vm-iso-deps'))
    try:
        import pycdlib
    finally:
        sys.path.pop(0)
    manifest = dict(id=meta['id'],suite=meta['suite'])
    for name,data in files.items():
        manifest[name]=dict(size=len(data),sha256=sha(data))
    raw=encoded(manifest)
    (tmp.parent/'dvd.json').write_bytes(raw)
    # The nonce-bound COM2 signature covers the loader including this exact resource.
    exe=tmp/'loader.exe'
    subprocess.run([SYS/'Microsoft.NET/Framework64/v4.0.30319/csc.exe','/nologo','/optimize+',
                    '/platform:x64','/r:System.Web.Extensions.dll','/out:'+str(exe),
                    '/resource:'+str(tmp.parent/'dvd.json')+',manifest',HERE/'ExactDvd.cs'],
                   cwd=tmp,check=True,timeout=30)
    loader=exe.read_bytes()
    path=tmp.parent/'delivery.iso'
    iso=pycdlib.PyCdlib()
    iso.new(interchange_level=3,vol_ident='EXACT_DVD')
    try:
        iso.add_fp(io.BytesIO(raw),len(raw),iso_path='/RUN.JSON;1')
        for name,data in files.items():
            iso.add_fp(io.BytesIO(data),len(data),iso_path='/'+name.upper()+'.BIN;1')
        # Master in memory to avoid repeated seeks on the host's ISO file.
        with io.BytesIO() as image:
            iso.write_fp(image,blocksize=1048576)
            with path.open('xb') as f:
                f.write(image.getbuffer())
                f.flush()
                os.fsync(f.fileno())
    finally:
        iso.close()
    meta.update(dvd=manifest,dvd_sha256=sha(raw),loader_sha256=sha(loader))
    return path,loader

def receipt(meta, result):
    manifest=meta['dvd']
    require(result['boot']==result['test']==meta['loader_sha256'],'DVD loader mismatch')
    require(manifest['id']==meta['id'] and manifest['suite']==meta['suite'] and
            sha(encoded(manifest))==meta['dvd_sha256'],'DVD manifest mismatch')
    names=('data',) if meta['suite']=='bench' else ('boot','test')
    managed=meta['suite']=='managed-rust'
    if managed:
        names+=('core','rust','bake')
    for name in names:
        require(manifest[name]['sha256']==meta[name], 'DVD input mismatch')
    first,sep,stdout=result['stdout'].partition('\n')
    fields=first.split()
    require(sep and len(fields)==(6 if managed else 5) and fields[:3]==['DVD2' if managed else 'DVD1',meta['id'],meta['dvd_sha256']],
            'DVD receipt missing or stale')
    copy,verify=map(int,fields[3:5])
    require(0<=copy<=90000 and 0<=verify<=90000,'Bad DVD timings')
    stats=dict(bytes=sum(manifest[k]['size'] for k in names),copy_ms=copy,verify_ms=verify)
    if managed:
        stats['guest_ms']=int(fields[5])
        require(0<stats['guest_ms']<=90000,'Invalid managed guest time')
    return stdout,stats

def deliver(tmp,meta,files,send,bundle):
    """Fallback is allowed only before sending, with the drive proven safe."""
    path=tmp.parent/'delivery.iso'
    start=time.monotonic()
    require(not path.exists() and not path.is_symlink(),'DVD path already exists')
    restored=True
    try:
        try:
            drive=Drive()
            path,loader=build(tmp,meta,files)
            meta['dvd_build_s']=round(time.monotonic()-start,3)
            require(drive.query()==drive.before,'DVD changed before mount')
            restored=False
            try:
                drive.mount(path)
            except BaseException:
                drive.restore(path)
                restored=True
                raise
        except (OSError,ImportError,RuntimeError,ValueError,subprocess.SubprocessError) as error:
            if not restored or meta['requested_transport']!='auto' or meta['suite']=='managed-rust':
                raise
            meta['fallback']=str(error)[:300]
            print('DVD unavailable before dispatch:',meta['fallback'],flush=True)
            return None
        try:
            print('DVD connected, sending signed loader',flush=True)
            result=send(bundle(loader,loader),'iso')
        finally:
            drive.restore(path)
            restored=True
            meta['dvd_restored']=True
        _,stats=receipt(meta,result['guest']['result'])
        stats.update(transport='iso',serial=result['transfer'],total_s=round(time.monotonic()-start,3))
        if 'guest_ms' in stats:
            stats['delivery_s']=round(stats['total_s']-stats['guest_ms']/1000,3)
        result['transfer']=stats
        return result
    finally:
        if restored:
            path.unlink(missing_ok=True)
        else:
            print('Retaining DVD until restoration is verified:',path,flush=True)

def selftest():
    import tempfile
    from unittest.mock import patch, Mock
    manifest=dict(id='run',suite='bench',data=dict(sha256='data',size=123))
    digest=sha(encoded(manifest))
    meta=dict(id='run',suite='bench',dvd=manifest,dvd_sha256=digest,loader_sha256='loader',data='data')
    result=dict(boot='loader',test='loader',stdout=f'DVD1 run {digest} 1 2\n')
    require(receipt(meta,result)[1]['bytes']==123,'Missing DVD bytes')
    for key,value in [('boot','wrong'),('test','wrong'),('stdout','DVD1 stale '+digest+' 1 2\n'),
                      ('stdout','DVD1 run stale 1 2\n')]:
        try:
            receipt(meta,{**result,key:value})
        except ValueError:
            continue
        raise RuntimeError('Accepted altered DVD receipt')
    with tempfile.TemporaryDirectory() as td, patch(__name__+'.Drive') as drive, \
            patch(__name__+'.build') as build_mock, patch('builtins.print'):
        tmp=Path(td)/'work'
        path=tmp.parent/'delivery.iso'
        def test_image(*args):
            path.touch()
            return path,b'loader'
        build_mock.side_effect=test_image
        mock=drive.return_value
        mock.query.return_value=mock.before
        mock.mount.side_effect=RuntimeError('test mount refused')
        send=Mock(side_effect=RuntimeError('test dispatch refused'))
        args=(tmp,dict(requested_transport='auto',suite='bench'),{},send,lambda a,b:b)
        require(deliver(*args) is None and not path.exists(),'No safe fallback')
        mock.restore.assert_called_once_with(path)
        send.assert_not_called()
        mock.mount.side_effect=None
        for restore_error in (None,RuntimeError('test restoration failed')):
            mock.restore.side_effect=restore_error
            try:
                deliver(*args)
            except RuntimeError as exc:
                require(str(exc)==str(restore_error or send.side_effect),'Unexpected DVD error')
            else:
                raise RuntimeError('Retried after dispatch or failed restore')
            require(path.exists()==bool(restore_error),'DVD retention mismatch')
    print('PASS DVD receipt checks, pre-dispatch fallback and restoration failures')
