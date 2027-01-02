//! Project M and Project+: Brawl with other files on the SD card and a set of codes.
//!
//! Afterglow starts them as Brawl with the codes in wiiflow/codes/gct/RSBE01.gct. Where the codes go in the Wii's
//! memory is in wiiflow/codes/gameconfig.txt; without it, more than 3 KB of codes would be left out without a word.
use crate::files::{self, put, say, size_text};
use crate::job::{Progress, Result};
use crate::package;
use std::fs::{self, File};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};

/// The only Brawl that the mods fit.
pub const BRAWL: &str = "RSBE01";
pub const GET_PLUS: &str = "https://projectplusgame.com/download";
pub const GET_M: &str = "https://pmunofficial.com/en/download/";
const NEWS: &str = "https://projectplusgame.com/launcher/update.xml";
const CODES: &str = "wiiflow/codes/gct/RSBE01.gct";
const CONFIG: &str = "wiiflow/codes/gameconfig.txt";
const OURS: &str = "afterglow-mods";
/// from 800022A8 to 80003000, where codes go when nothing else is said
const USUAL_ROOM: usize = 0xD58;

#[derive(Debug, Clone)]
struct Piece {
    /// the number in the .zip, or the file
    from: std::result::Result<usize, PathBuf>,
    to: String,
    size: u64,
}

/// A download, as it was dropped in.
#[derive(Debug, Clone)]
pub struct Mod {
    source: PathBuf,
    pub name: String,
    pub version: String,
    folder: String,
    pieces: Vec<Piece>,
    codes: Vec<u8>,
    config: String,
    /// with the space that is lost at the end of each file
    pub size: u64,
}

fn proper_name(folder: &str) -> String {
    match folder.to_ascii_lowercase().as_str() {
        "projectm" | "project m" => "Project M".into(),
        "project+" => "Project+".into(),
        _ => folder.into(),
    }
}

/// "3.2.1" in "Project+ v3.2.1 (Wii)", or ""
fn version_in(text: &str) -> String {
    text.split(|c: char| !(c.is_ascii_digit() || c == '.')).map(|t| t.trim_matches('.')).find(|t| t.contains('.')).unwrap_or("").into()
}

fn between<'a>(text: &'a str, a: &str, b: &str) -> Option<&'a str> {
    let t = &text[text.find(a)? + a.len()..];
    Some(t[..t.find(b)?].trim())
}

pub fn is_newer(a: &str, than: &str) -> bool {
    let n = |t: &str| t.split('.').map(|p| p.parse::<u32>().unwrap_or(0)).collect::<Vec<_>>();
    n(a) > n(than)
}

/// The newest Project+, from the file that its own launcher reads.
pub fn newest_plus(p: &Progress) -> Option<String> {
    let d = package::get_if_there(NEWS, 64 << 10, p)?;
    let t = String::from_utf8_lossy(&d).into_owned();
    let v = between(&t, "updateVersion=\"", "\"")?.to_string();
    (!v.is_empty() && v.len() < 12 && v.chars().all(|c| c.is_ascii_digit() || c == '.')).then_some(v)
}

/// None: it is something else.
pub fn look(path: &Path) -> Option<Result<Mod>> {
    let (mut all, outer) = if path.is_dir() { (in_folder(path)?, path.file_name()?.to_string_lossy().into_owned()) } else { in_zip(path)? };
    // the folder with "pf" in it is the mod
    let inside = |p: &Piece| {
        let l = p.to.to_ascii_lowercase();
        l.find("/pf/").map(|n| p.to[..n].to_string())
    };
    let folder = all.iter().filter_map(inside).find(|f| !f.to_ascii_lowercase().contains("private/"))?;
    let (above, folder) = folder.rsplit_once('/').map_or((String::new(), folder.as_str()), |(a, b)| (format!("{a}/"), b));
    let folder = folder.to_string();
    all.retain(|p| p.to.starts_with(&above));
    for p in &mut all {
        p.to = p.to[above.len()..].into();
    }
    Some(make(path, all, folder, &format!("{above} {outer}")))
}

