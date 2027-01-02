//! The newest Afterglow, from the public list that the Wii itself uses. The list is signed, and every file is checked.
use crate::files::{put, say};
use crate::job::{Progress, Result};
use base64::Engine;
use p256::ecdsa::signature::Verifier;
use sha2::{Digest, Sha256};
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::time::Duration;

const BASE: &str = "https://raw.githubusercontent.com/AlexGosse/Afterglow/updates/";
/// The same as GH_KEY in nintendont/start-menu.patch.
const KEY: [u8; 65] = [
    0x04, 0x29, 0xec, 0xe9, 0xc8, 0xa5, 0x21, 0x22, 0x0c, 0x17, 0x40, 0x04, 0x65, 0x2f, 0xea, 0x8a, 0xd6, 0x28, 0x12, 0x3f, 0x2e, 0x39,
    0x9f, 0xf8, 0x0e, 0xa7, 0xe4, 0x3d, 0xfe, 0x99, 0x39, 0xb5, 0xb5, 0x0a, 0x68, 0x57, 0x76, 0x56, 0xfa, 0xa2, 0x4a, 0x16, 0x39, 0x1f,
    0xff, 0x60, 0xfa, 0xaa, 0x18, 0x04, 0x93, 0x4b, 0x95, 0x0d, 0x1e, 0x76, 0xa5, 0xed, 0xd8, 0xec, 0xb3, 0x09, 0x08, 0x69, 0xbd,
];

#[derive(Debug, Clone, PartialEq)]
pub struct Item {
    pub size: u64,
    pub sha: String,
    pub name: String,
    /// on the card, without a slash at the start
    pub path: String,
}

#[derive(Debug, Clone, PartialEq)]
pub struct List {
    pub update: String,
    pub files: Vec<Item>,
}

impl List {
    pub fn size(&self) -> u64 {
        self.files.iter().map(|f| f.size).sum()
    }
}

pub fn read_list(data: &[u8]) -> Result<List> {
    read_list_with(data, &KEY)
}

fn read_list_with(data: &[u8], key: &[u8]) -> Result<List> {
    let bad = || "The list of Afterglow's files isn't genuine or was damaged on the way, so nothing was installed.".to_string();
    let at = data.windows(6).rposition(|w| w == b"\nsign ").ok_or_else(bad)? + 1;
    let (body, sign) = data.split_at(at);
    let sign = std::str::from_utf8(&sign[5..]).map_err(|_| bad())?.trim();
    let sign = base64::engine::general_purpose::STANDARD.decode(sign).map_err(|_| bad())?;
    let sign = p256::ecdsa::DerSignature::try_from(&sign[..]).map_err(|_| bad())?;
    let key = p256::ecdsa::VerifyingKey::from_sec1_bytes(key).map_err(|_| bad())?;
    key.verify(body, &sign).map_err(|_| bad())?;

    let text = std::str::from_utf8(body).map_err(|_| bad())?;
    let mut lines = text.lines();
    if lines.next() != Some("AFTERGLOW 1") {
        return Err("This installer is too old for the newest Afterglow. Please download the installer again.".into());
    }
    let mut list = List { update: String::new(), files: vec![] };
    for l in lines {
        if let Some(n) = l.strip_prefix("update ") {
            list.update = n.into();
        } else if let Some(f) = l.strip_prefix("file ") {
            let mut w = f.splitn(4, ' ');
            let (Some(size), Some(sha), Some(name), Some(path)) = (w.next(), w.next(), w.next(), w.next()) else { return Err(bad()) };
            let path = path.strip_prefix('/').ok_or_else(bad)?;
            let inside = ["apps/", "menu_apps/", "wiiflow/"].iter().any(|d| path.starts_with(d));
            if !inside || path.split('/').any(|p| p.is_empty() || p == "." || p == "..") || path.contains([':', '\\']) || !plain(name) {
                return Err(bad());
            }
            list.files.push(Item { size: size.parse().map_err(|_| bad())?, sha: sha.into(), name: name.into(), path: path.into() });
        }
    }
    let number = !list.update.is_empty() && list.update.bytes().all(|c| c.is_ascii_digit() || c == b'.');
    if !number || !list.files.iter().any(|f| f.path == "apps/wiiflow/boot.dol") || list.size() > 200 << 20 {
        return Err(bad());
    }
    Ok(list)
}

