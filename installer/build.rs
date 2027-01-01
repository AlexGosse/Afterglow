fn main() {
    println!("cargo::rustc-check-cfg=cfg(has_starter)");
    println!("cargo::rerun-if-changed=starter/build/afterglow-start.dol");
    println!("cargo::rerun-if-env-changed=AFTERGLOW_RELEASE");
    let there = std::path::Path::new("starter/build/afterglow-start.dol").exists();
    if there {
        println!("cargo::rustc-cfg=has_starter");
    } else if std::env::var_os("AFTERGLOW_RELEASE").is_some() {
        panic!("build starter/ first");
    }
    #[cfg(windows)]
    {
        let mut r = winresource::WindowsResource::new();
        r.set_icon("assets/icon.ico").set("ProductName", "Afterglow Installer").set("FileDescription", "Afterglow Installer");
        r.set_manifest(include_str!("assets/windows.manifest"));
        r.compile().unwrap();
    }
}
