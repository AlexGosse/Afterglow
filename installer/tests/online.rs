//! Needs the internet, so it only runs when asked: cargo test --test online -- --ignored
use installer::{extras, files, install, job::Progress, package};
use std::{collections::BTreeMap, fs, path::Path};

fn all(root: &Path) -> BTreeMap<String, Vec<u8>> {
    let mut m = BTreeMap::new();
    let mut todo = vec![root.to_path_buf()];
    while let Some(d) = todo.pop() {
        for e in fs::read_dir(d).unwrap().flatten() {
            if e.path().is_dir() { todo.push(e.path()) } else { m.insert(e.path().strip_prefix(root).unwrap().to_string_lossy().replace('\\', "/"), fs::read(e.path()).unwrap()); }
        }
    }
    m
}

#[test]
#[ignore]
fn install_and_undo() {
    let (card, store) = (tempfile::tempdir().unwrap(), tempfile::tempdir().unwrap());
    let (root, p) = (card.path(), Progress::default());
    files::put(&root.join("apps/wiiflow/boot.dol"), b"somebody's WiiFlow").unwrap();
    files::put(&root.join("private/save.bin"), b"save").unwrap();
    let before = all(root);
    let list = package::newest(&p).unwrap();
    let got = package::load(&list, store.path(), &p).unwrap();
    install::install(root, &got, &p).unwrap();
    assert_eq!(install::version(root).unwrap(), list.update);
    for f in &list.files {
        assert_eq!(package::sha(&fs::read(root.join(&f.path)).unwrap()), f.sha, "{}", f.path);
    }
    // once more over it, as for a repair
    install::install(root, &got, &p).unwrap();
    assert!(install::can_undo(root));
    install::undo(root, &p).unwrap();
    let after = all(root);
    for (k, v) in &before {
        assert_eq!(after.get(k), Some(v), "{k}");
    }
    eprintln!("left after undo: {:?}", after.keys().filter(|k| !before.contains_key(*k)).collect::<Vec<_>>());
}

#[test]
#[ignore]
fn extras_still_there() {
    let card = tempfile::tempdir().unwrap();
    for x in [&extras::SYSCHECK, &extras::CIOS, &extras::HACKMII, &extras::PRIILOADER] {
        x.add(card.path(), &Progress::default()).unwrap_or_else(|e| panic!("{}: {e}", x.name));
        assert!(x.is_on(card.path()), "{}", x.name);
    }
    eprintln!("{:#?}", all(card.path()).iter().map(|(k, v)| (k.clone(), v.len())).collect::<Vec<_>>());
}