fn make(path: &Path, all: Vec<Piece>, folder: String, names: &str) -> Result<Mod> {
    let name = proper_name(&folder);
    let find = |w: &str| all.iter().find(|p| p.to.eq_ignore_ascii_case(w));
    let first = |w: &[String]| w.iter().find_map(|w| find(w));
    let whole = format!("This isn't all of {name}. Drop in the .zip for the Wii as you downloaded it.");
    let codes = first(&[format!("{folder}/RSBE01.gct"), "codes/RSBE01.gct".into()]).ok_or(&whole)?;
    let config = first(&[format!("{folder}/gc.txt"), "gameconfig.txt".into(), format!("{folder}/gameconfig.txt")]);
    let codes = read(path, codes, 1 << 20)?;
    let config = match config {
        Some(c) => brawl_part(&String::from_utf8_lossy(&read(path, c, 1 << 20)?)),
        None => String::new(),
    };
    check_codes(&codes, &config).map_err(|e| format!("{name}: {e}"))?;
    let app = |t: &str| t.to_ascii_lowercase().starts_with("apps/") && t.matches('/').count() > 1;
    let mut version = version_in(names);
    if version.is_empty()
        && let Some(m) = all.iter().find(|p| app(&p.to) && p.to.ends_with("/meta.xml"))
    {
        version = between(&String::from_utf8_lossy(&read(path, m, 1 << 20)?), "<version>", "</version>").map(version_in).unwrap_or_default();
    }
    let mine = format!("{folder}/");
    let pieces: Vec<Piece> = all.iter().filter(|p| p.to.starts_with(&mine) || app(&p.to)).cloned().collect();
    // a "changed files" download has some of it
    if pieces.iter().map(|p| p.size).sum::<u64>() < 300 << 20 && !cfg!(test) {
        return Err(whole);
    }
    let size = pieces.iter().map(|p| p.size.next_multiple_of(32 << 10)).sum();
    Ok(Mod { source: path.into(), name, version, folder, pieces, codes, config, size })
}

fn check_codes(codes: &[u8], config: &str) -> Result<()> {
    if !codes.starts_with(&[0, 0xD0, 0xC0, 0xDE, 0, 0xD0, 0xC0, 0xDE]) {
        return Err("its codes (RSBE01.gct) are damaged.".into());
    }
    let hex = |w: &str| {
        let l = config.lines().find(|l| l.trim_start().to_ascii_lowercase().starts_with(w))?;
        u32::from_str_radix(l.split('=').nth(1)?.trim().trim_start_matches("0x"), 16).ok()
    };
    let room = match (hex("codeliststart"), hex("codelistend")) {
        (Some(a), Some(b)) if b > a => (b - a) as usize,
        _ => USUAL_ROOM,
    };
    if codes.len() > room {
        return Err("it doesn't say where its codes go (gameconfig.txt), so it couldn't start.".into());
    }
    Ok(())
}

fn in_zip(path: &Path) -> Option<(Vec<Piece>, String)> {
    if crate::games::ending(path) != "zip" {
        return None;
    }
    let mut z = zip::ZipArchive::new(File::open(path).ok()?).ok()?;
    let mut all = vec![];
    for i in 0..z.len() {
        let f = z.by_index_raw(i).ok()?;
        // names that lead out of the folder are left out
        let Some(n) = f.enclosed_name() else { continue };
        if f.is_file() {
            all.push(Piece { from: Ok(i), to: n.to_string_lossy().replace('\\', "/"), size: f.size() });
        }
    }
    Some((all, path.file_stem()?.to_string_lossy().into_owned()))
}

