//! What kind of game a file is, whether Afterglow can start it, and getting it onto a drive in the form the Wii wants.
//! The checks are the same as the menu's own (shelffix.c), so what goes through here also shows up there.
use crate::files::{self, FAT32_MOST, PIECE, make_folder, part_name, say, size_text};
use crate::job::{Progress, Result};
use nod::common::Format;
use nod::read::{DiscOptions, DiscReader};
use nod::write::{DiscWriter, FormatOptions, ProcessOptions};
use std::fs::{self, File};
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum System {
    Wii,
    GameCube,
    Nes,
    Snes,
    N64,
    GameBoy,
    GameBoyColor,
    Gba,
}

impl System {
    pub const ALL: [System; 8] =
        [System::Wii, System::GameCube, System::Nes, System::Snes, System::N64, System::GameBoy, System::GameBoyColor, System::Gba];

    pub fn name(self) -> &'static str {
        match self {
            System::Wii => "Wii",
            System::GameCube => "GameCube",
            System::Nes => "NES",
            System::Snes => "Super Nintendo",
            System::N64 => "Nintendo 64",
            System::GameBoy => "Game Boy",
            System::GameBoyColor => "Game Boy Color",
            System::Gba => "Game Boy Advance",
        }
    }

    pub fn is_disc(self) -> bool {
        matches!(self, System::Wii | System::GameCube)
    }

    fn folder(self) -> &'static str {
        match self {
            System::Wii => "wbfs",
            System::GameCube => "games",
            System::Nes => "roms/nes",
            System::Snes => "roms/snes",
            System::N64 => "roms/n64",
            System::GameBoy => "roms/gb",
            System::GameBoyColor => "roms/gbc",
            System::Gba => "roms/gba",
        }
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct Game {
    pub file: PathBuf,
    /// of the file inside a .zip
    pub inside: Option<usize>,
    pub system: System,
    /// "RMCE01", empty for the older ones
    pub id: String,
    pub title: String,
    /// 0 is the first
    pub disc: u8,
    /// what it takes at most on the drive
    pub size: u64,
    /// the file has to be turned into something the Wii can read
    pub convert: bool,
    pub ending: String,
    pub note: Option<String>,
}

const MAGIC_WII: [u8; 4] = [0x5D, 0x1C, 0x9E, 0xA3];
const MAGIC_GC: [u8; 4] = [0xC2, 0x33, 0x9F, 0x3D];
/// Disc images, as people have them.
pub const DISCS: [&str; 10] = ["iso", "wbfs", "gcm", "ciso", "cso", "rvz", "wia", "gcz", "tgc", "nfs"];
pub const ROMS: [&str; 13] = ["nes", "unf", "unif", "sfc", "smc", "swc", "fig", "z64", "n64", "v64", "gb", "gbc", "gba"];

pub fn ending(path: &Path) -> String {
    path.extension().unwrap_or_default().to_string_lossy().to_ascii_lowercase()
}

/// Worth a look when it is somewhere in a folder that was dropped in. Anything dropped by itself is always looked at.
pub fn may_be(path: &Path) -> bool {
    let e = ending(path);
    let hidden = path.file_name().is_some_and(|n| n.to_string_lossy().starts_with('.'));
    !hidden && (DISCS.contains(&e.as_str()) && e != "nfs" || ROMS.contains(&e.as_str()) || ["zip", "7z", "rar"].contains(&e.as_str()))
}

/// Everything that was dropped in, with folders opened.
pub fn collect(paths: &[PathBuf], p: &Progress) -> Result<Vec<PathBuf>> {
    let mut all = vec![];
    for path in paths {
        if !path.is_dir() {
            all.push(path.clone());
            continue;
        }
        let mut todo = vec![path.clone()];
        while let Some(d) = todo.pop() {
            p.check()?;
            // a folder that can't be opened is passed over
            for e in fs::read_dir(&d).into_iter().flatten().flatten() {
                let Ok(t) = e.file_type() else { continue };
                if t.is_dir() {
                    todo.push(e.path());
                } else if t.is_file() && may_be(&e.path()) {
                    all.push(e.path());
                }
                if all.len() > 20_000 {
                    return Err("That folder holds too many files. Drop in only the folder with your games.".into());
                }
            }
        }
    }
    all.sort();
    all.dedup();
    Ok(all)
}

