//! Help with what Afterglow needs on the Wii. A PC can't change or see the inside of a Wii, so this fetches the official
//! programs to the SD card, and the person runs them from the Homebrew Channel. Each comes from its makers' own place, and
//! only exactly the versions that were looked at are accepted.
use crate::files::put;
use crate::install;
use crate::job::{Progress, Result};
use crate::package::{get, sha};
use std::fs;
use std::io::Read;
use std::path::Path;

pub struct Extra {
    pub name: &'static str,
    url: &'static str,
    /// where it goes, from the top of the card
    pub folder: &'static str,
    /// in the .zip: these have to be there and be right. Others are left out.
    files: &'static [(&'static str, &'static str)],
    /// this much of the path in the .zip is cut off
    cut: &'static str,
}

pub static CIOS: Extra = Extra {
    name: "d2x cIOS installer",
    url: "https://hbb1.oscwii.org/api/contents/d2x-cios-installer/d2x-cios-installer.zip",
    folder: "apps/d2x-cios-installer",
    cut: "apps/d2x-cios-installer/",
    files: &[
        ("apps/d2x-cios-installer/boot.dol", "f46f7ff56cb1b152e79a91e41dab0e553eb9d9df3a05a93ee60a44d3c6374131"),
        ("apps/d2x-cios-installer/meta.xml", "c466009fa1783c6067adb5d57fa5e6991bdc382f140fe250cc660c0bedc76484"),
        ("apps/d2x-cios-installer/icon.png", "25edf68c27aac00d6579af03a637a375b135d4e8d8ada8f686274b860691f255"),
        ("apps/d2x-cios-installer/ciosmaps.xml", "b63aad0b79afc6280c14ab1e0bfead47261c3561c018ed4263ce6c1de662cc88"),
        ("apps/d2x-cios-installer/Changelog.txt", "4ba2eb3f4cb1dd7886a1df6a7df86dc2aae13ab09ae58b176d46d6028a40d2b5"),
        ("apps/d2x-cios-installer/d2x-v11-beta3/ES.app", "2f3fedfd11f34318a69e19ae47f6340b4ed5bc6a86482e636753780b2350499f"),
        ("apps/d2x-cios-installer/d2x-v11-beta3/USBS.app", "be0b918c083480324ca0699ddf07f9b6e92de0f36132b3049c9a2778f2523d55"),
        ("apps/d2x-cios-installer/d2x-v11-beta3/FFSP.app", "053bac1d483fa195c7ef904bdb549de4f6f8065d95fd311ac80d1cda63889558"),
        ("apps/d2x-cios-installer/d2x-v11-beta3/DIPP.app", "2ea1593075912a31a2461c1fef4a1405fd7ae27ad46a052738753dcf1b3e8ca7"),
        ("apps/d2x-cios-installer/d2x-v11-beta3/MLOAD.app", "7b8317b20804758bdf959df5237a7dd5bb905a6df25044f6f6c0f08c183c4c98"),
        ("apps/d2x-cios-installer/d2x-v11-beta3/FAT.app", "f8b81d418253445a15773378d229c95cfc2be28da0d405d87a2f1b807c7ee214"),
        ("apps/d2x-cios-installer/d2x-v11-beta3/EHCI.app", "09bdca8023562aa6a1888b68e204a1204c720d9896a428756a443d939f22c031"),
    ],
};

pub static SYSCHECK: Extra = Extra {
    name: "SysCheck",
    url: "https://hbb1.oscwii.org/api/contents/SysCheckME/SysCheckME.zip",
    folder: "apps/SysCheckME",
    cut: "apps/SysCheckME/",
    files: &[
        ("apps/SysCheckME/boot.dol", "1904ad3fa4c40f6c4eb084e42a185e604bb64461b586ab367f9d066dd79902a7"),
        ("apps/SysCheckME/meta.xml", "c81aaad48ab11c148d88445b8452e5c2a467436410958a2a9c20291914b160eb"),
        ("apps/SysCheckME/icon.png", "345d10363dc12e1eb1e9a623d1bac6710d057fe9d184b6ee07f4d36d7c31afa0"),
    ],
};

/// Its makers allow no copies in other downloads, so it always comes from their own page.
pub static HACKMII: Extra = Extra {
    name: "HackMii Installer (BootMii)",
    url: "https://bootmii.org/hackmii_installer_v1.2.zip",
    folder: "apps/hackmii_installer_v1.2",
    cut: "hackmii_installer_v1.2/",
    files: &[],
};
const HACKMII_ZIP: &str = "32b7406956860ffb50d46f83e5fb6b8d67cd2612781cd97619d0c2371c84c945";

