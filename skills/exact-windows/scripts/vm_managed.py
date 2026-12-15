"""Qualify the full Windows Rust pack on a trusted LF checkout and offline guest."""
import hashlib, json, os, re, shutil, subprocess, sys, tarfile, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent/'managed'
HOST = 'x86_64-pc-windows-msvc'
WASM = 'wasm32-unknown-unknown'
PARTS = {'core':'core','managed-rust':'rust','web-bake':'bake'}

def check(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def stage(root):
    sysroot = Path(subprocess.check_output(['rustc','--print','sysroot'],text=True).strip())
    entries = {}
    for pattern in ['bin/rustc.exe','bin/cargo.exe','bin/rustc_driver*.dll',
                    f'lib/rustlib/{HOST}/bin/rust-lld.exe',f'lib/rustlib/{HOST}/lib/*',
                    f'lib/rustlib/{WASM}/lib/*']:
        matches = [p for p in sysroot.glob(pattern) if p.is_file() and p.suffix!='.pdb']
        check(matches,'Missing Rust component '+pattern)
        for src in matches:
            rel = 'rust/'+src.relative_to(sysroot).as_posix()
            dest = root/rel
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src,dest)
            entries[rel] = sha(dest.read_bytes())
    return entries

def unpack_inputs(work, record, expected):
    pub = work/'publish'
    files = {'boot':(pub/'exact-bootstrap.exe').read_bytes()}
    check(sha(files['boot'])==record['bootstrap_sha256'],'Bootstrap hash mismatch')
    seen = set()
    for name,key in PARTS.items():
        part = record if name=='core' else record['parts'][name]
        digest = part['hash']
        check(re.fullmatch('[0-9a-f]{64}',digest),'Bad archive name')
        archive = pub/(digest+'.tar.gz')
        check(archive.stat().st_size==part['archive_bytes']<=512*1024**2 and
              part['raw_bytes']<=512*1024**2,'Invalid archive bounds')
        files[key] = archive.read_bytes()
        check(sha(files[key])==digest,'Archive hash mismatch for '+name)
        if name=='core':
            continue
        with tarfile.open(archive) as tar:
            for item in tar:
                if item.name=='manifest.json':
                    continue
                if key=='bake' and not item.name.startswith('lib/rustlib/'):
                    continue
                rel = ('rust/' if key=='bake' else '')+item.name
                check(item.isfile() and rel in expected and rel not in seen,'Unexpected compiler file '+rel)
                check((key=='bake')==rel.startswith('rust/lib/rustlib/'+WASM+'/'),'Misplaced '+rel)
                check(sha(tar.extractfile(item).read())==expected[rel],'Changed '+rel)
                seen.add(rel)
                if key=='rust':
                    tar.extract(item,work/'native',filter='data')
    check(seen==set(expected),'Missing packed compiler input')
    return files

def validate(report,meta):
    check(report['commit']==meta['head'] and report['parts']==meta['parts'],'Different release')
    for name,key in PARTS.items():
        check(report['parts'][name][0]==meta[key],'Wrong archive pin')
    check(report['build']==report['derive']=='x64 COFF','Missing native object')
    builds = report['builds']
    cold = builds['cold']
    for phase in ('cold','warm','relocated','one','two'):
        check(builds[phase]==cold and cold['answer']==6,'Warm or relocated output changed')
    check(builds['edit']['answer']==1,'Edited answer mismatch')
    for key in ('wasm','html'):
        values = [cold[key],builds['edit'][key]]
        check(all(re.fullmatch('[0-9a-f]{64}',v) for v in values) and values[0]!=values[1],
              'Invalid or unchanged '+key)
    # Windows may refresh ChangeTime on different files on either machine.
    return {k:v for k,v in report.items() if k!='change_times'}

def guest(stdout,meta):
    data = json.loads(stdout)
    check(validate(data,meta)==meta['host_result'],'Host and guest publications differ')
    return data