fn in_folder(path: &Path) -> Option<Vec<Piece>> {
    // itself the mod, or with the mod in it, or one deeper (an unpacked .zip)
    let has = |d: &Path| d.join("pf").is_dir();
    let down = |d: &Path| fs::read_dir(d).into_iter().flatten().flatten().map(|e| e.path()).filter(|p| p.is_dir()).take(200).collect::<Vec<_>>();
    let base = if has(path) {
        path.parent()?.to_path_buf()
    } else if down(path).iter().any(|d| has(d)) {
        path.to_path_buf()
    } else {
        down(path).into_iter().find(|d| down(d).iter().any(|d| has(d)))?
    };
    let mut all = vec![];
    let mut todo = vec![];
    for d in down(&base) {
        let n = d.file_name()?.to_string_lossy().to_ascii_lowercase();
        if has(&d) && (base != path.parent()? || d == path) || n == "apps" || n == "codes" {
            todo.push(d);
        }
    }
    let mut add = |f: PathBuf| {
        let to = f.strip_prefix(&base).ok()?.to_string_lossy().replace('\\', "/");
        all.push(Piece { size: fs::metadata(&f).ok()?.len(), from: Err(f), to });
        Some(())
    };
    add(base.join("gameconfig.txt"));
    while let Some(d) = todo.pop() {
        for e in fs::read_dir(d).ok()?.flatten() {
            if e.path().is_dir() {
                todo.push(e.path());
            } else {
                add(e.path());
            }
        }
    }
    all.sort_by(|a, b| a.to.cmp(&b.to));
    Some(all)
}

fn read(source: &Path, piece: &Piece, most: u64) -> Result<Vec<u8>> {
    let mut d = vec![];
    match &piece.from {
        Ok(i) => {
            let bad = |e: String| format!("The .zip is damaged ({e}). Download it again.");
            let mut z = zip::ZipArchive::new(File::open(source).map_err(|e| say("open", source, e))?).map_err(|e| bad(e.to_string()))?;
            z.by_index(*i).map_err(|e| bad(e.to_string()))?.take(most).read_to_end(&mut d).map_err(|e| bad(e.to_string()))?;
        }
        Err(f) => {
            File::open(f).map_err(|e| say("open", f, e))?.take(most).read_to_end(&mut d).map_err(|e| say("read", f, e))?;
        }
    }
    Ok(d)
}

/* ------------------------------------------------------- gameconfig.txt */

/// "RSBE??:" or "RMCE01:", the line above what belongs to a game
fn is_head(line: &str) -> Option<&str> {
    let h = line.trim().strip_suffix(':')?;
    (!h.contains([' ', '(', '='])).then_some(h)
}

fn for_brawl(head: &str) -> bool {
    !head.is_empty() && head.len() <= 6 && head.chars().zip(BRAWL.chars()).all(|(a, b)| a == '?' || a.eq_ignore_ascii_case(&b)) && !head.starts_with('?')
}

/// What is in it for Brawl alone.
fn brawl_part(text: &str) -> String {
    let mut out = String::new();
    let mut on = false;
    for l in text.lines() {
        if let Some(h) = is_head(l) {
            on = for_brawl(h);
        }
        if on && !l.trim().is_empty() {
            out += l.trim_end();
            out += "\n";
        }
    }
    out
}

/// The old text with another part for Brawl.
fn with_brawl(old: &str, part: &str) -> String {
    let mut out = String::new();
    let mut on = false;
    for l in old.lines() {
        if let Some(h) = is_head(l) {
            on = for_brawl(h);
        }
        if !on {
            out += l;
            out += "\n";
        }
    }
    out + part
}

fn text(path: &Path) -> String {
    fs::read(path).map(|d| String::from_utf8_lossy(&d).into_owned()).unwrap_or_default()
}

fn write_codes(root: &Path, codes: &[u8], config: &str) -> Result<()> {
    let c = root.join(CONFIG);
    let new = with_brawl(&text(&c), config);
    if new.trim().is_empty() {
        remove_file(&c)?;
    } else {
        put(&c, new.as_bytes())?;
    }
    put(&root.join(CODES), codes)
}

fn remove_file(f: &Path) -> Result<()> {
    if f.exists() { fs::remove_file(f).map_err(|e| say("remove", f, e)) } else { Ok(()) }
}

fn remove_folder(f: &Path) -> Result<()> {
    if f.exists() { fs::remove_dir_all(f).map_err(|e| say("remove the folder", f, e)) } else { Ok(()) }
}

