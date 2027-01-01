//! Putting Afterglow on a card, and taking it off again.
//! What was there before goes to /afterglow-backup, with a list (installed.txt) that is written before anything changes.
use crate::files::{self, make_folder, put, say, size_text};
use crate::job::{Progress, Result};
use crate::package::{ALWAYS, ONCE, sha};
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

pub const BACKUP: &str = "afterglow-backup";
const LIST: &str = "afterglow-backup/installed.txt";

/// What was at a place before.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Before {
    Nothing,
    AFile,
}

type Record = BTreeMap<String, Before>;

fn read_record(root: &Path) -> Result<Record> {
    let f = root.join(LIST);
    if !f.exists() {
        return Ok(Record::new());
    }
    let text = fs::read_to_string(&f).map_err(|e| say("read", &f, e))?;
    let mut r = Record::new();
    for l in text.lines().skip(1) {
        let Some((what, path)) = l.split_once('\t') else { continue };
        // never follow a changed list to another place
        if path.split(['/', '\\']).any(|p| p == ".." || p.is_empty()) || path.contains(':') {
            return Err("The list of what was installed (installed.txt) is damaged.".into());
        }
        r.insert(path.into(), if what == "had" { Before::AFile } else { Before::Nothing });
    }
    Ok(r)
}

fn write_record(root: &Path, r: &Record) -> Result<()> {
    let mut t = String::from("Afterglow Installer 1. Don't change this file: taking Afterglow off needs it.\n");
    for (path, b) in r {
        t += if *b == Before::AFile { "had\t" } else { "new\t" };
        t += path;
        t += "\n";
    }
    put(&root.join(LIST), t.as_bytes())
}

/// The update that is on a card, "?" when it doesn't say.
pub fn version(root: &Path) -> Option<String> {
    let d = fs::read(root.join("apps/wiiflow/boot.dol")).ok()?;
    let mark = b"AFTERGLOW_UPDATE=";
    let Some(at) = d.windows(mark.len()).position(|w| w == mark) else {
        let old = d.windows(9).any(|w| w == b"Afterglow");
        return old.then(|| "?".into());
    };
    let rest = &d[at + mark.len()..];
    let end = rest.iter().take(8).position(|&c| c == b';')?;
    Some(String::from_utf8_lossy(&rest[..end]).into_owned())
}

/// Can this installer take it off again?
pub fn can_undo(root: &Path) -> bool {
    root.join(LIST).exists()
}

/// Puts one file in its place, and what was there into the backup if it isn't ours.
pub fn place(root: &Path, record: &mut Record, path: &str, data: &[u8]) -> Result<()> {
    let to = root.join(path);
    if !record.contains_key(path) {
        let before = if to.exists() { Before::AFile } else { Before::Nothing };
        if before == Before::AFile {
            let old = fs::read(&to).map_err(|e| say("read", &to, e))?;
            put(&root.join(BACKUP).join("files").join(path), &old)?;
        }
        record.insert(path.into(), before);
        write_record(root, record)?;
    }
    if fs::read(&to).is_ok_and(|d| d == data) {
        return Ok(());
    }
    put(&to, data)
}

/// For the single files of the extras.
pub fn place_all(root: &Path, all: &[(String, Vec<u8>)], p: &Progress) -> Result<()> {
    let mut record = read_record(root)?;
    for (path, data) in all {
        p.say(format!("Writing {path}"));
        place(root, &mut record, path, data)?;
        p.add(data.len() as u64);
    }
    Ok(())
}

pub fn install(root: &Path, update: &[(String, Vec<u8>)], p: &Progress) -> Result<()> {
    let mut all: Vec<(&str, &[u8])> = update.iter().map(|(a, b)| (a.as_str(), &b[..])).collect();
    all.extend(ALWAYS);
    // the menu itself at the very end: only then the Homebrew Channel shows a complete Afterglow
    all.sort_by_key(|f| f.0 == "apps/wiiflow/boot.dol");
    let size: u64 = all.iter().map(|f| f.1.len() as u64).sum();
    if let Some((free, _)) = files::space(root)
        && free < 2 * size + (20 << 20)
    {
        return Err(format!("The card needs {} of free space, and has {}.", size_text(2 * size + (20 << 20)), size_text(free)));
    }
    let mut record = read_record(root)?;
    p.begin(size);
    for (path, data) in &all {
        p.check()?;
        p.say(format!("Writing {path}"));
        place(root, &mut record, path, data)?;
        p.add(data.len() as u64);
    }
    for (path, data) in ONCE {
        if !root.join(path).exists() {
            place(root, &mut record, path, data)?;
        }
    }
    p.say("Checking the card");
    for (path, data) in &all {
        let f = root.join(path);
        if sha(&fs::read(&f).map_err(|e| say("read", &f, e))?) != sha(data) {
            return Err(format!("\"{path}\" came back different from the card. The card may be broken. Try another one."));
        }
    }
    Ok(())
}

