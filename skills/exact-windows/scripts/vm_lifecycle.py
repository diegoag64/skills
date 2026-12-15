"""Local VMware controls for the offline Exact3 appliance."""
import ctypes as c
from ctypes import wintypes as w
import getpass, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

VM = Path(r'E:\VMs\Exact3')
VMX = VM/'exact-win11.vmx'
CLI = Path(r'E:\VMware\vmcli.exe')
NAME = 'Exact3/VMware/exact-win11'
BASE = '00-clean'
AUTO = '01-automated'

def require(condition, msg):
    if not condition:
        raise RuntimeError(msg)

class Credential(c.Structure):
    _fields_ = [('flags', w.DWORD), ('kind', w.DWORD), ('target', w.LPWSTR), ('comment', w.LPWSTR),
                ('modified', w.FILETIME), ('length', w.DWORD), ('blob', c.c_void_p),
                ('persist', w.DWORD), ('count', w.DWORD), ('attributes', c.c_void_p),
                ('alias', w.LPWSTR), ('username', w.LPWSTR)]

api = c.WinDLL('advapi32',use_last_error=True)
api.CredReadW.argtypes = [w.LPCWSTR,w.DWORD,w.DWORD,c.POINTER(c.POINTER(Credential))]
api.CredWriteW.argtypes = [c.POINTER(Credential),w.DWORD]
api.CredFree.argtypes = [c.c_void_p]
api.CredFree.restype = None
api.CredDeleteW.argtypes = [w.LPCWSTR,w.DWORD,w.DWORD]

def saved():
    p = c.POINTER(Credential)()
    if not api.CredReadW(NAME,1,0,c.byref(p)):
        if c.get_last_error()==1168:
            return None
        raise c.WinError(c.get_last_error())
    try:
        return c.string_at(p.contents.blob,p.contents.length).decode('utf-16-le')
    finally:
        api.CredFree(p)

def remember(password):
    old=saved()
    require(old is None or old==password,'Different saved credential. Use vm forget before replacing it.')
    if old is None:
        raw=password.encode('utf-16-le')
        blob=c.create_string_buffer(raw)
        record=Credential(kind=1,target=NAME,length=len(raw),blob=c.addressof(blob),
                          persist=2,username='exact-win11',comment='VMware Workstation VM unlock')
        try:
            if not api.CredWriteW(c.byref(record),0):
                raise c.WinError(c.get_last_error())
        finally:
            c.memset(blob,0,len(raw))
    require(saved()==password,'Windows Credential Manager verification failed')

def trusted():
    require(CLI.resolve()==CLI and VMX.resolve()==VMX,'Unexpected VMware paths')
    shell=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    verify=r"""$s=Get-AuthenticodeSignature -LiteralPath 'E:\VMware\vmcli.exe'
if($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch '^CN=(Broadcom Inc|VMware, Inc\.),'){exit 1}"""
    verify=verify+"\n"+verify.replace('vmcli.exe','vix.dll')+"\n"+verify.replace('vmcli.exe','vmware.exe')
    require(subprocess.run([shell,'-NoProfile','-NonInteractive','-Command',verify],timeout=30).returncode==0,
            'Verify the VMware CLI signature before unlocking')


# vmcli 26 reads a console even when its standard input is a pipe.
def console_worker():
    import msvcrt
    request=json.loads(sys.stdin.buffer.readline())
    kernel=c.WinDLL('kernel32',use_last_error=True)
    kernel.GetConsoleMode.argtypes=[w.HANDLE,c.POINTER(w.DWORD)]
    kernel.WriteConsoleInputW.argtypes=[w.HANDLE,c.c_void_p,w.DWORD,c.POINTER(w.DWORD)]
    class Key(c.Structure):
        _fields_=[('type',w.WORD),('down',w.BOOL),('repeat',w.WORD),('code',w.WORD),
                  ('scan',w.WORD),('char',w.WCHAR),('state',w.DWORD)]
    mode=w.DWORD()
    with open('CONIN$','rb',buffering=0) as console:
        h=msvcrt.get_osfhandle(console.fileno())
        require(kernel.GetConsoleMode(h,c.byref(mode)) and mode.value&4,'Expected fresh console')
        with subprocess.Popen([CLI,VMX,*request['args']],stdin=console,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,cwd=CLI.parent) as child:
            try:
                deadline=time.monotonic()+10
                sent=False
                while child.poll() is None and time.monotonic()<deadline:
                    require(kernel.GetConsoleMode(h,c.byref(mode)),'Console unavailable')
                    if not mode.value&4:
                        records=[]
                        for ch in request['password']+'\r':
                            for down in (True,False):
                                records.append(Key(1,down,1,13 if ch=='\r' else 0,0,ch,0))
                        n=w.DWORD()
                        events=(Key*len(records))(*records)
                        require(kernel.WriteConsoleInputW(h,events,len(records),c.byref(n)) and n.value==len(records),
                                'Could not submit private input')
                        sent=True
                        break
                    time.sleep(.02)
                out,err=child.communicate(timeout=120 if sent else 2)
                msg=(out+err).decode('utf-8','replace').replace(request['password'],'[redacted]')
                print(json.dumps([child.returncode,sent,msg]))
            finally:
                if child.poll() is None: child.kill()