def qualify(runner,tmp,meta,dispatch,refresh=False):
    import vm_pack_cache as cache
    root = Path.cwd().resolve()
    head = runner.revision('HEAD')
    tree = runner.git('rev-parse','HEAD^{tree}')
    check(not runner.git('status','--porcelain'),'Use a clean LF checkout')
    check(b'\r' not in (root/'web/src/route-links.js').read_bytes(),'Use an LF checkout')
    check(HOST in subprocess.check_output(['rustc','-vV'],text=True),'Use Rust x64 MSVC')
    meta.update(head=head,tree=tree,source='full managed Rust release with test catalog',
                rustc=subprocess.check_output(['rustc','--version'],text=True).strip())
    evidence=tmp.parent
    runner.write(evidence/'manifest.json',meta)
    env=os.environ.copy()
    for key in ('RUSTC','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','CARGO_TARGET_DIR','CARGO_ENCODED_RUSTFLAGS','RUSTFLAGS'):
        env.pop(key,None)
    env.update(CARGO_BUILD_JOBS='8',CC_x86_64_pc_windows_msvc=shutil.which('clang-cl') or 'clang-cl')
    def run(label,cmd,cwd=root,environment=env,timeout=1200):
        print(label,flush=True)
        log=evidence/(label+'.log')
        start=time.monotonic()
        with log.open('wb') as out:
            p=subprocess.run(cmd,cwd=cwd,env=environment,stdout=out,stderr=subprocess.STDOUT,timeout=timeout)
        check(p.returncode==0,'Failed '+label+' (see '+str(log)+')')
        meta.setdefault('preparation_s',{})[label]=round(time.monotonic()-start,3)
    with tempfile.TemporaryDirectory(prefix='exact-mr-',dir=Path.home()) as td:
        work=Path(td)
        pub=work/'publish'
        inputs=work/'prepared'
        expected=stage(inputs)
        slot, info = cache.lookup(runner,meta,expected,env,pub,refresh)
        runner.write(evidence/'manifest.json',meta)
        if info['status']!='hit':
            run('pack',[sys.executable,'-B','toolchain/pack.py',pub,'--managed-rust',inputs])
        record=json.loads((pub/'pack.json').read_bytes())
        check((record['commit'],record['tree'],record['target'])==(head,tree,HOST),'Wrong pack revision')
        shutil.copyfile(pub/'pack.json',evidence/'record.json')
        files=unpack_inputs(work,record,expected)
        meta.update(verified_files=len(expected),parts={name:[sha(files[key]),len(files[key])] for name,key in PARTS.items()})
        runner.write(evidence/'compiler-inputs.json',expected)
        run('native-link',[sys.executable,'-I','-B',HERE/'native.py',work/'native/rust',work/'host-check'])
        harness=work/'harness'
        src=harness/'src/bin'
        src.mkdir(parents=True)
        (harness/'Cargo.toml').write_text((HERE/'Cargo.in').read_text().replace('CHECKOUT',root.as_posix()))
        shutil.copyfile(root/'Cargo.lock',harness/'Cargo.lock')
        shutil.copyfile(HERE/'sign.rs',src/'sign.rs')
        static=dict(env,RUSTFLAGS='-C target-feature=+crt-static')
        import vm_signer
        exe=harness/'target'/HOST/'release'
        signer_slot, signer = vm_signer.prepare(runner,meta,harness,exe,run,static,HOST,refresh)
        runner.write(evidence/'manifest.json',meta)
        run('sign-and-check',[exe/'sign.exe',head],pub)
        for source in ('trust/catalog.txt','trust/targets.txt','trusted root.txt'):
            shutil.copyfile(pub/source,src/Path(source).name)
            shutil.copyfile(pub/source,evidence/Path(source).name)
        shutil.copyfile(pub/'pack.json',src/'record.json')
        for rel in ('app.contract','rust/src/lib.rs','app.rust.json'):
            (src/rel).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(root/'apps/web-fixture/data'/rel,src/rel)
        shutil.copyfile(HERE/'probe.rs',src/'probe.rs')
        vm_signer.probe(run,harness,exe,HOST)
        files['test']=(exe/'probe.exe').read_bytes()
        meta.update({key:sha(data) for key,data in files.items()})
        host=work/'check'
        boot=host/'Code/.exact-dev/cache/msvc'/HOST/'release/exact-bootstrap.exe'
        boot.parent.mkdir(parents=True)
        boot.write_bytes(files['boot'])
        for key in PARTS.values():
            (host/(key+'.bin')).write_bytes(files[key])
        print('Host: checking catalog, compiler, cache and six publications',flush=True)
        def run_host():
            with (evidence/'host.log').open('wb') as log:
                result=subprocess.run([exe/'probe.exe','host'],cwd=host,stderr=log,
                                      stdout=subprocess.PIPE,timeout=120)
            check(result.returncode==0,'Host probe failed. See host.log')
            return json.loads(result.stdout)

        native,result=parallel(run_host,lambda: dispatch(files),meta)
        meta['host_result']=validate(native,meta)
        runner.write(evidence/'host.json',native)
        check(head==runner.revision('HEAD') and not runner.git('status','--porcelain'),'Checkout changed')
        if info['status']!='hit':
            start=time.monotonic()
            record_bytes=(evidence/'record.json').read_bytes()
            check(record_bytes==(pub/'commits'/(head+'.json')).read_bytes(),'Pack records differ')
            cache.save(runner,slot,info['key'],evidence,record_bytes,files,PARTS)
            info['store_s']=round(time.monotonic()-start,3)
        if signer['status']!='hit':
            start=time.monotonic()
            vm_signer.save(runner,signer_slot,signer['key'],evidence,exe)
            signer['store_s']=round(time.monotonic()-start,3)
        signer['bytes']=signer_slot.stat().st_size
        info['bytes']=slot.stat().st_size
        return result