fn rename(a: &Path, b: &Path) -> Result<()> {
    if let Some(d) = b.parent() {
        files::make_folder(d)?;
    }
    fs::rename(a, b).map_err(|e| say("move", a, e))
}

/* -------------------------------------------------------- on the card */

#[derive(Debug, Clone, PartialEq, Default)]
pub struct OnCard {
    pub name: String,
    pub version: String,
    folder: String,
    /// Afterglow has its codes, and the right ones
    pub linked: bool,
    /// the one before it, which is kept
    pub before: Option<(String, String)>,
}

/// name, version, folder
fn note(f: &Path) -> Option<[String; 3]> {
    let t = text(f);
    let mut l = t.lines().map(|l| l.trim().to_string());
    let n = [l.next()?, l.next()?, l.next()?];
    (!n[2].is_empty() && !n[2].contains(['/', '\\', ':']) && !n[2].starts_with('.')).then_some(n)
}

/// The codes as the mod's own files have them: Project+ in its folder, Project M beside it.
fn own_codes(root: &Path, folder: &str) -> Option<(Vec<u8>, String)> {
    let near = |n: &str| {
        let places = [root.join(folder), root.join(OURS), root.join("codes"), root.to_path_buf()];
        // only Windows doesn't care about capitals
        places.iter().flat_map(|d| [d.join(n), d.join(n.replace("gct", "GCT"))]).find(|f| f.is_file())
    };
    let codes = fs::read(near("RSBE01.gct")?).ok()?;
    let config = brawl_part(&text(&near("gc.txt").or_else(|| near("gameconfig.txt")).unwrap_or_default()));
    check_codes(&codes, &config).ok()?;
    Some((codes, config))
}

pub fn on_card(root: &Path) -> Option<OnCard> {
    let here = |f: &str| root.join(f).join("pf").is_dir();
    let [name, version, folder] = note(&root.join(OURS).join("now.txt")).filter(|n| here(&n[2])).or_else(|| {
        // put there by hand
        let f = fs::read_dir(root).ok()?.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).find(|n| here(n) && !n.ends_with(".new"))?;
        let meta = text(&root.join("apps").join(&f).join("meta.xml"));
        Some([proper_name(&f), between(&meta, "<version>", "</version>").map(version_in).unwrap_or_default(), f])
    })?;
    let now = fs::read(root.join(CODES)).ok();
    let config = text(&root.join(CONFIG));
    let linked = match (&now, own_codes(root, &folder)) {
        (Some(n), Some((c, k))) => *n == c && brawl_part(&config) == k,
        (Some(n), None) => check_codes(n, &brawl_part(&config)).is_ok(),
        _ => false,
    };
    let before = note(&root.join(OURS).join("before/now.txt")).map(|n| (n[0].clone(), n[1].clone()));
    Some(OnCard { name, version, folder, linked, before })
}

/// Tells Afterglow about a mod that is there already, or that was changed by its own updater.
pub fn link(root: &Path) -> Result<()> {
    let m = on_card(root).ok_or("The mod isn't on the card any more.")?;
    let (codes, config) = own_codes(root, &m.folder).ok_or(format!("The codes of {} (RSBE01.gct) aren't on the card. Drop in its .zip instead.", m.name))?;
    write_codes(root, &codes, &config)
}

/// What the files in a folder take, or nothing.
fn size_of(dir: &Path) -> u64 {
    let (mut n, mut todo) = (0, vec![dir.to_path_buf()]);
    while let Some(d) = todo.pop() {
        for e in fs::read_dir(d).into_iter().flatten().flatten() {
            match e.metadata() {
                Ok(m) if m.is_dir() => todo.push(e.path()),
                Ok(m) => n += m.len().next_multiple_of(32 << 10),
                _ => {}
            }
        }
    }
    n
}

/// Is there room? And with the old version kept as well? Gives what is missing.
pub fn missing(m: &Mod, root: &Path, keep_old: bool) -> u64 {
    let Some((free, _)) = files::space(root) else { return 0 };
    let mut have = free;
    // the one before the last goes in any case
    have += size_of(&root.join(OURS).join("before"));
    have += size_of(&root.join(format!("{}.new", m.folder)));
    if !keep_old && let Some(old) = on_card(root) {
        have += size_of(&root.join(old.folder));
    }
    (m.size + (8 << 20)).saturating_sub(have)
}