pub fn inspect(path: &Path) -> Result<Game> {
    let e = ending(path);
    let mut f = File::open(path).map_err(|x| say("open", path, x))?;
    let size = f.metadata().map_err(|x| say("read", path, x))?.len();
    let mut head = vec![];
    (&mut f).take(0x8000).read_to_end(&mut head).map_err(|x| say("read", path, x))?;
    match e.as_str() {
        "7z" | "rar" => return Err(format!("It is packed as .{e}. Unpack it first (with 7-Zip, for example) and drop in what comes out.")),
        "zip" => return in_zip(path, f),
        "wad" => return Err("It is a .wad, which gets installed into the Wii itself. Afterglow doesn't do that.".into()),
        "nds" | "3ds" | "cia" | "xci" | "nsp" | "wux" | "wud" | "rpx" => return Err(format!("It is a .{e}, for a console that a Wii can't act as.")),
        "cue" | "bin" | "chd" | "pbp" => return Err("It is for a console that Afterglow doesn't play.".into()),
        x if x.starts_with("wbf") && x != "wbfs" => {
            return Err("It is a later part of a split Wii game. Drop in the .wbfs file, and keep the parts beside it.".into());
        }
        _ => {}
    }
    if ROMS.contains(&e.as_str()) {
        return rom(path, None, &path.file_name().unwrap_or_default().to_string_lossy(), &head, size);
    }
    if !DISCS.contains(&e.as_str()) {
        return Err(if e.is_empty() { "It has no ending like .iso, so it isn't clear what it is.".into() } else { format!("Afterglow doesn't know .{e} files.") });
    }
    disc(path, &head, size, &e)
}

fn disc(path: &Path, head: &[u8], size: u64, e: &str) -> Result<Game> {
    if head.get(0x200..0x204) == Some(b"NKIT") {
        return Err("It was shrunk with NKit, and the Wii can't be relied on to start those. Turn it back into a full .iso with the NKit program first.".into());
    }
    if e == "wbfs" {
        return wbfs(path, head);
    }
    let r = DiscReader::new(path, &DiscOptions::default()).map_err(|_| {
        if size == 0 {
            "The file is empty.".to_string()
        } else {
            "It isn't a Wii or GameCube disc, or the file is damaged.".to_string()
        }
    })?;
    let h = r.header();
    let system = if h.wii_magic == MAGIC_WII {
        System::Wii
    } else if h.gcn_magic == MAGIC_GC {
        System::GameCube
    } else {
        return Err("It isn't a Wii or GameCube disc.".into());
    };
    let id = String::from_utf8_lossy(&h.game_id).into_owned();
    if !id.bytes().all(|c| c.is_ascii_uppercase() || c.is_ascii_digit()) {
        return Err("The disc has no proper game ID, so Afterglow wouldn't list it.".into());
    }
    let meta = r.meta();
    // (meta.decrypted only tells how .rvz and .wia keep it inside)
    if system == System::Wii && !(h.has_partition_encryption() && h.has_partition_hashes()) {
        return Err("It is a decrypted copy, which can't be started on a Wii.".into());
    }
    let plain = meta.format == Format::Iso;
    let whole = r.disc_size();
    let most = match (system, meta.format) {
        (System::Wii, _) => whole + (4 << 20),
        _ if plain => size,
        _ => whole,
    };
    let mut note = None;
    if id == "GALE01" && h.disc_version != 2 {
        note = Some(format!("This is Melee 1.0{}. The fast start and competitive codes are made for 1.02.", h.disc_version));
    }
    Ok(Game {
        title: disc_title(path, &id, h.game_title_str()),
        file: path.into(),
        inside: None,
        system,
        id,
        disc: h.disc_num,
        size: most,
        convert: !(plain && system == System::GameCube),
        ending: e.into(),
        note,
    })
}

