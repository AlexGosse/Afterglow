//! On Windows, as administrator, with a file that acts as a drive ("Microsoft Virtual Disk"), made by test-drive.ps1:
//! AFTERGLOW_TEST_VIRTUAL=1 cargo test --test windows -- --ignored
#![cfg(windows)]
use installer::{drives, files, games, install, job::Progress, reformat};
use std::{fs, path::Path, process::Command};

fn virtual_drive() -> drives::Drive {
    let all = drives::list();
    eprintln!("{all:#?}");
    let mut v: Vec<_> = all.into_iter().filter(|d| d.name.contains("Virtual Disk")).collect();
    assert_eq!(v.len(), 1);
    v.remove(0)
}

#[test]
#[ignore]
fn keep_and_format() {
    let d = virtual_drive();
    assert!(matches!(d.state(), drives::State::Bad(_)), "NTFS is not for the Wii");
    assert!(d.can_format());
    let old = d.volume().unwrap().root.clone();
    eprintln!("on it: {:?}", d.contents());
    files::put(&old.join("My games/ä ö/save.bin"), &vec![7; 5_000_000]).unwrap();
    fs::File::create(old.join("film.mkv")).unwrap().set_len((4 << 30) + 5).unwrap();
    let pc = tempfile::tempdir().unwrap();
    let p = Progress::default();
    // a wrong mark must not touch anything
    let worker = |mark: u32| Command::new(env!("CARGO_BIN_EXE_afterglow-installer")).args(["--format-drive", &d.number.to_string(), &mark.to_string(), "GAMES"]).status().unwrap().code();
    assert_eq!(worker(d.mark() ^ 1), Some(10));
    assert!(old.join("My games/ä ö/save.bin").exists());
    // format_and_find starts its own program, which is this test here, so the real one is started directly (--test-format tries that way)
    let done = reformat::run(&d, Some(pc.path().join("copy")), &p, |d| {
        assert_eq!(worker(d.mark()), Some(0));
        Ok(virtual_drive().volume().unwrap().root.clone())
    })
    .unwrap();
    assert_eq!(done.left.len(), 1, "{:?}", done.left);
    let root = &done.root;
    assert_eq!(fs::read(root.join("My games/ä ö/save.bin")).unwrap(), vec![7; 5_000_000]);
    assert!(!root.join("film.mkv").exists());

    let now = virtual_drive();
    let v = now.volume().unwrap();
    assert_eq!((v.kind.as_str(), v.label.as_str()), ("FAT32", "GAMES"));
    assert!(matches!(now.state(), drives::State::Good), "{:?}", now.state());
    eprintln!("{} of {} free, {} bytes in all", v.free, v.total, now.size);
    let letter = root.to_string_lossy().trim_end_matches('\\').to_string();
    let c = Command::new("chkdsk").arg(&letter).output().unwrap();
    eprintln!("{}", String::from_utf8_lossy(&c.stdout));
    assert!(c.status.success());

    // a folder in place of a game, to see that Windows writes well to it
    install::try_write(root).unwrap();
    let rom = pc.path().join("Little Game.nes");
    files::put(&rom, &[&b"NES\x1a\x02\x01"[..], &[0; 10], &[3; 40960]].concat()).unwrap();
    let g = games::inspect(&rom).unwrap();
    games::add(&g, root, &p).unwrap();
    assert!(games::is_there(&g, root) && Path::new(root).join("roms/nes").is_dir());
}
