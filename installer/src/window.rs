use crate::look::*;
use crate::scene::{self, art};
use crate::texts::{self, *};
use eframe::egui::{self, Align, Color32, CornerRadius, Layout, RichText, ScrollArea, Sense, Stroke, Ui, vec2};
use installer::drives::{self, Bus, Drive, State};
use installer::extras::{self, BootMii, Report};
use installer::files::{self, size_text};
use installer::games::{self, Game, System};
use installer::job::{Job, Progress, Result, STOPPED};
use installer::mods::{self, Mod, OnCard};
use installer::{install, package, reformat, slippi};
use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};
use std::sync::mpsc::{Receiver, Sender, channel};
use std::time::{Duration, Instant};

#[derive(Clone, Copy, PartialEq)]
enum Page {
    Start,
    Drives,
    Install,
    Games,
    Mods,
    Types,
}

const PAGES: [(Page, &str); 6] = [(Page::Start, "What you need"), (Page::Drives, "Drives"), (Page::Install, "Install"), (Page::Games, "Add games"), (Page::Mods, "Project M"), (Page::Types, "File types")];
/// Slippi Online inside Afterglow, in updates that have it
const SLIPPI: &str = "apps/wiiflow/bins/slippi-online.dol";
/// the first update whose sign-in page takes the login over the network
const SIGN_IN: u32 = 50;
const LOGIN: &str = "slippwii/user.json";
/// how long the opening takes, in seconds
const OPENING: f32 = 2.6;

#[derive(Clone, Copy, PartialEq)]
enum Console {
    Wii,
    WiiU,
    Mini,
}

/// Where something goes.
#[derive(Clone, PartialEq)]
struct Target {
    root: PathBuf,
    name: String,
    /// a folder on this PC, for cards that can't be put into it
    folder: bool,
}

/// What is known about a card, read in the background.
#[derive(Clone, Default, PartialEq)]
struct CardFacts {
    root: PathBuf,
    version: Option<String>,
    can_undo: bool,
    bootmii: Option<BootMii>,
    report: Option<Report>,
    has_apps: bool,
    cios: bool,
    check: bool,
    hackmii: bool,
    priiloader: bool,
    space: Option<(u64, u64)>,
    slippi: bool,
    login: bool,
    brawl: Option<bool>,
    on: Option<OnCard>,
}

impl CardFacts {
    fn look(root: &Path) -> Self {
        CardFacts {
            root: root.into(),
            version: install::version(root),
            can_undo: install::can_undo(root),
            bootmii: Some(extras::bootmii(root)),
            report: extras::report(root),
            has_apps: root.join("apps").is_dir(),
            cios: extras::CIOS.is_on(root),
            check: extras::SYSCHECK.is_on(root),
            hackmii: extras::HACKMII.is_on(root),
            priiloader: extras::PRIILOADER.is_on(root),
            space: files::space(root),
            slippi: root.join(SLIPPI).is_file(),
            login: root.join(LOGIN).is_file(),
            brawl: None,
            on: None,
        }
    }
}

enum Row {
    Ready(Box<Game>),
    /// a name and why not
    Not(String, String),
    Done(Box<Game>),
    Failed(Box<Game>, String),
}

enum News {
    Drives(Vec<Drive>, Vec<CardFacts>),
    Update(Result<package::List>),
    Plus(Option<String>),
    Cover(String, Option<egui::ColorImage>),
}

enum Work {
    Look(Job<Looked>),
    Small(Job<String>),
    Setup(Job<String>),
    Format(Job<reformat::Done>, bool),
    Copy(Job<Vec<(PathBuf, Option<usize>, Result<()>)>>),
}

#[derive(Default)]
struct Looked {
    rows: Vec<Row>,
    /// a mod, or why it isn't one
    mods: Vec<Result<Mod>>,
}

enum Box_ {
    Message(String, String, Mark),
    Format(Drive, FormatAsk),
    Undo,
    TakeOff,
    SignIn(SignIn),
}

struct FormatAsk {
    keep: bool,
    sure: bool,
    names: (Vec<String>, usize),
    label: String,
}

/// Slippi's login goes straight to the Wii.
#[derive(Default)]
struct SignIn {
    file: Option<PathBuf>,
    /// waits for the browser since then
    web: Option<(std::time::SystemTime, Instant)>,
    /// saved by the browser just for this, so it goes away again
    temporary: bool,
    to_wii: bool,
    address: String,
    digits: String,
    step: SignStep,
    error: Option<String>,
}

impl Drop for SignIn {
    fn drop(&mut self) {
        if self.temporary
            && let Some(f) = &self.file
        {
            let _ = std::fs::remove_file(f);
        }
    }
}

#[derive(Default)]
enum SignStep {
    #[default]
    Ready,
    Looking(Job<slippi::Link>),
    Digits(slippi::Link),
    Sending(Job<(String, String)>),
    Done(String, String),
}

fn pick_login() -> Option<PathBuf> {
    rfd::FileDialog::new().set_title("Your Slippi login (user.json)").add_filter("Slippi login", &["json"]).pick_file()
}

/// Collected while drawing, done afterward.
enum Act {
    Go(Page),
    Card(Option<Target>),
    Usb(Option<Target>),
    PickFolder(bool),
    AskFormat(Box<Drive>),
    Format(Box<Drive>, bool, String),
    Install,
    AskUndo,
    Undo,
    Zip,
    Extra(&'static extras::Extra),
    Priiloader,
    BootMii(bool),
    PickGames,
    Add(Vec<PathBuf>),
    Remove(usize),
    ClearDone,
    Copy,
    Open(String),
    Licenses,
    Setup,
    Link,
    GoBack,
    AskTakeOff,
    TakeOff,
    DropMod,
    Login(PathBuf),
    SignIn,
}

/// What a mod still lacks in room; worked out once, because it walks through the card.
#[derive(Default)]
struct Room(std::cell::RefCell<Option<(String, u64)>>);

impl Room {
    fn get(&self, root: &Path, m: &Mod, keep: bool, on: Option<&OnCard>) -> u64 {
        let key = format!("{root:?} {} {} {} {keep} {on:?}", m.name, m.version, m.size);
        let mut c = self.0.borrow_mut();
        if c.as_ref().is_none_or(|c| c.0 != key) {
            *c = Some((key, mods::missing(m, root, keep)));
        }
        c.as_ref().unwrap().1
    }
}

struct App {
    room: Room,
    page: Page,
    console: Console,
    wii: bool,
    gamecube: bool,
    old: bool,
    drives: Vec<Drive>,
    looked: bool,
    facts: HashMap<PathBuf, CardFacts>,
    card: Option<Target>,
    usb: Option<Target>,
    /// the person chose, so nothing is chosen for them any more
    chosen: (bool, bool),
    newest: Option<Result<package::List>>,
    rows: Vec<Row>,
    /// dropped in, not on the card yet
    new_mod: Option<Mod>,
    keep_old: bool,
    newest_plus: Option<String>,
    covers: HashMap<String, Option<egui::TextureHandle>>,
    show_covers: bool,
    asked: HashSet<String>,
    work: Option<Work>,
    open: Option<Box_>,
    news: (Sender<News>, Receiver<News>),
    /// roots to look at, for the thread that watches the drives
    watch: Sender<Vec<PathBuf>>,
    began: Instant,
    /// when the page was opened
    turned: Instant,
    sun: egui::Pos2,
    lean: f32,
    shot: Option<(PathBuf, Instant)>,
}

pub fn open() {
    let icon = eframe::icon_data::from_png_bytes(include_bytes!("../assets/icon.png")).unwrap_or_default();
    let v = egui::ViewportBuilder::default().with_inner_size([1160.0, 760.0]).with_min_inner_size([920.0, 600.0]).with_icon(icon).with_title("Afterglow Installer");
    // for pictures of a whole page
    let v = match std::env::var("AFTERGLOW_TRY_HEIGHT").ok().and_then(|h| h.parse().ok()) {
        Some(h) => v.with_inner_size([1160.0, h]),
        None => v,
    };
    let options = eframe::NativeOptions { viewport: v, centered: true, ..Default::default() };
    if let Err(e) = eframe::run_native("Afterglow Installer", options, Box::new(|cc| Ok(Box::new(App::new(cc))))) {
        rfd::MessageDialog::new()
            .set_level(rfd::MessageLevel::Error)
            .set_title("Afterglow Installer")
            .set_description(format!("The window could not be opened: {e}\n\nAn update of your PC's graphics driver may help. You can also use the .zip for the SD card from\n{PROJECT}"))
            .show();
    }
}

impl App {
    fn new(cc: &eframe::CreationContext<'_>) -> Self {
        crate::look::set(&cc.egui_ctx);
        scene::load(&cc.egui_ctx);
        #[cfg(windows)]
        installer::windows::dark_title();
        let news = channel();
        let (watch, roots) = channel::<Vec<PathBuf>>();
        let (tell, ctx) = (news.0.clone(), cc.egui_ctx.clone());
        std::thread::spawn(move || {
            let mut watched: Vec<PathBuf> = vec![];
            // looking for Brawl takes longer, so that isn't done each time
            let mut slow: HashMap<PathBuf, (Instant, Option<bool>, Option<OnCard>)> = HashMap::new();
            loop {
                let d = drives::list();
                let mut all: Vec<PathBuf> = d.iter().filter_map(|d| d.volume()).filter(|v| !v.kind.is_empty()).map(|v| v.root.clone()).collect();
                all.extend(watched.iter().filter(|w| !all.contains(w)).cloned().collect::<Vec<_>>());
                let facts = all.iter().filter(|r| r.exists()).map(|r| {
                    let mut f = CardFacts::look(r);
                    if slow.get(r).is_none_or(|s| s.0.elapsed() > Duration::from_secs(20)) {
                        slow.insert(r.clone(), (Instant::now(), mods::brawl(r), mods::on_card(r)));
                    }
                    (_, f.brawl, f.on) = slow[r].clone();
                    f
                }).collect();
                if tell.send(News::Drives(d, facts)).is_err() {
                    return;
                }
                ctx.request_repaint();
                match roots.recv_timeout(Duration::from_secs(3)) {
                    Ok(r) => {
                        watched = r;
                        slow.clear();
                    }
                    Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => return,
                    _ => {}
                }
            }
        });
        let (tell, ctx) = (news.0.clone(), cc.egui_ctx.clone());
        std::thread::spawn(move || {
            let _ = tell.send(News::Update(package::newest(&Progress::default())));
            let _ = tell.send(News::Plus(mods::newest_plus(&Progress::default())));
            ctx.request_repaint();
        });
        let mut app = App {
            room: Room::default(),
            page: Page::Start,
            console: Console::Wii,
            wii: true,
            gamecube: true,
            old: true,
            drives: vec![],
            looked: false,
            facts: HashMap::new(),
            card: None,
            usb: None,
            chosen: (false, false),
            newest: None,
            rows: vec![],
            new_mod: None,
            keep_old: true,
            newest_plus: None,
            covers: HashMap::new(),
            show_covers: true,
            asked: HashSet::new(),
            work: None,
            open: None,
            news,
            watch,
            began: Instant::now(),
            turned: Instant::now(),
            sun: egui::pos2(0.6, 1.0),
            lean: 0.0,
            shot: None,
        };
        app.for_tests();
        app
    }

    /// Pictures of the pages without a person: AFTERGLOW_TRY_SHOT=file.png, _PAGE=0..5 (needed for the others), _DROP=files with ";" between them.
    fn for_tests(&mut self) {
        let Some(n) = std::env::var("AFTERGLOW_TRY_PAGE").ok().and_then(|n| n.parse::<usize>().ok()) else { return };
        self.page = PAGES[n.min(5)].0;
        self.shot = std::env::var_os("AFTERGLOW_TRY_SHOT").map(|f| (f.into(), Instant::now()));
        if std::env::var_os("AFTERGLOW_TRY_FORMAT").is_some()
            && let Some(d) = drives::list().into_iter().find(|d| matches!(d.state(), State::Bad(_)))
        {
            self.do_it(Act::AskFormat(Box::new(d)), None);
        }
        if std::env::var_os("AFTERGLOW_TRY_WORK").is_some() {
            self.work = Some(Work::Small(Job::start("Installing Afterglow", |p| {
                p.say("Copying games.dol");
                p.begin(100);
                p.add(64);
                std::thread::sleep(Duration::from_secs(60));
                Ok(String::new())
            })));
        }
        if let Ok(d) = std::env::var("AFTERGLOW_TRY_DROP") {
            self.do_it(Act::Add(d.split(';').map(PathBuf::from).collect()), None);
        }
    }

    fn fact(&self) -> Option<&CardFacts> {
        self.facts.get(&self.card.as_ref()?.root)
    }

    fn drive_at(&self, root: &Path) -> Option<&Drive> {
        self.drives.iter().find(|d| d.volumes.iter().any(|v| v.root == root))
    }