pub static PRIILOADER: Extra = Extra {
    name: "Priiloader installer",
    url: "https://hbb1.oscwii.org/api/contents/priiloader/priiloader.zip",
    folder: "apps/priiloader",
    cut: "apps/priiloader/",
    files: &[
        ("apps/priiloader/boot.dol", "f10f780a02ef9ff5b08c2665bebe81aa53961f80959ef3b67ec87eb4bc221d43"),
        ("apps/priiloader/meta.xml", "5fbfc485a3b53158be5d5d10d2ee76de3ff3bf0b4c56681d3ddafe2e18356385"),
        ("apps/priiloader/icon.png", "460ca3d656eea62595c792b1c20fa4086fd4dc52e7f456c0658972e21ff3ec78"),
        ("apps/priiloader/hacks_hash.ini", "aea1a0009a327298f0608809c240aaf0ca5f5de3b12ef7ad761901dc4cb74ff4"),
    ],
};

impl Extra {
    pub fn is_on(&self, root: &Path) -> bool {
        ["boot.dol", "boot.elf"].iter().any(|f| root.join(self.folder).join(f).exists())
    }

    /// Downloads and checks it. Gives the files as they go on the card.
    pub fn load(&self, p: &Progress) -> Result<Vec<(String, Vec<u8>)>> {
        p.say(format!("Downloading the {}", self.name));
        let zip = get(self.url, 20 << 20, p, false)?;
        self.open(&zip)
    }

    fn open(&self, zip: &[u8]) -> Result<Vec<(String, Vec<u8>)>> {
        let changed = || format!("The {} on the internet isn't the version this installer knows, so it was left alone. Look for a newer Afterglow Installer, or get it by hand.", self.name);
        let whole = self.files.is_empty();
        if whole && sha(zip) != HACKMII_ZIP {
            return Err(changed());
        }
        let mut z = zip::ZipArchive::new(std::io::Cursor::new(zip)).map_err(|_| changed())?;
        let mut all = vec![];
        for i in 0..z.len() {
            let mut f = z.by_index(i).map_err(|_| changed())?;
            let name = f.name().to_string();
            let want = self.files.iter().find(|x| x.0 == name).map(|x| x.1);
            if f.is_dir() || name.contains("..") || !whole && want.is_none() {
                continue;
            }
            // programs for a PC that sends files to the Wii
            let Some(rest) = name.strip_prefix(self.cut).filter(|r| !r.starts_with("wiiload")) else { continue };
            let mut data = vec![];
            f.by_ref().take(20 << 20).read_to_end(&mut data).map_err(|_| changed())?;
            if want.is_some_and(|w| w != sha(&data)) {
                return Err(changed());
            }
            all.push((format!("{}/{rest}", self.folder), data));
        }
        if all.is_empty() || all.len() < self.files.len() {
            return Err(changed());
        }
        Ok(all)
    }

    pub fn add(&self, root: &Path, p: &Progress) -> Result<()> {
        let all = self.load(p)?;
        install::place_all(root, &all, p)
    }
}

/* ------------------------------------------------------------ starting at power-on */
/// The small program that Priiloader keeps in the Wii. It opens Afterglow from the card (starter/).
pub const STARTER_PATH: &str = "apps/afterglow-start/boot.dol";
#[cfg(has_starter)]
pub const STARTER: Option<&[u8]> = Some(include_bytes!("../starter/build/afterglow-start.dol"));
#[cfg(not(has_starter))]
pub const STARTER: Option<&[u8]> = None;
const STARTER_META: &str = include_str!("../starter/meta.xml");

