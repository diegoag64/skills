"""Offline VMware transport. Never interpret guest data as commands or filenames."""
import argparse, base64, ctypes, gzip, hashlib, json, msvcrt, os, re, struct, subprocess, sys, time, uuid
from pathlib import Path
from ctypes import wintypes as w
sys.path.insert(0,str(Path(__file__).resolve().parent))
from vm_media import sign, EXE, PIPE, ROOT, VM

K = ctypes.WinDLL("kernel32", use_last_error=True)
K.CreateFileW.restype = w.HANDLE
K.CreateFileW.argtypes = [w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE]
K.PeekNamedPipe.argtypes = [w.HANDLE,w.LPVOID,w.DWORD,w.LPVOID,ctypes.POINTER(w.DWORD),w.LPVOID]
K.GetNamedPipeServerProcessId.argtypes = [w.HANDLE,ctypes.POINTER(w.DWORD)]
K.CloseHandle.argtypes = [w.HANDLE]
TARGET = "x86_64-pc-windows-msvc"
TESTS = ['pinned_launch_reuses_and_restamps_the_installed_windows_tree','unsupported_update_leaves_the_pin_and_cache_alone']

def sha(b):
    return hashlib.sha256(b).hexdigest()

def check(ok,msg):
    if not ok: raise ValueError(msg)

def encode(b):
    return base64.b64encode(b).decode('ascii')

def bundle(boot,test):
    return gzip.compress(struct.pack('<II',len(boot),len(test))+boot+test,compresslevel=3,mtime=0)

class Pipe:
    def __init__(self,name,server=None):
        deadline = time.monotonic()+4
        while True:
            # SECURITY_SQOS_PRESENT | SECURITY_ANONYMOUS
            h=K.CreateFileW('\\\\.\\pipe\\'+name,0xc0000000,0,None,3,0x100000,None)
            if h != w.HANDLE(-1).value: break
            err=ctypes.get_last_error()
            if time.monotonic()>=deadline:
                raise RuntimeError('Pipe unavailable (%s). Check exact-win11, COM2 and other clients.'%err)
            time.sleep(.1)
        self.h=h
        self.file=os.fdopen(msvcrt.open_osfhandle(h,os.O_BINARY|os.O_RDWR),'r+b',buffering=0)
        self.pending=b''
        pid=w.DWORD()
        try:
            check(K.GetNamedPipeServerProcessId(h,ctypes.byref(pid)),'Unknown pipe owner')
            if server is None:
                vmx = (VM/'exact-win11.vmx').read_text(encoding='utf-8')
                check('ethernet0.startConnected = "FALSE"' in vmx and PIPE in vmx,'Check offline VM configuration')
                with (VM/'vmware.log').open('rb') as log:
                    first=log.readline(1024)
                check(f'vmware-vmx.exe {pid.value} '.encode() in first and f'pid={pid.value} '.encode() in first,
                      'Pipe does not belong to the current exact-win11 session')
                process=subprocess.check_output(['powershell.exe','-NoProfile','-NonInteractive','-Command',
                    f'(Get-Process -Id {pid.value}).ProcessName'],text=True,timeout=10)
                check(process.strip().lower()=='vmware-vmx','Unexpected VMware process')
            else:
                check(pid.value==server,'Wrong loopback process')
        except BaseException:
            self.file.close()
            raise

    def send(self,line):
        data=(line+'\n').encode('ascii')
        check(self.file.write(data)==len(data),'Short pipe write')

    def line(self,timeout):
        limit=time.monotonic()+timeout
        while b'\n' not in self.pending:
            if time.monotonic()>limit: raise TimeoutError('No guest response. Check the ExactVM console in the guest.')
            size=w.DWORD()
            if not K.PeekNamedPipe(self.h,None,0,None,ctypes.byref(size),None):
                raise ctypes.WinError(ctypes.get_last_error())
            if size.value:
                self.pending+=self.file.read(min(8192,size.value))
                check(len(self.pending)<=32768,'Oversized guest reply')
            else: time.sleep(.001)
        data,self.pending=self.pending.split(b'\n',1)
        return data.strip().decode('ascii','replace')

