//! Small things about files that several parts need.
use crate::job::{Progress, Result};
use std::fs::{self, File};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};

pub const PIECE: usize = 1 << 20;
/// FAT32 can't hold a file of 4 GB.
pub const FAT32_MOST: u64 = u32::MAX as u64;

/// An error in words, with the file's name.
pub fn say(what: &str, path: &Path, e: std::io::Error) -> String {
    let name = path.file_name().unwrap_or(path.as_os_str()).to_string_lossy();
    // "disk full" and "write protected" are the two that a person can do something about
    let why = match e.raw_os_error() {
        Some(112) if cfg!(windows) => "the drive is full".to_string(),
        Some(28) if cfg!(unix) => "the drive is full".to_string(),
        Some(19) if cfg!(windows) => "the drive is write protected. Look for a small lock switch on the SD card".to_string(),
        Some(5) if cfg!(windows) => "Windows refused it. Another program may be using it".to_string(),
        Some(21) | Some(1167) | Some(433) if cfg!(windows) => "the drive was unplugged".to_string(),
        _ => e.to_string(),
    };
    format!("Could not {what} \"{name}\": {why}.")
}

pub fn size_text(bytes: u64) -> String {
    let b = bytes as f64;
    if b >= 1e12 {
        format!("{:.1} TB", b / 1e12)
    } else if b >= 1e10 {
        format!("{:.0} GB", b / 1e9)
    } else if b >= 1e9 {
        format!("{:.1} GB", b / 1e9)
    } else if b >= 1e6 {
        format!("{:.0} MB", b / 1e6)
    } else {
        format!("{:.0} KB", (b / 1e3).ceil())
    }
}

/// Copies a file to a new one beside its final name, and gives its check sum. An unfinished copy is removed.
pub fn copy(from: &Path, to: &Path, p: &Progress) -> Result<u32> {
    let part = part_name(to);
    let r = (|| {
        let mut a = File::open(from).map_err(|e| say("read", from, e))?;
        let mut b = File::create(&part).map_err(|e| say("write", to, e))?;
        let mut sum = crc32fast::Hasher::new();
        let mut piece = vec![0; PIECE];
        loop {
            p.check()?;
            let n = a.read(&mut piece).map_err(|e| say("read", from, e))?;
            if n == 0 {
                break;
            }
            b.write_all(&piece[..n]).map_err(|e| say("write", to, e))?;
            sum.update(&piece[..n]);
            p.add(n as u64);
        }
        b.sync_all().map_err(|e| say("write", to, e))?;
        drop(b);
        fs::rename(&part, to).map_err(|e| say("write", to, e))?;
        Ok(sum.finalize())
    })();
    if r.is_err() {
        let _ = fs::remove_file(&part);
    }
    r
}

pub fn part_name(to: &Path) -> PathBuf {
    let mut s = to.as_os_str().to_owned();
    s.push(".part");
    s.into()
}

pub fn sum(path: &Path, p: &Progress) -> Result<u32> {
    let mut f = File::open(path).map_err(|e| say("read", path, e))?;
    let mut sum = crc32fast::Hasher::new();
    let mut piece = vec![0; PIECE];
    loop {
        p.check()?;
        let n = f.read(&mut piece).map_err(|e| say("read", path, e))?;
        if n == 0 {
            return Ok(sum.finalize());
        }
        sum.update(&piece[..n]);
        p.add(n as u64);
    }
}

pub fn make_folder(path: &Path) -> Result<()> {
    fs::create_dir_all(path).map_err(|e| say("make the folder", path, e))
}

/// Writes a small file as a whole, or not at all.
pub fn put(path: &Path, data: &[u8]) -> Result<()> {
    if let Some(dir) = path.parent() {
        make_folder(dir)?;
    }
    let part = part_name(path);
    let r = (|| {
        let mut f = File::create(&part)?;
        f.write_all(data)?;
        f.sync_all()?;
        drop(f);
        if fs::read(&part)? != data {
            return Err(std::io::Error::other("it came back different"));
        }
        fs::rename(&part, path)
    })();
    if r.is_err() {
        let _ = fs::remove_file(&part);
    }
    r.map_err(|e| say("write", path, e))
}

/// Free and whole size of the drive that a folder is on. None when nobody knows.
pub fn space(path: &Path) -> Option<(u64, u64)> {
    #[cfg(windows)]
    return crate::windows::space(path);
    #[cfg(not(windows))]
    {
        // only for trying the program on another computer
        let out = std::process::Command::new("df").args(["-B1", "--output=avail,size"]).arg(path).output().ok()?;
        let text = String::from_utf8(out.stdout).ok()?;
        let mut n = text.lines().nth(1)?.split_whitespace().map(|x| x.parse().ok());
        Some((n.next()??, n.next()??))
    }
}

/// Where the browser puts what it downloads.
pub fn downloads() -> Option<PathBuf> {
    #[cfg(windows)]
    return crate::windows::downloads();
    #[cfg(not(windows))]
    Some(PathBuf::from(std::env::var_os("HOME")?).join("Downloads"))
}
