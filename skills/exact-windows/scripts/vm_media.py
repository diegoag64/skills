"""Build the offline VM runner and its loopback-only test double."""
import hashlib, io, os, json, sys, subprocess, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path('F:/Code/.exact-dev')
VM = Path('E:/VMs/Exact3')
PIPE = 'exact3-win11-v1'
SYS = Path(os.environ['SystemRoot'])
EXE = ROOT/'bin/ExactLoop.exe'

def sign(message=None):
    # The host account's key is never copied to the VM.
    cmd = """$ErrorActionPreference='Stop'
$p=[Security.Cryptography.CspParameters]::new(24)
$p.KeyContainerName='Exact3-Offline-VM-v1'
$p.Flags=[Security.Cryptography.CspProviderFlags]::UseNonExportableKey
$k=[Security.Cryptography.RSACryptoServiceProvider]::new(2048,$p)
""" + ("$k.ToXmlString($false)" if message is None else
       "[Convert]::ToBase64String($k.SignData([Text.Encoding]::ASCII.GetBytes([Console]::ReadLine()),'SHA256'))")
    return subprocess.check_output([SYS/'System32/WindowsPowerShell/v1.0/powershell.exe','-NoProfile','-NonInteractive','-Command',cmd],
        text=True,input=(message or '')+'\n',timeout=12).strip()

def build():
    sys.path.insert(0,str(ROOT/'vm-iso-deps'))
    import pycdlib
    pub = sign()
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp)/'ExactGuest.cs'
        src.write_text((HERE/'ExactGuest.cs').read_text().replace('PUBLIC_KEY_XML',pub),encoding='utf-8')
        guest = Path(tmp)/'EXACTVM.EXE'
        for exe,options in [(guest,[]),(EXE,['/define:LOOPBACK'])]:
            subprocess.run([SYS/'Microsoft.NET/Framework64/v4.0.30319/csc.exe','/nologo','/optimize+','/platform:x64',
                '/r:System.Web.Extensions.dll','/out:'+str(exe),*options,src],check=True)
        files = {'EXACTVM.EXE':guest.read_bytes()}
    files['INSTALL.CMD'] = ('@echo off\nsetlocal\n'
        'set "dst=%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\\ExactVM.exe"\n'
        'if exist "%dst%" (echo Already installed. Run EXACTVM.EXE or sign in again. & pause & exit /b 1)\n'
        'copy /b "%~dp0EXACTVM.EXE" "%dst%" || (pause & exit /b 1)\n'
        'start "Exact3 offline" /min "%dst%"\n').replace('\n','\r\n').encode()
    iso=pycdlib.PyCdlib()
    iso.new(interchange_level=3,vol_ident="EXACT3_RUN")
    for name,b in files.items():
        iso.add_fp(io.BytesIO(b),len(b),iso_path="/"+name+";1")
    out=VM/'runner.iso'
    with out.open('xb') as f:
        iso.write_fp(f)
    iso.close()
    iso.open(str(out))
    for name,b in files.items():
        buf=io.BytesIO()
        iso.get_file_from_iso_fp(buf,iso_path="/"+name+";1")
        if buf.getvalue()!=b: raise ValueError('Disc verification')
    iso.close()
    manifest = {k:hashlib.sha256(v).hexdigest() for k,v in files.items()}
    manifest['iso']=hashlib.sha256(out.read_bytes()).hexdigest()
    manifest['public']=hashlib.sha256(pub.encode()).hexdigest()
    (ROOT/'bin/runner.json').write_text(json.dumps(manifest,indent=2))
    print(manifest)

if __name__=='__main__': build()