def cli(password,*args):
    require(password and not any(x in password for x in '\r\n\0'),'Single-line VM unlock password required')
    startup=subprocess.STARTUPINFO()
    startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow=subprocess.SW_HIDE
    proc=subprocess.run([sys.executable,'-I','-B',__file__,'--console'],
        input=json.dumps(dict(password=password,args=args)).encode()+b'\n',capture_output=True,
        startupinfo=startup,creationflags=subprocess.CREATE_NEW_CONSOLE,timeout=145)
    if proc.returncode:
        raise RuntimeError('Private VMware console failed: '+proc.stderr.decode(errors='replace').splitlines()[-1][:150])
    code,sent,msg=json.loads(proc.stdout)
    if code or 'User must be a member' in msg:
        raise RuntimeError('VMware command failed: '+str(code)+' (private prompt answered: '+str(sent)+'). Check VMware state and authentication.')
    return msg.strip()

if __name__=='__main__' and sys.argv[1:]==['--console']:
    console_worker()

def query(password,module):
    try:
        return json.loads(cli(password,module,'query','-f','json'))
    except json.JSONDecodeError:
        raise RuntimeError('Unrecognized VMware '+module+' response') from None

def unique(info,name):
    matches=[r['uid'] for r in info['snapshots'] if r['displayName']==name]
    require(len(matches)==1 and type(matches[0])==int and matches[0]>0,'Expected exactly one '+name)
    require(sum(r['uid']==matches[0] for r in info['snapshots'])==1,'Ambiguous snapshot ID')
    return matches[0]

def profile(raw):
    fields={}
    for k,v in re.findall(r'(?im)^\s*([\w.:]+)\s*=\s*"([^"]*)"\s*$',raw):
        key=k.lower()
        if key.startswith(('ethernet','serial','sharedfolder','vtpm','usb.')):
            require(key not in fields,'Duplicate VM setting '+key)
            fields[key]=v
    expected={'ethernet0.startconnected':'FALSE','serial1.present':'TRUE','serial1.filetype':'pipe',
              'serial1.filename':r'\\.\pipe\exact3-win11-v1','serial1.startconnected':'TRUE',
              'serial1.pipe.endpoint':'server','serial1.trynorxloss':'TRUE','vtpm.present':'TRUE',
              'sharedfolder.maxnum':'0','usb.present':'FALSE','serial0.startconnected':'FALSE'}
    for k,v in expected.items():
        require(fields.get(k)==v,'Check guest setting '+k)
    require(not any(re.match(r'ethernet(?!0\.)\d+\.present$',k) and v.upper()!='FALSE'
                    for k,v in fields.items()),'Unexpected adapter')
    return {k:fields[k] for k in expected}

def cold(power):
    require(power.get('PowerState')=='off' and power.get('cleanShutdown') is True,
            'Require a normal Windows shutdown')
    require(not list(VM.glob('*.lck')) and not list(VM.glob('*.vmss')),'Close the guest tab and fully shut down first')
    return profile(VMX.read_text(encoding='utf-8'))

def restore_uid(info,record,discard):
    require(discard,'Restore discards guest changes. Supply --discard-guest-changes only with explicit permission.')
    uid=unique(info,AUTO)
    require(uid!=unique(info,BASE) and record.get('name')==AUTO and record.get('uid')==uid and
            record.get('clean_uid')==unique(info,BASE) and record.get('vm')==str(VMX),
            'Snapshot identity changed. Inspect Snapshot Manager.')
    return uid

def inventory(info):
    return {'current':info.get('currentUID'),'clean':unique(info,BASE),
            'automated':[r['uid'] for r in info['snapshots'] if r['displayName']==AUTO]}