    fn take_news(&mut self, ctx: &egui::Context) {
        while let Ok(n) = self.news.1.try_recv() {
            match n {
                News::Drives(d, f) => {
                    self.drives = d;
                    self.looked = true;
                    self.facts = f.into_iter().map(|f| (f.root.clone(), f)).collect();
                    self.choose();
                }
                News::Update(u) => self.newest = Some(u),
                News::Plus(v) => self.newest_plus = v,
                News::Cover(id, i) => {
                    let t = i.map(|i| ctx.load_texture(&id, i, Default::default()));
                    self.covers.insert(id, t);
                }
            }
        }
    }

    /// Takes the obvious drives by itself, and lets go of those that were unplugged.
    fn choose(&mut self) {
        let here = |t: &Option<Target>, s: &Self| t.as_ref().is_some_and(|t| t.folder || s.drive_at(&t.root).is_some_and(|d| !matches!(d.state(), State::Bad(_))));
        if self.card.is_some() && !here(&self.card, self) {
            (self.card, self.chosen.0) = (None, false);
        }
        if self.usb.is_some() && !here(&self.usb, self) {
            (self.usb, self.chosen.1) = (None, false);
        }
        let fit: Vec<(bool, Target)> = self
            .drives
            .iter()
            .filter(|d| !matches!(d.state(), State::Bad(_)))
            .filter_map(|d| {
                let root = d.volume()?.root.clone();
                // a card in a USB reader looks like a USB stick
                let card = d.bus == Bus::Card || self.facts.get(&root).is_some_and(|f| f.version.is_some() || f.bootmii != Some(BootMii::No));
                Some((card, Target { root, name: d.title(), folder: false }))
            })
            .collect();
        if self.card.is_none() && !self.chosen.0 {
            let mut c = fit.iter().filter(|f| f.0);
            if let (Some(one), None) = (c.next(), c.next()) {
                self.card = Some(one.1.clone());
            }
        }
        if self.usb.is_none() && !self.chosen.1 {
            let mut u = fit.iter().filter(|f| !f.0 && Some(&f.1) != self.card.as_ref());
            if let (Some(one), None) = (u.next(), u.next()) {
                self.usb = Some(one.1.clone());
            }
        }
    }

    fn look_again(&self) {
        *self.room.0.borrow_mut() = None;
        let w = [&self.card, &self.usb].into_iter().flatten().filter(|t| t.folder).map(|t| t.root.clone()).collect();
        let _ = self.watch.send(w);
    }

    fn say(&mut self, title: &str, text: impl Into<String>, m: Mark) {
        self.open = Some(Box_::Message(title.into(), text.into(), m));
    }

    fn end_work(&mut self) {
        let Some(w) = &self.work else { return };
        match w {
            Work::Look(j) => {
                let Some(r) = j.finished() else { return };
                self.work = None;
                match r {
                    Ok(new) => {
                        let mut wrong = vec![];
                        for m in new.mods {
                            match m {
                                Ok(m) => self.new_mod = Some(m),
                                Err(e) => wrong.push(e),
                            }
                            self.do_it(Act::Go(Page::Mods), None);
                        }
                        if self.page == Page::Mods {
                            // things that have nothing to do with it are said here, because the list is on another page
                            for r in &new.rows {
                                match r {
                                    Row::Ready(g) if g.id == mods::BRAWL => {}
                                    Row::Ready(g) if g.id.starts_with("RSB") => wrong.push(format!("\"{}\" is Brawl from another region ({}). Project M only works with the American one (RSBE01).", g.title, g.id)),
                                    Row::Ready(g) => wrong.push(format!("\"{}\" isn't part of Project M. It waits for you under Add games.", g.title)),
                                    Row::Not(n, e) => wrong.push(format!("{n}: {e}")),
                                    _ => {}
                                }
                            }
                        }
                        if !wrong.is_empty() {
                            wrong.truncate(6);
                            self.say("Something doesn't fit", wrong.join("\n\n"), Mark::Warn);
                        }
                        for n in new.rows {
                            if self.page == Page::Mods && matches!(n, Row::Not(..)) {
                                continue;
                            }
                            let file = |r: &Row| match r {
                                Row::Ready(g) | Row::Done(g) | Row::Failed(g, _) => Some((g.file.clone(), g.inside)),
                                _ => None,
                            };
                            let f = file(&n);
                            // the same file again takes the place of the old line
                            self.rows.retain(|r| f.is_none() || file(r) != f);
                            self.rows.push(n);
                        }
                    }
                    Err(e) if e == STOPPED => {}
                    Err(e) => self.say("That didn't work", e, Mark::Bad),
                }
            }
            Work::Small(j) => {
                let Some(r) = j.finished() else { return };
                let title = j.title.clone();
                self.work = None;
                match r {
                    Ok(t) => self.say("Done", t, Mark::Good),
                    Err(e) => self.say(&format!("{title}: not finished"), e, Mark::Bad),
                }
            }
            Work::Setup(j) => {
                let Some(r) = j.finished() else { return };
                self.work = None;
                match r {
                    Ok(t) => {
                        self.new_mod = None;
                        for r in &mut self.rows {
                            if let Row::Ready(g) = r
                                && g.id == mods::BRAWL
                            {
                                *r = Row::Done(g.clone());
                            }
                        }
                        self.say("Project M is ready", t, Mark::Good);
                    }
                    Err(e) if e == STOPPED => {}
                    Err(e) => self.say("Project M isn't ready yet", e, Mark::Bad),
                }
            }
            Work::Format(j, was_card) => {
                let Some(r) = j.finished() else { return };
                let was_card = *was_card;
                self.work = None;
                match r {
                    Ok(d) => {
                        let mut t = "The drive is FAT32 now, and the Wii can read it.".to_string();
                        if let Some(c) = &d.copy {
                            t += &format!("\n\nYour files are back on it. There is still a copy on your PC, which you can delete when you have checked everything:\n{}", c.display());
                        }
                        if !d.left.is_empty() {
                            t += "\n\nThese couldn't go back and are only in that copy:";
                            for l in d.left.iter().take(8) {
                                t += &format!("\n- {l}");
                            }
                            if d.left.len() > 8 {
                                t += &format!("\n- and {} more", d.left.len() - 8);
                            }
                        }
                        let m = if d.left.is_empty() { Mark::Good } else { Mark::Warn };
                        if was_card {
                            self.card = None;
                            self.chosen.0 = false;
                        }
                        self.say("The drive is ready", t, m);
                    }
                    Err(e) => self.say("The drive wasn't finished", e, Mark::Bad),
                }
            }
            Work::Copy(j) => {
                let Some(r) = j.finished() else { return };
                self.work = None;
                match r {
                    Ok(all) => {
                        let (mut good, mut not) = (0, 0);
                        for (file, inside, r) in all {
                            let Some(row) = self.rows.iter_mut().find(|x| matches!(x, Row::Ready(g) if g.file == file && g.inside == inside)) else { continue };
                            let Row::Ready(g) = row else { continue };
                            let g = g.clone();
                            match r {
                                Ok(()) => {
                                    good += 1;
                                    *row = Row::Done(g);
                                }
                                Err(e) if e == STOPPED => {}
                                Err(e) => {
                                    not += 1;
                                    *row = Row::Failed(g, e);
                                }
                            }
                        }
                        let games = |n: i32| if n == 1 { "1 game is".to_string() } else { format!("{n} games are") };
                        if good > 0 {
                            let more = if not > 0 { format!("\n\n{} not copied. The list says why.", games(not)) } else { String::new() };
                            self.say(
                                "Games copied",
                                format!("{} on the drive. Afterglow finds them the next time it starts.\n\nBefore you unplug the drive, right-click it in Windows Explorer and choose Eject.{more}", games(good)),
                                if not > 0 { Mark::Warn } else { Mark::Good },
                            );
                        } else if not > 0 {
                            self.say("Nothing was copied", "The list says why for each game.", Mark::Bad);
                        }
                    }
                    Err(e) => self.say("Copying stopped", e, Mark::Bad),
                }
            }
        }
        self.look_again();
    }

