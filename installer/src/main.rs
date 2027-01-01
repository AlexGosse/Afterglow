#![cfg_attr(all(windows, not(debug_assertions)), windows_subsystem = "windows")]
//! The installer's window. Everything that takes time runs in the background (job.rs).
mod look;
mod scene;
mod texts;
mod window;

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        // the second copy of this program, with an administrator's rights, for formatting alone
        #[cfg(windows)]
        Some("--format-drive") => std::process::exit(installer::windows::format_worker(&args[1..])),
        // for GitHub: a real format, permission and all, of a drive that is only a file
        #[cfg(windows)]
        Some("--test-format") if std::env::var_os("AFTERGLOW_TEST_VIRTUAL").is_some() => {
            let d = installer::drives::list().into_iter().find(|d| d.name.contains("Virtual Disk"));
            let r = d.ok_or("no virtual drive".to_string()).and_then(|d| installer::reformat::format_and_find(&d, "AFTERGLOW"));
            let out = args.get(1).cloned().unwrap_or("format.txt".into());
            let _ = std::fs::write(out, format!("{r:?}"));
            std::process::exit(r.is_err() as i32);
        }
        // for GitHub: the plain .zip
        Some("--make-zip") => {
            let p = installer::job::Progress::default();
            let r = installer::package::newest(&p).and_then(|l| {
                let files = installer::package::load(&l, &installer::package::store(), &p)?;
                let to = args.get(1).cloned().unwrap_or_else(|| format!("Afterglow-{}-sd-card.zip", l.update));
                installer::package::write_zip(&l, &files, to.as_ref())
            });
            if let Err(e) = r {
                eprintln!("{e}");
                std::process::exit(1);
            }
        }
        _ => window::open(),
    }
}
