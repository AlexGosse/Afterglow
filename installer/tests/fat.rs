//! Checks the formatter with the usual tools for FAT: fsck.fat and mtools. Skipped where they aren't there.
use installer::drives::{Bus, Drive, Volume};
use installer::job::Progress;
use installer::{fat32, files, reformat};
use std::fs::{self, File};
use std::io::{self, Seek, SeekFrom, Write};
use std::process::Command;

/// Only the partition, as a file of its own.
struct Part(File);
impl Write for Part {
    fn write(&mut self, d: &[u8]) -> io::Result<usize> {
        // holes instead of empty pieces
        if d.iter().all(|&b| b == 0) {
            self.0.seek(SeekFrom::Current(d.len() as i64))?;
            return Ok(d.len());
        }
        self.0.write(d)
    }
    fn flush(&mut self) -> io::Result<()> {
        self.0.flush()
    }
}
impl Seek for Part {
    fn seek(&mut self, to: SeekFrom) -> io::Result<u64> {
        let SeekFrom::Start(n) = to else { panic!() };
        self.0.seek(SeekFrom::Start(n.checked_sub(1 << 20).expect("before the partition")))
    }
}

#[test]
fn checked_by_others() {
    if Command::new("fsck.fat").output().is_err() || Command::new("mcopy").arg("-V").output().is_err() {
        eprintln!("skipped: no dosfstools or mtools");
        return;
    }
    let t = tempfile::tempdir().unwrap();
    for bytes in [128u64 << 20, 1 << 30, 4_000_000_000, 32_010_928_128, 64_021_856_256, 320_072_933_376] {
        let l = fat32::layout(bytes).unwrap();
        let img = t.path().join("part.img");
        let f = File::create(&img).unwrap();
        f.set_len(l.sectors as u64 * 512).unwrap();
        fat32::write(&mut Part(f), &l, "my wii", 0x1234ABCD, |_, _| {}).unwrap();
        let o = Command::new("fsck.fat").args(["-n", "-v"]).arg(&img).output().unwrap();
        let text = String::from_utf8_lossy(&o.stdout);
        assert!(o.status.success(), "{bytes}: {text}");
        assert!(text.contains("32 bit entries"), "{text}");
        // another program puts a file on it and reads it back
        let (a, b) = (t.path().join("a"), t.path().join("b"));
        fs::write(&a, vec![42u8; 3_000_000]).unwrap();
        for args in [vec![a.to_str().unwrap(), "::/Game [RMCE01].wbfs"], // for mcopy, [ ] in a name to read would mean a choice of letters
            vec!["::/Game ?RMCE01?.wbfs", b.to_str().unwrap()]] {
            let o = Command::new("mcopy").arg("-i").arg(&img).args(args).output().unwrap();
            assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
        }
        assert!(fs::read(&a).unwrap() == fs::read(&b).unwrap());
        assert!(Command::new("fsck.fat").arg("-n").arg(&img).output().unwrap().status.success());
        fs::remove_file(&b).unwrap();
        let table = fat32::partition_table(&l, 1);
        assert_eq!((table[450], &table[510..]), (0x0C, &[0x55, 0xAA][..]));
    }
}

#[test]
fn kept_and_put_back() {
    let t = tempfile::tempdir().unwrap();
    let (old, new, pc) = (t.path().join("old"), t.path().join("new"), t.path().join("pc"));
    for (f, n) in [("a.txt", 5), ("Spiele/Ä ö/b.bin", 3_000_000), ("$RECYCLE.BIN/x", 9), ("empty file", 0)] {
        files::put(&old.join(f), &vec![9; n]).unwrap();
    }
    fs::create_dir_all(old.join("empty/folder")).unwrap();
    // too big for FAT32, and no game
    File::create(old.join("film.mkv")).unwrap().set_len((4 << 30) + 5).unwrap();
    fs::create_dir(&new).unwrap();
    let drive = Drive {
        number: 1,
        name: "x".into(),
        serial: "y".into(),
        bus: Bus::Usb,
        size: 64 << 30,
        sector: 512,
        gpt: false,
        parts: 1,
        volumes: vec![Volume { root: old.clone(), label: "".into(), kind: "NTFS".into(), total: 1, free: 1 }],
    };
    let p = Progress::default();
    // no permission: nothing happens
    let e = reformat::run(&drive, Some(pc.join("one")), &p, |_| Err("No.".into())).err().unwrap();
    assert!(e.contains("No.") && e.contains("one"));
    assert!(old.join("a.txt").exists());
    let done = reformat::run(&drive, Some(pc.join("two")), &p, |_| Ok(new.clone())).unwrap();
    assert_eq!(done.left.len(), 1, "{:?}", done.left);
    assert!(done.left[0].starts_with("film.mkv"));
    assert_eq!(fs::read(new.join("Spiele/Ä ö/b.bin")).unwrap().len(), 3_000_000);
    assert!(new.join("empty/folder").is_dir() && new.join("empty file").exists());
    assert!(!new.join("film.mkv").exists() && pc.join("two/film.mkv").exists() && !new.join("$RECYCLE.BIN").exists());
    // a part that Windows can't read: refused before anything is done
    let mut odd = drive.clone();
    odd.parts = 2;
    assert!(reformat::run(&odd, Some(pc.join("three")), &p, |_| panic!()).is_err());
}