    /* -------------------------------------------------------- doing things */
    fn do_it(&mut self, act: Act, ctx: Option<&egui::Context>) {
        let quiet = matches!(act, Act::Go(_) | Act::Open(_) | Act::Licenses);
        if self.work.is_some() && !quiet {
            return;
        }
        let card = self.card.as_ref().map(|c| c.root.clone());
        match act {
            Act::Go(p) => {
                if self.page != p {
                    (self.page, self.turned) = (p, Instant::now());
                }
            }
            Act::Open(url) => {
                if let Some(c) = ctx {
                    c.open_url(egui::OpenUrl::new_tab(url));
                }
            }
            Act::Licenses => {
                let f = package::store().join("licenses.txt");
                let ok = files::put(&f, include_bytes!("../THIRD-PARTY.txt")).is_ok();
                let with = if cfg!(windows) { "notepad" } else { "xdg-open" };
                if !ok || std::process::Command::new(with).arg(&f).spawn().is_err() {
                    self.say("Licenses", format!("The list is also at {PROJECT}, folder installer, THIRD-PARTY.txt."), Mark::Note);
                }
            }
            Act::Card(t) => {
                if t.is_some() && t == self.usb {
                    self.usb = None;
                }
                self.card = t;
                self.chosen.0 = true;
                self.look_again();
            }
            Act::Usb(t) => {
                if t.is_some() && t == self.card {
                    self.card = None;
                }
                self.usb = t;
                self.chosen.1 = true;
                self.look_again();
            }
            Act::PickFolder(for_card) => {
                if let Some(d) = rfd::FileDialog::new().set_title("Choose a folder").pick_folder() {
                    let t = Target { name: format!("Folder {}", d.display()), root: d, folder: true };
                    self.do_it(if for_card { Act::Card(Some(t)) } else { Act::Usb(Some(t)) }, ctx);
                }
            }
            Act::AskFormat(d) => {
                let label = d.volume().map(|v| v.label.clone()).filter(|l| !l.trim().is_empty()).unwrap_or("WII".into());
                let readable = d.volumes.iter().any(|v| !v.kind.is_empty());
                let ask = FormatAsk { keep: readable, sure: false, names: d.contents(), label };
                self.open = Some(Box_::Format(*d, ask));
            }
            Act::Format(d, keep, label) => {
                let to = if keep {
                    let base = rfd::FileDialog::new().set_title("Where on your PC should the files wait?").pick_folder();
                    let Some(base) = base else { return };
                    if d.volumes.iter().any(|v| base.starts_with(&v.root)) {
                        return self.say("Choose another folder", "That folder is on the drive that gets erased. Choose one on your PC.", Mark::Warn);
                    }
                    let name = |n| if n == 0 { "Afterglow drive copy".to_string() } else { format!("Afterglow drive copy {}", n + 1) };
                    (0..1000).map(|n| base.join(name(n))).find(|p| !p.exists())
                } else {
                    None
                };
                if keep && to.is_none() {
                    return;
                }
                self.open = None;
                let was_card = card.is_some_and(|c| d.volumes.iter().any(|v| v.root == c));
                let j = Job::start("Preparing the drive", move |p| reformat::run(&d, to, p, |d| reformat::format_and_find(d, &label)));
                self.work = Some(Work::Format(j, was_card));
            }
            Act::Install => {
                let Some(root) = card else { return };
                let j = Job::start("Installing Afterglow", move |p| {
                    install::try_write(&root)?;
                    let list = package::newest(p)?;
                    let files = package::load(&list, &package::store(), p)?;
                    install::install(&root, &files, p)?;
                    Ok(format!(
                        "Afterglow, Update {}, is on the card.\n\n1. Right-click the card in Windows Explorer and choose Eject.\n2. Put it into the Wii and open the Homebrew Channel.\n3. Start Afterglow.\n\nLater updates come over Wi-Fi: Settings, Updates.",
                        list.update
                    ))
                });
                self.work = Some(Work::Small(j));
            }
            Act::AskUndo => self.open = Some(Box_::Undo),
            Act::Undo => {
                let Some(root) = card else { return };
                self.open = None;
                self.work = Some(Work::Small(Job::start("Taking Afterglow off", move |p| {
                    install::undo(&root, p)?;
                    Ok("The installer's files are gone, and what was there before is back. Your games, saves and Afterglow's settings are still on the card.".into())
                })));
            }
            Act::Zip => {
                let Some(list) = self.newest.as_ref().and_then(|n| n.as_ref().ok()).cloned() else { return };
                let name = format!("Afterglow-{}-sd-card.zip", list.update);
                let Some(to) = rfd::FileDialog::new().set_file_name(name).add_filter("Zip", &["zip"]).save_file() else { return };
                self.work = Some(Work::Small(Job::start("Making the .zip", move |p| {
                    let files = package::load(&list, &package::store(), p)?;
                    package::write_zip(&list, &files, &to)?;
                    Ok(format!("Saved as {}.\n\nUnpack it to the top of an SD card. \"READ ME.txt\" inside has the steps.", to.display()))
                })));
            }
            Act::Extra(x) => {
                let Some(root) = card else { return };
                self.work = Some(Work::Small(Job::start(format!("Getting the {}", x.name), move |p| {
                    x.add(&root, p)?;
                    Ok(format!("The {} is on the card. It is in the Homebrew Channel's list now. Follow the steps on this page.", x.name))
                })));
            }
            Act::Priiloader => {
                let Some(root) = card else { return };
                self.work = Some(Work::Small(Job::start("Getting Priiloader", move |p| {
                    extras::add_priiloader(&root, p)?;
                    Ok("The Priiloader installer and the Afterglow starter are on the card. Follow the steps on this page.".into())
                })));
            }
            Act::BootMii(on) => {
                let Some(root) = card else { return };
                match extras::set_bootmii(&root, on) {
                    Ok(()) => self.look_again(),
                    Err(e) => self.say("That didn't work", e, Mark::Bad),
                }
            }
            Act::PickGames => {
                let mut ends: Vec<&str> = games::DISCS.to_vec();
                ends.extend(games::ROMS);
                ends.push("zip");
                if let Some(f) = rfd::FileDialog::new().set_title("Choose your games").add_filter("Games", &ends).add_filter("All files", &["*"]).pick_files() {
                    self.do_it(Act::Add(f), ctx);
                }
            }
            Act::Add(paths) => {
                if self.page != Page::Mods {
                    self.do_it(Act::Go(Page::Games), None);
                }
                self.work = Some(Work::Look(Job::start("Looking at your files", move |p| {
                    p.say("Looking for games");
                    let mut mods = vec![];
                    let mut paths = paths;
                    paths.retain(|x| match mods::look(x) {
                        Some(m) => {
                            mods.push(m);
                            false
                        }
                        None => true,
                    });
                    if paths.is_empty() {
                        return Ok(Looked { mods, ..Default::default() });
                    }
                    let single: HashSet<_> = paths.iter().filter(|x| !x.is_dir()).cloned().collect();
                    p.say("Looking through the folders");
                    let all = games::collect(&paths, p)?;
                    if all.is_empty() && mods.is_empty() {
                        return Err("There are no games in there that Afterglow knows. The page File types has all of them.".into());
                    }
                    p.begin(all.len() as u64);
                    let mut rows = vec![];
                    for f in all {
                        p.check()?;
                        let name = f.file_name().unwrap_or_default().to_string_lossy().into_owned();
                        p.say(&name);
                        match games::inspect(&f) {
                            Ok(g) => rows.push(Row::Ready(Box::new(g))),
                            // in a folder, a part of a game and a readme aren't worth a line
                            Err(_) if !single.contains(&f) && games::ending(&f) == "zip" => {}
                            Err(e) => rows.push(Row::Not(name, e)),
                        }
                        p.add(1);
                    }
                    Ok(Looked { rows, mods })
                })));
            }
            Act::DropMod => self.new_mod = None,
            Act::Setup => {
                let Some(card) = card else { return };
                let games = self.games_to().map(|t| t.root.clone()).unwrap_or(card.clone());
                let have = self.brawl_there();
                let brawl = self.brawl_row().filter(|_| !have).cloned();
                let (m, keep) = (self.new_mod.clone(), self.keep_old);
                self.work = Some(Work::Setup(Job::start("Setting up Project M", move |p| {
                    install::try_write(&card)?;
                    let size = brawl.as_ref().map_or(0, |b| b.size);
                    // together on one card, there has to be room for both
                    if let (Some(b), Some((free, _))) = (&brawl, files::space(&games)) {
                        let with = if games == card { m.as_ref().map_or(0, |m| m.size) } else { 0 };
                        if free < b.size.saturating_add(with) && free < (b.size / 2).saturating_add(with) {
                            return Err(format!("There isn't enough room: {} free, and Brawl needs up to {}{}.", size_text(free), size_text(b.size), if with > 0 { format!(", the mod {}", size_text(with)) } else { String::new() }));
                        }
                    }
                    p.begin(size + m.as_ref().map_or(0, |m| m.size));
                    if let Some(b) = &brawl {
                        p.say("Copying Brawl");
                        games::add(b, &games, p)?;
                        p.set(size);
                    }
                    if let Some(m) = &m {
                        mods::install(m, &card, keep, p)?;
                    } else if mods::on_card(&card).is_some_and(|o| !o.linked) {
                        mods::link(&card)?;
                    }
                    Ok("In Afterglow, open Games. Project M is in the list, beside Brawl.\n\nBefore you unplug the card and the drive, right-click them in Windows Explorer and choose Eject.".into())
                })));
            }
            Act::Link => {
                let Some(root) = card else { return };
                match mods::link(&root) {
                    Ok(()) => self.look_again(),
                    Err(e) => self.say("That didn't work", e, Mark::Bad),
                }
            }
            Act::GoBack => {
                let Some(root) = card else { return };
                self.work = Some(Work::Small(Job::start("Going back", move |p| {
                    p.firm(true);
                    mods::go_back(&root)?;
                    Ok("The version before is back. The newer one is kept, so you can change your mind the same way.".into())
                })));
            }
            Act::AskTakeOff => self.open = Some(Box_::TakeOff),
            Act::TakeOff => {
                let Some(root) = card else { return };
                self.open = None;
                self.work = Some(Work::Small(Job::start("Taking Project M off", move |p| {
                    p.firm(true);
                    mods::take_off(&root, p)?;
                    Ok("It is off the card. Brawl is still there.".into())
                })));
            }
            Act::Login(f) => {
                let Some(root) = card else { return };
                // never shown, never kept anywhere else
                match slippi::read_login(&f).and_then(|d| files::put(&root.join(LOGIN), &d)) {
                    Ok(()) => self.say("Your Slippi login is on the card", "Treat this card like a password: anyone who has the file slippwii/user.json can play as you.", Mark::Good),
                    Err(e) => self.say("That didn't work", e, Mark::Bad),
                }
                self.look_again();
            }
            Act::SignIn => {
                let mut s = SignIn::default();
                (s.file, s.to_wii) = (slippi::launcher_file(), self.wii_signs_in());
                self.open = Some(Box_::SignIn(s));
            }
            Act::Remove(i) => {
                if i < self.rows.len() {
                    self.rows.remove(i);
                }
            }
            Act::ClearDone => self.rows.retain(|r| matches!(r, Row::Ready(_))),
            Act::Copy => {
                let Some(root) = self.games_to().map(|t| t.root.clone()) else { return };
                let todo: Vec<Game> = self.rows.iter().filter_map(|r| if let Row::Ready(g) = r { Some((**g).clone()) } else { None }).collect();
                self.work = Some(Work::Copy(Job::start("Copying games", move |p| {
                    install::try_write(&root)?;
                    p.begin(todo.iter().map(|g| g.size).sum());
                    let mut all = vec![];
                    let mut before = 0;
                    for (i, g) in todo.iter().enumerate() {
                        let what = if g.convert { "Converting" } else { "Copying" };
                        p.say(format!("{what} {} ({} of {})", g.title, i + 1, todo.len()));
                        let r = games::add(g, &root, p).map(|_| ());
                        let stop = r.as_ref().is_err_and(|e| e == STOPPED);
                        all.push((g.file.clone(), g.inside, r));
                        if stop {
                            break;
                        }
                        before += g.size;
                        p.set(before);
                    }
                    Ok(all)
                })));
            }
        }
    }

    /// Whether there is an Afterglow that takes the login over the network.
    fn wii_signs_in(&self) -> bool {
        std::env::var_os("AFTERGLOW_TRY_LOGIN").is_some() || self.newest.as_ref().is_some_and(|n| n.as_ref().is_ok_and(|n| n.update.parse().is_ok_and(|n: u32| n >= SIGN_IN)))
    }

    fn brawl_row(&self) -> Option<&Game> {
        self.rows.iter().find_map(|r| match r {
            Row::Ready(g) if g.id == mods::BRAWL => Some(&**g),
            _ => None,
        })
    }

    fn brawl_there(&self) -> bool {
        [&self.usb, &self.card].into_iter().flatten().any(|t| self.facts.get(&t.root).is_some_and(|f| f.brawl == Some(true)))
    }

    fn games_to(&self) -> Option<&Target> {
        self.usb.as_ref().or(self.card.as_ref())
    }

    fn want_covers(&mut self, ctx: &egui::Context) {
        if !self.show_covers {
            return;
        }
        let ids: Vec<String> = self
            .rows
            .iter()
            .filter_map(|r| match r {
                Row::Ready(g) | Row::Done(g) | Row::Failed(g, _) if g.system.is_disc() => Some(g.id.clone()),
                _ => None,
            })
            .filter(|id| !self.asked.contains(id))
            .take(40)
            .collect();
        if ids.is_empty() {
            return;
        }
        self.asked.extend(ids.iter().cloned());
        let (tell, ctx) = (self.news.0.clone(), ctx.clone());
        std::thread::spawn(move || {
            for id in ids {
                // the place that the Wii itself gets them from
                let places: &[&str] = match id.as_bytes()[3] {
                    b'E' => &["US", "EN"],
                    b'J' => &["JA", "EN"],
                    _ => &["EN", "US"],
                };
                let p = Progress::default();
                let i = places.iter().find_map(|l| package::get_if_there(&format!("https://art.gametdb.com/wii/cover/{l}/{id}.png"), 2 << 20, &p)).and_then(|d| decode(&d));
                let _ = tell.send(News::Cover(id, i));
                ctx.request_repaint();
            }
        });
    }
}

/* ------------------------------------------------------------ drawing */
impl eframe::App for App {
    fn ui(&mut self, ui: &mut Ui, _: &mut eframe::Frame) {
        let ctx = ui.ctx().clone();
        self.take_news(&ctx);
        self.end_work();
        self.want_covers(&ctx);
        let mut acts = vec![];

        let dropped: Vec<PathBuf> = ctx.input(|i| i.raw.dropped_files.iter().map(|f| f.path().to_path_buf()).collect());
        if !dropped.is_empty() && self.open.is_none() {
            acts.push(Act::Add(dropped));
        }

        let t = self.began.elapsed().as_secs_f32();
        let all = ui.max_rect();
        self.sky(ui, all, t);
        // the opening: first the sun and the name, then everything else
        let shown = if self.shot.is_some() { 1.0 } else { smooth((t - OPENING + 0.9) / 0.9) };
        if shown < 1.0 {
            self.opening(ui, all, t, 1.0 - shown);
            if ctx.input(|i| i.pointer.any_pressed() || !i.keys_down.is_empty()) {
                self.began -= Duration::from_secs_f32(OPENING);
            }
        }
        let busy = self.work.as_ref().is_some_and(|w| !matches!(w, Work::Look(_)));
        let bar = if self.work.is_some() && !busy { 84.0 } else { 0.0 };
        let side = egui::Rect::from_min_max(all.min + vec2(18.0, 18.0), egui::pos2(all.left() + 238.0, all.bottom() - 18.0));
        let middle = egui::Rect::from_min_max(egui::pos2(side.right() + 8.0, all.top()), egui::pos2(all.right(), all.bottom() - bar));
        if !busy && shown > 0.0 {
            let put = |r| egui::UiBuilder::new().max_rect(r);
            ui.scope_builder(put(side), |ui| {
                ui.set_opacity(shown);
                self.side(ui, side, &mut acts);
            });
            let turn = smooth(self.turned.elapsed().as_secs_f32() / 0.35);
            ui.scope_builder(put(middle), |ui| {
                ui.set_opacity(shown * turn);
                ScrollArea::vertical().id_salt(self.page as u8).auto_shrink([false, false]).show(ui, |ui| {
                    let wide = (ui.available_width() - 44.0).min(980.0);
                    egui::Frame::new().inner_margin(egui::Margin { left: 22, right: 22, top: 26, bottom: 24 }).show(ui, |ui| {
                        ui.set_width(wide);
                        ui.add_space((1.0 - turn) * 18.0);
                        match self.page {
                            Page::Start => self.start(ui, &mut acts),
                            Page::Drives => self.drives(ui, &mut acts),
                            Page::Install => self.install(ui, &mut acts),
                            Page::Games => self.games(ui, &mut acts),
                            Page::Mods => self.mods(ui, &mut acts),
                            Page::Types => types(ui, &mut acts),
                        }
                    });
                });
            });
            if bar > 0.0 {
                let r = egui::Rect::from_min_max(egui::pos2(side.right() + 30.0, all.bottom() - bar), egui::pos2(all.right() - 22.0, all.bottom() - 18.0));
                glass(ui.painter(), r, 20);
                ui.scope_builder(put(r.shrink2(vec2(20.0, 10.0))), |ui| self.bar(ui));
            }
        }
        if busy {
            self.sunrise(ui, all, t);
        }
        self.boxes(&ctx, &mut acts);
        for a in acts {
            self.do_it(a, Some(&ctx));
        }
        // everything moves a little, but not while nobody can see it
        if !ctx.input(|i| i.viewport().minimized == Some(true)) {
            let quick = ctx.input(|i| i.viewport().focused != Some(false)) || t < OPENING;
            ctx.request_repaint_after(Duration::from_millis(if quick { 25 } else { 60 }));
        } else if self.work.is_some() {
            ctx.request_repaint_after(Duration::from_millis(500));
        }
        // no closing in the middle of something
        if ctx.input(|i| i.viewport().close_requested())
            && let Some(w) = &self.work
            && !matches!(w, Work::Look(_))
        {
            ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
            self.say("Still working", "Wait until it is finished, or press Stop first. Closing now could leave the drive half done.", Mark::Warn);
        }
        self.photo(&ctx);
    }
}

impl App {
    fn photo(&mut self, ctx: &egui::Context) {
        let Some((f, from)) = &self.shot else { return };
        ctx.request_repaint_after(Duration::from_millis(200));
        if from.elapsed() < Duration::from_secs(8) {
            return;
        }
        let f = f.clone();
        self.shot = None;
        ctx.request_screenshot(move |i| {
            let data: Vec<u8> = i.pixels().iter().flat_map(|p| p.to_array()).collect();
            let _ = image::save_buffer(&f, &data, i.resolution()[0] as u32, i.resolution()[1] as u32, image::ColorType::Rgba8);
            std::process::exit(0);
        });
    }