/// Only the start of it, as the Wii looks at it. Other programs fill in the rest of the header in different ways.
fn wbfs(path: &Path, head: &[u8]) -> Result<Game> {
    let d = head.get(0x200..0x300).filter(|d| head.starts_with(b"WBFS") && d[0x18..0x1C] == MAGIC_WII);
    let d = d.ok_or("It is called .wbfs, but there is no Wii game in it, or the file is damaged.")?;
    if !d[..6].iter().all(|c| c.is_ascii_uppercase() || c.is_ascii_digit()) {
        return Err("The disc has no proper game ID, so Afterglow wouldn't list it.".into());
    }
    let id = String::from_utf8_lossy(&d[..6]).into_owned();
    let name = d[0x20..0x60].split(|&c| c == 0).next().unwrap_or_default();
    Ok(Game {
        title: disc_title(path, &id, &String::from_utf8_lossy(name)),
        file: path.into(),
        inside: None,
        system: System::Wii,
        id,
        disc: d[6],
        size: parts_of(path)?,
        convert: false,
        ending: "wbfs".into(),
        note: None,
    })
}

/// A .wbfs with its .wbf1, .wbf2 ...
fn wbfs_parts(path: &Path) -> Vec<PathBuf> {
    let mut all = vec![path.to_path_buf()];
    for i in 1..10 {
        let p = path.with_extension(format!("wbf{i}"));
        if !p.exists() {
            break;
        }
        all.push(p);
    }
    all
}

fn parts_of(path: &Path) -> Result<u64> {
    let mut n = 0;
    for p in wbfs_parts(path) {
        n += fs::metadata(&p).map_err(|e| say("read", &p, e))?.len();
    }
    Ok(n)
}

fn rom(path: &Path, inside: Option<usize>, name: &str, head: &[u8], size: u64) -> Result<Game> {
    let e = ending(Path::new(name));
    let at = |n: usize, what: &[u8]| head.get(n..n + what.len()) == Some(what);
    let (system, good) = match e.as_str() {
        "nes" | "unf" | "unif" => (System::Nes, at(0, b"NES\x1A") || at(0, b"UNIF")),
        "sfc" | "smc" | "swc" | "fig" => (System::Snes, (0x8000..=0x80_0200).contains(&size) && (size & 0x3FF) % 0x200 == 0),
        "z64" | "n64" | "v64" => (System::N64, at(0, b"\x80\x37\x12\x40") || at(0, b"\x37\x80\x40\x12") || at(0, b"\x40\x12\x37\x80")),
        "gb" => (System::GameBoy, at(0x104, b"\xCE\xED\x66\x66")),
        "gbc" => (System::GameBoyColor, at(0x104, b"\xCE\xED\x66\x66")),
        _ => (System::Gba, head.get(0xB2) == Some(&0x96)),
    };
    if !good {
        return Err(format!("It is called .{e}, but it isn't a {} game, or the file is damaged.", system.name()));
    }
    let stem = Path::new(name).file_stem().unwrap_or_default().to_string_lossy().into_owned();
    Ok(Game {
        file: path.into(),
        inside,
        system,
        id: String::new(),
        title: clean(&stem),
        disc: 0,
        size,
        convert: false,
        ending: e,
        note: None,
    })
}

/// The Wii starts older games only when they are unpacked, so that happens here.
fn in_zip(path: &Path, f: File) -> Result<Game> {
    let bad = |_| "The .zip can't be opened. It may be damaged.".to_string();
    let mut z = zip::ZipArchive::new(f).map_err(bad)?;
    let mut found = vec![];
    let mut disc = false;
    for i in 0..z.len() {
        let Ok(x) = z.by_index_raw(i) else { continue };
        let name = x.name().to_string();
        let e = ending(Path::new(&name));
        if x.is_file() && ROMS.contains(&e.as_str()) && !name.starts_with("__MACOSX") {
            found.push(i);
        }
        disc |= DISCS.contains(&e.as_str());
    }
    let i = match found[..] {
        [i] => i,
        [] if disc => return Err("There is a disc game inside this .zip. Unpack it first and drop in what comes out.".into()),
        [] => return Err("There is no game inside this .zip that Afterglow knows.".into()),
        _ => return Err(format!("There are {} games inside this .zip. Unpack it first and drop in the folder.", found.len())),
    };
    let mut x = z.by_index(i).map_err(|e| match e {
        zip::result::ZipError::UnsupportedArchive(_) => "The .zip has a password or an unusual kind of packing. Unpack it first.".to_string(),
        _ => "The .zip can't be opened. It may be damaged.".to_string(),
    })?;
    let (name, size) = (x.name().replace('\\', "/"), x.size());
    if size > 256 << 20 {
        return Err("The file inside this .zip is too big for a game of its kind.".into());
    }
    let mut head = vec![];
    x.by_ref().take(0x8000).read_to_end(&mut head).map_err(|_| "The .zip is damaged.".to_string())?;
    rom(path, Some(i), name.rsplit('/').next().unwrap_or(&name), &head, size)
}