def exchange(p,suite,payload,run_id,chunk=6144,seed='',progress=None):
    def reply(timeout):
        line=p.line(timeout)
        if line.startswith('ERROR '+run_id+' '):
            msg=line.split(' ',2)[2]
            try: msg=base64.b64decode(msg,validate=True).decode()
            except ValueError: pass
            raise ValueError('Guest refused: '+ascii(msg[:1500]))
        return line
    p.send('\nHELLO '+run_id)
    line=reply(12)
    check(re.fullmatch('READY '+run_id+' [A-Za-z0-9+/]{32}',line),'Invalid greeting or stale reply')
    body=f'{suite} {run_id} {line.split()[2]} {len(payload)} {sha(payload)}'
    sig=sign(body)
    if seed=='bad-signature': sig=('A' if sig[0]!='A' else 'B')+sig[1:]
    p.send(body+' '+sig)
    check(reply(10)=='GO '+run_id,'Guest handshake failed')
    start=time.monotonic()
    retries=0
    report_at=start+30
    # 6144 payload bytes encode to 8192 characters, leaving room for the header in a 9000-character guest frame.
    check(0 < chunk <= 6144, "Frame exceeds the guest line limit")
    for i,pos in enumerate(range(0,len(payload),chunk)):
        if time.monotonic()>=report_at:
            print(f'{pos*100//len(payload)}% sent, {retries} retries',flush=True)
            report_at=time.monotonic()+30
        b=payload[pos:pos+chunk]
        for attempt in range(4):
            digest='0'*64 if seed=='retry' and not i and not attempt else sha(b)
            p.send(f'{run_id} {i} {digest} {encode(b)}')
            ack=reply(8)
            if ack==f'ACK {run_id} {i}': break
            check(ack==f'RETRY {run_id} {i}','Frame out of sequence')
            retries+=1
        else: raise RuntimeError('Repeated corrupt serial frame')
    seconds=time.monotonic()-start
    stats=dict(bytes=len(payload),seconds=round(seconds,3),KiB_s=round(len(payload)/seconds/1024,2),retries=retries)
    if progress: progress(stats)
    line=reply(130)
    check(line.startswith('RESULT '+run_id+' '),'Wrong result ID')
    result=json.loads(base64.b64decode(line.split(' ',2)[2],validate=True))
    check(result['id']==run_id and result['sha256']==sha(payload),'Result mismatch')
    return dict(guest=result,transfer=stats)

def validate(res,meta):
    g=res['guest']
    check(g['id']==meta['id'] and g['sha256']==meta['sha256'],'Different guest run or payload')
    r=g['result']
    check(g['elevated'] is False and int(g['build'])>=22000,'Expected a Windows 11 standard user')
    dvd=meta.get('transport')=='iso'
    if meta['suite']=='bench' and not dvd:
        check(r['status']=='bench','Bad benchmark result')
        return
    check(g['runtime']==[],'VC runtime present. Guest is not clean')
    check(r['status']=='completed' and r['target']==TARGET,'Guest run incomplete')
    if dvd:
        import vm_dvd
        stdout,stats=vm_dvd.receipt(meta,r)
        check(meta.get('dvd_restored') is True,'DVD restoration unconfirmed')
        check(all(res['transfer'][k]==v for k,v in stats.items()),'DVD statistics mismatch')
        if meta['suite']=='bench':
            check(not stdout,'Unexpected benchmark output')
            return
    else:
        check(all(r[k]==meta[k] for k in ['boot','test']),'Executable mismatch')
        stdout=r['stdout']
    if meta['suite']=='managed-rust':
        import vm_managed
        check(dvd,'Managed Rust requires DVD delivery')
        return vm_managed.guest(stdout,meta)
    if meta['suite']=='web':
        import vm_web
        vm_web.validate(stdout,meta)
        return
    check(meta['suite']=='signed-cache','Unknown test suite')
    check('2 passed; 0 failed' in stdout and all('test '+t+' ... ok' in stdout for t in TESTS),'Expected both signed-cache tests')

