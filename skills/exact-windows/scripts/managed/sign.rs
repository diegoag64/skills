#![cfg(all(windows, target_arch = "x86_64"))]

use exact_toolchain::{
    catalog::{build_signed_catalog, VerifiedCatalog, PAGE_LIMIT},
    cohort::{CatalogReleasePin, CatalogReleaseStatus},
    release::unix_time,
    Pack, Packed, TARGET,
};
use exact_trust::{
    encode_envelope, key_id, serialize_root, serialize_targets, sha256_bytes, sha256_hex,
    FreshnessPolicy, PublicKeyEntry, RoleKeys, RootMetadata, SignatureEntry, TargetsMetadata,
};
use ring::signature::{Ed25519KeyPair, KeyPair};
use std::{collections::BTreeMap, fs, path::Path, process::Command};

fn launcher(home: &Path) -> Command {
    let mut cmd = Command::new(home.join("exact-bootstrap.exe"));
    cmd.current_dir(home)
        .env_clear()
        .env("SystemRoot", std::env::var_os("SystemRoot").unwrap())
        .env("USERPROFILE", home)
        .env("TEMP", home)
        .env("TMP", home)
        .env("PATH", "");
    cmd
}

fn role(key: &Ed25519KeyPair) -> RoleKeys {
    let public_key = key.public_key().as_ref().try_into().unwrap();
    RoleKeys {
        threshold: 1,
        keys: vec![PublicKeyEntry {
            key_id: key_id(&public_key),
            public_key,
        }],
    }
}

fn signed(payload: String, key: &Ed25519KeyPair) -> String {
    encode_envelope(
        &payload,
        &[SignatureEntry {
            key_id: key_id(key.public_key().as_ref().try_into().unwrap()),
            signature: key.sign(payload.as_bytes()).as_ref().try_into().unwrap(),
        }],
    )
}

fn signed_pin(home: &Path, pack: &Pack, packed: &Packed) -> String {
    let root_key = Ed25519KeyPair::from_seed_unchecked(&[1; 32]).unwrap();
    let targets_key = Ed25519KeyPair::from_seed_unchecked(&[2; 32]).unwrap();
    let now = unix_time().unwrap();
    let root = RootMetadata {
        domain: "exact.example".into(),
        channel: "beta".into(),
        version: 1,
        issued_at: now - 60,
        expires_at: now + 7200,
        freshness: FreshnessPolicy::SignedHead { max_age_secs: 3600 },
        max_targets_validity: 3600,
        root: role(&root_key),
        targets: role(&targets_key),
        timestamp: RoleKeys {
            threshold: 0,
            keys: vec![],
        },
    };
    let anchor = home.join("trusted root.txt");
    fs::write(&anchor, signed(serialize_root(&root), &root_key)).unwrap();
    let record = fs::read(home.join("commits").join(format!("{}.json", pack.commit))).unwrap();
    let v: serde_json::Value = serde_json::from_slice(&record).unwrap();
    let archive = fs::read(pack.origin.join(format!("{}.tar.gz", packed.hash))).unwrap();
    let targets = TargetsMetadata {
        domain: root.domain.clone(),
        channel: root.channel.clone(),
        sequence: 1,
        issued_at: now,
        expires_at: now + 3600,
        target: TARGET.into(),
        commit: pack.commit.clone(),
        manifest_sha256: sha256_bytes(&record),
        manifest_bytes: record.len() as u64,
        core_sha256: Some(sha256_bytes(&archive)),
        qualification_sha256: None,
    };
    let targets = signed(serialize_targets(&targets), &targets_key);
    let row = CatalogReleasePin {
        sequence: 1,
        signed_at: now,
        commit: pack.commit.clone(),
        version: None,
        status: CatalogReleaseStatus::Active,
        record_sha256: sha256_hex(&record),
        core_sha256: packed.hash.clone(),
        core_bytes: packed.archive_bytes,
        parts: v["parts"]
            .as_object()
            .unwrap()
            .iter()
            .map(|(name, p)| {
                (
                    name.clone(),
                    exact_toolchain::cohort::CatalogPartPin {
                        sha256: p["hash"].as_str().unwrap().to_owned(),
                        archive_bytes: p["archive_bytes"].as_u64().unwrap(),
                    },
                )
            })
            .collect(),
    };
    let catalog = build_signed_catalog(
        std::slice::from_ref(&row),
        &root,
        targets.as_bytes(),
        &[&targets_key],
    )
    .unwrap();
    let trust = pack.origin.join("trust");
    fs::create_dir_all(&trust).unwrap();
    fs::write(trust.join("targets.txt"), targets).unwrap();
    let list = || {
        launcher(home)
            .args(["--releases", "--airgapped-origin", "--json"])
            .arg(&pack.origin)
            .arg(&anchor)
            .output()
            .unwrap()
    };
    let path = trust.join("catalog.txt");
    let mut invalid =
        exact_trust::parse_envelope(&catalog.head_bytes, "catalog", PAGE_LIMIT).unwrap();
    invalid.signatures[0].signature[0] ^= 1;
    fs::write(&path, encode_envelope(invalid.payload, &invalid.signatures)).unwrap();
    let refused = list();
    assert_eq!(refused.status.code(), Some(3));
    assert!(refused.stdout.is_empty());
    let reason = String::from_utf8_lossy(&refused.stderr);
    assert!(
        reason.starts_with("toolchain.trust-refused:")
            && reason.contains("catalog signature threshold"),
        "{reason}"
    );
    fs::write(&path, catalog.head_bytes).unwrap();
    let output = list();
    assert!(output.status.success(), "{output:?}");
    let verified: VerifiedCatalog = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(verified.target, TARGET);
    assert_eq!(verified.releases, [row]);
    verified.releases[0].core_sha256.clone()
}

fn main() {
    let home = std::env::current_dir().unwrap();
    let commit = std::env::args().nth(1).unwrap();
    let v: serde_json::Value = serde_json::from_slice(
        &fs::read(home.join("commits").join(format!("{commit}.json"))).unwrap(),
    )
    .unwrap();
    let packed = Packed {
        hash: v["hash"].as_str().unwrap().into(),
        raw_bytes: 0,
        archive_bytes: v["archive_bytes"].as_u64().unwrap(),
        files: BTreeMap::new(),
    };
    let pack = Pack {
        target: TARGET.into(),
        commit,
        origin: home.clone(),
        directory: home.clone(),
    };
    println!("{}", signed_pin(&home, &pack, &packed));
}