    /// The sun stands somewhere else on each page, and follows slowly.
    fn sky(&mut self, ui: &Ui, all: egui::Rect, t: f32) {
        let busy = self.work.as_ref().is_some_and(|w| !matches!(w, Work::Look(_)));
        let to = if self.shot.is_none() && t < OPENING - 0.7 {
            egui::pos2(0.5, 0.56)
        } else if busy {
            egui::pos2(0.5, 1.1)
        } else {
            match self.page {
                Page::Start => egui::pos2(0.84, 0.2),
                Page::Drives => egui::pos2(0.9, 0.34),
                Page::Install => egui::pos2(0.8, 0.5),
                Page::Games => egui::pos2(0.86, 0.66),
                Page::Mods => egui::pos2(0.87, 0.13),
                Page::Types => egui::pos2(0.74, 0.77),
            }
        };
        let dt = ui.input(|i| i.stable_dt).min(0.1);
        let k = 1.0 - (-dt * 2.6).exp();
        self.sun += (to - self.sun) * k;
        let lean = ui.input(|i| i.pointer.latest_pos()).map_or(0.0, |p| ((p.x - all.center().x) / all.width() * 2.0).clamp(-1.0, 1.0));
        self.lean += (lean - self.lean) * k;
        scene::draw(ui.painter(), all, t, self.sun, self.lean);
    }

    fn opening(&self, ui: &Ui, all: egui::Rect, t: f32, k: f32) {
        let k = k * smooth((t - 0.5) / 0.9);
        let [w, h] = art().logo.resolution();
        let size = vec2(430.0, 430.0 * h as f32 / w as f32);
        let r = egui::Rect::from_center_size(egui::pos2(all.center().x, all.top() + all.height() * 0.3 - 12.0 * smooth(t / 2.0)), size);
        ui.painter().image(art().glow.id(), r.expand2(vec2(200.0, 120.0)), ALL, Color32::from_black_alpha((120.0 * k) as u8));
        ui.painter().image(art().logo.id(), r, ALL, Color32::WHITE.gamma_multiply(k));
    }

    fn side(&self, ui: &mut Ui, r: egui::Rect, acts: &mut Vec<Act>) {
        glass(ui.painter(), r, 24);
        let [w, h] = art().logo.resolution();
        let logo = egui::Rect::from_min_size(r.min + vec2(20.0, 24.0), vec2(172.0, 172.0 * h as f32 / w as f32));
        ui.painter().image(art().glow.id(), logo.expand2(vec2(50.0, 40.0)), ALL, scene::light(WARM, 0.25));
        ui.painter().image(art().logo.id(), logo, ALL, Color32::WHITE);
        ui.painter().text(logo.left_bottom() + vec2(2.0, 8.0), egui::Align2::LEFT_TOP, "Installer", egui::FontId::new(15.0, bold()), SOFT);
        let top = logo.bottom() + 52.0;
        let line = |i: f32| egui::Rect::from_min_size(egui::pos2(r.left() + 12.0, top + i * 54.0), vec2(r.width() - 24.0, 48.0));
        let on = PAGES.iter().position(|p| p.0 == self.page).unwrap_or(0);
        let at = ui.ctx().animate_value_with_time(ui.scope_id().with("at"), on as f32, 0.18);
        sunset(ui.painter(), line(at), 15, 0.0);
        let f = self.fact();
        let done = [false, self.card.is_some(), f.is_some_and(|f| f.version.is_some()), self.rows.iter().any(|r| matches!(r, Row::Done(_))), self.brawl_there() && f.is_some_and(|f| f.on.as_ref().is_some_and(|o| o.linked)), false];
        for (i, (p, name)) in PAGES.into_iter().enumerate() {
            let r = line(i as f32);
            let x = ui.interact(r, ui.scope_id().with(name), Sense::click()).on_hover_cursor(egui::CursorIcon::PointingHand);
            x.widget_info(|| egui::WidgetInfo::selected(egui::Role::Button, true, i == on, name));
            let hot = ui.ctx().animate_bool(x.id, x.hovered() || x.has_focus());
            if i != on {
                ui.painter().rect_filled(r, CornerRadius::same(15), Color32::from_rgba_premultiplied(40, 28, 36, 40).gamma_multiply(hot));
            }
            let ink = if i == on { Color32::WHITE } else { TEXT.gamma_multiply(0.82 + 0.18 * hot) };
            ui.painter().image(art().pages[i].id(), egui::Rect::from_center_size(r.left_center() + vec2(28.0, 0.0), vec2(24.0, 24.0)), ALL, ink);
            ui.painter().text(r.left_center() + vec2(52.0, 0.0), egui::Align2::LEFT_CENTER, name, egui::FontId::new(17.0, bold()), ink);
            if done[i] {
                let c = r.right_center() - vec2(20.0, 0.0);
                ui.painter().circle_filled(c, 4.0, if i == on { Color32::WHITE } else { GOOD });
            }
            if x.clicked() {
                acts.push(Act::Go(p));
            }
        }
        // what was chosen, always in sight
        let mut y = r.bottom() - 22.0;
        for (name, t) in [("Games", &self.usb), ("SD card", &self.card)] {
            let what = t.as_ref().map_or(if name == "Games" && self.card.is_some() { "on the SD card" } else { "not chosen yet" }, |t| t.name.as_str());
            let g = ui.painter().layout_job({
                let mut j = egui::text::LayoutJob::single_section(what.into(), egui::TextFormat::simple(egui::FontId::proportional(13.5), if t.is_some() { TEXT } else { SOFT }));
                j.wrap = egui::text::TextWrapping::truncate_at_width(r.width() - 40.0);
                j
            });
            y -= g.size().y;
            ui.painter().galley(egui::pos2(r.left() + 20.0, y), g, TEXT);
            y -= 17.0;
            ui.painter().text(egui::pos2(r.left() + 20.0, y), egui::Align2::LEFT_TOP, name, egui::FontId::new(12.5, bold()), WARM);
            y -= 10.0;
        }
    }

    fn running(&self) -> Option<(&str, &Progress)> {
        Some(match self.work.as_ref()? {
            Work::Look(j) => (&j.title, &j.progress),
            Work::Small(j) | Work::Setup(j) => (&j.title, &j.progress),
            Work::Format(j, _) => (&j.title, &j.progress),
            Work::Copy(j) => (&j.title, &j.progress),
        })
    }

    /// Long work takes the whole window: a sun that fills with light.
    fn sunrise(&self, ui: &mut Ui, all: egui::Rect, t: f32) {
        let Some((title, p)) = self.running() else { return };
        ui.painter().rect_filled(all, 0, Color32::from_rgba_unmultiplied(14, 6, 30, 120));
        let size = (all.height() * 0.36).min(300.0);
        let c = egui::pos2(all.center().x, all.top() + all.height() * 0.34);
        scene::filling(ui.painter(), c, size, p.part(), t);
        let r = egui::Rect::from_min_max(egui::pos2(all.center().x - 320.0, c.y + size / 2.0 + 30.0), egui::pos2(all.center().x + 320.0, all.bottom() - 20.0));
        ui.scope_builder(egui::UiBuilder::new().max_rect(r).layout(Layout::top_down(Align::Center)), |ui| {
            if let Some(k) = p.part() {
                ui.label(strong(format!("{} %", (k * 100.0) as u32)).size(44.0));
            }
            ui.label(strong(title).size(24.0));
            ui.add(egui::Label::new(RichText::new(p.text()).color(TEXT).size(16.0)).truncate());
            ui.add_space(14.0);
            if p.is_firm() {
                ui.label(soft("Leave the drive plugged in. This part can't be stopped."));
            } else if choice(ui, "Stop", false).clicked() {
                p.stop();
            }
        });
    }