fn plain(name: &str) -> bool {
    !name.starts_with('.') && name.bytes().all(|c| c.is_ascii_alphanumeric() || b"-_.".contains(&c))
}

/* ------------------------------------------------------------ the network */
pub fn get(url: &str, most: u64, p: &Progress, count: bool) -> Result<Vec<u8>> {
    let mut last = String::new();
    for n in 0..3 {
        p.check()?;
        if n > 0 {
            std::thread::sleep(Duration::from_secs(n * 2));
        }
        let mut got = 0;
        match get_once(url, most, p, count, &mut got) {
            Ok(d) => return Ok(d),
            Err(e) if e == crate::job::STOPPED => return Err(e),
            Err(e) => last = e,
        }
        if count {
            p.add(0u64.wrapping_sub(got));
        }
    }
    let host = url.split('/').nth(2).unwrap_or(url);
    Err(format!("Could not download from {host}. Check your internet connection and try again. ({last})"))
}

/// For a picture that may not exist: once, and without a word.
pub fn get_if_there(url: &str, most: u64, p: &Progress) -> Option<Vec<u8>> {
    get_once(url, most, p, false, &mut 0).ok()
}

fn get_once(url: &str, most: u64, p: &Progress, count: bool, got: &mut u64) -> Result<Vec<u8>> {
    let tls = ureq::tls::TlsConfig::builder().root_certs(ureq::tls::RootCerts::PlatformVerifier).build();
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .tls_config(tls)
        .https_only(!cfg!(test))
        .timeout_connect(Some(Duration::from_secs(20)))
        .timeout_recv_response(Some(Duration::from_secs(30)))
        .timeout_global(Some(Duration::from_secs(900)))
        .user_agent("afterglow-installer")
        .build()
        .into();
    let mut answer = agent.get(url).call().map_err(|e| e.to_string())?;
    let mut r = answer.body_mut().as_reader();
    let mut data = vec![];
    let mut piece = vec![0; 1 << 16];
    loop {
        p.check()?;
        let n = r.read(&mut piece).map_err(|e| e.to_string())?;
        if n == 0 {
            return Ok(data);
        }
        data.extend_from_slice(&piece[..n]);
        if data.len() as u64 > most {
            return Err("the file is bigger than it should be".into());
        }
        if count {
            p.add(n as u64);
            *got += n as u64;
        }
    }
}

pub fn sha(data: &[u8]) -> String {
    Sha256::digest(data).iter().map(|b| format!("{b:02x}")).collect()
}

/// Where downloads are kept, so that a second card doesn't need them again.
pub fn store() -> PathBuf {
    let base = std::env::var_os("LOCALAPPDATA").map(PathBuf::from).unwrap_or_else(std::env::temp_dir);
    base.join("Afterglow Installer")
}

pub fn newest(p: &Progress) -> Result<List> {
    p.say("Looking for the newest Afterglow");
    read_list(&get(&format!("{BASE}afterglow-v2.txt"), 1 << 20, p, false)?)
}

/// Downloads what isn't in the store yet, and checks everything.
pub fn load(list: &List, store: &Path, p: &Progress) -> Result<Vec<(String, Vec<u8>)>> {
    p.begin(list.size());
    let dir = store.join(&list.update);
    let mut all = vec![];
    for f in &list.files {
        p.say(format!("Downloading Afterglow, Update {}", list.update));
        let kept = dir.join(&f.name);
        let data = match fs::read(&kept) {
            Ok(d) if sha(&d) == f.sha => {
                p.add(f.size);
                d
            }
            _ => {
                let url = format!("{BASE}{}/{}", list.update, f.name);
                let mut d = get(&url, f.size, p, true)?;
                if sha(&d) != f.sha {
                    d = get(&url, f.size, p, false)?;
                }
                if sha(&d) != f.sha {
                    return Err(format!("\"{}\" arrived damaged. Please try again in a few minutes.", f.name));
                }
                // no space for it isn't a reason to stop
                let _ = put(&kept, &d);
                d
            }
        };
        all.push((f.path.clone(), data));
    }
    Ok(all)
}