/* ------------------------------------------------------------ names */
/// Without what FAT32 doesn't allow in a name.
pub fn clean(name: &str) -> String {
    let s: String = name
        .chars()
        .map(|c| match c {
            ':' | '|' => '-',
            '/' | '\\' => ' ',
            c => c,
        })
        .filter(|c| !c.is_control() && !"<>\"?*".contains(*c))
        .collect();
    let s: String = s.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(80).collect();
    let s = s.trim_matches(|c| c == ' ' || c == '.').to_string();
    let device = ["CON", "PRN", "AUX", "NUL"].contains(&s.to_ascii_uppercase().as_str());
    if s.is_empty() || device { format!("Game {s}").trim().to_string() } else { s }
}

/// "Mario Kart Wii [RMCE01]", "RMCE01_Mario Kart Wii" and "Mario Kart Wii (USA)" are all Mario Kart Wii.
/// A file that is only called "game" gets the name of its folder, or the one on the disc.
fn disc_title(path: &Path, id: &str, on_disc: &str) -> String {
    let tidy = |s: &str| {
        let low = s.to_ascii_uppercase();
        let mut s = s;
        if low.starts_with(id) && s.len() > 7 && matches!(s.as_bytes()[6], b'_' | b' ' | b'-') {
            s = &s[7..];
        }
        let end = [" (", " ["].iter().filter_map(|x| s.find(x)).filter(|&n| n > 0).min().unwrap_or(s.len());
        s[..end].trim().to_string()
    };
    let useful = |s: &str| {
        let never = ["game", "disc", "disc1", "disc2", "disc 1", "disc 2", "image", "iso", "wbfs", "roms", "games"];
        s.chars().count() > 2 && !never.contains(&s.to_ascii_lowercase().as_str()) && !s.to_ascii_uppercase().starts_with(&id[..4])
    };
    let file = tidy(&path.file_stem().unwrap_or_default().to_string_lossy());
    let folder = tidy(&path.parent().and_then(|p| p.file_name()).unwrap_or_default().to_string_lossy());
    let t = if useful(&file) {
        file
    } else if path.file_stem().is_some_and(|s| !useful(&s.to_string_lossy())) && useful(&folder) && folder_is_its_own(path) {
        folder
    } else {
        on_disc.trim().to_string()
    };
    clean(&t)
}

/// Is this folder only for this game? "Downloads" isn't a title.
fn folder_is_its_own(path: &Path) -> bool {
    let Some(dir) = path.parent() else { return false };
    fs::read_dir(dir).into_iter().flatten().flatten().filter(|e| DISCS.contains(&ending(&e.path()).as_str())).count() <= 2
        && !["downloads", "desktop", "documents"].contains(&dir.file_name().unwrap_or_default().to_string_lossy().to_ascii_lowercase().as_str())
}

/* ------------------------------------------------------------ copying */
/// Where it goes, from the top of the drive.
pub fn place(g: &Game) -> PathBuf {
    let base = Path::new(g.system.folder());
    match g.system {
        System::Wii => base.join(format!("{} [{}]", g.title, g.id)).join(format!("{}.wbfs", g.id)),
        // Nintendont changes between these two by itself
        System::GameCube => base.join(format!("{} [{}]", g.title, g.id)).join(if g.disc == 0 { "game.iso" } else { "disc2.iso" }),
        _ => base.join(format!("{}.{}", g.title, g.ending)),
    }
}

/// The folder of a game that is already on the drive, whatever it is called there.
pub fn folder_there(g: &Game, root: &Path) -> Option<PathBuf> {
    let end = format!("[{}]", g.id);
    fs::read_dir(root.join(g.system.folder())).ok()?.flatten().find(|e| e.file_name().to_string_lossy().ends_with(&end)).map(|e| e.path())
}

pub fn is_there(g: &Game, root: &Path) -> bool {
    if !g.system.is_disc() {
        return root.join(place(g)).exists();
    }
    match folder_there(g, root) {
        Some(f) if g.system == System::GameCube => f.join(place(g).file_name().unwrap()).exists(),
        Some(f) => f.join(format!("{}.wbfs", g.id)).exists(),
        None => false,
    }
}