/// Takes off what the installer put there, and brings back what was there before. Games and saves stay.
pub fn undo(root: &Path, p: &Progress) -> Result<()> {
    let record = read_record(root)?;
    p.begin(record.len() as u64);
    // first look whether everything is there
    for (path, b) in &record {
        let old = root.join(BACKUP).join("files").join(path);
        if *b == Before::AFile && !old.exists() {
            return Err(format!("The backup of \"{path}\" is missing in the folder {BACKUP}. Nothing was changed."));
        }
    }
    let mut folders: Vec<PathBuf> = vec![];
    for (path, b) in &record {
        p.say(format!("Taking off {path}"));
        let f = root.join(path);
        if *b == Before::AFile {
            let old = root.join(BACKUP).join("files").join(path);
            put(&f, &fs::read(&old).map_err(|e| say("read", &old, e))?)?;
        } else if f.exists() {
            fs::remove_file(&f).map_err(|e| say("remove", &f, e))?;
        }
        let mut up = Path::new(path).parent();
        while let Some(d) = up.filter(|d| !d.as_os_str().is_empty()) {
            folders.push(root.join(d));
            up = d.parent();
        }
        p.add(1);
    }
    // Windows only removes empty folders this way
    folders.sort_by_key(|f| std::cmp::Reverse(f.components().count()));
    folders.dedup();
    for f in folders {
        let _ = fs::remove_dir(f);
    }
    let b = root.join(BACKUP);
    fs::remove_dir_all(&b).map_err(|e| say("remove the folder", &b, e))
}

/// Something that can be written to at all?
pub fn try_write(root: &Path) -> Result<()> {
    make_folder(root)?;
    let f = root.join("afterglow-test.tmp");
    put(&f, b"test")?;
    fs::remove_file(&f).map_err(|e| say("remove", &f, e))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tree(root: &Path) -> BTreeMap<PathBuf, Vec<u8>> {
        let p = Progress::default();
        let c = crate::reformat::walk(root, &p).unwrap();
        c.files.iter().map(|f| (f.path.clone(), fs::read(root.join(&f.path)).unwrap())).collect()
    }

    #[test]
    fn there_and_back() {
        let t = tempfile::tempdir().unwrap();
        let root = t.path();
        let p = Progress::default();
        // someone's WiiFlow
        put(&root.join("apps/wiiflow/boot.dol"), b"their own WiiFlow").unwrap();
        put(&root.join("apps/wiiflow/meta.xml"), b"<app/>").unwrap();
        put(&root.join("wiiflow/wiiflow_lite.ini"), b"settings").unwrap();
        put(&root.join("apps/other/boot.dol"), b"x").unwrap();
        let before = tree(root);
        let up = |n: u8| vec![
            ("apps/wiiflow/boot.dol".to_string(), format!("Afterglow AFTERGLOW_UPDATE={n};").into_bytes()),
            ("apps/wiiflow/cores/nes.core".to_string(), vec![n; 5000]),
            ("apps/nintendont/boot.dol".to_string(), vec![n; 300]),
        ];
        assert_eq!(version(root), None);
        install(root, &up(48), &p).unwrap();
        assert_eq!(version(root).as_deref(), Some("48"));
        assert!(root.join("wiiflow/shelf.txt").exists() && root.join("wiiflow/sounds/music.agband").exists());
        // the menu changes its list, and gets a newer update over Wi-Fi, which the installer then brings up to date
        fs::write(root.join("wiiflow/shelf.txt"), b"changed").unwrap();
        fs::write(root.join("apps/wiiflow/boot.dol"), b"from the Wii").unwrap();
        install(root, &up(49), &p).unwrap();
        assert_eq!(fs::read(root.join("wiiflow/shelf.txt")).unwrap(), b"changed");
        // a save stays
        put(&root.join("afterglow/saves/a.srm"), b"save").unwrap();
        undo(root, &p).unwrap();
        let mut after = tree(root);
        assert_eq!(after.remove(Path::new("afterglow/saves/a.srm")).unwrap(), b"save");
        assert!(after == before);
        assert!(!root.join("apps/nintendont").exists() && !can_undo(root));
    }

    #[test]
    fn stopped_half_way() {
        let t = tempfile::tempdir().unwrap();
        let root = t.path();
        put(&root.join("apps/wiiflow/boot.dol"), b"old").unwrap();
        let before = tree(root);
        let mut r = Record::new();
        place(root, &mut r, "apps/wiiflow/cores/nes.core", b"new").unwrap();
        place(root, &mut r, "apps/wiiflow/boot.dol", b"new").unwrap();
        // pulled out here; the undo still knows everything
        undo(root, &Progress::default()).unwrap();
        assert!(tree(root) == before);
    }

    #[test]
    fn bad_record() {
        let t = tempfile::tempdir().unwrap();
        put(&t.path().join(LIST), b"x\nnew\t../../etc/passwd\n").unwrap();
        assert!(undo(t.path(), &Progress::default()).is_err());
    }
}