    /// What is running, at the bottom.
    fn bar(&self, ui: &mut Ui) {
        let Some((title, p)) = self.running() else { return };
        ui.horizontal(|ui| {
            ui.label(strong(title).size(16.0));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if p.is_firm() {
                    ui.label(soft("Can't be stopped now"));
                } else if ui.button("Stop").clicked() {
                    p.stop();
                }
                ui.add(egui::Label::new(soft(p.text())).truncate());
            });
        });
        let b = egui::ProgressBar::new(p.part().unwrap_or(0.0)).desired_height(10.0).fill(WARM);
        ui.add(b.animate(p.part().is_none()));
    }

    fn boxes(&mut self, ctx: &egui::Context, acts: &mut Vec<Act>) {
        let Some(mut b) = self.open.take() else { return };
        let mut close = false;
        let f = egui::Frame::new().fill(Color32::from_rgba_unmultiplied(36, 20, 58, 246)).stroke(Stroke::new(1.0, LINE)).corner_radius(CornerRadius::same(24)).inner_margin(egui::Margin::same(28)).shadow(egui::Shadow { offset: [0, 0], blur: 60, spread: 4, color: PINK.gamma_multiply(0.35) });
        let r = egui::Modal::new(egui::Id::unique("box")).frame(f).show(ctx, |ui| {
            ui.set_width(520.0);
            match &mut b {
                Box_::Message(title, text, m) => {
                    ui.horizontal(|ui| {
                        mark(ui, *m);
                        ui.label(strong(&*title).size(21.0));
                    });
                    ui.add_space(4.0);
                    ScrollArea::vertical().max_height(340.0).show(ui, |ui| ui.add(egui::Label::new(&*text).wrap()));
                    ui.add_space(10.0);
                    ui.with_layout(Layout::right_to_left(Align::Min), |ui| close |= main_button(ui, "OK", true).clicked());
                }
                Box_::Undo => {
                    ui.label(strong("Take Afterglow off this card?").size(21.0));
                    ui.label("The installer removes the files it put there, and brings back what was there before. Your games and saves stay.");
                    if self.fact().is_some_and(|f| f.priiloader) {
                        ui.label(RichText::new("If you set up Priiloader for Afterglow, change its Autoboot back to \"System Menu\" on the Wii.").color(WARN));
                    }
                    ui.add_space(10.0);
                    ui.horizontal(|ui| {
                        if main_button(ui, "Take it off", true).clicked() {
                            acts.push(Act::Undo);
                        }
                        close |= ui.button("Cancel").clicked();
                    });
                }
                Box_::TakeOff => {
                    ui.label(strong("Take Project M off the card?").size(21.0));
                    ui.label("Its files, its replays and the version before it get deleted from the SD card. Brawl stays.");
                    ui.add_space(10.0);
                    ui.horizontal(|ui| {
                        if main_button(ui, "Take it off", true).clicked() {
                            acts.push(Act::TakeOff);
                        }
                        close |= ui.button("Cancel").clicked();
                    });
                }
                Box_::SignIn(s) => close |= sign_in_box(ui, s, self.card.is_some(), acts),
                Box_::Format(d, ask) => close |= format_box(ui, d, ask, acts),
            }
        });
        // a click beside it must not close a question about erasing
        close |= r.should_close() && !matches!(b, Box_::Format(..) | Box_::SignIn(..));
        if !close && self.open.is_none() {
            self.open = Some(b);
        }
    }

    fn need_card(&self, ui: &mut Ui, acts: &mut Vec<Act>) -> bool {
        if self.card.is_some() {
            return true;
        }
        if ui.button("Choose your SD card first").clicked() {
            acts.push(Act::Go(Page::Drives));
        }
        false
    }

    fn start(&mut self, ui: &mut Ui, acts: &mut Vec<Act>) {
        title(ui, "What you need", "Afterglow is a home menu for your Wii, with all your games behind one screen.");
        card(ui, |ui| {
            ui.label(strong("Which console do you have?").size(17.0));
            ui.horizontal(|ui| {
                for (c, n) in [(Console::Wii, "Wii"), (Console::WiiU, "Wii U"), (Console::Mini, "Wii mini")] {
                    if choice(ui, n, self.console == c).clicked() {
                        self.console = c;
                    }
                }
            });
            if self.console != Console::Wii {
                ui.horizontal(|ui| {
                    mark(ui, Mark::Warn);
                    let t = if self.console == Console::Mini { "Afterglow has never been tried on a Wii mini, and a Wii mini has no SD card slot, which Afterglow needs." } else { "Nobody has tried Afterglow in a Wii U's Wii mode. It may not start." };
                    ui.add(egui::Label::new(RichText::new(t).color(WARN)).wrap());
                });
            }
            ui.add_space(6.0);
            ui.label(strong("What do you want to play?").size(17.0));
            ui.horizontal_wrapped(|ui| {
                for (on, name) in [(&mut self.wii, "Wii games"), (&mut self.gamecube, "GameCube games"), (&mut self.old, "NES, Super Nintendo, N64, Game Boy")] {
                    if choice(ui, name, *on).clicked() {
                        *on = !*on;
                    }
                }
            });
        });
        let f = self.fact().cloned().unwrap_or_default();
        let report = f.report.clone();

        let hbc = if f.version.is_some() || report.is_some() { Mark::Good } else { Mark::Open };
        need(ui, hbc, "The Homebrew Channel", "needed", |ui| {
            ui.label("It lets the Wii start programs from an SD card. This installer can't put it on the Wii, because every way in starts on the Wii itself. The guide explains it step by step and is free.");
            if ui.button("Open the guide (wii.hacks.guide)").clicked() {
                acts.push(Act::Open(GUIDE.into()));
            }
        });

        need(ui, if self.card.is_some() { Mark::Good } else { Mark::Open }, "An SD card, formatted as FAT32", "needed", |ui| {
            ui.label(match &self.card {
                Some(c) => format!("Chosen: {}. Afterglow itself takes about 16 MB.", c.name),
                None => "Afterglow itself goes on it and takes about 16 MB. The next page checks the card and can format it.".into(),
            });
            if ui.button(if self.card.is_some() { "Change" } else { "Go to Drives" }).clicked() {
                acts.push(Act::Go(Page::Drives));
            }
        });

        need(ui, if self.usb.is_some() { Mark::Good } else { Mark::Open }, "A USB drive for games", "optional", |ui| {
            ui.label(match &self.usb {
                Some(c) => format!("Chosen: {}.", c.name),
                None => "Games can also be on the SD card. For many Wii or GameCube games, a USB hard drive is better. USB sticks work less reliably.".into(),
            });
            ui.label(soft("A Wii game takes 0.5 to 8 GB, a GameCube game up to 1.5 GB, and older games almost nothing."));
        });

        if self.wii {
            let found = report.as_ref().and_then(|r| r.cios.clone());
            let m = match (&report, &found) {
                (_, Some(_)) => Mark::Good,
                (Some(_), None) => Mark::Warn,
                _ => Mark::Open,
            };
            need(ui, m, "A cIOS in the Wii", "for Wii games", |ui| {
                match (&report, &found) {
                    (_, Some(v)) => {
                        ui.label(format!("The check found it ({v}). Nothing to do."));
                        return;
                    }
                    (Some(r), None) if r.other_cios => ui.label(RichText::new("The check found an older cIOS in slot 249. Some games may not start with it.").color(WARN)),
                    (Some(_), None) => ui.label(RichText::new("The check didn't find it.").color(WARN)),
                    _ => ui.label("An addition to the Wii's own system that lets Wii games start from a drive. Your Wii may have it already, if you have used a USB loader before. A PC can't see that, but a small program on the Wii can."),
                };
                if self.console != Console::Wii {
                    ui.label(RichText::new("It is a different one for your console, and the wrong one can break it for good. Please follow the guide.").color(BAD));
                    if ui.button("Open the guide").clicked() {
                        acts.push(Act::Open(GUIDE_CIOS.into()));
                    }
                    return;
                }
                if !self.need_card(ui, acts) {
                    return;
                }
                if report.as_ref().is_some_and(|r| r.wii_u) {
                    ui.label(RichText::new("The check says that this is a Wii U. The cIOS for a Wii would break it.").color(BAD));
                    return;
                }
                ui.horizontal_wrapped(|ui| {
                    if ui.button(if f.check { "Put the check on the card again" } else { "1. Put the check on the card" }).clicked() {
                        acts.push(Act::Extra(&extras::SYSCHECK));
                    }
                    if ui.button(if f.cios { "Put the cIOS installer on the card again" } else { "2. Put the cIOS installer on the card" }).clicked() {
                        acts.push(Act::Extra(&extras::CIOS));
                    }
                });
                steps(ui, "How to run the check", &CHECK_STEPS, f.check && report.is_none());
                steps(ui, "How to install the cIOS", &CIOS_STEPS, f.cios);
                ui.label(soft("The cIOS installer writes to the Wii's internal memory, and you do that step yourself on the Wii. Only for a normal Wii. Made by davebaol, xabby666, XFlak and others."));
                if ui.link("The same in the guide, with pictures").clicked() {
                    acts.push(Act::Open(GUIDE_CIOS.into()));
                }
            });
        }
        if self.gamecube {
            need(ui, Mark::Note, "GameCube games", "nothing more", |ui| {
                ui.label("They need no additions. Memory cards are kept as files on the drive. GameCube controllers fit only into Wiis that have the ports on top. Without them, other controllers work too.");
            });
        }
        let online = |l: &package::List| l.files.iter().any(|f| format!("{f:?}").contains("slippi-online.dol"));
        let newest = self.newest.as_ref().and_then(|n| n.as_ref().ok());
        if self.gamecube && (f.slippi || newest.is_some_and(online)) {
            need(ui, if f.login { Mark::Good } else { Mark::Open }, "Slippi Online", "optional", |ui| {
                ui.label("Melee online against other people, built into Afterglow. It needs your own Melee (NTSC 1.02), a Slippi account and a wired network adapter for the Wii. Wi-Fi is too slow for it. The first start loads Slippi's own files over the cable.");
                ui.label(soft("Two adapters are known to work: Nintendo's own (RVL-015), and Apple's A1277 after a one-time change."));
                if ui.button(if self.wii_signs_in() { "Sign in on my Wii" } else if f.login { "Change the Slippi login" } else { "Sign in to Slippi..." }).clicked() {
                    acts.push(Act::SignIn);
                }
            });
        }
        if self.old {
            need(ui, Mark::Note, "Older games", "nothing more", |ui| {
                ui.label("The emulators are built into Afterglow, and saves go to the SD card.");
            });
        }
        need(ui, if f.bootmii == Some(BootMii::Afterglow) { Mark::Good } else { Mark::Note }, "Start by itself when the Wii turns on", "optional", |ui| {
            match f.bootmii {
                Some(BootMii::Afterglow) => {
                    ui.label("This card already has Afterglow's own power-on screen. You can change it in Afterglow: Settings, Startup.");
                    return;
                }
                _ => ui.label("Without this, you open Afterglow from the Homebrew Channel. There are two ways to shorten that."),
            };
            if self.console != Console::Wii {
                ui.label(soft("Only on a normal Wii."));
                return;
            }
            if !self.need_card(ui, acts) {
                return;
            }
            ui.add_space(4.0);
            ui.label(strong("With BootMii: go straight to the Homebrew Channel"));
            match f.bootmii {
                Some(b @ (BootMii::Usual | BootMii::OpensHomebrew)) => {
                    let mut on = b == BootMii::OpensHomebrew;
                    if ui.checkbox(&mut on, "Open the Homebrew Channel after 3 seconds").changed() {
                        acts.push(Act::BootMii(on));
                    }
                    ui.label(soft("Changes one setting of BootMii on the card. It works if your Wii shows BootMii when it turns on."));
                }
                _ => {
                    ui.label("BootMii isn't on this card. Its installer also makes backups of the whole Wii, which is a good idea in any case. At power-on it only works on Wiis made until about 2008. The installer tells you.");
                    ui.horizontal_wrapped(|ui| {
                        if ui.button(if f.hackmii { "Get the BootMii installer again" } else { "Get the BootMii installer" }).clicked() {
                            acts.push(Act::Extra(&extras::HACKMII));
                        }
                        ui.label(soft("Free, downloaded from its makers at bootmii.org. Run \"HackMii Installer\" in the Homebrew Channel."));
                    });
                }
            }
            ui.add_space(6.0);
            ui.label(strong("With Priiloader: go straight to Afterglow"));
            ui.label("Works on every Wii, but changes its own start-up program. It goes to the Wii Menu when the SD card is missing.");
            ui.label(RichText::new("New: nobody has tried this with Afterglow on a real Wii yet.").color(WARN));
            if extras::STARTER.is_some() {
                if ui.button(if f.priiloader { "Put Priiloader on the card again" } else { "Put Priiloader on the card" }).clicked() {
                    acts.push(Act::Priiloader);
                }
                steps(ui, "How to set it up", &PRIILOADER_STEPS, f.priiloader);
            }
            if ui.link("More about Priiloader in the guide").clicked() {
                acts.push(Act::Open(GUIDE_POWER.into()));
            }
        });
        need(ui, Mark::Note, "Wi-Fi on the Wii", "optional", |ui| {
            ui.label("For updates and box art. You set it up in Afterglow: Settings, Wi-Fi.");
        });
        ui.add_space(6.0);
        if main_button(ui, "Next: Drives", true).clicked() {
            acts.push(Act::Go(Page::Drives));
        }
    }

    fn drives(&self, ui: &mut Ui, acts: &mut Vec<Act>) {
        title(ui, "Drives", "Plug in your SD card, and a USB drive if you want one for games.");
        if self.drives.is_empty() {
            card(ui, |ui| {
                ui.label(strong(if self.looked { "No SD card or USB drive found yet" } else { "Looking for drives..." }).size(17.0));
                ui.label(soft("They show up here as soon as they are plugged in. Your PC's own drives are never listed."));
            });
        }
        for d in &self.drives {
            let root = d.volume().map(|v| v.root.clone());
            let is = |t: &Option<Target>| t.as_ref().is_some_and(|t| Some(&t.root) == root.as_ref());
            card(ui, |ui| {
                let state = d.state();
                ui.horizontal(|ui| {
                    let m = match state {
                        State::Good => Mark::Good,
                        State::Poor(_) => Mark::Warn,
                        State::Bad(_) => Mark::Bad,
                    };
                    mark(ui, m);
                    ui.label(strong(d.title()).size(18.0));
                    tag(ui, if d.bus == Bus::Card { "SD card" } else { "USB" }, SOFT);
                    if is(&self.card) {
                        tag(ui, "For Afterglow", WARM);
                    }
                    if is(&self.usb) {
                        tag(ui, "For games", PINK);
                    }
                });
                let v = d.volume();
                let kind = v.map(|v| v.kind.as_str()).filter(|k| !k.is_empty()).unwrap_or("unknown format");
                let free = v.filter(|v| v.total > 0).map(|v| format!(", {} free", size_text(v.free))).unwrap_or_default();
                ui.label(soft(format!("{}, {kind}{free}", size_text(d.size))));
                match &state {
                    State::Good => {
                        ui.label("Ready for the Wii.");
                    }
                    State::Poor(t) => {
                        ui.add(egui::Label::new(RichText::new(t).color(WARN)).wrap());
                    }
                    State::Bad(t) => {
                        ui.add(egui::Label::new(RichText::new(t).color(BAD)).wrap());
                    }
                }
                ui.horizontal_wrapped(|ui| {
                    if let (Some(root), false) = (&root, matches!(state, State::Bad(_))) {
                        let t = || Target { root: root.clone(), name: d.title(), folder: false };
                        if !is(&self.card) && ui.button("Use as the Wii's SD card").clicked() {
                            acts.push(Act::Card(Some(t())));
                        }
                        if !is(&self.usb) && ui.button("Use for games").clicked() {
                            acts.push(Act::Usb(Some(t())));
                        }
                    }
                    if state != State::Good && d.can_format() && ui.button("Format it for the Wii...").clicked() {
                        acts.push(Act::AskFormat(Box::new(d.clone())));
                    }
                });
            });
        }
        card(ui, |ui| {
            for (name, t, for_card) in [("SD card for Afterglow", &self.card, true), ("Drive for games", &self.usb, false)] {
                ui.horizontal(|ui| {
                    mark(ui, if t.is_some() { Mark::Good } else { Mark::Open });
                    ui.label(strong(format!("{name}:")));
                    match t {
                        Some(t) => {
                            ui.add(egui::Label::new(&t.name).truncate());
                            if ui.small_button("Remove").clicked() {
                                acts.push(if for_card { Act::Card(None) } else { Act::Usb(None) });
                            }
                        }
                        None => {
                            ui.label(soft(if for_card { "not chosen" } else { "not chosen, games go on the SD card" }));
                        }
                    }
                });
            }
            ui.collapsing("My SD card doesn't fit into this PC", |ui| {
                ui.label("Choose an empty folder on your PC instead. Everything goes in there as it would on the card. Copy what is in it to the card afterward, for example over Wi-Fi.");
                ui.horizontal(|ui| {
                    if ui.button("Folder in place of the SD card").clicked() {
                        acts.push(Act::PickFolder(true));
                    }
                    if ui.button("Folder in place of the USB drive").clicked() {
                        acts.push(Act::PickFolder(false));
                    }
                });
            });
        });
        ui.horizontal(|ui| {
            if main_button(ui, "Next: Install", self.card.is_some()).clicked() {
                acts.push(Act::Go(Page::Install));
            }
            if self.card.is_none() {
                ui.label(soft("Choose which one is the Wii's SD card."));
            }
        });
    }

    fn install(&self, ui: &mut Ui, acts: &mut Vec<Act>) {
        title(ui, "Install", "Puts the newest Afterglow on the SD card. Nothing changes inside the Wii.");
        let f = self.fact().cloned().unwrap_or_default();
        card(ui, |ui| {
            let newest = match &self.newest {
                None => "Looking for the newest version...".to_string(),
                Some(Ok(l)) => format!("Newest version: Update {} ({})", l.update, size_text(l.size())),
                Some(Err(e)) => e.clone(),
            };
            let Some(c) = &self.card else {
                ui.label(strong("No SD card chosen yet").size(18.0));
                self.need_card(ui, acts);
                return;
            };
            ui.label(strong(&c.name).size(18.0));
            ui.label(newest);
            ui.horizontal(|ui| {
                let (m, t) = match &f.version {
                    Some(v) if v == "?" => (Mark::Note, "An older Afterglow is on this card.".into()),
                    Some(v) => (Mark::Good, format!("Update {v} is on this card.")),
                    None => (Mark::Open, "Afterglow isn't on this card yet.".into()),
                };
                mark(ui, m);
                ui.label(t);
            });
            ui.add_space(6.0);
            let same = matches!((&f.version, &self.newest), (Some(v), Some(Ok(l))) if *v == l.update);
            let name = if same { "Install again" } else if f.version.is_some() { "Update Afterglow" } else { "Install Afterglow" };
            if main_button(ui, name, self.work.is_none()).clicked() {
                acts.push(Act::Install);
            }
            ui.label(soft("Every file is checked, first against Afterglow's signature and then again on the card. Files that were there before, such as WiiFlow's, are kept in the folder afterglow-backup."));
        });
        if f.version.is_some() {
            card(ui, |ui| {
                ui.label(strong("On the Wii").size(17.0));
                ui.label("1. Eject the card in Windows, and put it into the Wii.\n2. Open the Homebrew Channel and start Afterglow.\n3. Games are looked for in the background. They show up in Games after a moment.");
            });
        }
        card(ui, |ui| {
            ui.label(strong("Take Afterglow off again").size(17.0));
            ui.label("Removes what this installer put on the card, and brings back what was there before. Games and saves stay.");
            let can = f.can_undo && self.card.is_some();
            if ui.add_enabled(can && self.work.is_none(), egui::Button::new("Take it off...")).clicked() {
                acts.push(Act::AskUndo);
            }
            if !can {
                ui.label(soft("This installer hasn't put anything on this card."));
            }
        });
        card(ui, |ui| {
            ui.label(strong("For people without a PC like this one").size(17.0));
            ui.label("Save everything as a plain .zip, which anyone can unpack to an SD card on any computer or phone.");
            if ui.add_enabled(matches!(self.newest, Some(Ok(_))) && self.work.is_none(), egui::Button::new("Save as .zip...")).clicked() {
                acts.push(Act::Zip);
            }
        });
        if main_button(ui, "Next: Add games", f.version.is_some()).clicked() {
            acts.push(Act::Go(Page::Games));
        }
    }

    /// Two things to drag in. Each ticks itself off, and the next one is lit.
    fn mods(&mut self, ui: &mut Ui, acts: &mut Vec<Act>) {
        title(ui, "Project M", "Two things to drag in, and the installer does the rest.");
        let f = self.fact().cloned().unwrap_or_default();
        let on = f.on.clone();
        let brawl = if self.brawl_there() { 2 } else { self.brawl_row().is_some() as u8 };
        let linked = on.as_ref().is_some_and(|o| o.linked);
        let have_mod = if self.new_mod.is_some() { 1 } else { linked as u8 * 2 };
        let (ready, done) = (self.card.is_some() && brawl > 0 && have_mod > 0, brawl == 2 && have_mod == 2);

        if self.card.is_none() {
            card(ui, |ui| {
                ui.label(strong("First choose the Wii's SD card").size(18.0));
                if main_button(ui, "Go to Drives", true).clicked() {
                    acts.push(Act::Go(Page::Drives));
                }
            });
        }
        if done {
            let o = on.as_ref().unwrap();
            card(ui, |ui| {
                ui.horizontal(|ui| {
                    mark(ui, Mark::Good);
                    ui.label(strong(format!("{} is ready", named(&o.name, &o.version))).size(21.0));
                });
                if f.version.is_none() {
                    ui.label("One thing is missing: Afterglow itself isn't on this card yet.");
                    if main_button(ui, "Go to Install", true).clicked() {
                        acts.push(Act::Go(Page::Install));
                    }
                }
                ui.label("In Afterglow, open Games. It is in the list as Project M, beside Brawl.");
                if o.name == "Project+"
                    && let Some(n) = self.newest_plus.as_ref().filter(|n| mods::is_newer(n, &o.version))
                {
                    ui.label(strong(format!("Project+ {n} is out.")).color(WARM));
                    ui.label("Get it, and drag the new .zip in here. Your saves and replays stay, and so does the old version, in case you want to go back.");
                    if main_button(ui, &format!("Get Project+ {n}"), true).clicked() {
                        acts.push(Act::Open(mods::GET_PLUS.into()));
                    }
                } else if o.name == "Project+" && self.newest_plus.is_some() {
                    ui.label(soft("This is the newest version."));
                } else {
                    ui.label(soft("To update it, drag in the newer .zip."));
                }
            });
        }
        // the place to drop things, always the same
        drop_zone(ui, acts, if done { 104.0 } else { 150.0 }, match (brawl, have_mod) {
            (0, 0) => "Drag Brawl and Project M here",
            (0, _) => "Now drag Brawl here",
            (_, 0) => "Now drag the Project M download here",
            _ => "Drag a newer version here",
        });
        ui.add_space(6.0);

        let lit = if brawl == 0 { 1 } else if have_mod == 0 { 2 } else { 3 };
        if !done {
            step(ui, 1, "Your Brawl", brawl > 0, lit == 1, |ui| match brawl {
                2 => {
                    ui.label("It is on the drive.");
                }
                1 => {
                    let b = self.brawl_row().unwrap();
                    let to = self.games_to().map_or("the drive".into(), |t| t.name.clone());
                    ui.label(format!("Got it. It goes to {to} and takes up to {}.", size_text(b.size)));
                }
                _ => {
                    ui.label("Your own copy of Super Smash Bros. Brawl, as .iso, .wbfs or .rvz. It has to be the American one, with the ID RSBE01.");
                    if [&self.usb, &self.card].into_iter().flatten().any(|t| self.facts.get(&t.root).is_some_and(|f| f.brawl == Some(false))) {
                        ui.label(RichText::new("The Brawl on your drive is from another region, and doesn't work with it.").color(WARN));
                    }
                }
            });
        }
        if !done || self.new_mod.is_some() {
            step(ui, 2, "Project+ or Project M", have_mod > 0, lit == 2, |ui| {
                if let Some(m) = &self.new_mod {
                    ui.horizontal(|ui| {
                        ui.label(format!("Got it: {}, {}.", named(&m.name, &m.version), size_text(m.size)));
                        if ui.small_button("Remove").clicked() {
                            acts.push(Act::DropMod);
                        }
                    });
                    if let Some(o) = &on {
                        ui.label(format!("It takes the place of {}. Your saves and replays stay.", named(&o.name, &o.version)));
                        ui.checkbox(&mut self.keep_old, "Keep the old version on the card, to be able to go back");
                    }
                    let short = match &self.card {
                        Some(c) => self.room.get(&c.root, m, self.keep_old, on.as_ref()),
                        None => 0,
                    };
                    if short > 0 {
                        ui.label(RichText::new(format!("The SD card has {} too little room.", size_text(short))).color(BAD));
                        ui.label(if on.is_some() && self.keep_old { "Don't keep the old version, or make room on the card." } else { "Make room or use a bigger card. For a 2 GB card, Project+ has a smaller download called Wii Lite." });
                    }
                } else if linked {
                    let o = on.as_ref().unwrap();
                    ui.label(format!("{} is on the card.", named(&o.name, &o.version)));
                } else if let Some(o) = &on {
                    ui.label(format!("{} is on the card already, but Afterglow doesn't know its codes.", named(&o.name, &o.version)));
                    if main_button(ui, "Use the one on the card", true).clicked() {
                        acts.push(Act::Link);
                    }
                } else {
                    ui.label("Project+ is the newer one, and still gets updates. Get the download for the Wii, and drag in the .zip as it is. Don't unpack it.");
                    ui.horizontal(|ui| {
                        if main_button(ui, "Get Project+", true).clicked() {
                            acts.push(Act::Open(mods::GET_PLUS.into()));
                        }
                        if ui.button("Get Project M 3.6").clicked() {
                            acts.push(Act::Open(mods::GET_M.into()));
                        }
                    });
                    ui.label(soft("On the page of Project+, take \"Wii\". It is about 1.8 GB, and 2.1 GB on the card. For a 2 GB card, take \"Wii Lite\"."));
                }
            });
        }
        if !done || self.new_mod.is_some() {
            step(ui, 3, "Put it all in place", false, lit == 3, |ui| {
                ui.label("Everything gets unpacked and put where it belongs. Nothing on the card is lost.");
                let name = if on.is_some() && self.new_mod.is_some() && linked { "Update it" } else { "Set it up" };
                if main_button(ui, name, ready && self.work.is_none()).clicked() {
                    acts.push(Act::Setup);
                }
            });
        }
        if f.report.as_ref().is_none_or(|r| r.cios.is_none()) {
            card(ui, |ui| {
                ui.horizontal(|ui| {
                    mark(ui, Mark::Note);
                    ui.label("Like every Wii game on a drive, Brawl needs a cIOS in the Wii.");
                    if ui.link("How to check that").clicked() {
                        acts.push(Act::Go(Page::Start));
                    }
                });
            });
        }
        if let Some(o) = &on {
            ui.horizontal(|ui| {
                if let Some((n, v)) = &o.before
                    && ui.button(format!("Go back to {}", named(n, v))).clicked()
                {
                    acts.push(Act::GoBack);
                }
                if ui.button("Take it off...").clicked() {
                    acts.push(Act::AskTakeOff);
                }
            });
        }
        ui.label(soft("Project M and Project+ are made by fans and aren't part of Afterglow. They come from their makers' own pages."));
    }

    fn games(&mut self, ui: &mut Ui, acts: &mut Vec<Act>) {
        title(ui, "Add games", "Drop in your own games. The installer checks each one and puts it in the right place.");
        drop_zone(ui, acts, if self.rows.is_empty() { 190.0 } else { 104.0 }, "Drag games or whole folders here");
        ui.add_space(6.0);

        let to = self.games_to().cloned();
        let ready = || self.rows.iter().filter_map(|r| if let Row::Ready(g) = r { Some(g) } else { None });
        let need: u64 = ready().map(|g| g.size).sum();
        let count = ready().count();
        card(ui, |ui| {
            let Some(t) = &to else {
                ui.label("No drive chosen yet, so the games can't go anywhere.");
                if ui.button("Choose a drive").clicked() {
                    acts.push(Act::Go(Page::Drives));
                }
                return;
            };
            ui.horizontal(|ui| {
                ui.label("They go to");
                ui.add(egui::Label::new(strong(&t.name)).truncate());
                if self.usb.is_some() && self.card.is_some() && ui.small_button("Use the SD card instead").clicked() {
                    acts.push(Act::Usb(None));
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.checkbox(&mut self.show_covers, "Show covers").on_hover_text("Box art comes from gametdb.com, which gets the game's ID for that");
                });
            });
            let space = self.facts.get(&t.root).and_then(|f| f.space).or_else(|| files::space(&t.root));
            if let Some((free, total)) = space.filter(|s| s.1 > 0) {
                let used = total - free;
                let (r, _) = ui.allocate_exact_size(vec2(ui.available_width(), 10.0), Sense::hover());
                let p = ui.painter();
                let w = |n: u64| r.width() * (n as f64 / total as f64).min(1.0) as f32;
                let bit = |from: f32, to: f32| egui::Rect::from_min_max(egui::pos2(r.left() + from, r.top()), egui::pos2(r.left() + to.max(from + 2.0), r.bottom()));
                p.rect_filled(r, 5, BACK);
                let fits = need < free;
                if need > 0 {
                    p.rect_filled(bit(0.0, w(used.saturating_add(need))), 5, if fits { WARM } else { BAD });
                }
                p.rect_filled(bit(0.0, w(used)), 5, LINE);
                let t = if count == 0 {
                    format!("{} of {} free", size_text(free), size_text(total))
                } else if fits {
                    format!("{} free. The games need up to {}.", size_text(free), size_text(need))
                } else {
                    format!("Not everything fits: {} free, and the games need up to {}. Take some off the list.", size_text(free), size_text(need))
                };
                let near = fits && count > 0 && free - need < total / 50;
                ui.label(RichText::new(t).color(if !fits { BAD } else { SOFT }));
                if near {
                    ui.label(RichText::new("The drive will be almost full. Leave some space for saves.").color(WARN));
                }
            }
            ui.horizontal(|ui| {
                let name = match count {
                    0 => "Copy games".to_string(),
                    1 => "Copy 1 game".into(),
                    n => format!("Copy {n} games"),
                };
                if main_button(ui, &name, count > 0 && self.work.is_none()).clicked() {
                    acts.push(Act::Copy);
                }
                if self.rows.len() > count && ui.button("Clear finished and refused ones").clicked() {
                    acts.push(Act::ClearDone);
                }
            });
        });
        let root = to.as_ref().map(|t| t.root.clone());
        // what needs reading comes as lines, the games as covers
        for (i, row) in self.rows.iter().enumerate() {
            let (name, why) = match row {
                Row::Not(n, e) => (n, e),
                Row::Failed(g, e) => (&g.title, e),
                _ => continue,
            };
            card(ui, |ui| {
                ui.horizontal(|ui| {
                    mark(ui, Mark::Bad);
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if self.work.is_none() && ui.button("Remove").clicked() {
                            acts.push(Act::Remove(i));
                        }
                        ui.with_layout(Layout::left_to_right(Align::Center), |ui| ui.add(egui::Label::new(strong(name).size(16.0)).truncate()));
                    });
                });
                ui.add(egui::Label::new(RichText::new(why).color(BAD)).wrap());
            });
        }
        let tiles: Vec<(usize, &Row, &Game)> = self.rows.iter().enumerate().filter_map(|(i, r)| if let Row::Ready(g) | Row::Done(g) = r { Some((i, r, &**g)) } else { None }).collect();
        let across = ((ui.available_width() + 20.0) / (150.0 + 20.0)).floor().max(1.0) as usize;
        let size = vec2((ui.available_width() + 20.0 - 14.0) / across as f32 - 20.0, 0.0);
        let size = vec2(size.x, size.x * 1.4 + 62.0);
        for line in tiles.chunks(across) {
            let (r, _) = ui.allocate_exact_size(vec2(ui.available_width(), size.y + 12.0), Sense::hover());
            // only what is on the screen is drawn
            if !ui.is_rect_visible(r) {
                continue;
            }
            for (k, (i, row, g)) in line.iter().enumerate() {
                let r = egui::Rect::from_min_size(r.min + vec2(7.0 + k as f32 * (size.x + 20.0), 6.0), size);
                self.tile(ui, r, *i, matches!(row, Row::Done(_)), g, root.as_deref(), acts);
            }
        }
        if self.rows.is_empty() {
            ui.horizontal(|ui| {
                ui.label(soft("Not sure which files work?"));
                if ui.link("File types explains all of them").clicked() {
                    acts.push(Act::Go(Page::Types));
                }
            });
        }
        ui.label(soft("Only add games that you own. Afterglow comes without any."));
    }

    fn tile(&self, ui: &mut Ui, r: egui::Rect, i: usize, done: bool, g: &Game, root: Option<&Path>, acts: &mut Vec<Act>) {
        let x = ui.interact(r, ui.scope_id().with(("tile", &g.file, g.inside)), Sense::hover());
        let hot = ui.ctx().animate_bool_with_time(x.id, x.contains_pointer(), 0.14);
        let p = ui.painter();
        let c = egui::Rect::from_min_size(r.min, vec2(r.width(), r.width() * 1.4)).expand(hot * 3.0).translate(vec2(0.0, -4.0 * hot));
        let tone = color(g.system);
        // dark behind the words, because the sky is bright there
        let back = r.expand2(vec2(7.0, 4.0));
        p.rect_filled(back, CornerRadius::same(14), GLASS);
        p.rect_stroke(back, CornerRadius::same(14), Stroke::new(1.0, EDGE), egui::StrokeKind::Inside);
        p.add(egui::Shadow { offset: [0, 10], blur: 22, spread: 0, color: Color32::from_black_alpha(130) }.as_shape(c, CornerRadius::same(10)));
        if hot > 0.0 {
            p.add(egui::Shadow { offset: [0, 0], blur: 34, spread: 2, color: WARM.gamma_multiply(0.8 * hot) }.as_shape(c, CornerRadius::same(10)));
        }
        let art_ = self.covers.get(&g.id).and_then(|c| c.as_ref()).filter(|_| self.show_covers);
        let fill = |id, tint| egui::epaint::RectShape::filled(c, CornerRadius::same(8), tint).with_texture(id, ALL);
        match art_ {
            Some(t) => {
                p.add(fill(t.id(), Color32::WHITE));
            }
            None => {
                let kind = g.title.bytes().fold(0usize, |a, b| a.wrapping_mul(31).wrapping_add(b as usize)) % 3;
                p.add(fill(art().cases[kind].id(), tone));
                let mut j = egui::text::LayoutJob::simple(g.title.clone(), egui::FontId::new(19.0, bold()), Color32::WHITE, c.width() - 36.0);
                j.wrap.max_rows = 4;
                let t = ui.painter().layout_job(j);
                let at = c.left_top() + vec2(22.0, 16.0);
                p.galley_with_override_text_color(at + vec2(0.0, 1.5), t.clone(), Color32::from_black_alpha(150));
                p.galley(at, t, TEXT);
            }
        }
        p.rect_stroke(c, CornerRadius::same(8), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 236, 224, 50)), egui::StrokeKind::Inside);
        let there = !done && root.is_some_and(|r| games::is_there(g, r));
        let (m, text) = if done {
            (Mark::Good, "On the drive".to_string())
        } else if there {
            (Mark::Note, "Already on the drive".into())
        } else if g.note.is_some() {
            (Mark::Warn, size_text(g.size))
        } else if g.convert {
            (Mark::Open, format!("Up to {}", size_text(g.size)))
        } else {
            (Mark::Open, size_text(g.size))
        };
        if m != Mark::Open {
            let at = egui::Rect::from_center_size(c.right_top() + vec2(-18.0, 18.0), egui::Vec2::splat(22.0));
            p.circle_filled(at.center(), 13.0, BACK);
            mark(&mut ui.new_child(egui::UiBuilder::new().max_rect(at)), m);
        }
        let line = |text: &str, size: f32, color, y: f32| {
            let mut j = egui::text::LayoutJob::single_section(text.into(), egui::TextFormat::simple(egui::FontId::new(size, if y < 20.0 { bold() } else { egui::FontFamily::Proportional }), color));
            j.wrap = egui::text::TextWrapping::truncate_at_width(r.width());
            let t = ui.painter().layout_job(j);
            ui.painter().galley_with_override_text_color(egui::pos2(r.left() + 2.0, r.top() + r.width() * 1.4 + y + 1.5), t.clone(), Color32::from_black_alpha(170));
            ui.painter().galley(egui::pos2(r.left() + 2.0, r.top() + r.width() * 1.4 + y), t, TEXT);
        };
        let name = if g.disc > 0 { format!("{} (Disc {})", g.title, g.disc + 1) } else { g.title.clone() };
        line(&name, 15.5, TEXT, 10.0);
        line(&format!("{}, {text}", g.system.name()), 13.5, if done { GOOD } else { Color32::from_rgb(240, 220, 230) }, 31.0);
        if self.work.is_none() && x.contains_pointer() {
            let b = egui::Rect::from_center_size(c.center_bottom() - vec2(0.0, 24.0), vec2(96.0, 32.0));
            ui.painter().rect_filled(b, 16, Color32::from_rgba_unmultiplied(20, 8, 36, 215));
            let b = ui.new_child(egui::UiBuilder::new().max_rect(b)).add_sized(b.size(), egui::Button::new("Remove").corner_radius(16));
            if b.clicked() {
                acts.push(Act::Remove(i));
            }
        }
        let more = g.note.clone().unwrap_or_else(|| if g.convert { "Gets converted while it is copied, and is usually smaller afterward.".into() } else { "Ready to copy.".into() });
        x.on_hover_ui(|ui| {
            ui.set_max_width(320.0);
            ui.label(strong(name));
            ui.label(soft(format!("{}{}", if g.id.is_empty() { String::new() } else { format!("{}  ", g.id) }, g.file.file_name().unwrap_or_default().to_string_lossy())));
            ui.label(more);
        });
    }
}