pub fn install(m: &Mod, root: &Path, keep_old: bool, p: &Progress) -> Result<()> {
    let short = missing(m, root, keep_old);
    if short > 0 {
        return Err(format!("{} needs {}, and the card has {} too little. Make room, or use a bigger card.", m.name, size_text(m.size), size_text(short)));
    }
    let (ours, old) = (root.join(OURS), on_card(root));
    let new = root.join(format!("{}.new", m.folder));
    let new_apps = ours.join("apps.new");
    remove_folder(&ours.join("before"))?;
    remove_folder(&new)?;
    remove_folder(&new_apps)?;
    if !keep_old && let Some(o) = &old {
        // its saves wait on the card
        keep_saves(&root.join(&o.folder), &ours.join("saves"))?;
        remove_folder(&root.join(&o.folder))?;
    }
    let mine = format!("{}/", m.folder);
    let mut z = match m.source.is_file() {
        true => Some(zip::ZipArchive::new(File::open(&m.source).map_err(|e| say("open", &m.source, e))?).map_err(|e| format!("The .zip is damaged ({e})."))?),
        false => None,
    };
    let mut piece = vec![0; files::PIECE];
    for f in &m.pieces {
        p.say(format!("{}: {}", m.name, f.to));
        let to = match f.to.strip_prefix(&mine) {
            Some(t) => new.join(t),
            None => new_apps.join(&f.to[5..]),
        };
        files::make_folder(to.parent().unwrap())?;
        let mut out = File::create(&to).map_err(|e| say("write", &to, e))?;
        let mut from: Box<dyn Read> = match (&f.from, &mut z) {
            (Ok(i), Some(z)) => Box::new(z.by_index(*i).map_err(|e| format!("The .zip is damaged ({e})."))?),
            (Err(f), _) => Box::new(File::open(f).map_err(|e| say("open", f, e))?),
            _ => return Err("The .zip isn't there any more.".into()),
        };
        loop {
            p.check()?;
            // the check sum of the .zip is looked at on the way
            let n = from.read(&mut piece).map_err(|e| say("read", &m.source, e))?;
            if n == 0 {
                break;
            }
            out.write_all(&piece[..n]).map_err(|e| say("write", &to, e))?;
            p.add(n as u64);
        }
    }
    // from here on it is only renaming
    p.say("Putting it in its place");
    let before = ours.join("before");
    if let (Some(o), true) = (&old, keep_old) {
        put(&before.join("now.txt"), format!("{}\n{}\n{}\n", o.name, o.version, o.folder).as_bytes())?;
        stash_codes(root, &before)?;
        keep_saves(&root.join(&o.folder), &ours.join("saves"))?;
        rename(&root.join(&o.folder), &before.join(&o.folder))?;
    }
    swap_apps(root, &new_apps, &before.join("apps"), keep_old && old.is_some())?;
    let there = root.join(&m.folder);
    // a leftover without "pf", or one that stayed from another try
    remove_folder(&there)?;
    rename(&new, &there)?;
    if old.as_ref().is_some_and(|o| o.folder.eq_ignore_ascii_case(&m.folder)) {
        bring_saves(&ours.join("saves"), &there)?;
    }
    remove_folder(&ours.join("saves"))?;
    put(&ours.join("RSBE01.gct"), &m.codes)?;
    put(&ours.join("gameconfig.txt"), m.config.as_bytes())?;
    write_codes(root, &m.codes, &m.config)?;
    put(&ours.join("now.txt"), format!("{}\n{}\n{}\n", m.name, m.version, m.folder).as_bytes())
}

fn stash_codes(root: &Path, to: &Path) -> Result<()> {
    if let Ok(c) = fs::read(root.join(CODES)) {
        put(&to.join("RSBE01.gct"), &c)?;
    }
    put(&to.join("gameconfig.txt"), brawl_part(&text(&root.join(CONFIG))).as_bytes())
}

