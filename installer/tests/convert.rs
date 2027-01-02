//! AFTERGLOW_TEST_ISO=a Wii disc's .iso: every kind of packed file becomes a .wbfs that the tool "wit" finds in order.
use installer::{games, job::Progress};
use nod::{common::Format, read::{DiscOptions, DiscReader}, write::{DiscWriter, FormatOptions, ProcessOptions}};
use std::{fs, io::{Seek, SeekFrom, Write}, path::Path, process::Command};

fn pack(iso: &Path, to: &Path, f: Format) {
    let d = DiscReader::new(iso, &DiscOptions::default()).unwrap();
    let w = DiscWriter::new(d, &FormatOptions::new(f)).unwrap();
    let mut o = fs::File::create(to).unwrap();
    let end = w.process(|b, _, _| o.write_all(&b), &ProcessOptions::default()).unwrap();
    if !end.header.is_empty() {
        o.seek(SeekFrom::Start(0)).unwrap();
        o.write_all(&end.header).unwrap();
    }
}

#[test]
fn every_kind() {
    let Some(iso) = std::env::var_os("AFTERGLOW_TEST_ISO") else { return eprintln!("skipped: no AFTERGLOW_TEST_ISO") };
    let iso = Path::new(&iso);
    let t = tempfile::tempdir_in(iso.parent().unwrap()).unwrap();
    let mut kinds = vec![("iso", None)];
    if std::env::var_os("AFTERGLOW_TEST_ISO_ONLY").is_none() {
        kinds.extend([("rvz", Some(Format::Rvz)), ("wia", Some(Format::Wia)), ("ciso", Some(Format::Ciso)), ("gcz", Some(Format::Gcz)), ("wbfs", Some(Format::Wbfs))]);
    }
    std::thread::scope(|s| {
        for (end, f) in kinds {
            let t = t.path();
            s.spawn(move || {
                let from = if f.is_some() { t.join(format!("game.{end}")) } else { iso.to_path_buf() };
                if let Some(f) = f {
                    pack(iso, &from, f);
                }
                let g = games::inspect(&from).unwrap_or_else(|e| panic!("{end}: {e}"));
                let root = t.join(format!("drive-{end}"));
                fs::create_dir(&root).unwrap();
                games::add(&g, &root, &Progress::default()).unwrap_or_else(|e| panic!("{end}: {e}"));
                assert!(games::is_there(&g, &root));
                let dir = root.join(games::place(&g));
                let dir = if dir.is_dir() { dir } else { dir.parent().unwrap().to_path_buf() };
                let mut files: Vec<_> = fs::read_dir(&dir).unwrap().flatten().map(|f| (f.file_name(), f.metadata().unwrap().len())).collect();
                files.sort();
                eprintln!("{end}: {files:?}");
                assert!(files.iter().all(|f| f.1 < 4 << 30));
                let first = dir.join(&files.iter().find(|f| f.0.to_string_lossy().ends_with(".wbfs")).unwrap().0);
                let o = Command::new("wit").arg("verify").arg(&first).output().unwrap();
                let text = String::from_utf8_lossy(&o.stdout);
                assert!(o.status.success() && text.contains("+OK"), "{end}: {text}");
            });
        }
    });
}