const ALL: egui::Rect = egui::Rect { min: egui::pos2(0.0, 0.0), max: egui::pos2(1.0, 1.0) };

/// From 0 to 1 with a soft start and end.
fn smooth(k: f32) -> f32 {
    let k = k.clamp(0.0, 1.0);
    k * k * (3.0 - 2.0 * k)
}

fn color(s: System) -> Color32 {
    match s {
        System::Wii => Color32::from_rgb(120, 205, 240),
        System::GameCube => Color32::from_rgb(168, 140, 255),
        System::Nes => Color32::from_rgb(255, 120, 120),
        System::Snes => Color32::from_rgb(196, 150, 230),
        System::N64 => Color32::from_rgb(120, 220, 150),
        _ => Color32::from_rgb(255, 180, 110),
    }
}

/// The outline of a box with round corners, as points.
fn round(r: egui::Rect, c: f32) -> Vec<egui::Pos2> {
    let mut all = vec![];
    for (x, y, from) in [(r.right() - c, r.top() + c, -90.0f32), (r.right() - c, r.bottom() - c, 0.0), (r.left() + c, r.bottom() - c, 90.0), (r.left() + c, r.top() + c, 180.0)] {
        for k in 0..=6 {
            let a = (from + k as f32 * 15.0).to_radians();
            all.push(egui::pos2(x + c * a.cos(), y + c * a.sin()));
        }
    }
    all.push(all[0]);
    all
}