def selftest():
    def one(seed,suite):
        name='exact-test-'+uuid.uuid4().hex
        proc=subprocess.Popen([EXE,name],stdout=subprocess.DEVNULL)
        try:
            p=Pipe(name,proc.pid)
            with p.file:
                a,b=os.urandom(65536),os.urandom(131072)
                payload=bundle(a,b) if suite=='signed-cache' else os.urandom(256*1024)
                try: r=exchange(p,suite,payload,uuid.uuid4().hex,seed=seed)
                except ValueError as e:
                    if seed=='bad-signature' and 'Signature' in str(e): return
                    raise
                check(seed!='bad-signature','Accepted forged signature')
                if suite=='signed-cache':
                    result=r['guest']['result']
                    check(result['status']=='simulated' and result['boot']==sha(a) and result['test']==sha(b),'Loopback bytes')
                if seed=='retry': check(r['transfer']['retries']==1,'Missing retry')
                print('Local pipe only',r['transfer'])
        finally:
            try: proc.wait(2)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()
    for kind,suite in [('bad-signature','bench'),('retry','bench'),('','signed-cache')]:
        one(kind,suite)
    import copy
    meta=dict(id='run',sha256='digest',suite='signed-cache',boot='a',test='b')
    outcome=dict(status='completed',target=TARGET,boot='a',test='b',stdout='2 passed; 0 failed\n'+'\n'.join('test '+t+' ... ok' for t in TESTS))
    original=dict(id='run',sha256='digest',elevated=False,runtime=[],build=26300,result=outcome)
    validate(dict(guest=original),meta)
    for field,value in [('id','old'),('sha256','old'),('runtime',['vcruntime140.dll']),('elevated',True),
                        ('boot','other'),('test','other'),('stdout','2 passed; 0 failed'),('target','other')]:
        mutated=copy.deepcopy(original)
        (mutated if field in original else mutated['result'])[field]=value
        try: validate(dict(guest=mutated),meta)
        except ValueError: continue
        raise RuntimeError('Accepted altered '+field)
    sample=(VM/'exact-win11.vmx').read_bytes()
    for percent in (2,100):
        tuned=speed_config(sample,percent)
        check(timing(tuned)==percent and speed_config(tuned,percent)==tuned,'COM2 speed edit failed')
        check(re.sub(TIMING+rb'\r?\n',b'',tuned)==re.sub(TIMING+rb'\r?\n',b'',sample),'Unrelated VM setting changed')
    print('PASS COM2 timing and rollback in memory')
    quiet=quiet_config(sample)
    check(quiet==sample.replace(b'serial0.startConnected = "TRUE"', b'serial0.startConnected = "FALSE"')
          and quiet_config(quiet)==quiet,'Unexpected change to boot settings')
    print('PASS rejected eight altered results and checked COM1 edit in memory')
    print('PASS loopback only: forged signature refused, corrupt frame retried, compressed bundle round-tripped')

def build(folder):
    """Run under exact_win.run's cache lock, with a private output bundle."""
    target=ROOT/'cache/msvc'
    check(Path(os.environ['CARGO_TARGET_DIR'])==target,'Use the MSVC cache lane')
    # Cargo may reuse intermediates from a newer checkout with the same package versions.
    # Keep only the final bootstrap path stable for the fixture's embedded F: path.
    scratch=folder/'build'
    env=dict(os.environ,CARGO_BUILD_BUILD_DIR=str(scratch),RUSTFLAGS='-Ctarget-feature=+crt-static',CARGO_BUILD_JOBS='8')
    args=['cargo','test','--locked','--release','--target',TARGET,'-p','exact-toolchain',
          '--test','windows_cache','--message-format=json-render-diagnostics','--','--test-threads=1']
    print(args,env['RUSTFLAGS'],flush=True)
    with subprocess.Popen(args,env=env,stdout=subprocess.PIPE) as result:
        try:
            log=result.communicate(timeout=1200)[0].decode('utf-8','replace')
        except BaseException:
            if result.poll() is None:
                subprocess.run([Path(os.environ['SystemRoot'])/'System32/taskkill.exe','/PID',str(result.pid),'/T','/F'],timeout=10)
            raise
    tests=[]
    for line in log.splitlines():
        if not line.startswith('{'):
            print(line)
            continue
        row=json.loads(line)
        if row.get('reason')=='compiler-artifact' and row['target']['name']=='windows_cache' and row['executable']:
            tests.append(Path(row['executable']).resolve())
    check(result.returncode==0, f'Native Cargo test exited {result.returncode}')
    release=target/TARGET/'release'
    artifacts=scratch/TARGET/'release'
    check(len(tests)==1 and tests[0].is_relative_to(artifacts) and re.fullmatch('windows_cache-[a-f0-9]+[.]exe',tests[0].name),'Unexpected Cargo test binary')
    check('2 passed; 0 failed' in log and all('test '+name+' ... ok' in log for name in TESTS),'Native checks incomplete')
    (folder/'test.exe').write_bytes(tests[0].read_bytes())
    (folder/'after.exe').write_bytes((release/'exact-bootstrap.exe').read_bytes())