def snapshot_action(a,runner,pw,log):
    if a.action=='restore': require(a.discard_guest_changes,'Restore requires --discard-guest-changes')
    power=query(pw,'Power')
    info=query(pw,'Snapshot')
    before=inventory(info)
    log.update(power=power['PowerState'],before=before)
    marker=runner.contained(runner.ROOT/'bin'/'automated-snapshot.json')
    if a.action=='snapshots':
        print('Power',log['power'],'snapshots',before)
        return
    if a.action=='snapshot':
        require(not before['automated'] and not marker.exists(),'01-automated already exists or is recorded')
        require(shutil.disk_usage(VM).free>=25<<30,'Low VM volume space')
        cold(power)
        cli(pw,'Snapshot','Take',AUTO)
        after=query(pw,'Snapshot')
        uid=unique(after,AUTO)
        require(after['currentUID']==uid and unique(after,BASE)==before['clean'],'Inspect new snapshot')
        record=dict(vm=str(VMX),name=AUTO,uid=uid,clean_uid=before['clean'],created=log['started'])
        with marker.open('x',encoding='utf8') as f:
            json.dump(record,f,indent=2)
    else:
        record=json.loads(marker.read_text())
        uid=restore_uid(info,record,a.discard_guest_changes)
        cold(power)
        cli(pw,'Snapshot','Revert',str(uid))
        after=query(pw,'Snapshot')
        require(restore_uid(after,record,True)==uid and after['currentUID']==uid,'Restore not confirmed')
    log['after']=inventory(after)
    cold(query(pw,'Power'))
    print('Verified',a.action,AUTO,uid,'powered off. Clean UID',before['clean'])

def manage(a,runner):
    import datetime, uuid
    def now():
        return datetime.datetime.now(datetime.timezone.utc)
    with runner.hold('vm-automation'):
        if a.action=='forget':
            if saved() is not None and not api.CredDeleteW(NAME,1,0):
                raise c.WinError(c.get_last_error())
            print('Removed the Exact3 VM unlock credential only')
            return
        trusted()
        if a.action=='enroll':
            require(sys.stdin.isatty(),'Run enrollment interactively in a private terminal')
            password=getpass.getpass('VMware VM unlock password: ')
            unique(query(password,'Snapshot'),BASE)
            remember(password)
            print('Stored verified VMware credential for this Windows account')
            return
        pw=saved()
        require(pw,'Run exact-win vm enroll first')
        dest=runner.contained(runner.ROOT/'evidence'/(now().strftime('%Y%m%dT%H%M%SZ-')+'vm-'+a.action+'-'+uuid.uuid4().hex[:8]))
        dest.mkdir()
        log=dict(action=a.action,status='incomplete',started=now().isoformat())
        runner.write(dest/'manifest.json',log)
        print('Evidence',dest,flush=True)
        try:
            if a.action=='start':
                start(pw,log)
            else:
                snapshot_action(a,runner,pw,log)
            log['status']='passed'
        except BaseException:
            log['status']='failed'
            raise
        finally:
            log['finished']=now().isoformat()
            runner.write(dest/'manifest.json',log)

def running():
    return 'exact3-win11-v1' in os.listdir(r'\\.\pipe') and (VM/'exact-win11.vmx.lck').exists()

def start(pw,log):
    profile(VMX.read_text(encoding='utf-8'))
    if running():
        log['already_running']=True
    else:
        power=query(pw,'Power')
        log['before']=power['PowerState']
        cold(power)
        launch(log)
        log['already_running']=False
    profile(VMX.read_text(encoding='utf-8'))
    log['pipe_visible']=True
    require(query(pw,'Power')['PowerState']=='on','VMware did not confirm power on')
    ready(log)

def power_on(password):
    # VMware's public vix.h defines Workstation=3, VM_ENCRYPTION_PASSWORD=7001,
    # JOB_RESULT_HANDLE=3010 and VMPOWEROP_LAUNCH_GUI=0x0200.
    dll=c.CDLL(str(CLI.with_name('vix.dll')))
    I,P,S,E=c.c_int,c.c_void_p,c.c_char_p,c.c_uint64
    def bind(name,ret,*args):
        fn=getattr(dll,name)
        fn.argtypes=args
        fn.restype=ret
        return fn
    connect=bind('VixHost_Connect',I,I,I,S,I,S,S,I,I,P,P)
    alloc=bind('VixPropertyList_AllocPropertyList',E,I,c.POINTER(I),I)
    open_vm=bind('VixHost_OpenVM',I,I,S,I,I,P,P)
    power=bind('VixVM_PowerOn',I,I,I,I,P,P)
    wait=bind('VixJob_Wait',E,I,I)
    release=bind('Vix_ReleaseHandle',None,I)
    disconnect=bind('VixHost_Disconnect',None,I)
    describe=bind('Vix_GetErrorText',S,E,S)
    def checked(error):
        if error:
            raise RuntimeError('VMware VIX '+str(error)+': '+(describe(error,None) or b'').decode(errors='replace'))
    def job(handle,output=True):
        require(handle,'VMware did not create a job')
        try:
            result=I()
            checked(wait(handle,3010,c.byref(result),I(0)) if output else wait(handle,0))
            if output: require(result.value,'VMware returned an empty handle')
            return result.value
        finally:
            release(handle)
    host=job(connect(-1,3,None,0,None,None,0,0,None,None))
    props=I()
    machine=0
    try:
        checked(alloc(host,c.byref(props),7001,S(password.encode('utf-8')),I(0)))
        machine=job(open_vm(host,str(VMX).encode(),0,props.value,None,None))
        job(power(machine,0x0200,0,None,None),False)
    finally:
        if machine: release(machine)
        if props.value: release(props.value)
        disconnect(host)