/// Puts the game on the drive. Gives the file it is now.
pub fn add(g: &Game, root: &Path, p: &Progress) -> Result<PathBuf> {
    if is_there(g, root) {
        return Err("It is already on the drive.".into());
    }
    if let Some((free, _)) = files::space(root)
        && free < g.size + (8 << 20)
    {
        return Err(format!("There isn't enough space: it needs {}, and {} are free.", size_text(g.size), size_text(free)));
    }
    let mut to = root.join(place(g));
    // the second disc goes beside the first
    if g.system == System::GameCube
        && let Some(f) = folder_there(g, root)
    {
        to = f.join(to.file_name().unwrap());
    }
    let dir = to.parent().unwrap().to_path_buf();
    let new_folder = !dir.exists();
    make_folder(&dir)?;
    let r = match (g.system, g.inside) {
        (_, Some(i)) => unpack(g, i, &to, p),
        (System::Wii, _) if g.ending == "wbfs" => copy_wbfs(&g.file, &to, p),
        (System::Wii, _) => write_disc(&g.file, &to, Format::Wbfs, p),
        (System::GameCube, _) if g.convert => write_disc(&g.file, &to, Format::Iso, p),
        _ => files::copy(&g.file, &to, p).map(|_| ()),
    };
    if let Err(e) = r {
        if new_folder && g.system.is_disc() {
            let _ = fs::remove_dir(&dir);
        }
        return Err(e);
    }
    Ok(to)
}

fn unpack(g: &Game, i: usize, to: &Path, p: &Progress) -> Result<()> {
    let bad = |_| "The .zip can't be read.".to_string();
    let f = File::open(&g.file).map_err(|e| say("open", &g.file, e))?;
    let mut z = zip::ZipArchive::new(f).map_err(bad)?;
    let mut data = vec![];
    // the check sum is looked at in reading
    z.by_index(i).map_err(bad)?.take(300 << 20).read_to_end(&mut data).map_err(|_| "The .zip is damaged.".to_string())?;
    p.add(data.len() as u64);
    files::put(to, &data)
}

/// Writes to x.wbfs, x.wbf1 ... so that no part is too big for FAT32.
struct Split {
    to: PathBuf,
    most: u64,
    /// the parts under their temporary names
    parts: Vec<(File, PathBuf, PathBuf)>,
    here: u64,
    done: bool,
}

/// What other Wii programs use: 4 GB without 32 KB
const PART_MOST: u64 = (4 << 30) - (32 << 10);

impl Split {
    fn new(to: &Path, most: u64) -> Self {
        Split { to: to.into(), most, parts: vec![], here: 0, done: false }
    }
    fn next(&mut self) -> std::io::Result<()> {
        let n = self.parts.len();
        let last = if n == 0 { self.to.clone() } else { self.to.with_extension(format!("wbf{n}")) };
        let part = part_name(&last);
        self.parts.push((File::create(&part)?, part, last));
        self.here = 0;
        Ok(())
    }
    fn write(&mut self, mut data: &[u8]) -> std::io::Result<()> {
        while !data.is_empty() {
            if self.parts.is_empty() || self.here == self.most {
                self.next()?;
            }
            let n = data.len().min((self.most - self.here) as usize);
            self.parts.last_mut().unwrap().0.write_all(&data[..n])?;
            self.here += n as u64;
            data = &data[n..];
        }
        Ok(())
    }
    fn finish(mut self, header: &[u8]) -> std::io::Result<()> {
        if !header.is_empty() {
            let f = &mut self.parts[0].0;
            f.seek(SeekFrom::Start(0))?;
            f.write_all(header)?;
        }
        for (f, _, _) in &self.parts {
            f.sync_all()?;
        }
        let all: Vec<_> = self.parts.drain(..).map(|(_, a, b)| (a, b)).collect();
        // the first one last: without it nothing counts as a game
        for (a, b) in all.iter().rev() {
            if let Err(e) = fs::rename(a, b) {
                for (a, b) in &all {
                    let _ = fs::remove_file(a);
                    let _ = fs::remove_file(b);
                }
                return Err(e);
            }
        }
        self.done = true;
        Ok(())
    }
}