def binaries(folder):
    a,b=(folder/'after.exe').read_bytes(),(folder/'test.exe').read_bytes()
    check(str(ROOT/'cache/msvc'/TARGET/'release/exact-bootstrap.exe').encode() in b,'Embedded Cargo bootstrap path mismatch')
    check(all(x.startswith(b'MZ') and 1<len(x)<33554432 for x in (a,b)),'Invalid fixture files')
    return a,b

def prepare(a,runner,tmp,meta):
    import types
    if a.action=='bench':
        data=os.urandom(a.size*1024**2 if a.size else 65536)
        meta['data']=sha(data)
        return dict(data=data)
    if a.suite=='web':
        import vm_web
        boot,test=vm_web.prepare(a,runner,tmp,meta)
        return dict(boot=boot,test=test)
    if a.replay:
        folder=runner.contained(ROOT/'evidence'/runner.safe_name(a.replay))
        record=json.loads((folder/'fixture.json').read_text())
        boot,test=binaries(folder)
        check(sha(boot)==record['files']['BOOT.EXE'] and sha(test)==record['files']['TEST.EXE'],'Fixture hashes changed')
        meta.update(head=record['head'],tree=record['tree'],source='saved '+a.replay)
    else:
        head=runner.revision('HEAD')
        tree=runner.git('rev-parse','HEAD^{tree}')
        cmd=[sys.executable,'-I','-B',str(Path(__file__).resolve()),'_build',str(tmp)]
        opts=types.SimpleNamespace(action='run',base=head,stack=[],lane='msvc',label='vm-native',
            scope='Signed-cache fixture only. Explicit static MSVC test flags, not a release pack.',argv=cmd)
        status=runner.run(opts)
        meta['native_evidence']=opts.evidence.name
        check(status==0,'Native checks failed. See vm-native evidence.')
        check(head==runner.revision('HEAD') and not runner.git('status','--porcelain'),'Checkout changed')
        boot,test=binaries(tmp)
        meta.update(head=head,tree=tree,source='local static MSVC fixture')
    meta.update(boot=sha(boot),test=sha(test))
    return dict(boot=boot,test=test)

def dispatch(a,runner,tmp,meta,files):
    def send(payload,transport):
        check(len(payload)<=33554432,'Serial payload exceeds 32 MiB. Use --transport iso.')
        meta.update(transport=transport,sha256=sha(payload),size=len(payload))
        runner.write(tmp.parent/'manifest.json',meta)
        (tmp/'payload').write_bytes(payload)
        print('Sending',len(payload),'bytes over COM2',flush=True)
        subprocess.run([sys.executable,'-I','-B',str(Path(__file__).resolve()),'_send',str(tmp)],
                       timeout=780 if a.action=='test' or len(payload)>1048576 else 160,check=True)
        return json.loads((tmp/'result.json').read_text())
    if a.transport!='serial':
        import vm_dvd
        result=vm_dvd.deliver(tmp,meta,files,send,bundle)
        if result is not None:
            return result
    check(a.suite!='managed-rust','Managed Rust exceeds the serial limit. Check DVD availability.')
    if a.action=='bench':
        payload=files['data']
    else:
        check(all(len(f)<=33554432 for f in files.values()),'Fixture exceeds serial limit. Use --transport iso.')
        payload=bundle(files['boot'],files['test'])
    result=send(payload,'serial')
    result['transfer']['transport']='serial'
    return result

