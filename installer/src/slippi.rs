//! Your Slippi login, from the Slippi Launcher on this PC, or from Slippi's own website, to your Wii over the home network.
//! Slippi has no sign-in for other programs, so this one never asks for the email or the password.
//!
//! The login works like a password. So the Wii shows six digits that come from the keys of both sides,
//! and nothing of the login leaves the PC before they were typed in here and fit. Something in between
//! has other keys and so other digits, and it has to settle on its key before it can know them.
//!
//! PC: LOGIN            Wii: OK <SHA-256 of "afterglow commit", its key and a random number N>
//! PC: KEY <PC key>     Wii: OK <Wii key> <N>, and only then the digits on the TV
//! PC: ACCOUNT <size> <tag>, then the login, encrypted     Wii: OK <name>\t<code>
use crate::job::Result;
use p256::elliptic_curve::subtle::ConstantTimeEq;
use sha2::{Digest, Sha256};
use std::io::{Read, Write};
use std::net::{Ipv4Addr, SocketAddr, TcpStream, UdpSocket};
use std::path::{Path, PathBuf};
use std::time::Duration;
use x25519_dalek::{EphemeralSecret, PublicKey};

pub const PORT: u16 = 4500;
pub const LAUNCHER: &str = "https://slippi.gg/downloads";
/// Slippi's page for getting the login file. The person signs in there, in their own browser.
pub const WEBSITE: &str = "https://slippi.gg/online/enable";
const MOST: usize = 4096;
const READY: &str = "OK Afterglow 1 login";

/// The login, where the Slippi Launcher keeps it.
pub fn launcher_file() -> Option<PathBuf> {
    let f = PathBuf::from(std::env::var_os("APPDATA")?).join("Slippi Launcher/netplay/User/Slippi/user.json");
    f.is_file().then_some(f)
}

/// The login that the browser has just saved, once it is there.
pub fn downloaded(since: std::time::SystemTime) -> Option<PathBuf> {
    downloaded_in(&crate::files::downloads()?, since)
}

fn downloaded_in(folder: &Path, since: std::time::SystemTime) -> Option<PathBuf> {
    std::fs::read_dir(folder).ok()?.flatten().map(|e| e.path()).find(|p| {
        let name = p.file_name().unwrap_or_default().to_string_lossy().to_lowercase();
        // "user.json", or "user (1).json"
        name.starts_with("user") && name.ends_with(".json") && p.metadata().and_then(|m| m.modified()).is_ok_and(|t| t >= since) && read_login(p).is_ok()
    })
}

/// "Name (CODE#123)", to show whose login it is.
pub fn whose(login: &[u8]) -> String {
    let t = String::from_utf8_lossy(login);
    let word = |k: &str| {
        let r = t.split_once(&format!("\"{k}\""))?.1.trim_start().strip_prefix(':')?.trim_start().strip_prefix('"')?;
        r.split_once('"').map(|x| x.0.to_string()).filter(|x| !x.is_empty() && !x.contains('\\'))
    };
    match (word("displayName"), word("connectCode")) {
        (Some(n), Some(c)) => format!("{n} ({c})"),
        (a, b) => a.or(b).unwrap_or("your account".into()),
    }
}

pub fn read_login(f: &Path) -> Result<Vec<u8>> {
    let size = std::fs::metadata(f).map_err(|e| crate::files::say("read", f, e))?.len();
    let data = if size as usize <= MOST { std::fs::read(f).map_err(|e| crate::files::say("read", f, e))? } else { vec![] };
    let t = String::from_utf8_lossy(&data);
    if !t.contains("\"uid\"") || !t.contains("\"playKey\"") {
        return Err("That isn't a Slippi login. It is called user.json, and it is there after you have logged in to the Slippi Launcher and pressed Play once.".into());
    }
    Ok(data)
}

fn hmac(key: &[u8; 32], parts: &[&[u8]]) -> [u8; 32] {
    let pad = |with: u8| {
        let mut p = [with; 64];
        p.iter_mut().zip(key).for_each(|(a, b)| *a ^= b);
        p
    };
    let mut h = Sha256::new_with_prefix(pad(0x36));
    parts.iter().for_each(|p| h.update(p));
    let inner = h.finalize();
    Sha256::new_with_prefix(pad(0x5c)).chain_update(inner).finalize().into()
}

