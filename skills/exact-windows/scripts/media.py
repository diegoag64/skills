"""Package the two release-mode upstream Windows fixture tests without a checkout in the guest."""
from pathlib import Path
import hashlib, io, json, re, sys
root = Path("F:/Code/.exact-dev")
sys.path.insert(0, str(root/"vm-iso-deps"))
import pycdlib
evidence = Path(sys.argv[1]).resolve()
if evidence.parent != root/"evidence":
    raise SystemExit("Use an Exact3 evidence folder")
m = json.loads((evidence/"manifest.json").read_text())
log = (evidence/"output.log").read_bytes()
if m["status"] != "passed" or hashlib.sha256(log).hexdigest() != m["output.log"] or b"2 passed; 0 failed" not in log:
    raise SystemExit("Check the native fixture run first")
target = root/"cache/msvc/release"
test = Path(re.search(rb"Running tests[\\/]windows_cache.rs \((.+?\.exe)\)", log)[1].decode()).resolve()
if not test.is_relative_to(target) or not re.fullmatch(r"windows_cache-[a-f0-9]+\.exe",test.name):
    raise SystemExit("Unexpected fixture path")
boot = target/"exact-bootstrap.exe"
data = {"BOOT.EXE":boot.read_bytes(),"TEST.EXE":test.read_bytes(),"RUN.PS1":Path(__file__).with_name("guest.ps1").read_bytes()}
if str(boot).encode() not in data["TEST.EXE"]:
    raise SystemExit("Unexpected embedded bootstrap path")
record = dict(head=m["head"],tree=m["tree"],files={k:hashlib.sha256(v).hexdigest() for k,v in data.items()})
data["BUILD.JSON"] = json.dumps(record).encode()
iso = pycdlib.PyCdlib()
iso.new(interchange_level=3,vol_ident="EXACT3_TEST")
for name,b in data.items():
    iso.add_fp(io.BytesIO(b),len(b),iso_path="/"+name+";1")
out = Path("E:/VMs/Exact3/fixture.iso")
with out.open("xb") as f:
    iso.write_fp(f)
iso.close()
iso.open(str(out))
for name,b in data.items():
    buf = io.BytesIO()
    iso.get_file_from_iso_fp(buf,iso_path="/"+name+";1")
    if buf.getvalue()!=b:
        raise SystemExit("Disc verification failed")
iso.close()
record["iso_sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
(evidence/"fixture.json").write_text(json.dumps(record,indent=2))
print(record)