/// The new programs to apps/, the old ones of the same names to where they are kept.
fn swap_apps(root: &Path, new: &Path, old: &Path, keep: bool) -> Result<()> {
    for e in fs::read_dir(new).into_iter().flatten().flatten() {
        let there = root.join("apps").join(e.file_name());
        if there.exists() {
            if keep {
                rename(&there, &old.join(e.file_name()))?;
            } else {
                remove_folder(&there)?;
            }
        }
        rename(&e.path(), &there)?;
    }
    remove_folder(new)
}

/// Replays and saves that the mod writes into its own folder.
const PERSONAL: [&str; 2] = ["rp", "saves"];

fn copy_all(from: &Path, to: &Path) -> Result<()> {
    for e in fs::read_dir(from).into_iter().flatten().flatten() {
        let t = to.join(e.file_name());
        if e.path().is_dir() {
            copy_all(&e.path(), &t)?;
        } else {
            files::make_folder(to)?;
            files::copy(&e.path(), &t, &Progress::default())?;
        }
    }
    Ok(())
}

fn keep_saves(folder: &Path, to: &Path) -> Result<()> {
    remove_folder(to)?;
    PERSONAL.iter().try_for_each(|n| copy_all(&folder.join(n), &to.join(n)))
}

fn bring_saves(from: &Path, folder: &Path) -> Result<()> {
    PERSONAL.iter().try_for_each(|n| copy_all(&from.join(n), &folder.join(n)))
}

/// The version before this one comes back, and this one is kept in its place.
pub fn go_back(root: &Path) -> Result<()> {
    let (ours, now) = (root.join(OURS), on_card(root).ok_or("There is no mod on the card.")?);
    let before = ours.join("before");
    let [name, version, folder] = note(&before.join("now.txt")).filter(|n| before.join(&n[2]).is_dir()).ok_or("The version before isn't on the card any more.")?;
    let next = ours.join("next");
    remove_folder(&next)?;
    put(&next.join("now.txt"), format!("{}\n{}\n{}\n", now.name, now.version, now.folder).as_bytes())?;
    stash_codes(root, &next)?;
    keep_saves(&root.join(&now.folder), &ours.join("saves"))?;
    rename(&root.join(&now.folder), &next.join(&now.folder))?;
    rename(&before.join(&folder), &root.join(&folder))?;
    if folder.eq_ignore_ascii_case(&now.folder) {
        bring_saves(&ours.join("saves"), &root.join(&folder))?;
    }
    remove_folder(&ours.join("saves"))?;
    swap_apps(root, &before.join("apps"), &next.join("apps"), true)?;
    let (codes, config) = (fs::read(before.join("RSBE01.gct")).map_err(|e| say("read", &before.join("RSBE01.gct"), e))?, text(&before.join("gameconfig.txt")));
    put(&ours.join("RSBE01.gct"), &codes)?;
    put(&ours.join("gameconfig.txt"), config.as_bytes())?;
    write_codes(root, &codes, &config)?;
    put(&ours.join("now.txt"), format!("{name}\n{version}\n{folder}\n").as_bytes())?;
    remove_folder(&before)?;
    rename(&next, &before)
}

/// Brawl itself stays.
pub fn take_off(root: &Path, p: &Progress) -> Result<()> {
    let m = on_card(root).ok_or("There is no mod on the card.")?;
    p.say(format!("Taking off {}", m.name));
    remove_file(&root.join(CODES))?;
    let c = root.join(CONFIG);
    if c.exists() {
        let t = with_brawl(&text(&c), "");
        if t.trim().is_empty() { remove_file(&c)? } else { put(&c, t.as_bytes())? }
    }
    remove_folder(&root.join("apps").join(m.folder.to_ascii_lowercase()))?;
    remove_folder(&root.join(&m.folder))?;
    remove_folder(&root.join(OURS))
}