fn hex(d: &[u8]) -> String {
    d.iter().map(|b| format!("{b:02x}")).collect()
}

fn unhex(t: &str) -> Option<[u8; 32]> {
    if t.len() != 64 || !t.bytes().all(|b| b.is_ascii_hexdigit()) {
        return None;
    }
    let mut out = [0; 32];
    for (i, o) in out.iter_mut().enumerate() {
        *o = u8::from_str_radix(&t[i * 2..i * 2 + 2], 16).ok()?;
    }
    Some(out)
}

/// The key for the login and the digits on the TV.
fn agree(shared: &[u8; 32], pc: &[u8; 32], wii: &[u8; 32], n: &[u8; 32]) -> ([u8; 32], String) {
    let k = hmac(shared, &[b"afterglow slippi login", pc, wii, n]);
    let d = hmac(&k, &[b"digits"]);
    (k, format!("{:06}", u32::from_be_bytes([d[0], d[1], d[2], d[3]]) % 1_000_000))
}

fn commit(wii: &[u8; 32], n: &[u8; 32]) -> [u8; 32] {
    Sha256::new_with_prefix(b"afterglow commit").chain_update(wii).chain_update(n).finalize().into()
}

fn encrypt(k: &[u8; 32], data: &mut [u8]) {
    for (i, part) in data.chunks_mut(32).enumerate() {
        let b = hmac(k, &[b"data", &(i as u32).to_be_bytes()]);
        part.iter_mut().zip(b).for_each(|(a, b)| *a ^= b);
    }
}

const GONE: &str = "The Wii doesn't answer any more. Open its sign-in page again and try once more.";

fn ask(s: &mut TcpStream, line: &str) -> Result<String> {
    s.write_all(format!("{line}\n").as_bytes()).map_err(|_| GONE)?;
    answer(s)
}

fn answer(s: &mut TcpStream) -> Result<String> {
    let mut l = vec![];
    let mut b = [0];
    while l.len() < 400 {
        if s.read(&mut b).map_err(|_| GONE)? == 0 {
            return Err(GONE.into());
        }
        if b[0] == b'\n' {
            return Ok(String::from_utf8_lossy(&l).trim_end().to_string());
        }
        l.push(b[0]);
    }
    Err(GONE.into())
}

/// What the Wii says, in words for people.
fn said(l: &str) -> Result<&str> {
    match l.strip_prefix("OK") {
        Some(r) => Ok(r.trim_start_matches(' ')),
        None => Err(match l {
            "ERR locked" => "That were too many tries. Close the sign-in page on the Wii and open it again.".into(),
            "ERR not a login" => "The Wii can't use this login. Log in to the Slippi Launcher again, press Play once, and try again.".into(),
            "ERR card write failed" => "The Wii couldn't write to its SD card.".into(),
            _ => "That didn't work. Open the sign-in page on the Wii again and try once more.".to_string(),
        }),
    }
}

fn connect(to: SocketAddr, wait: Duration) -> Option<(TcpStream, String)> {
    let mut s = TcpStream::connect_timeout(&to, wait).ok()?;
    s.set_read_timeout(Some(Duration::from_secs(4))).ok()?;
    s.set_write_timeout(Some(Duration::from_secs(4))).ok()?;
    let hello = ask(&mut s, "HELLO").ok()?;
    hello.starts_with("OK Afterglow").then_some((s, hello))
}