def quiet_config(data):
    check(b'serial1.fileType = "pipe"' in data and PIPE.encode() in data and
          b'serial0.fileName = "guest.log"' in data and b'ethernet0.startConnected = "FALSE"' in data,
          'Unexpected VM configuration')
    new,n=re.subn(rb'(?im)^serial0\.startConnected = "(?:TRUE|FALSE)"(?=\r?$)',
                  b'serial0.startConnected = "FALSE"',data)
    check(n==1,'Check COM1 settings')
    return new

TIMING = rb'(?im)^serial1\.pipe\.charTimePercent[ \t]*=[ \t]*"([0-9]+)"[ \t]*(?=\r?$)'

def timing(data):
    values=re.findall(TIMING,data)
    check(len(values)<=1 and len(values)==len(re.findall(rb'(?im)^[ \t]*serial1\.pipe\.charTimePercent\b',data)),
          'Check duplicate or malformed COM2 timing')
    return int(values[0]) if values else 100

def speed_config(data,percent):
    check(1<=percent<=100,'Use a character time between 1 and 100 percent')
    check(PIPE.encode() in data and b'serial1.tryNoRxLoss = "TRUE"' in data and
          b'ethernet0.startConnected = "FALSE"' in data,'Unexpected VM configuration')
    if timing(data)==percent:
        return data
    setting=b'serial1.pipe.charTimePercent = "%d"' % percent
    if re.search(TIMING,data):
        return re.sub(TIMING,setting,data)
    anchor=b'serial1.fileType = "pipe"'
    check(data.count(anchor)==1,'Expected one COM2 pipe')
    return data.replace(anchor,anchor+(b'\r\n' if b'\r\n' in data else b'\n')+setting)

def configure(runner,percent=None):
    config=VM/'exact-win11.vmx'
    def offline():
        check(config.resolve()==config and not list(VM.glob('*.lck')) and not list(VM.glob('*.vmss'))
              and PIPE not in os.listdir(r'\\.\pipe'), 'Fully shut down exact-win11 and close its tab first')
        raw=config.read_bytes()
        check(b'cleanShutdown = "TRUE"' in raw,'Confirm clean guest shutdown')
        return raw
    with runner.hold('vm-automation'):
        before=offline()
        after=quiet_config(before) if percent is None else speed_config(before,percent)
        if before==after:
            print('Already configured')
            return
        backup=VM/('exact-win11.before-quiet-boot.vmx.bak' if percent is None else
                   'exact-win11.before-speed-'+sha(before)[:12]+'.vmx.bak')
        with backup.open('xb') as f: f.write(before)
        temp=VM/('quiet-'+uuid.uuid4().hex+'.tmp')
        with temp.open('xb') as f: f.write(after)
        try:
            check(backup.read_bytes()==before and offline()==before,'VM configuration changed')
            os.replace(temp,config)
            check(config.read_bytes()==after,'Check VM configuration')
        finally:
            temp.unlink(missing_ok=True)
        print('COM1 disconnected at boot.' if percent is None else f'COM2 character time {percent}%.','Backup:',backup)