/// Brawl on a drive, wherever it is. Some(true): the right one. Some(false): only one from another region.
pub fn brawl(root: &Path) -> Option<bool> {
    let mut found = None;
    let mut todo = vec![(root.to_path_buf(), 0)];
    while let Some((d, deep)) = todo.pop() {
        for e in fs::read_dir(d).into_iter().flatten().flatten() {
            let (f, Ok(m)) = (e.path(), e.metadata()) else { continue };
            if m.is_dir() {
                if deep < 4 && !f.join("pf").is_dir() && e.file_name() != *OURS {
                    todo.push((f, deep + 1));
                }
                continue;
            }
            let at = match crate::games::ending(&f).as_str() {
                "wbfs" => 0x200,
                "iso" => 0,
                _ => continue,
            };
            let mut head = vec![];
            let _ = File::open(&f).map(|f| f.take(0x210).read_to_end(&mut head));
            match head.get(at..at + 6) {
                Some(b"RSBE01") => return Some(true),
                Some(x) if x.starts_with(b"RSB") => found = Some(false),
                _ => {}
            }
        }
    }
    found
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    const GCT: [u8; 8] = [0, 0xD0, 0xC0, 0xDE, 0, 0xD0, 0xC0, 0xDE];

    fn zip_of(to: &Path, all: &[(&str, &[u8])]) {
        let mut z = zip::ZipWriter::new(Cursor::new(vec![]));
        for (n, d) in all {
            z.start_file(*n, zip::write::SimpleFileOptions::default()).unwrap();
            z.write_all(d).unwrap();
        }
        fs::write(to, z.finish().unwrap().into_inner()).unwrap();
    }

    fn plus(to: &Path, v: &str, fill: u8) {
        let big = [&GCT[..], &vec![fill; 100_000]].concat();
        let n = |t: &str| format!("Project+ v{v} (Wii)/{t}");
        let meta = format!("<version>{v}</version>");
        let (small, large) = ([fill; 9], [fill; 70_000]);
        let all: Vec<(String, &[u8])> = vec![
            (n("apps/project+/boot.elf"), &small),
            (n("apps/project+/meta.xml"), meta.as_bytes()),
            (n("private/wii/app/RSBE/hackless.elf"), b"no"),
            (n("Project+/RSBE01.GCT"), &big),
            (n("Project+/gc.txt"), b"RSBE??:\r\ncodeliststart = 80566528\r\ncodelistend = 80580000\r\nhooktype = 7\r\npoke(800042B8, 60000000)"),
            (n("Project+/pf/fighter/a.pac"), &large),
            (n("Project+/saves/x.sav"), b"new"),
        ];
        zip_of(to, &all.iter().map(|(a, b)| (a.as_str(), *b)).collect::<Vec<_>>());
    }

    #[test]
    fn plus_updates_and_back() {
        let t = tempfile::tempdir().unwrap();
        let (root, p) = (t.path().join("sd"), Progress::default());
        fs::create_dir(&root).unwrap();
        put(&root.join(CONFIG), b"RMCE01:\nhooktype = 1\nRSBE01:\nold = 1\n").unwrap();
        let (a, b) = (t.path().join("a.zip"), t.path().join("b.zip"));
        plus(&a, "3.2", 1);
        plus(&b, "3.2.1", 2);
        let m = look(&a).unwrap().unwrap();
        assert_eq!((m.name.as_str(), m.version.as_str()), ("Project+", "3.2"));
        install(&m, &root, true, &p).unwrap();
        let c = on_card(&root).unwrap();
        assert!(c.linked && c.before.is_none() && c.version == "3.2", "{c:?}");
        assert!(!root.join("private").exists() && root.join("apps/project+/boot.elf").exists());
        let k = text(&root.join(CONFIG));
        assert!(k.starts_with("RMCE01:\nhooktype = 1\nRSBE??:\ncodeliststart") && !k.contains("old") && k.ends_with("60000000)\n"), "{k}");
        // played in the meantime
        put(&root.join("Project+/saves/x.sav"), b"mine").unwrap();
        put(&root.join("Project+/rp/replay.bin"), b"r").unwrap();
        install(&look(&b).unwrap().unwrap(), &root, true, &p).unwrap();
        let c = on_card(&root).unwrap();
        assert_eq!((c.linked, c.version.as_str(), c.before), (true, "3.2.1", Some(("Project+".into(), "3.2".into()))));
        assert_eq!(fs::read(root.join("Project+/saves/x.sav")).unwrap(), b"mine");
        assert!(root.join("Project+/rp/replay.bin").exists());
        assert_eq!(fs::read(root.join("Project+/pf/fighter/a.pac")).unwrap()[0], 2);
        go_back(&root).unwrap();
        let c = on_card(&root).unwrap();
        assert_eq!((c.linked, c.version.as_str(), c.before), (true, "3.2", Some(("Project+".into(), "3.2.1".into()))));
        assert_eq!(fs::read(root.join("apps/project+/boot.elf")).unwrap()[0], 1);
        assert_eq!(fs::read(root.join("Project+/pf/fighter/a.pac")).unwrap()[0], 1);
        go_back(&root).unwrap();
        assert_eq!(on_card(&root).unwrap().version, "3.2.1");
        // its own updater changed the codes
        put(&root.join("Project+/RSBE01.GCT"), &GCT).unwrap();
        assert!(!on_card(&root).unwrap().linked);
        link(&root).unwrap();
        assert!(on_card(&root).unwrap().linked);
        // without keeping the old one
        install(&look(&a).unwrap().unwrap(), &root, false, &p).unwrap();
        let c = on_card(&root).unwrap();
        assert!(c.linked && c.before.is_none());
        assert_eq!(fs::read(root.join("Project+/saves/x.sav")).unwrap(), b"mine");
        take_off(&root, &p).unwrap();
        assert!(on_card(&root).is_none() && !root.join("Project+").exists() && !root.join(CODES).exists() && !root.join(OURS).exists());
        assert_eq!(text(&root.join(CONFIG)), "RMCE01:\nhooktype = 1\n");
    }

    #[test]
    fn project_m() {
        let t = tempfile::tempdir().unwrap();
        let (root, p, z) = (t.path().join("sd"), Progress::default(), t.path().join("projectm_homebrew3.6.zip"));
        let codes = [&GCT[..], &[7; 9000]].concat();
        let all: [(&str, &[u8]); 4] = [("projectm/pf/a.pac", b"x"), ("codes/RSBE01.gct", &codes), ("gameconfig.txt", b"RSBE01:\ncodeliststart = 80570000\ncodelistend = 80580000\n"), ("apps/projectm/boot.elf", b"e")];
        zip_of(&z, &all);
        fs::create_dir(&root).unwrap();
        let m = look(&z).unwrap().unwrap();
        assert_eq!((m.name.as_str(), m.version.as_str()), ("Project M", "3.6"));
        install(&m, &root, true, &p).unwrap();
        assert!(on_card(&root).unwrap().linked);
        // without the place for the codes it wouldn't start
        zip_of(&z, &all[..2]);
        assert!(look(&z).unwrap().is_err());
        // unpacked by hand, both as a drop and on a card
        let hand = t.path().join("hand");
        for (n, d) in all {
            put(&hand.join(n), d).unwrap();
        }
        assert_eq!(look(&hand).unwrap().unwrap().pieces.len(), 2);
        assert!(!on_card(&hand).unwrap().linked);
        link(&hand).unwrap();
        assert!(on_card(&hand).unwrap().linked);
        // something else
        zip_of(&z, &[("game.nes", b"NES")]);
        assert!(look(&z).is_none());
        assert!(is_newer("3.10", "3.9.1") && is_newer("3.2.1", "3.2") && !is_newer("3.2", "3.2"));
    }

    #[test]
    fn finds_brawl() {
        let t = tempfile::tempdir().unwrap();
        assert_eq!(brawl(t.path()), None);
        let mut d = vec![0; 0x300];
        d[0x200..0x206].copy_from_slice(b"RSBP01");
        put(&t.path().join("wbfs/x/RSBP01.wbfs"), &d).unwrap();
        assert_eq!(brawl(t.path()), Some(false));
        d[0x203] = b'E';
        put(&t.path().join("My games/b.wbfs"), &d).unwrap();
        assert_eq!(brawl(t.path()), Some(true));
    }
}