/// Asks each address of the home network.
fn search() -> Result<TcpStream> {
    // this only picks a way out, nothing gets sent
    let me = UdpSocket::bind("0.0.0.0:0").and_then(|u| u.connect("192.0.2.1:9").and_then(|_| u.local_addr()));
    let Ok(SocketAddr::V4(me)) = me else { return Err("This PC isn't connected to a network.".into()) };
    let [a, b, c, own] = me.ip().octets();
    let (tell, hear) = std::sync::mpsc::channel();
    for d in (1..255).filter(|d| *d != own) {
        let tell = tell.clone();
        std::thread::spawn(move || {
            if let Some(f) = connect((Ipv4Addr::new(a, b, c, d), PORT).into(), Duration::from_millis(2500)) {
                let _ = tell.send(f);
            }
        });
    }
    drop(tell);
    let mut other = false;
    while let Ok((s, hello)) = hear.recv_timeout(Duration::from_secs(8)) {
        if hello == READY {
            return Ok(s);
        }
        other = true;
    }
    Err(if other { NOT_THERE } else { "No Wii found. Open the Slippi sign-in page on the Wii. If it is open, type the address from the TV in here." }.into())
}

const NOT_THERE: &str = "The Wii answers, but its Slippi sign-in page isn't open.";

/// Waits for the digits from the TV.
pub struct Link {
    s: TcpStream,
    key: [u8; 32],
    digits: String,
}

/// `address` as on the TV, or empty to look for the Wii.
pub fn start(address: &str) -> Result<Link> {
    let address = address.trim();
    if address.is_empty() {
        return start_on(search()?);
    }
    let ip: Ipv4Addr = address.parse().map_err(|_| "An address looks like 192.168.1.23.")?;
    // the login stays at home
    if !(ip.is_private() || ip.is_link_local() || ip.is_loopback()) {
        return Err("That isn't an address in a home network.".into());
    }
    let (s, hello) = connect((ip, PORT).into(), Duration::from_secs(5)).ok_or("No Wii answers at this address. Is the sign-in page open?")?;
    if hello != READY {
        return Err(NOT_THERE.into());
    }
    start_on(s)
}

fn start_on(mut s: TcpStream) -> Result<Link> {
    // the Wii has a slow processor
    let _ = s.set_read_timeout(Some(Duration::from_secs(10)));
    let bad = || "The Wii's answer makes no sense, so nothing was sent. Try again.".to_string();
    let promise = unhex(said(&ask(&mut s, "LOGIN")?)?).ok_or_else(bad)?;
    let mine = EphemeralSecret::random();
    let pc = PublicKey::from(&mine).to_bytes();
    let l = ask(&mut s, &format!("KEY {}", hex(&pc)))?;
    let (wii, n) = said(&l)?.split_once(' ').and_then(|(a, b)| Some((unhex(a)?, unhex(b)?))).ok_or_else(bad)?;
    let shared = mine.diffie_hellman(&PublicKey::from(wii));
    if commit(&wii, &n) != promise || !shared.was_contributory() {
        return Err(bad());
    }
    let (key, digits) = agree(shared.as_bytes(), &pc, &wii, &n);
    Ok(Link { s, key, digits })
}