fn drop_zone(ui: &mut Ui, acts: &mut Vec<Act>, high: f32, text: &str) {
    let over = ui.ctx().input(|i| !i.raw.hovered_files.is_empty());
    let (r, x) = ui.allocate_exact_size(vec2(ui.available_width(), high), Sense::click());
    let x = x.on_hover_cursor(egui::CursorIcon::PointingHand);
    x.widget_info(|| egui::WidgetInfo::labeled(egui::Role::Button, true, text));
    let hot = over || x.hovered();
    let p = ui.painter();
    glass(p, r, 24);
    let k = ui.ctx().animate_bool(x.id, hot);
    p.with_clip_rect(r).image(art().glow.id(), egui::Rect::from_center_size(r.center_bottom(), vec2(r.width() * 1.1, r.height() * 2.2)), ALL, scene::light(Color32::from_rgb(255, 100, 110), 0.22 + 0.4 * k));
    let line = egui::Shape::dashed_line(&round(r.shrink(6.0), 14.0), Stroke::new(2.0, if hot { WARM } else { EDGE }), 9.0, 7.0);
    p.extend(line);
    p.text(r.center() - vec2(0.0, 12.0), egui::Align2::CENTER_CENTER, if over { "Let go to add them" } else { text }, egui::FontId::new(21.0, bold()), TEXT);
    p.text(r.center() + vec2(0.0, 16.0), egui::Align2::CENTER_CENTER, "or click to choose files", egui::FontId::proportional(15.0), SOFT);
    if x.clicked() {
        acts.push(Act::PickGames);
    }
}