impl Drop for Split {
    fn drop(&mut self) {
        if !self.done {
            for (f, part, _) in self.parts.drain(..) {
                drop(f);
                let _ = fs::remove_file(part);
            }
        }
    }
}

fn copy_wbfs(from: &Path, to: &Path, p: &Progress) -> Result<()> {
    copy_split(&wbfs_parts(from), to, PART_MOST, p)
}

fn copy_split(from: &[PathBuf], to: &Path, most: u64, p: &Progress) -> Result<()> {
    let mut out = Split::new(to, most);
    let mut piece = vec![0; PIECE];
    for f in from {
        let mut a = File::open(f).map_err(|e| say("read", f, e))?;
        loop {
            p.check()?;
            let n = a.read(&mut piece).map_err(|e| say("read", f, e))?;
            if n == 0 {
                break;
            }
            out.write(&piece[..n]).map_err(|e| say("write", to, e))?;
            p.add(n as u64);
        }
    }
    out.finish(&[]).map_err(|e| say("write", to, e))
}

fn write_disc(from: &Path, to: &Path, format: Format, p: &Progress) -> Result<()> {
    let threads = std::thread::available_parallelism().map_or(2, |n| n.get()).saturating_sub(1).clamp(1, 8);
    let options = DiscOptions { preloader_threads: 1, ..Default::default() };
    let bad = |e: nod::Error| format!("The file can't be read to its end. It may be damaged ({e}).");
    let r = DiscReader::new(from, &options).map_err(bad)?;
    let w = DiscWriter::new(r, &FormatOptions::new(format)).map_err(bad)?;
    let mut out = Split::new(to, if format == Format::Wbfs { PART_MOST } else { FAT32_MOST });
    let mut before = 0;
    let mut trouble = None;
    let end = w.process(
        |data, at, _| {
            if let Err(e) = p.check() {
                trouble = Some(e);
                return Err(std::io::Error::other("stopped"));
            }
            p.add(at.saturating_sub(before));
            before = before.max(at);
            out.write(&data).map_err(|e| {
                trouble = Some(say("write", to, std::io::Error::from(e.kind())));
                if let Some(code) = e.raw_os_error() {
                    trouble = Some(say("write", to, std::io::Error::from_raw_os_error(code)));
                }
                e
            })
        },
        &ProcessOptions { processor_threads: threads, ..Default::default() },
    );
    match end {
        Ok(end) => out.finish(&end.header).map_err(|e| say("write", to, e)),
        Err(e) => Err(trouble.unwrap_or_else(|| bad(e))),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn disc_file(dir: &Path, name: &str, id: &str, wii: bool, size: usize) -> PathBuf {
        let mut d = vec![0u8; size];
        d[..6].copy_from_slice(id.as_bytes());
        if wii { d[0x18..0x1C].copy_from_slice(&MAGIC_WII) } else { d[0x1C..0x20].copy_from_slice(&MAGIC_GC) }
        d[0x20..0x2A].copy_from_slice(b"Title Here");
        for (i, b) in d[0x8000..].iter_mut().enumerate().filter(|x| x.0 % 7 == 0) {
            *b = (i / 7 % 251) as u8;
        }
        let p = dir.join(name);
        fs::create_dir_all(p.parent().unwrap()).unwrap();
        fs::write(&p, d).unwrap();
        p
    }

    #[test]
    fn names() {
        let t = |p: &str| disc_title(Path::new(p), "RMCE01", "ON DISC");
        assert_eq!(t("/x/Mario Kart Wii (USA) [RMCE01].iso"), "Mario Kart Wii");
        assert_eq!(t("/x/RMCE01_Mario Kart.wbfs"), "Mario Kart");
        assert_eq!(t("/Downloads/game.iso"), "ON DISC");
        assert_eq!(t("/nowhere/Mario Kart [RMCE01]/RMCE01.wbfs"), "Mario Kart");
        assert_eq!(clean("Zelda: A/B \"x\"?. "), "Zelda- A B x");
        assert_eq!(clean("..."), "Game");
        assert_eq!(clean("nul"), "Game nul");
    }

    #[test]
    fn gamecube() {
        let t = tempfile::tempdir().unwrap();
        let p = Progress::default();
        let root = t.path().join("usb");
        fs::create_dir(&root).unwrap();
        let one = disc_file(t.path(), "My Game (Disc 1).iso", "G4BE08", false, 3 << 20);
        let g = inspect(&one).unwrap();
        assert_eq!((g.system, g.id.as_str(), g.title.as_str(), g.disc, g.convert), (System::GameCube, "G4BE08", "My Game", 0, false));
        let to = add(&g, &root, &p).unwrap();
        assert!(to.ends_with("games/My Game [G4BE08]/game.iso"));
        assert_eq!(fs::read(&to).unwrap(), fs::read(&one).unwrap());
        assert!(add(&g, &root, &p).unwrap_err().contains("already"));
        // the second disc, with another name, lands beside it
        let two = disc_file(t.path(), "Other name.iso", "G4BE08", false, 3 << 20);
        let mut d = fs::read(&two).unwrap();
        d[6] = 1;
        fs::write(&two, d).unwrap();
        let g = inspect(&two).unwrap();
        assert!(add(&g, &root, &p).unwrap().ends_with("games/My Game [G4BE08]/disc2.iso"));
        // stopped: nothing stays behind
        let three = inspect(&disc_file(t.path(), "Third.iso", "GZLE01", false, 3 << 20)).unwrap();
        p.stop();
        assert_eq!(add(&three, &root, &p).unwrap_err(), crate::job::STOPPED);
        assert_eq!(fs::read_dir(root.join("games")).unwrap().count(), 1);
    }

    #[test]
    fn split() {
        let t = tempfile::tempdir().unwrap();
        let p = Progress::default();
        let data: Vec<u8> = (0..3_500_000u32).map(|i| (i % 253) as u8).collect();
        let (a, b) = (t.path().join("a.wbfs"), t.path().join("a.wbf1"));
        fs::write(&a, &data[..2_000_000]).unwrap();
        fs::write(&b, &data[2_000_000..]).unwrap();
        let to = t.path().join("out/R.wbfs");
        fs::create_dir(t.path().join("out")).unwrap();
        copy_split(&wbfs_parts(&a), &to, 1_000_000, &p).unwrap();
        let mut back = vec![];
        for f in wbfs_parts(&to) {
            let d = fs::read(f).unwrap();
            assert!(d.len() <= 1_000_000);
            back.extend(d);
        }
        assert!(back == data);
        assert_eq!(fs::read_dir(t.path().join("out")).unwrap().count(), 4);
    }

    #[test]
    fn roms_and_zip() {
        let t = tempfile::tempdir().unwrap();
        let p = Progress::default();
        let mut nes = b"NES\x1A".to_vec();
        nes.resize(40_976, 7);
        let f = t.path().join("Mega Man 2 (USA).zip");
        let mut z = zip::ZipWriter::new(File::create(&f).unwrap());
        let o = zip::write::SimpleFileOptions::default();
        z.start_file("readme.txt", o).unwrap();
        z.write_all(b"hi").unwrap();
        z.start_file("in/Mega Man 2 (USA).nes", o).unwrap();
        z.write_all(&nes).unwrap();
        z.finish().unwrap();
        let g = inspect(&f).unwrap();
        assert_eq!((g.system, g.title.as_str()), (System::Nes, "Mega Man 2 (USA)"));
        let to = add(&g, t.path(), &p).unwrap();
        assert!(to.ends_with("roms/nes/Mega Man 2 (USA).nes"));
        assert_eq!(fs::read(to).unwrap(), nes);
        for (name, data, want) in [
            ("a.z64", vec![0u8; 4096], "isn't a Nintendo 64"),
            ("a.7z", vec![1], "Unpack"),
            ("a.iso", vec![0; 1 << 20], "isn't a Wii or GameCube"),
            ("a.wbf1", vec![0; 9], "later part"),
            ("a.txt", vec![0; 9], "doesn't know"),
            ("a.iso", vec![], "empty"),
        ] {
            let f = t.path().join(name);
            fs::write(&f, data).unwrap();
            let e = inspect(&f).unwrap_err();
            assert!(e.contains(want), "{name}: {e}");
        }
        let mut nkit = fs::read(disc_file(t.path(), "n.iso", "GZLE01", false, 1 << 20)).unwrap();
        nkit[0x200..0x204].copy_from_slice(b"NKIT");
        fs::write(t.path().join("n.iso"), nkit).unwrap();
        assert!(inspect(&t.path().join("n.iso")).unwrap_err().contains("NKit"));
    }
}