def launch(log):
    # Bound the native job to a separate worker. Never stop the VM if the API stalls.
    proc=subprocess.Popen([sys.executable,'-I','-B',__file__,'--power'],cwd=CLI.parent)
    try:
        until=time.monotonic()+90
        fallback=time.monotonic()+12
        while not running() and time.monotonic()<until:
            if proc.poll() not in (None,0):
                raise RuntimeError('VMware power job failed')
            if time.monotonic()>=fallback and (VM/'exact-win11.vmx.lck').exists():
                subprocess.Popen([CLI.with_name('vmware.exe'),'-x',VMX],cwd=CLI.parent,
                                 stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                log['requested_gui_power']=True
                fallback=until
            time.sleep(1)
        require(running(),'VMware has not exposed COM2. Check Workstation.')
        proc.wait(timeout=15)
        require(proc.returncode==0,'Check VMware power job status')
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()

def ready(log):
    # The guest Startup runner may not have opened COM2 until after Windows sign-in.
    print('Waiting for the test runner. Sign in to the standard account if Windows asks.',flush=True)
    deadline=time.monotonic()+150
    while time.monotonic()<deadline:
        result=subprocess.run([sys.executable,'-I','-B',__file__,'--probe'],capture_output=True,timeout=25)
        if result.returncode==0:
            log['probe']=json.loads(result.stdout)
            print('Guest ready. Windows build',log['probe']['build'])
            return
        require(result.returncode==3,'Guest probe failed. Check VM identity and runner configuration.')
        time.sleep(2)
    raise RuntimeError('VM powered on but the test runner did not respond. Check the guest login.')

def probe():
    import uuid
    sys.path.insert(0,str(Path(__file__).parent))
    import vm_bridge as bridge
    uid=uuid.uuid4().hex
    data=os.urandom(1024)
    try:
        client=bridge.Pipe(bridge.PIPE)
        with client.file:
            res=bridge.exchange(client,'bench',data,uid)
    except (TimeoutError,BrokenPipeError):
        sys.exit(3)
    bridge.validate(res,dict(id=uid,sha256=bridge.sha(data),suite='bench'))
    require(res['guest']['runtime']==[],'Unexpected runtime in guest')
    print(json.dumps(dict(build=res['guest']['build'],revision=res['guest']['revision'],id=uid)))

if __name__=='__main__' and sys.argv[1:]==['--power']:
    trusted()
    profile(VMX.read_text(encoding='utf-8'))
    require(not running() and not list(VM.glob('*.lck')),'VM already open')
    power_on(saved())
if __name__=='__main__' and sys.argv[1:]==['--probe']:
    probe()

def selftest():
    info=dict(snapshots=[dict(uid=1,displayName=BASE),dict(uid=2,displayName=AUTO)])
    record=dict(name=AUTO,uid=2,clean_uid=1,vm=str(VMX))
    require(restore_uid(info,record,True)==2,'Expected automated snapshot')
    raw=VMX.read_text(encoding='utf-8')
    profile(raw)
    def refused(fn,*args):
        try: fn(*args)
        except RuntimeError: return
        raise RuntimeError('Unsafe lifecycle input accepted')
    refused(restore_uid,info,record,False)
    for change in [dict(uid=1),dict(clean_uid=3),dict(vm='other'),dict(name=BASE)]:
        refused(restore_uid,info,{**record,**change},True)
    for rows in [info['snapshots'][:1],info['snapshots']+[dict(uid=3,displayName=AUTO)],
                 info['snapshots']+[dict(uid=2,displayName='other')]]:
        refused(restore_uid,dict(snapshots=rows),record,True)
    refused(profile,raw.replace('ethernet0.startConnected = "FALSE"','ethernet0.startConnected = "TRUE"'))
    refused(profile,raw+'\nethernet1.present = "TRUE"\n')
    refused(cold,dict(PowerState='on',cleanShutdown=True))
    refused(cold,dict(PowerState='off',cleanShutdown=False))
    print('PASS snapshot identity, discard authorization, offline profile and clean shutdown guards')