/// Gives true when it is over.
fn sign_in_box(ui: &mut Ui, s: &mut SignIn, card: bool, acts: &mut Vec<Act>) -> bool {
    let fail = |s: &mut SignIn, e: String| {
        s.error = Some(e);
        s.digits.clear();
        s.step = SignStep::Ready;
    };
    let heard = match &s.step {
        SignStep::Looking(j) => j.finished().map(|r| r.map(SignStep::Digits)),
        SignStep::Sending(j) => j.finished().map(|r| r.map(|(a, b)| SignStep::Done(a, b))),
        _ => None,
    };
    match heard {
        Some(Ok(n)) => s.step = n,
        Some(Err(e)) => fail(s, e),
        None => {}
    }
    let mut close = false;
    let (mut next, mut other) = (None, false);
    if let SignStep::Done(name, code) = &s.step {
        ui.horizontal(|ui| {
            mark(ui, Mark::Good);
            ui.label(strong("Your Wii is signed in").size(21.0));
        });
        ui.label(format!("{name}  {code}"));
        ui.label(soft("Treat the Wii's SD card like a password now: it holds your Slippi login."));
        ui.add_space(10.0);
        return main_button(ui, "OK", true).clicked();
    }
    ui.label(strong("Sign in to Slippi").size(21.0));
    if let Some(e) = &s.error {
        ui.label(RichText::new(e).color(BAD));
    }
    // once a second, for what the browser saves
    if let Some((since, last)) = &mut s.web
        && s.file.is_none()
        && last.elapsed() > Duration::from_secs(1)
    {
        *last = Instant::now();
        s.file = slippi::downloaded(*since);
        s.temporary = s.file.is_some();
    }
    match &mut s.step {
        SignStep::Ready if s.file.is_none() => {
            if s.web.is_some() {
                ui.label("1. In your browser, sign in on slippi.gg.");
                ui.label("2. Press Download there. The installer picks the file up by itself.");
                ui.label(soft("The page says that it is outdated and that the Slippi Launcher is the better way. If it doesn't work for you, take the launcher."));
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label("Waiting for the file...");
                });
            } else {
                ui.label("The installer never asks for your password. You sign in with Slippi itself:");
                if main_button(ui, "Sign in on slippi.gg", true).clicked() {
                    s.web = Some((std::time::SystemTime::now() - Duration::from_secs(2), Instant::now()));
                    ui.ctx().open_url(egui::OpenUrl::new_tab(slippi::WEBSITE));
                }
                ui.label(soft("Or with the Slippi Launcher: log in there and press Play once. The installer finds that login by itself."));
            }
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                if ui.button("Get the launcher").clicked() {
                    ui.ctx().open_url(egui::OpenUrl::new_tab(slippi::LAUNCHER));
                }
                if ui.button("I have the launcher, look again").clicked() {
                    s.file = slippi::launcher_file();
                    s.error = s.file.is_none().then(|| "No login from the launcher on this PC yet.".into());
                }
                if ui.button("Choose user.json...").clicked() {
                    s.file = pick_login();
                }
                close |= ui.button("Cancel").clicked();
            });
        }
        SignStep::Ready => {
            let login = slippi::read_login(s.file.as_ref().unwrap());
            match &login {
                Ok(d) => {
                    ui.horizontal(|ui| {
                        mark(ui, Mark::Good);
                        ui.label(strong(format!("Login found: {}", slippi::whose(d))));
                    });
                }
                Err(e) => {
                    ui.label(RichText::new(e).color(BAD));
                }
            }
            if s.to_wii {
                ui.add_space(6.0);
                ui.label("On the Wii, go to Slippi Online in the games list and press X. Open the first line, then choose Account and Sign in. When the TV says so, press the button here. The login only goes through your home network.");
                ui.horizontal(|ui| {
                    ui.label(soft("If the Wii isn't found, type in the address from the TV:"));
                    ui.add(egui::TextEdit::singleline(&mut s.address).desired_width(120.0).hint_text("192.168..."));
                });
            } else if !card {
                ui.label("Choose your SD card under Drives first.");
            }
            ui.add_space(10.0);
            ui.horizontal(|ui| {
                if s.to_wii && main_button(ui, "Sign in on my Wii", login.is_ok()).clicked() {
                    let a = s.address.clone();
                    next = Some(SignStep::Looking(Job::start("Looking for the Wii", move |_| slippi::start(&a))));
                }
                let to_card = card && if s.to_wii { ui.button("Put it on the SD card").clicked() } else { main_button(ui, "Put it on the SD card", login.is_ok()).clicked() };
                if to_card && login.is_ok() {
                    acts.push(Act::Login(s.file.clone().unwrap()));
                }
                if ui.button("Another account...").clicked() {
                    other = true;
                }
                close |= ui.button("Cancel").clicked();
            });
        }
        SignStep::Looking(_) | SignStep::Sending(_) => {
            ui.horizontal(|ui| {
                ui.spinner();
                ui.label(if matches!(s.step, SignStep::Looking(_)) { "Looking for the Wii..." } else { "Signing in..." });
            });
            ui.add_space(10.0);
            close |= ui.button("Cancel").clicked();
        }
        SignStep::Digits(_) => {
            ui.label(strong("Type in the six digits from your TV"));
            let r = ui.add(egui::TextEdit::singleline(&mut s.digits).desired_width(190.0).font(egui::FontId::new(32.0, bold())).char_limit(7));
            if s.digits.is_empty() && !r.has_focus() {
                r.request_focus();
            }
            ui.label(soft("If the TV shows no digits, cancel: then something else answered."));
            ui.add_space(10.0);
            let all = s.digits.chars().filter(char::is_ascii_digit).count() == 6;
            ui.horizontal(|ui| {
                if main_button(ui, "Sign in", all).clicked() || all && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                    if let (SignStep::Digits(l), Some(f)) = (std::mem::take(&mut s.step), s.file.clone()) {
                        let d = std::mem::take(&mut s.digits);
                        next = Some(SignStep::Sending(Job::start("Signing in", move |_| l.send(&d, slippi::read_login(&f)?))));
                    }
                }
                close |= ui.button("Cancel").clicked();
            });
        }
        SignStep::Done(..) => {}
    }
    if other {
        let to_wii = s.to_wii;
        *s = SignIn::default();
        s.to_wii = to_wii;
    }
    if let Some(n) = next {
        s.error = None;
        s.step = n;
    }
    close
}

/// "Project+ 3.2.1"
fn named(name: &str, version: &str) -> String {
    format!("{name} {version}").trim_end().into()
}

/// One step of several. The one to do next has a light around it.
fn step(ui: &mut Ui, n: u8, name: &str, done: bool, lit: bool, add: impl FnOnce(&mut Ui)) {
    let back = ui.painter().add(egui::Shape::Noop);
    let top = ui.cursor().min;
    card(ui, |ui| {
        ui.horizontal(|ui| {
            if done {
                mark(ui, Mark::Good);
            } else {
                let (r, _) = ui.allocate_exact_size(vec2(24.0, 24.0), Sense::hover());
                ui.painter().circle_filled(r.center(), 12.0, if lit { WARM } else { LINE });
                ui.painter().text(r.center(), egui::Align2::CENTER_CENTER, n, egui::FontId::new(15.0, bold()), if lit { BACK } else { TEXT });
            }
            ui.label(strong(name).size(18.0));
        });
        add(ui);
    });
    if lit {
        let r = egui::Rect::from_min_max(top, egui::pos2(top.x + ui.available_width(), ui.cursor().min.y - 16.0));
        let beat = 0.75 + 0.25 * (ui.input(|i| i.time) * 2.2).sin() as f32;
        ui.painter().set(back, egui::Shadow { offset: [0, 0], blur: 30, spread: 3, color: WARM.gamma_multiply(0.85 * beat) }.as_shape(r, CornerRadius::same(20)));
        ui.painter().rect_stroke(r, CornerRadius::same(20), Stroke::new(1.6, WARM), egui::StrokeKind::Inside);
    }
}

fn need(ui: &mut Ui, m: Mark, name: &str, when: &str, add: impl FnOnce(&mut Ui)) {
    card(ui, |ui| {
        ui.horizontal(|ui| {
            mark(ui, m);
            ui.label(strong(name).size(17.0));
            tag(ui, when, if when == "needed" { WARM } else { SOFT });
        });
        add(ui);
    });
}

fn steps(ui: &mut Ui, name: &str, all: &[&str], open: bool) {
    egui::CollapsingHeader::new(strong(name)).id_salt((name, open)).default_open(open).show(ui, |ui| {
        for (i, s) in all.iter().enumerate() {
            ui.horizontal_top(|ui| {
                ui.label(strong(format!("{}.", i + 1)).color(WARM));
                ui.add(egui::Label::new(*s).wrap());
            });
        }
    });
}

/// Gives true when it is to be closed.
fn format_box(ui: &mut Ui, d: &Drive, ask: &mut FormatAsk, acts: &mut Vec<Act>) -> bool {
    ui.label(strong("Format this drive for the Wii?").size(21.0));
    egui::Frame::new().fill(BACK).corner_radius(CornerRadius::same(12)).inner_margin(egui::Margin::same(14)).show(ui, |ui| {
        ui.set_width(ui.available_width());
        ui.label(strong(d.title()).size(18.0));
        let make = if d.name.is_empty() { String::new() } else { format!("{}, ", d.name) };
        ui.label(soft(format!("{make}{}", size_text(d.size))));
        for v in d.volumes.iter().filter(|v| v.total > 0) {
            ui.label(format!("{}  {} used, {}", v.root.display(), size_text(v.total.saturating_sub(v.free)), v.kind));
        }
        let (names, all) = &ask.names;
        if *all == 0 {
            ui.label(soft(if d.volumes.iter().any(|v| !v.kind.is_empty()) { "It looks empty." } else { "Windows can't show what is on it." }));
        } else {
            let more = if *all > names.len() { format!(" and {} more", all - names.len()) } else { String::new() };
            ui.label(format!("On it: {}{more}", names.join(", ")));
        }
    });
    ui.label("Formatting erases everything on it and makes it FAT32.");
    if d.size > (2 << 40) {
        ui.label(RichText::new("FAT32 can only use the first 2 TB of this drive.").color(WARN));
    }
    let readable = d.volumes.iter().any(|v| !v.kind.is_empty());
    if readable {
        ui.radio_value(&mut ask.keep, true, "Keep my files: copy them to this PC first, and put them back afterward");
        ui.radio_value(&mut ask.keep, false, "Erase everything");
    }
    if !ask.keep {
        ui.checkbox(&mut ask.sure, RichText::new(format!("Yes, erase everything on {}", d.title())).color(BAD));
    } else {
        ui.label(soft("The copy is checked before anything gets erased, and it stays on your PC afterward. With a big drive this takes hours."));
    }
    ui.add_space(8.0);
    let mut close = false;
    ui.horizontal(|ui| {
        let (name, on) = if ask.keep { ("Choose where to copy...", true) } else { ("Erase and format", ask.sure) };
        if main_button(ui, name, on).clicked() {
            acts.push(Act::Format(Box::new(d.clone()), ask.keep, ask.label.clone()));
        }
        close = ui.button("Cancel").clicked();
    });
    ui.label(soft("Windows will ask for your permission after that."));
    close
}

fn types(ui: &mut Ui, acts: &mut Vec<Act>) {
    title(ui, "File types", "Games come in many kinds of files. Most of them work, and the installer changes those that don't.");
    for k in &texts::KINDS {
        card(ui, |ui| {
            ui.label(strong(k.name).size(18.0).color(color(k.systems[0])));
            egui::Grid::new(k.name).num_columns(2).spacing([14.0, 4.0]).show(ui, |ui| {
                for (m, name, list) in [(Mark::Good, "Work as they are", k.good), (Mark::Note, "The installer changes them", k.made), (Mark::Bad, "Don't work", k.not)] {
                    ui.horizontal(|ui| {
                        mark(ui, m);
                        ui.label(soft(name));
                    });
                    ui.label(strong(list));
                    ui.end_row();
                }
            });
            ui.label(k.text);
        });
    }
    card(ui, |ui| {
        ui.label(strong("Words you may meet").size(18.0));
        for (w, t) in texts::WORDS {
            ui.horizontal_top(|ui| {
                ui.allocate_ui_with_layout(vec2(110.0, 20.0), Layout::left_to_right(Align::Min), |ui| {
                    ui.set_min_width(110.0);
                    ui.label(strong(w).color(WARM));
                });
                ui.add(egui::Label::new(t).wrap());
            });
        }
    });
    card(ui, |ui| {
        ui.label(strong("Where the games go").size(18.0));
        ui.label("The installer uses the folders that other Wii programs know too: wbfs for Wii, games for GameCube and roms for the older ones. Afterglow looks through the whole drive, so games that you copy by hand can be in any folder.");
    });
    ui.horizontal(|ui| {
        ui.label(soft(format!("Afterglow Installer {}. Free software, made by fans. Not by Nintendo.", env!("CARGO_PKG_VERSION"))));
        if ui.link("Licenses").clicked() {
            acts.push(Act::Licenses);
        }
        if ui.link("Source").clicked() {
            acts.push(Act::Open(PROJECT.into()));
        }
    });
}