def parallel(host, dispatch, meta):
    from concurrent.futures import ThreadPoolExecutor

    def timed(call):
        start=time.monotonic()
        result=call()
        return result,start,time.monotonic()

    # Keep the VM, DVD restoration and manifest writes on the calling thread.
    with ThreadPoolExecutor(max_workers=1) as worker:
        pending=worker.submit(timed,host)
        guest_result,g0,g1=timed(dispatch)
        native,h0,h1=pending.result()
    meta['preparation_s']['host']=round(h1-h0,3)
    meta['parallel_s']=dict(dispatch=round(g1-g0,3),wall=round(max(g1,h1)-min(g0,h0),3),
                            overlap=round(max(0,min(h1,g1)-max(h0,g0)),3))
    return native,guest_result


def parallel_selftest():
    from threading import Event
    for failure in ('none','host','guest'):
        ready,started,done=Event(),Event(),Event()
        def host():
            ready.set()
            check(started.wait(5),'Guest did not overlap host')
            done.set()
            if failure=='host':
                raise RuntimeError('host')
            return 'native'
        def dispatch():
            check(ready.wait(5),'Host did not start')
            started.set()
            if failure=='guest':
                raise RuntimeError('guest')
            return 'guest'
        try:
            pair=parallel(host,dispatch,dict(preparation_s={}))
        except RuntimeError as e:
            check(failure!='none' and str(e)==failure,'Wrong failure')
        else:
            check(failure=='none' and pair==('native','guest'),'Lost qualification failure')
        check(done.is_set(),'Host outlived qualification')
    print('PASS concurrent host and guest, host and guest failures, worker cleanup')

def selftest():
    parallel_selftest()
    import copy
    parts={k:[sha(k.encode()),1] for k in PARTS}
    meta=dict(head='head',parts=parts,**{key:parts[name][0] for name,key in PARTS.items()})
    builds={k:dict(answer=6,wasm='a'*64,html='b'*64) for k in ('cold','warm','relocated','one','two')}
    builds['edit']=dict(answer=1,wasm='c'*64,html='d'*64)
    good=dict(commit='head',parts=parts,build='x64 COFF',derive='x64 COFF',builds=builds,change_times={})
    meta['host_result']=validate(good,meta)
    guest(json.dumps(good),meta)
    for change in ('pin','warm','edit','relocated','one','two','derive','commit','host'):
        bad=copy.deepcopy(good)
        if change=='pin':
            bad['parts']['managed-rust'][0]='0'*64
        elif change in ('derive','commit'):
            bad[change]='invalid'
        elif change=='host':
            bad['builds']['edit']['wasm']='e'*64
        else:
            bad['builds'][change]['html']='f'*64 if change!='edit' else 'b'*64
        try:
            guest(json.dumps(bad),meta)
        except ValueError:
            continue
        raise RuntimeError('Accepted changed '+change)
    print('PASS managed Rust rejects altered pins, objects, revisions and publication results')