/* ------------------------------------------------------------ what an update doesn't have */
/// Also needed on an empty card. Updates never bring these.
pub const ALWAYS: [(&str, &[u8]); 4] = [
    ("apps/wiiflow/meta.xml", include_bytes!("../card/meta.xml")),
    ("apps/wiiflow/icon.png", include_bytes!("../card/icon.png")),
    ("wiiflow/sounds/music.agband", include_bytes!("../../sound/files/music.agband")),
    ("wiiflow/sounds/instruments-license.txt", include_bytes!("../../sound/instruments-license.txt")),
];
/// Only when they aren't there yet: the menu and the person change them.
pub const ONCE: [(&str, &[u8]); 2] = [
    // an empty games list, so that the first look at Games doesn't have to make one
    ("wiiflow/shelf.txt", include_bytes!("../card/shelf.txt")),
    // Melee's settings (NIN_CFG, version 14) with the menu's "Competitive standard": UCF, frozen Stadium, stealth extras.
    // Without this file Melee starts with no codes at all, and the menu can't change them.
    ("slippi_nincfg.bin", include_bytes!("../card/slippi_nincfg.bin")),
];

/// The plain zip for people without a PC program.
pub fn write_zip(list: &List, files: &[(String, Vec<u8>)], to: &Path) -> Result<()> {
    use std::io::Write;
    let bad = |e: zip::result::ZipError| format!("The .zip could not be written: {e}");
    let f = fs::File::create(to).map_err(|e| say("write", to, e))?;
    let mut z = zip::ZipWriter::new(f);
    let o = zip::write::SimpleFileOptions::default();
    let read_me = include_str!("../card/READ ME.txt").replace("{update}", &list.update).replace('\n', "\r\n");
    let licenses = include_str!("../../LICENSES.md");
    let mut all: Vec<(&str, &[u8])> = vec![("READ ME.txt", read_me.as_bytes()), ("AFTERGLOW LICENSES.md", licenses.as_bytes())];
    all.extend(files.iter().map(|(p, d)| (p.as_str(), &d[..])));
    all.extend(ALWAYS);
    all.extend(ONCE);
    for (p, d) in all {
        z.start_file(p, o).map_err(bad)?;
        z.write_all(d).map_err(|e| say("write", to, e))?;
    }
    z.finish().map_err(bad)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use p256::ecdsa::{DerSignature, SigningKey, signature::Signer};

    fn signed(body: &str) -> (Vec<u8>, Vec<u8>) {
        let k = SigningKey::from_slice(&[7; 32]).unwrap();
        let s: DerSignature = k.sign(body.as_bytes());
        let s = base64::engine::general_purpose::STANDARD.encode(s.as_bytes());
        (format!("{body}sign {s}\n").into_bytes(), k.verifying_key().to_encoded_point(false).as_bytes().to_vec())
    }

    #[test]
    fn lists() {
        // the real one of Update 47 (tests/afterglow-v2.txt)
        let real = include_bytes!("../tests/afterglow-v2.txt");
        let l = read_list(real).unwrap();
        assert_eq!((l.update.as_str(), l.files.len()), ("47", 8));
        let mut other = real.to_vec();
        other[20] ^= 1;
        assert!(read_list(&other).is_err());

        let ok = "AFTERGLOW 1\nupdate 9\nfile 3 ab boot.dol /apps/wiiflow/boot.dol\n";
        let (d, k) = signed(ok);
        assert!(read_list_with(&d, &k).is_ok());
        assert!(read_list(&d).is_err(), "signed by someone else");
        for path in ["/../x", "/apps/../../x", "/boot.dol", "/apps/a:b", "/apps//x"] {
            let (d, k) = signed(&format!("{ok}file 3 ab x {path}\n"));
            assert!(read_list_with(&d, &k).is_err(), "{path}");
        }
        let (d, k) = signed(&format!("{ok}file 3 ab ../x /apps/x\n"));
        assert!(read_list_with(&d, &k).is_err());
    }
}