pub fn add_priiloader(root: &Path, p: &Progress) -> Result<()> {
    let mut all = PRIILOADER.load(p)?;
    let starter = STARTER.ok_or("This copy of the installer was made without the Afterglow starter.")?;
    all.push((STARTER_PATH.into(), starter.to_vec()));
    all.push(("apps/afterglow-start/meta.xml".into(), STARTER_META.into()));
    install::place_all(root, &all, p)
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum BootMii {
    /// its files aren't on this card
    No,
    /// its own screen, or whatever it was set to
    Usual,
    /// goes on to the Homebrew Channel by itself
    OpensHomebrew,
    /// Afterglow's own power-on screen is there
    Afterglow,
}

pub fn bootmii(root: &Path) -> BootMii {
    let d = root.join("bootmii");
    if d.join("ppcorig.elf").exists() || d.join("agmenu.elf").exists() {
        return BootMii::Afterglow;
    }
    if !d.join("armboot.bin").exists() || !d.join("ppcboot.elf").exists() {
        return BootMii::No;
    }
    let t = fs::read_to_string(d.join("bootmii.ini")).unwrap_or_default();
    let on = t.lines().any(|l| l.trim().replace(' ', "").eq_ignore_ascii_case("AUTOBOOT=HBC"));
    if on { BootMii::OpensHomebrew } else { BootMii::Usual }
}

/// Only these two lines change.
fn with_homebrew(ini: &str, on: bool) -> String {
    let is = |l: &str, k: &str| l.trim_start().to_ascii_uppercase().replace(' ', "").starts_with(&format!("{k}="));
    let mut t: Vec<&str> = ini.lines().filter(|l| !is(l, "AUTOBOOT") && !(on && is(l, "BOOTDELAY"))).collect();
    if on {
        // three seconds to stay in BootMii
        t.extend(["AUTOBOOT=HBC", "BOOTDELAY=3"]);
    }
    t.join("\r\n") + "\r\n"
}

pub fn set_bootmii(root: &Path, on: bool) -> Result<()> {
    let f = root.join("bootmii/bootmii.ini");
    let keep = root.join("bootmii/bootmii-before-afterglow.ini");
    if on {
        let old = match fs::read(&f) {
            Ok(d) => d,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => vec![],
            Err(e) => return Err(crate::files::say("read", &f, e)),
        };
        if !keep.exists() {
            put(&keep, &old)?;
        }
        put(&f, with_homebrew(&String::from_utf8_lossy(&old), true).as_bytes())
    } else if let Ok(old) = fs::read(&keep) {
        put(&f, &old)?;
        fs::remove_file(&keep).map_err(|e| crate::files::say("remove", &keep, e))
    } else {
        let now = fs::read_to_string(&f).unwrap_or_default();
        put(&f, with_homebrew(&now, false).as_bytes())
    }
}

/* ------------------------------------------------------------ what SysCheck found */
#[derive(Debug, Clone, PartialEq, Default)]
pub struct Report {
    /// a Wii U
    pub wii_u: bool,
    /// "d2x-v11beta3", at 249, which Afterglow uses
    pub cios: Option<String>,
    /// 249 is there, but not the usual kind
    pub other_cios: bool,
    pub priiloader: bool,
}

pub fn report(root: &Path) -> Option<Report> {
    let t = fs::read(root.join("SysCheck.csv")).ok()?;
    read_report(&String::from_utf8_lossy(&t))
}

fn read_report(t: &str) -> Option<Report> {
    let mut r = Report::default();
    let mut any = false;
    for l in t.lines().map(str::trim) {
        r.priiloader |= l.starts_with("Priiloader");
        let (v, l) = match l.strip_prefix('v') {
            Some(x) if x.starts_with("IOS") => (true, x),
            _ => (false, l),
        };
        let Some(rest) = l.strip_prefix("IOS") else { continue };
        let n: String = rest.chars().take_while(|c| c.is_ascii_digit()).collect();
        any |= !n.is_empty();
        r.wii_u |= v;
        if n != "249" {
            continue;
        }
        match rest.split_once("Info: ").map(|x| x.1.split(')').next().unwrap_or("").trim()) {
            Some(i) if i.to_ascii_lowercase().contains("d2x") => r.cios = Some(i.to_string()),
            _ => r.other_cios = !rest.contains("Stub") && !rest.contains("stub"),
        }
    }
    any.then_some(r)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bootmii_ini() {
        let old = "# my file\nVIDEO=PROGRESSIVE\n#AUTOBOOT=SYSMENU\nautoboot = SYSMENU\nBOOTDELAY=0\n";
        let new = with_homebrew(old, true);
        assert_eq!(new, "# my file\r\nVIDEO=PROGRESSIVE\r\n#AUTOBOOT=SYSMENU\r\nAUTOBOOT=HBC\r\nBOOTDELAY=3\r\n");
        let t = tempfile::tempdir().unwrap();
        let root = t.path();
        assert_eq!(bootmii(root), BootMii::No);
        for (f, d) in [("armboot.bin", "x"), ("ppcboot.elf", "x"), ("bootmii.ini", old)] {
            put(&root.join("bootmii").join(f), d.as_bytes()).unwrap();
        }
        assert_eq!(bootmii(root), BootMii::Usual);
        set_bootmii(root, true).unwrap();
        set_bootmii(root, true).unwrap();
        assert_eq!(bootmii(root), BootMii::OpensHomebrew);
        set_bootmii(root, false).unwrap();
        assert_eq!(fs::read_to_string(root.join("bootmii/bootmii.ini")).unwrap(), old);
        put(&root.join("bootmii/ppcorig.elf"), b"x").unwrap();
        assert_eq!(bootmii(root), BootMii::Afterglow);
    }

    #[test]
    fn reports() {
        // made from the lines that SysCheck's source writes
        let t = "SysCheck ModMii Edition v2.5.0\r\nRegion: NTSC-U\r\nPriiloader installed\r\n\r\nIOS58 (rev 6176): USB 2.0\r\nIOS249[56] (rev 65535, Info: d2x-v11beta3): Trucha Bug, NAND Access, USB 2.0\r\nIOS254 (rev 65281): BootMii\r\n";
        let r = read_report(t).unwrap();
        assert_eq!(r, Report { wii_u: false, cios: Some("d2x-v11beta3".into()), other_cios: false, priiloader: true });
        let r = read_report("IOS58 (rev 6176): USB 2.0\nIOS249[38] (rev 17): x").unwrap();
        assert!(r.cios.is_none() && r.other_cios);
        assert!(read_report("IOS58 (rev 6176): x").unwrap().cios.is_none());
        assert!(read_report("vIOS58 (rev 6432): x").unwrap().wii_u);
        assert!(read_report("something else").is_none());
    }
}
