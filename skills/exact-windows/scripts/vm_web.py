"""Package a fixed web qualification executable for the existing signed two-file transport."""
import gzip, hashlib, io, json, os, re, struct, subprocess, sys, tarfile, types
from pathlib import Path

HERE=Path(__file__).resolve().parent
TARGET='x86_64-pc-windows-msvc'

def check(ok,msg):
    if not ok: raise ValueError(msg)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def sources(head):
    output=subprocess.check_output(['git','archive','--format=tar',head,'apps/hello','apps/shop'])
    files={}
    with tarfile.open(fileobj=io.BytesIO(output)) as archive:
        for item in archive:
            name=item.name.removeprefix('apps/')
            if not name.endswith(('.contract','.json')): continue
            check(item.isfile() and re.fullmatch(r'(hello|shop)/(data/)?[A-Za-z0-9_-]+\.(contract|json)',name),'Unexpected web fixture path')
            files[name]=archive.extractfile(item).read()
    for app in ('hello','shop'):
        for leaf in ('app.contract','app.json'):
            check(app+'/'+leaf in files,'Missing app source')
    return files

def compile_test(folder,cli,files):
    resource=folder/'web.gz'
    with resource.open('wb') as raw, gzip.GzipFile(filename='',fileobj=raw,mode='wb',compresslevel=6,mtime=0) as f:
        f.write(struct.pack('<I',1+len(files)))
        for name,b in [('exact.exe',cli),*sorted(files.items())]:
            f.write(struct.pack('<II',len(name),len(b)))
            f.write(name.encode('ascii'))
            f.write(b)
    exe=folder/'web_fixture.exe'
    compiler=Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([compiler,'/nologo','/platform:x64','/optimize+','/r:System.Web.Extensions.dll',
        '/out:'+str(exe),'/resource:'+str(resource)+',web',HERE/'ExactWebFixture.cs'],check=True,timeout=40)
    check(exe.stat().st_size<=32*1024*1024,'Web test executable too large')
    return exe

def validate(text,meta,*,native=False):
    result=json.loads(text)
    check(result['suite']=='web-v1' and result['cli']==meta['cli'],'Web CLI mismatch')
    for app in ('hello','shop'):
        row=result[app]
        check(re.fullmatch('[a-f0-9]{64}',row['index']),'Static page digest missing')
        if not native:
            check(app in meta.get('native_pages',{}),'Missing native page digest')
            check(row['index']==meta['native_pages'][app],app+' guest/host static index mismatch')
        live=row['live']
        check(0<live['port']<=65535 and live['home']==200,app+' dev server response')
        if app=='hello': check(live['rebuilt'] is True,'Missing Hello live rebuild')
        else: check(live['cart']==200,'Missing Shop cart')
    return result

def prepare(a,runner,tmp,meta):
    if a.replay:
        check(a.replay=='msvc-crt','Web replay requires the msvc-crt evidence')
        folder=runner.contained(runner.ROOT/'evidence'/a.replay)
        info=json.loads((folder/'fixture.json').read_text())
        head=runner.revision(info['head'])
        tree=runner.git('rev-parse',head+'^{tree}')
        check(tree==info['tree'],'Replay tree mismatch')
        cli=(folder/'exact.exe').read_bytes()
        boot=(folder/'after.exe').read_bytes()
        check(sha(cli)==info['files']['EXACT.EXE'] and sha(boot)==info['files']['BOOT.EXE'],'Saved executable mismatch')
        meta.update(source='saved msvc-crt')
    else:
        head=runner.revision('HEAD')
        tree=runner.git('rev-parse','HEAD^{tree}')
        cmd=[sys.executable,'-I','-B',str(HERE/'vm_web.py'),str(tmp)]
        opts=types.SimpleNamespace(action='run',base=head,stack=[],lane='msvc',label='vm-web-native',
            scope='Web fixture release CLI and bootstrap with explicit static MSVC flags.',argv=cmd)
        status=runner.run(opts)
        meta['native_evidence']=opts.evidence.name
        check(status==0,'Web fixture build failed. See vm-web-native evidence.')
        check(head==runner.revision('HEAD') and not runner.git('status','--porcelain'),'Checkout changed')
        cli=(tmp/'exact.exe').read_bytes()
        boot=(tmp/'exact-bootstrap.exe').read_bytes()
        meta.update(source='local static MSVC web fixture')
    files=sources(head)
    meta.update(head=head,tree=tree,cli=sha(cli),boot=sha(boot),apps={k:sha(b) for k,b in files.items()},
                harness=sha((HERE/'ExactWebFixture.cs').read_bytes()))
    exe=compile_test(tmp,cli,files)
    print('Checking Hello and Shop publication and live HTTP on host',flush=True)
    result=subprocess.run([exe,'--test-threads=1'],cwd=tmp,capture_output=True,timeout=90)
    check(result.returncode==0,'Host web fixture: '+ascii(result.stderr.decode(errors='replace')[:1000]))
    native=validate(result.stdout,meta,native=True)
    meta['native_pages']={app:native[app]['index'] for app in ('hello','shop')}
    runner.write(tmp.parent/'native-web.json',native)
    test=exe.read_bytes()
    meta['test']=sha(test)
    return boot,test

def build(folder):
    env=dict(os.environ,CARGO_TARGET_DIR=str(folder/'cargo'),RUSTFLAGS='-Ctarget-feature=+crt-static',CARGO_BUILD_JOBS='8')
    cmd=['cargo','build','--locked','--release','--target',TARGET,'-p','exact-cli','--bin','exact',
         '-p','exact-toolchain','--bin','exact-bootstrap']
    print(cmd,env['RUSTFLAGS'],flush=True)
    with subprocess.Popen(cmd,env=env) as p:
        try: status=p.wait(timeout=1800)
        except BaseException:
            if p.poll() is None:
                subprocess.run([Path(os.environ['SystemRoot'])/'System32/taskkill.exe','/PID',str(p.pid),'/T','/F'],timeout=10)
            raise
    check(status==0,'Cargo build failed')
    for name in ('exact.exe','exact-bootstrap.exe'):
        (folder/'cargo'/TARGET/'release'/name).replace(folder/name)


def selftest():
    from copy import deepcopy
    meta=dict(cli='a'*64,native_pages={'hello':'b'*64,'shop':'c'*64})
    good=dict(suite='web-v1',cli=meta['cli'])
    for app in ('hello','shop'):
        good[app]=dict(index=meta['native_pages'][app],live=dict(home=200,port=1234,cart=200 if app=='shop' else 0,rebuilt=app=='hello'))
    validate(json.dumps(good),meta)
    try:
        validate(json.dumps(good),dict(cli=meta['cli']))
    except ValueError:
        pass
    else:
        raise RuntimeError('Accepted missing native comparison')
    for path,value in [('suite','other'),('cli','d'*64),('hello.index','c'*64),('shop.index','b'*64),
                       ('hello.live.rebuilt',False),('hello.live.home',500),('shop.live.port',0),
                       ('shop.live.home',302),('shop.live.cart',404)]:
        altered=deepcopy(good)
        fields=path.split('.')
        item=altered
        for key in fields[:-1]:
            item=item[key]
        item[fields[-1]]=value
        try:
            validate(json.dumps(altered),meta)
        except ValueError:
            continue
        raise RuntimeError('Accepted altered web result '+path)
    print('PASS web fixture rejects nine incorrect CLI, static and HTTP results')

if __name__=='__main__':
    build(Path(sys.argv[1]))
