//! The SD cards and USB drives that are plugged into this computer, and whether a Wii can use them.
use std::path::PathBuf;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Bus {
    Usb,
    Card,
    Other,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Volume {
    /// "E:\"
    pub root: PathBuf,
    pub label: String,
    /// "FAT32", "NTFS", or empty for one that Windows can't read
    pub kind: String,
    pub total: u64,
    pub free: u64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Drive {
    /// Windows' number for it: \\.\PhysicalDrive3
    pub number: u32,
    pub name: String,
    pub serial: String,
    pub bus: Bus,
    pub size: u64,
    pub sector: u32,
    /// the newer kind of partition table
    pub gpt: bool,
    /// those that Windows shows
    pub volumes: Vec<Volume>,
    /// how many partitions there are, seen or not
    pub parts: u32,
}

#[derive(Debug, Clone, PartialEq)]
pub enum State {
    /// FAT32: for everything
    Good,
    /// Afterglow can be installed on it, or not; games only in part
    Poor(String),
    /// it has to be formatted first
    Bad(String),
}

impl Drive {
    /// So that the drive that gets erased is the one that was shown.
    pub fn mark(&self) -> u32 {
        crc32fast::hash(format!("{}|{}|{}|{}", self.number, self.name, self.serial, self.size).as_bytes())
    }

    pub fn volume(&self) -> Option<&Volume> {
        self.volumes.iter().find(|v| v.kind == "FAT32").or(self.volumes.iter().find(|v| !v.kind.is_empty())).or(self.volumes.first())
    }

    pub fn letters(&self) -> String {
        let l: Vec<_> = self.volumes.iter().map(|v| v.root.to_string_lossy().trim_end_matches('\\').to_string()).collect();
        l.join(", ")
    }

    pub fn title(&self) -> String {
        let label = self.volume().map(|v| v.label.trim()).unwrap_or("");
        let what = if self.bus == Bus::Card { "SD card" } else { "USB drive" };
        let name = if !label.is_empty() { label } else if !self.name.trim().is_empty() { self.name.trim() } else { what };
        match self.letters() {
            l if l.is_empty() => name.to_string(),
            l => format!("{name} ({l})"),
        }
    }

    pub fn state(&self) -> State {
        let Some(v) = self.volume() else {
            return State::Bad("Windows can't read anything on it. It may be empty, or from another system.".into());
        };
        if self.sector != 512 {
            return State::Bad(format!("It works in pieces of {} bytes, and the Wii's programs need 512. Formatting can't change that.", self.sector));
        }
        match v.kind.as_str() {
            "FAT32" if self.gpt => State::Poor("It is FAT32, but with a newer partition table that some Wii programs can't read.".into()),
            "FAT32" if self.parts > 1 => State::Poor("It is FAT32, but split into several parts. Some Wii programs only look at the first one.".into()),
            "FAT32" => State::Good,
            "exFAT" => State::Bad("It is exFAT. The Homebrew Channel can't read that, and Wii games can't start from it.".into()),
            "NTFS" => State::Bad("It is NTFS, the format of Windows itself. Afterglow can't read that.".into()),
            "FAT" | "FAT16" => State::Poor("It is FAT, which works for Afterglow but is meant for small cards.".into()),
            "" | "RAW" => State::Bad("Windows can't read its format.".into()),
            k => State::Bad(format!("It is {k}, which the Wii can't read.")),
        }
    }

    pub fn can_format(&self) -> bool {
        self.sector == 512 && crate::fat32::layout(self.size).is_some()
    }

    /// The first names on it, so that a person recognizes the drive.
    pub fn contents(&self) -> (Vec<String>, usize) {
        let mut names = vec![];
        for v in &self.volumes {
            for e in std::fs::read_dir(&v.root).into_iter().flatten().flatten() {
                let n = e.file_name().to_string_lossy().into_owned();
                if !crate::reformat::is_pcs_own(&n) {
                    names.push(n);
                }
            }
        }
        names.sort_by_key(|n| n.to_lowercase());
        let all = names.len();
        names.truncate(8);
        (names, all)
    }
}

pub fn list() -> Vec<Drive> {
    // made-up drives, for looking at the window on any computer:
    // AFTERGLOW_TRY_DRIVES="sd|MY CARD|FAT32|32000000000|C:\somewhere;usb|..."
    if let Ok(t) = std::env::var("AFTERGLOW_TRY_DRIVES") {
        return t.split(';').enumerate().filter_map(|(i, d)| made_up(i as u32 + 90, d)).collect();
    }
    #[cfg(windows)]
    return crate::windows::drives();
    #[cfg(not(windows))]
    vec![]
}

fn made_up(number: u32, text: &str) -> Option<Drive> {
    let f: Vec<_> = text.split('|').collect();
    let [bus, label, kind, size, root] = f[..] else { return None };
    let size = size.parse().ok()?;
    Some(Drive {
        number,
        name: "Made-up drive".into(),
        serial: number.to_string(),
        bus: if bus == "sd" { Bus::Card } else { Bus::Usb },
        size,
        sector: 512,
        gpt: false,
        parts: 1,
        volumes: vec![Volume { root: root.into(), label: label.into(), kind: kind.into(), total: size, free: size / 10 * 6 }],
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn states() {
        let d = |k: &str| made_up(1, &format!("usb|X|{k}|64000000000|/tmp")).unwrap();
        assert_eq!(d("FAT32").state(), State::Good);
        assert!(matches!(d("NTFS").state(), State::Bad(_)));
        assert!(matches!(d("exFAT").state(), State::Bad(_)));
        let other = Drive { size: 1, ..d("FAT32") };
        assert_ne!(other.mark(), d("FAT32").mark());
    }
}