def report(runner,suite):
    candidates=sorted((ROOT/'evidence').glob(f'*-vm-{suite}-????????/manifest.json'))
    check(candidates,'No automated '+suite+' evidence')
    path=runner.contained(candidates[-1])
    meta=json.loads(path.read_text())
    print('Evidence',path.parent)
    print(meta.get('head','No recorded revision'),meta.get('source',''),meta['status'])
    check(meta['suite']==suite,'Unexpected evidence suite')
    check(meta['status']=='passed',ascii(meta.get('error','Run incomplete or still in progress')))
    record=json.loads(runner.contained(path.with_name('guest.json')).read_text())
    if meta.get('transport')=='iso':
        import vm_dvd
        check(sha(runner.contained(path.with_name('dvd.json')).read_bytes())==meta['dvd_sha256'],'DVD manifest changed')
    if suite=='web':
        import vm_web
        vm_web.validate(runner.contained(path.with_name('native-web.json')).read_text(),meta)
    verified=validate(record,meta)
    if suite=='managed-rust':
        import vm_managed
        def saved(name):
            return json.loads(runner.contained(path.with_name(name)).read_bytes())
        check(vm_managed.validate(saved('host.json'),meta)==meta['host_result'],'Host evidence changed')
        check(saved('guest-report.json')==verified,'Guest evidence changed')
    guest=record['guest']
    print('Windows',str(int(guest['build']))+'.'+str(int(guest['revision'])),TARGET,'standard user')
    print('Verified',meta['dvd_sha256'] if meta.get('transport')=='iso' else meta['sha256'])
    if suite=='bench':
        print('PASS transport benchmark')
    elif suite=='managed-rust':
        print('PASS full managed Rust, host linking, guest x64 objects, six matching Wasm and HTML builds')
        if 'artifact_cache' in meta:
            print('Managed pack',meta['artifact_cache'])
        if 'signer_cache' in meta:
            print('Managed signer',meta['signer_cache'])
        if 'parallel_s' in meta:
            print('Concurrent host and VM (seconds)',meta['parallel_s'])
        print('Host preparation (seconds)',meta['preparation_s'])
    elif suite=='web':
        print('PASS Hello and Shop static web, live HTTP, Hello edit, Shop cart')
    else:
        print('PASS',*TESTS,sep='\n')
    print('Transfer',record['transfer'])

def command(a,runner):
    import tempfile, datetime
    if a.action=='report':
        return report(runner,a.suite)
    if a.action in ('quiet-boot','speed'):
        check(not (VM/'exact-win11.vmx.lck').exists(),'Fully shut down exact-win11 and close its tab first')
        return configure(runner,getattr(a,'percent',None))
    if a.action=='selftest':
        import vm_lifecycle
        import vm_web
        import vm_dvd
        import vm_managed
        import vm_pack_cache
        vm_pack_cache.selftest()
        vm_managed.selftest()
        vm_dvd.selftest()
        vm_web.selftest()
        vm_lifecycle.selftest()
        selftest()
        return
    if a.action=='status':
        config=(VM/'exact-win11.vmx').read_text(encoding='utf-8')
        print('COM2 configured:',PIPE in config,'offline at boot:','ethernet0.startConnected = "FALSE"' in config)
        print('COM2 character time:',timing(config.encode()),'%')
        print('VM lock:',(VM/'exact-win11.vmx.lck').exists(),'pipe visible:',PIPE in os.listdir(r'\\.\pipe'))
        print('Use vm bench to verify a live guest.')
        return
    check(PIPE in os.listdir(r'\\.\pipe'),'Start exact-win11 offline and sign in to the test account first')
    uid=uuid.uuid4().hex
    now=datetime.datetime.now(datetime.timezone.utc)
    dest=runner.contained(ROOT/'evidence'/(now.strftime('%Y%m%dT%H%M%SZ-')+'vm-'+a.suite+'-'+uid[:8]))
    dest.mkdir()
    print('Evidence',dest,flush=True)
    meta=dict(status='incomplete',requested_transport=a.transport,id=uid,suite=a.suite,started=now.isoformat(),chunk=a.chunk,char_time_percent=timing((VM/"exact-win11.vmx").read_bytes()))
    runner.write(dest/'manifest.json',meta)
    try:
        with runner.hold('vm-automation'), tempfile.TemporaryDirectory(dir=dest) as td:
            tmp=Path(td)
            if a.suite=='managed-rust':
                import vm_managed
                result=vm_managed.qualify(runner,tmp,meta,
                    lambda files: dispatch(a,runner,tmp,meta,files),a.refresh_pack)
            else:
                files=prepare(a,runner,tmp,meta)
                result=dispatch(a,runner,tmp,meta,files)
            runner.write(dest/'guest.json',result)
            verified=validate(result,meta)
            if a.suite=='managed-rust':
                runner.write(dest/'guest-report.json',verified)
            meta.update(status='passed',transfer=result['transfer'])
            print('PASS',a.suite,'guest build',result['guest']['build'],result['transfer'])
    except BaseException as e:
        meta.update(status='failed',error=str(e)[:2000])
        if (dest/'transport-error.txt').exists():
            detail=(dest/'transport-error.txt').read_text(encoding='utf-8')
            meta['error']=detail
            raise RuntimeError(detail) from e
        raise
    finally:
        meta['finished']=datetime.datetime.now(datetime.timezone.utc).isoformat()
        runner.write(dest/'manifest.json',meta)

