use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs,
    path::{Path, PathBuf},
    process::Command,
};
fn hash(b: &[u8]) -> String {
    format!("{:x}", Sha256::digest(b))
}
fn write(p: impl AsRef<Path>, data: impl AsRef<[u8]>) {
    fs::create_dir_all(p.as_ref().parent().unwrap()).unwrap();
    fs::write(p, data).unwrap();
}
fn main() {
    let root = std::env::current_dir().unwrap();
    let guest = std::env::args().nth(1).as_deref() != Some("host");
    let boot =
        root.join(r"Code\.exact-dev\cache\msvc\x86_64-pc-windows-msvc\release\exact-bootstrap.exe");
    let home = root.join("user");
    struct Cleanup(PathBuf);
    impl Drop for Cleanup {
        fn drop(&mut self) {
            if self.0.exists() {
                fs::remove_dir_all(&self.0).unwrap();
            }
        }
    }
    assert!(!home.exists());
    let _cleanup = Cleanup(home.clone());
    let origin = home.join("origin");
    let cache = home.join("cache");
    if guest {
        let u = PathBuf::from(std::env::var_os("USERPROFILE").unwrap());
        for name in [
            ".cargo/bin/cargo.exe",
            ".cargo/bin/rustc.exe",
            ".rustup/toolchains",
        ] {
            assert!(!u.join(name).exists(), "user Rust found");
        }
        for path in std::env::split_paths(&std::env::var_os("PATH").unwrap()) {
            for exe in ["rustc.exe", "cargo.exe"] {
                assert!(!path.join(exe).exists(), "Rust on guest PATH");
            }
        }
    }
    assert!(!home.exists());
    fs::create_dir_all(&origin).unwrap();
    let rec: Value = serde_json::from_slice(include_bytes!("record.json")).unwrap();
    let pin = rec["hash"].as_str().unwrap();
    assert_eq!(hash(&fs::read(&boot).unwrap()), rec["bootstrap_sha256"]);
    let inputs = |app: &Path| {
        write(app.join("app.contract"), include_bytes!("app.contract"));
        write(
            app.join("rust/src/lib.rs"),
            include_bytes!("rust/src/lib.rs"),
        );
        write(app.join("rust/Cargo.toml"),"[workspace]\n[package]\nname=\"web-fixture-rust-data\"\nversion=\"0.1.0\"\nedition=\"2021\"\n[lib]\ncrate-type=[\"cdylib\"]\n[dependencies]\nexact-logic-abi=\"0.1\"\nexact-data-seam=\"0.1\"\n");
        let mut config: Value = serde_json::from_slice(include_bytes!("app.rust.json")).unwrap();
        config["toolchain"] = json!(format!("sha256:{pin}"));
        write(app.join("app.json"), config.to_string());
    };
    write(
        origin
            .join("commits")
            .join(format!("{}.json", rec["commit"].as_str().unwrap())),
        include_bytes!("record.json"),
    );
    write(
        origin.join("trust/catalog.txt"),
        include_bytes!("catalog.txt"),
    );
    write(
        origin.join("trust/targets.txt"),
        include_bytes!("targets.txt"),
    );
    let anchor = home.join("trusted root.txt");
    write(&anchor, include_bytes!("trusted root.txt"));
    let cmd = || {
        let mut c = Command::new(&boot);
        c.current_dir(&home)
            .env_clear()
            .env("PATH", "")
            .env("SystemRoot", std::env::var_os("SystemRoot").unwrap())
            .env("TEMP", &home)
            .env("TMP", &home)
            .env("USERPROFILE", &home)
            .env("HOME", &home)
            .env("CARGO_HOME", home.join("cargo"))
            .env("RUSTUP_HOME", home.join("rustup"))
            .env("CARGO_NET_OFFLINE", "true")
            .env(
                "CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_LINKER",
                home.join("missing.exe"),
            );
        c
    };
    let list = cmd()
        .args(["--releases", "--airgapped-origin", "--json"])
        .arg(&origin)
        .arg(&anchor)
        .output()
        .unwrap();
    assert!(list.status.success(), "{list:?}");
    let cat: Value = serde_json::from_slice(&list.stdout).unwrap();
    let row = &cat["releases"][0];
    assert_eq!(row["core_sha256"], pin);
    let mut report = json!({"commit":rec["commit"],"parts":{}});
    for k in ["core", "managed-rust", "web-bake"] {
        let p = if k == "core" { &rec } else { &rec["parts"][k] };
        let h = p["hash"].as_str().unwrap();
        let size = p["archive_bytes"].as_u64().unwrap();
        if k != "core" {
            assert_eq!(row["parts"][k]["sha256"], h, "{row}");
            assert_eq!(row["parts"][k]["archive_bytes"], size);
        }
        let local = match k {
            "core" => "core.bin",
            "managed-rust" => "rust.bin",
            "web-bake" => "bake.bin",
            _ => unreachable!(),
        };
        let source = root.join(local);
        assert_eq!(source.metadata().unwrap().len(), size);
        let mut digest = Sha256::new();
        std::io::copy(&mut fs::File::open(&source).unwrap(), &mut digest).unwrap();
        assert_eq!(format!("{:x}", digest.finalize()), h);
        fs::rename(source, origin.join(format!("{h}.tar.gz"))).unwrap();
        report["parts"][k] = json!([h, size]);
    }
    let modules = |app: &Path| {
        fs::read_dir(app.join(".exact/web-bake/wasm32-unknown-unknown/release"))
            .unwrap()
            .map(|e| e.unwrap().path())
            .filter(|p| {
                p.extension().is_some_and(|v| v == "wasm")
                    && p.file_name()
                        .unwrap()
                        .to_string_lossy()
                        .starts_with("exact_bake_")
            })
            .collect::<Vec<_>>()
    };
    let build = |name: &str, phase: &str| {
        let before = if phase == "edit" {
            modules(&home.join(name))
        } else {
            vec![]
        };
        let app = home.join(name);
        let out = home.join(phase);
        let cold = phase == "cold";
        let o = cmd()
            .arg(&app)
            .arg(&origin)
            .arg(&cache)
            .args(["--airgapped-origin", "--", "--static-web", "build"])
            .arg(&app)
            .arg("--out")
            .arg(&out)
            .arg("--json")
            .output()
            .unwrap();
        let err = String::from_utf8_lossy(&o.stderr);
        let stdout = String::from_utf8_lossy(&o.stdout);
        if !guest {
            eprintln!("{phase} {err}");
        }
        assert!(
            o.status.success(),
            "{phase} {:?} {:.620} {:.410}",
            o.status.code(),
            stdout,
            err
        );
        let r: Value = serde_json::from_slice(&o.stdout).unwrap();
        assert_eq!(r["exit_code"], 0);
        for k in ["core", "managed-rust", "web-bake"] {
            let p = if k == "core" { &rec } else { &rec["parts"][k] };
            let n = if cold {
                p["archive_bytes"].as_u64().unwrap()
            } else {
                0
            };
            let expected = if k == "core" {
                format!("toolchain: fetched_bytes={n}")
            } else {
                format!("toolchain: part={k} fetched_bytes={n} ")
            };
            assert!(
                err.lines()
                    .any(|l| l == expected || k != "core" && l.starts_with(&expected)),
                "{phase} {err}"
            );
        }
        let html = fs::read_to_string(out.join("answer/index.html")).unwrap();
        let answer = if phase == "edit" { 1 } else { 6 };
        assert!(
            html.contains(&format!("data-testid=\"data-answer\">{answer}</div>")),
            "{phase} answer"
        );
        let wasm: Vec<_> = modules(&app)
            .into_iter()
            .filter(|p| !before.contains(p))
            .collect();
        assert_eq!(wasm.len(), 1, "{phase}");
        let w = &wasm[0];
        let bytes = fs::read(w).unwrap();
        assert!(bytes.starts_with(b"\0asm"));
        (
            json!({"wasm":hash(&bytes),"html":hash(html.as_bytes()),"answer":answer}),
            w.metadata().unwrap().modified().unwrap(),
        )
    };
    let initial = "letter counts";
    inputs(&home.join(initial));
    assert!(!cache.exists());
    let (cold, time) = build(initial, "cold");
    let stamps = || {
        let mut map = BTreeMap::new();
        for (name, p) in rec["parts"].as_object().unwrap() {
            let dir = cache.join(p["hash"].as_str().unwrap());
            if !matches!(name.as_str(), "managed-rust" | "web-bake") {
                assert!(!dir.exists());
                continue;
            }
            let exe = dir.join(if name == "managed-rust" {
                "rust/bin/rustc.exe"
            } else {
                "libexec/exact-web-bake.exe"
            });
            map.insert(
                name.clone(),
                (
                    fs::metadata(exe).unwrap().modified().unwrap(),
                    serde_json::from_slice::<Value>(&fs::read(dir.join(".complete.json")).unwrap())
                        .unwrap(),
                ),
            );
        }
        map
    };
    let installed = stamps();
    let compiler = cache
        .join(rec["parts"]["managed-rust"]["hash"].as_str().unwrap())
        .join("rust");
    let eval = cache.join(rec["parts"]["web-bake"]["hash"].as_str().unwrap());
    assert!(!compiler.join("lib/rustlib/wasm32-unknown-unknown").exists());
    assert!(eval.join("lib/rustlib/wasm32-unknown-unknown/lib").is_dir());
    for (name,src,kind) in [("build","fn main(){println!(\"cargo:rustc-cfg=probe\");}","bin"),("derive","extern crate proc_macro; #[proc_macro] pub fn echo(x: proc_macro::TokenStream)->proc_macro::TokenStream{x}","proc-macro")]{
 let source=home.join(format!("{name}.rs"));write(&source,src);
 let obj=home.join(format!("{name}.obj"));
 let result=Command::new(compiler.join("bin/rustc.exe")).env_clear().env("SystemRoot",std::env::var_os("SystemRoot").unwrap()).env("PATH","").env("TEMP",&home).env("TMP",&home).args(["--crate-type",kind,"--emit=obj"]).arg(&source).arg("-o").arg(&obj).output().unwrap();
 assert!(result.status.success(),"{name}: {}",String::from_utf8_lossy(&result.stderr));
 assert!(fs::read(obj).unwrap().starts_with(&[0x64,0x86]));
 report[name]=json!("x64 COFF");
 }
    let (warm, t) = build(initial, "warm");
    assert_eq!(time, t);
    assert_eq!(cold, warm);
    let moved = "moved app";
    inputs(&home.join(moved));
    let (relocated, _) = build(moved, "relocated");
    assert_eq!(cold["wasm"], relocated["wasm"]);
    let src = home.join(moved).join("rust/src/lib.rs");
    let s = fs::read_to_string(&src).unwrap();
    assert!(s.contains("count(args, 97)"));
    write(src, s.replace("count(args, 97)", "count(args, 98)"));
    let (edit, _) = build(moved, "edit");
    assert_ne!(edit["wasm"], cold["wasm"]);
    for name in ["one", "two"] {
        inputs(&home.join(name));
    }
    let barrier = std::sync::Barrier::new(2);
    let parallel = |name, phase| {
        barrier.wait();
        build(name, phase).0
    };
    let (a, b) = std::thread::scope(|scope| {
        let task = scope.spawn(|| parallel("one", "first"));
        let second = parallel("two", "second");
        (task.join().unwrap(), second)
    });
    assert_eq!(a, b);
    assert_eq!(a["wasm"], cold["wasm"]);
    let mut after = stamps();
    let mut changes = json!({});
    for (name, (_, original)) in &installed {
        let current = &mut after.get_mut(name).unwrap().1;
        let mut n = 0;
        for (file, stamp) in current["files"].as_object_mut().unwrap() {
            let prev = &original["files"][file]["changed"];
            if &stamp["changed"] != prev {
                n += 1;
                stamp["changed"] = prev.clone();
            }
        }
        changes[name] = json!(n);
    }
    assert!(
        installed == after,
        "identity, modification time or manifest metadata changed"
    );
    report["change_times"] = changes;
    report["builds"] =
        json!({"cold":cold,"warm":warm,"relocated":relocated,"edit":edit,"one":a,"two":b});
    println!("{report}");
}