impl Link {
    /// Gives the name and the code of the account, as the Wii read them.
    pub fn send(mut self, typed: &str, mut login: Vec<u8>) -> Result<(String, String)> {
        let typed: String = typed.chars().filter(|c| !c.is_whitespace()).collect();
        if !bool::from(typed.as_bytes().ct_eq(self.digits.as_bytes())) {
            return Err("Those aren't the digits that belong to this try, so nothing was sent. Start again, and type in the new ones.".into());
        }
        encrypt(&self.key, &mut login);
        let tag = hmac(&self.key, &[b"tag", &login]);
        let mut all = format!("ACCOUNT {} {}\n", login.len(), hex(&tag)).into_bytes();
        all.extend(login);
        self.s.write_all(&all).map_err(|_| GONE)?;
        // it writes to the SD card first
        let _ = self.s.set_read_timeout(Some(Duration::from_secs(20)));
        let l = answer(&mut self.s)?;
        let (name, code) = said(&l)?.split_once('\t').unwrap_or_default();
        Ok((name.into(), code.into()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::net::TcpListener;

    const LOGIN: &[u8] = br#"{"uid":"u","playKey":"made up for the test","displayName":"Test","connectCode":"TEST#123"}"#;

    fn line(s: &mut TcpStream) -> Option<String> {
        answer(s).ok()
    }

    /// Acts like the Wii. Gives the digits on its TV and what it received.
    fn wii(liar: bool) -> (SocketAddr, std::sync::mpsc::Receiver<String>, std::thread::JoinHandle<Option<Vec<u8>>>) {
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let at = l.local_addr().unwrap();
        let (tv, see) = std::sync::mpsc::channel();
        let t = std::thread::spawn(move || {
            let mut s = l.accept().unwrap().0;
            assert_eq!(line(&mut s)?, "HELLO");
            s.write_all(format!("{READY}\n").as_bytes()).unwrap();
            assert_eq!(line(&mut s)?, "LOGIN");
            let key = EphemeralSecret::random();
            let me = PublicKey::from(&key).to_bytes();
            let n = [9; 32];
            s.write_all(format!("OK {}\n", hex(&commit(&me, if liar { &[8; 32] } else { &n }))).as_bytes()).unwrap();
            let pc = unhex(line(&mut s)?.strip_prefix("KEY ").unwrap()).unwrap();
            s.write_all(format!("OK {} {}\n", hex(&me), hex(&n)).as_bytes()).unwrap();
            let (k, digits) = agree(key.diffie_hellman(&PublicKey::from(pc)).as_bytes(), &pc, &me, &n);
            tv.send(digits).unwrap();
            let l = line(&mut s)?;
            let mut w = l.strip_prefix("ACCOUNT ").unwrap().split(' ');
            let mut d = vec![0; w.next().unwrap().parse().unwrap()];
            s.read_exact(&mut d).unwrap();
            assert_ne!(d, LOGIN);
            assert_eq!(w.next().unwrap(), hex(&hmac(&k, &[b"tag", &d])));
            encrypt(&k, &mut d);
            s.write_all(b"OK Test\tTEST#123\n").unwrap();
            Some(d)
        });
        (at, see, t)
    }

    fn link(at: SocketAddr) -> Result<Link> {
        start_on(connect(at, Duration::from_secs(1)).unwrap().0)
    }

    #[test]
    fn signs_in() {
        let (at, tv, t) = wii(false);
        let l = link(at).unwrap();
        let d = tv.recv().unwrap();
        assert_eq!(l.send(&format!("{} {}", &d[..3], &d[3..]), LOGIN.to_vec()).unwrap(), ("Test".into(), "TEST#123".into()));
        assert_eq!(t.join().unwrap().unwrap(), LOGIN);
    }

    #[test]
    fn wrong_digits_send_nothing() {
        let (at, tv, t) = wii(false);
        let l = link(at).unwrap();
        let d = tv.recv().unwrap();
        assert!(l.send(if d == "000000" { "000001" } else { "000000" }, LOGIN.to_vec()).is_err());
        assert!(t.join().unwrap().is_none());
    }

    #[test]
    fn broken_promise() {
        let (at, _tv, t) = wii(true);
        assert!(link(at).is_err());
        assert!(t.join().unwrap().is_none());
    }

    #[test]
    fn known_hmac() {
        // RFC 4231, test 1, with its key filled up with zeros, which is the same key
        let mut k = [0; 32];
        k[..20].fill(0x0b);
        assert_eq!(hex(&hmac(&k, &[b"Hi ", b"There"])), "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7");
    }

    #[test]
    fn from_the_browser() {
        let d = tempfile::tempdir().unwrap();
        let before = std::time::SystemTime::now() - Duration::from_secs(5);
        std::fs::write(d.path().join("users.json"), b"{}").unwrap();
        assert_eq!(downloaded_in(d.path(), before), None);
        let f = d.path().join("user (1).json");
        std::fs::write(&f, LOGIN).unwrap();
        assert_eq!(downloaded_in(d.path(), before), Some(f));
        assert_eq!(downloaded_in(d.path(), before + Duration::from_secs(60)), None);
        assert_eq!(whose(LOGIN), "Test (TEST#123)");
        assert_eq!(whose(br#"{"uid": "u", "connectCode" : "A#1"}"#), "A#1");
    }

    #[test]
    fn only_at_home() {
        assert!(start("8.8.8.8").is_err());
        assert!(start("wii").is_err());
    }
}