def main(args,runner):
    parser=argparse.ArgumentParser(prog='exact-win vm')
    sub=parser.add_subparsers(dest='action',required=True)
    lifecycle=('enroll','forget','snapshots','snapshot','restore','start')
    for name in lifecycle:
        cmd=sub.add_parser(name)
        if name=='restore':
            cmd.add_argument('--discard-guest-changes',action='store_true')
    for name in ['status','selftest','bench','test','report','quiet-boot','speed']:
        q=sub.add_parser(name)
        if name=='speed':
            q.add_argument('--percent',type=int,required=True,help='COM2 character time, 1..100. Default VMware timing is 100.')
        if name in ('bench','test'):
            q.add_argument('--chunk',type=int,choices=[256,512,1024,2048,3072,4096,6144],default=6144)
            q.set_defaults(suite='bench')
            q.add_argument('--transport',choices=['auto','iso','serial'],default='serial' if name=='bench' else 'auto')
        if name=='bench':
            q.add_argument('--size',type=int,help='Random payload in MiB (1..512). Default 64 KiB.')
        if name in ('test','report'):
            q.add_argument('--suite',choices=['signed-cache','web','managed-rust']+(['bench'] if name=='report' else []),default='signed-cache')
        if name=='test':
            q.add_argument('--start',action='store_true',help='Start the offline VM if needed and wait for its runner')
            q.add_argument('--refresh-pack',action='store_true',help='Repack managed Rust and rebuild its signer')
            q.add_argument('--replay',help='Replay a previously verified local fixture, e.g. msvc-crt')
    opts=parser.parse_args(args)
    if opts.action=='bench' and opts.size is not None:
        if not 1<=opts.size<=512 or (opts.transport=='serial' and opts.size>32):
            parser.error('Use 1..512 MiB for ISO, 1..32 MiB for serial')
    if opts.action=='test' and opts.refresh_pack and opts.suite!='managed-rust':
        parser.error('--refresh-pack requires managed-rust')
    if opts.action=='test' and opts.suite=='managed-rust' and (opts.replay or opts.transport=='serial'):
        parser.error('Managed Rust needs the current clean checkout and ISO delivery')
    if opts.action in lifecycle:
        import vm_lifecycle
        return vm_lifecycle.manage(opts,runner)
    if getattr(opts,'start',False):
        import vm_lifecycle
        vm_lifecycle.manage(argparse.Namespace(action='start'),runner)
    return command(opts,runner)

if __name__=='__main__':
    folder=Path(sys.argv[2])
    if sys.argv[1]=='_build':
        build(folder)
    elif sys.argv[1]=='_send':
        try:
            m=json.loads((folder.parent/'manifest.json').read_text())
            payload=(folder/'payload').read_bytes()
            check(sha(payload)==m['sha256'],'Payload changed')
            p=Pipe(PIPE)
            with p.file:
                # V1 calls its signed bootstrap + fixture layout "signed-cache".
                # The signed executable and the host verdict identify the actual suite.
                transport='signed-cache' if m.get('transport')=='iso' or m['suite']=='web' else m['suite']
                result=exchange(p,transport,payload,m['id'],m['chunk'],progress=lambda stats:print('Transfer',stats,flush=True))
            (folder/'result.json').write_text(json.dumps(result))
        except Exception as e:
            (folder.parent/'transport-error.txt').write_text(str(e)[:2000],encoding='utf-8')
            sys.exit(1)
