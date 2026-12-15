from pathlib import Path
import subprocess,os,sys
rust=Path(sys.argv[1]).resolve()
src=Path(sys.argv[2]).resolve()
src.mkdir()
for path,data in {
'Cargo.toml':'''[workspace]
[package]
name="host-check"
edition="2021"
version="0.1.0"
[dependencies]
macro-check={path="macro"}
''',
'build.rs':'fn main(){println!("cargo:rustc-env=HOST_TEST=qualified");}',
'src/main.rs':'fn main(){println!("{}",macro_check::echo!(env!("HOST_TEST")));}',
'macro/Cargo.toml':'''[package]
name="macro-check"
edition="2021"
version="0.1.0"
[lib]
proc-macro=true
''',
'macro/src/lib.rs':'extern crate proc_macro; #[proc_macro] pub fn echo(x: proc_macro::TokenStream)->proc_macro::TokenStream{x}',
}.items():
 p=src/path
 p.parent.mkdir(exist_ok=True)
 p.write_text(data)
env={k:os.environ[k] for k in ('SystemRoot','TEMP','TMP','USERPROFILE','ProgramFiles','ProgramFiles(x86)','ProgramData')}
env.update(PATH=str(rust/'bin'),CARGO_HOME=str(src/'cargo'),RUSTC=str(rust/'bin/rustc.exe'))
subprocess.run([rust/'bin/cargo.exe','build','--offline','--verbose'],cwd=src,env=env,check=True)
if subprocess.check_output([src/'target/debug/host-check.exe'],env=env).strip()!=b'qualified':
    raise RuntimeError("Host build script or macro output mismatch")
print("PASS host build.rs + proc macro linked and executed with installed MSVC and SDK")