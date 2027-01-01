//! Erasing a drive so that the Wii can read it, with the files on it kept on the PC and put back afterward.
use crate::drives::{self, Drive};
use crate::files::{self, FAT32_MOST, copy, make_folder, say, size_text};
use crate::games;
use crate::job::{Progress, Result};
use std::fs;
use std::path::{Path, PathBuf};

/// What Windows and other systems put on a drive for themselves.
pub fn is_pcs_own(name: &str) -> bool {
    ["System Volume Information", "$RECYCLE.BIN", "RECYCLER", ".Trashes", ".Spotlight-V100", ".fseventsd", ".TemporaryItems"]
        .iter()
        .any(|n| n.eq_ignore_ascii_case(name))
}

#[derive(Debug, Clone)]
pub struct Entry {
    /// from the top of the drive
    pub path: PathBuf,
    pub size: u64,
}

#[derive(Debug, Clone, Default)]
pub struct Contents {
    pub files: Vec<Entry>,
    /// also the empty ones
    pub folders: Vec<PathBuf>,
    pub bytes: u64,
}

pub fn walk(root: &Path, p: &Progress) -> Result<Contents> {
    let mut all = Contents::default();
    let mut todo = vec![PathBuf::new()];
    while let Some(dir) = todo.pop() {
        p.check()?;
        let full = root.join(&dir);
        for e in fs::read_dir(&full).map_err(|e| say("open the folder", &full, e))? {
            let e = e.map_err(|e| say("read the folder", &full, e))?;
            let name = e.file_name();
            if dir.as_os_str().is_empty() && is_pcs_own(&name.to_string_lossy()) {
                continue;
            }
            let path = dir.join(&name);
            let t = e.file_type().map_err(|x| say("read", &e.path(), x))?;
            if t.is_symlink() {
                return Err(format!("\"{}\" is a link to another place, which can't be copied. Copy this drive by hand first.", path.display()));
            }
            if t.is_dir() {
                all.folders.push(path.clone());
                todo.push(path);
            } else {
                let size = e.metadata().map_err(|x| say("read", &e.path(), x))?.len();
                all.bytes += size;
                all.files.push(Entry { path, size });
            }
        }
    }
    all.files.sort_by(|a, b| a.path.cmp(&b.path));
    all.folders.sort();
    Ok(all)
}

/// Copies everything to an empty folder and reads the copy again. Gives the check sums in the order of the files.
pub fn save(root: &Path, c: &Contents, to: &Path, p: &Progress) -> Result<Vec<u32>> {
    if let Some((free, _)) = files::space(to)
        && free < c.bytes + (1 << 30)
    {
        return Err(format!("There isn't enough space on your PC: the files need {}, and {} are free.", size_text(c.bytes), size_text(free)));
    }
    if to.exists() && fs::read_dir(to).map_err(|e| say("open", to, e))?.next().is_some() {
        return Err(format!("\"{}\" isn't empty.", to.display()));
    }
    make_folder(to)?;
    for f in &c.folders {
        make_folder(&to.join(f))?;
    }
    p.begin(2 * c.bytes);
    let mut sums = vec![];
    for f in &c.files {
        p.say(format!("Copying to your PC: {}", f.path.display()));
        sums.push(copy(&root.join(&f.path), &to.join(&f.path), p)?);
    }
    for (f, sum) in c.files.iter().zip(&sums) {
        p.say(format!("Checking the copy: {}", f.path.display()));
        let t = to.join(&f.path);
        let len = fs::metadata(&t).map_err(|e| say("read", &t, e))?.len();
        if len != f.size || files::sum(&t, p)? != *sum {
            return Err(format!("The copy of \"{}\" on your PC isn't the same as the file on the drive.", f.path.display()));
        }
    }
    Ok(sums)
}

/// Puts the files back. Gives those that don't fit on a FAT32 drive and stay on the PC.
pub fn put_back(from: &Path, c: &Contents, sums: &[u32], root: &Path, p: &Progress) -> Result<Vec<String>> {
    let mut left = vec![];
    p.begin(c.bytes);
    for f in &c.folders {
        make_folder(&root.join(f))?;
    }
    for (f, sum) in c.files.iter().zip(sums) {
        p.say(format!("Putting back: {}", f.path.display()));
        let (a, b) = (from.join(&f.path), root.join(&f.path));
        if f.size > FAT32_MOST {
            // a Wii game can be split, anything else can't
            match games::inspect(&a) {
                Ok(g) if g.system == games::System::Wii => match games::add(&g, root, p) {
                    Ok(_) => {}
                    Err(e) if e == crate::job::STOPPED => return Err(e),
                    Err(e) => left.push(format!("{} ({e})", f.path.display())),
                },
                _ => left.push(format!("{} ({}, and FAT32 stops at 4 GB)", f.path.display(), size_text(f.size))),
            }
            continue;
        }
        if copy(&a, &b, p)? != *sum {
            return Err(format!("The copy of \"{}\" on your PC has changed.", f.path.display()));
        }
    }
    Ok(left)
}

pub struct Done {
    /// where the files are on the PC
    pub copy: Option<PathBuf>,
    pub left: Vec<String>,
    pub root: PathBuf,
}

/// All of it. `keep`: the folder on the PC for the files; None erases them.
/// `format` is the real thing, or something else in a test. It gives the top folder of the new drive.
pub fn run(drive: &Drive, keep: Option<PathBuf>, p: &Progress, format: impl FnOnce(&Drive) -> Result<PathBuf>) -> Result<Done> {
    let mut saved = None;
    if let Some(to) = keep {
        let with: Vec<_> = drive.volumes.iter().filter(|v| !v.kind.is_empty()).collect();
        if with.len() != drive.volumes.len() || drive.parts as usize > drive.volumes.len() {
            return Err("Part of this drive can't be read by Windows, so its files can't be kept. Nothing was changed.".into());
        }
        let mut all = vec![];
        for v in with {
            p.say("Looking at what is on the drive");
            let c = walk(&v.root, p)?;
            // several parts of a drive each get a folder
            let folder = if drive.volumes.len() > 1 {
                to.join(v.root.to_string_lossy().chars().filter(|c| c.is_alphanumeric()).collect::<String>())
            } else {
                to.clone()
            };
            let sums = save(&v.root, &c, &folder, p)?;
            all.push((folder, c, sums));
        }
        saved = Some((to, all));
    }
    p.check()?;
    p.firm(true);
    p.begin(0);
    p.say("Formatting. Windows asks for your permission first. Don't unplug the drive");
    let root = format(drive).map_err(|e| match &saved {
        Some((to, _)) => format!("{e}\n\nYour files are safe in {}", to.display()),
        None => e,
    })?;
    p.firm(false);
    let mut left = vec![];
    if let Some((to, all)) = &saved {
        let several = all.len() > 1;
        for (folder, c, sums) in all {
            let place = if several { root.join(folder.file_name().unwrap_or_default()) } else { root.clone() };
            left.extend(put_back(folder, c, sums, &place, p).map_err(|e| {
                format!("The drive is ready, but not all files are back on it. {e}\n\nAll of them are safe in {}", to.display())
            })?);
        }
    }
    Ok(Done { copy: saved.map(|s| s.0), left, root })
}

/// The real way: the formatting part, then waiting for the drive to come back.
pub fn format_and_find(drive: &Drive, label: &str) -> Result<PathBuf> {
    // it may have been changed since it was shown
    let now = drives::list().into_iter().find(|d| d.number == drive.number);
    if now.as_ref().map(|d| d.mark()) != Some(drive.mark()) {
        return Err("The drive isn't there any more, or it is another one now. Nothing was changed.".into());
    }
    #[cfg(windows)]
    crate::windows::format(drive, label)?;
    #[cfg(not(windows))]
    {
        let _ = label;
        Err::<(), _>("Formatting works only on Windows.".to_string())?;
    }
    for _ in 0..40 {
        if let Some(v) = drives::list().into_iter().find(|d| d.number == drive.number).and_then(|d| d.volume().cloned())
            && v.kind == "FAT32"
        {
            return Ok(v.root);
        }
        std::thread::sleep(std::time::Duration::from_millis(500));
    }
    Err("The drive was formatted, but Windows doesn't show it yet. Unplug it and plug it in again.".into())
}
