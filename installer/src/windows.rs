//! Windows' own ways to list drives and to format one. Formatting needs an administrator, so the program starts itself
//! a second time for just that (format_worker). The window stays without those rights: otherwise Windows wouldn't let
//! anyone drag files into it.
use crate::drives::{Bus, Drive, Volume};
use crate::{fat32, job::Result};
use std::ffi::{OsStr, OsString, c_void};
use std::io::{self, Seek, SeekFrom, Write};
use std::mem::{size_of, zeroed};
use std::os::windows::ffi::{OsStrExt, OsStringExt};
use std::path::Path;
use std::ptr::{null, null_mut};
use std::time::{Duration, Instant};
use windows_sys::Win32::Foundation::*;
use windows_sys::Win32::Storage::FileSystem::*;
use windows_sys::Win32::System::IO::DeviceIoControl;
use windows_sys::Win32::System::Ioctl::*;
use windows_sys::Win32::System::SystemInformation::{GetSystemWindowsDirectoryW, GetTickCount64};
use windows_sys::Win32::System::Threading::{GetExitCodeProcess, INFINITE, WaitForSingleObject};
use windows_sys::Win32::UI::Shell::{SEE_MASK_NOASYNC, SEE_MASK_NOCLOSEPROCESS, SHELLEXECUTEINFOW, ShellExecuteExW};

fn wide(s: impl AsRef<OsStr>) -> Vec<u16> {
    s.as_ref().encode_wide().chain([0]).collect()
}

fn text(w: &[u16]) -> String {
    let n = w.iter().position(|&c| c == 0).unwrap_or(w.len());
    OsString::from_wide(&w[..n]).to_string_lossy().into_owned()
}

/// An open drive or volume.
struct Device(HANDLE);

impl Drop for Device {
    fn drop(&mut self) {
        unsafe { CloseHandle(self.0) };
    }
}

impl Device {
    fn open(path: &str, access: u32) -> io::Result<Device> {
        let p = wide(path);
        let h = unsafe { CreateFileW(p.as_ptr(), access, FILE_SHARE_READ | FILE_SHARE_WRITE, null(), OPEN_EXISTING, 0, null_mut()) };
        if h == INVALID_HANDLE_VALUE { Err(io::Error::last_os_error()) } else { Ok(Device(h)) }
    }

    /// Gives how many bytes came back.
    fn control(&self, code: u32, input: &[u8], output: &mut [u8]) -> io::Result<usize> {
        let mut n = 0;
        let i = if input.is_empty() { null() } else { input.as_ptr() as *const c_void };
        let o = if output.is_empty() { null_mut() } else { output.as_mut_ptr() as *mut c_void };
        let ok = unsafe { DeviceIoControl(self.0, code, i, input.len() as u32, o, output.len() as u32, &mut n, null_mut()) };
        if ok == 0 { Err(io::Error::last_os_error()) } else { Ok(n as usize) }
    }

    fn ask<T>(&self, code: u32) -> io::Result<T> {
        let mut t: T = unsafe { zeroed() };
        let mut n = 0;
        let ok = unsafe { DeviceIoControl(self.0, code, null(), 0, &mut t as *mut T as *mut c_void, size_of::<T>() as u32, &mut n, null_mut()) };
        if ok == 0 { Err(io::Error::last_os_error()) } else { Ok(t) }
    }
}

fn bytes_of<T>(t: &T) -> &[u8] {
    unsafe { std::slice::from_raw_parts(t as *const T as *const u8, size_of::<T>()) }
}

impl Write for Device {
    fn write(&mut self, data: &[u8]) -> io::Result<usize> {
        let mut n = 0;
        let ok = unsafe { WriteFile(self.0, data.as_ptr(), data.len() as u32, &mut n, null_mut()) };
        if ok == 0 { Err(io::Error::last_os_error()) } else { Ok(n as usize) }
    }
    fn flush(&mut self) -> io::Result<()> {
        // some card readers don't know this, and keep nothing back either
        unsafe { FlushFileBuffers(self.0) };
        Ok(())
    }
}

impl Seek for Device {
    fn seek(&mut self, to: SeekFrom) -> io::Result<u64> {
        let (how, n) = match to {
            SeekFrom::Start(n) => (FILE_BEGIN, n as i64),
            SeekFrom::Current(n) => (FILE_CURRENT, n),
            SeekFrom::End(n) => (FILE_END, n),
        };
        let mut at = 0;
        let ok = unsafe { SetFilePointerEx(self.0, n, &mut at, how) };
        if ok == 0 { Err(io::Error::last_os_error()) } else { Ok(at as u64) }
    }
}

pub fn space(path: &Path) -> Option<(u64, u64)> {
    // the folder may not be there yet
    let there = path.ancestors().find(|p| p.exists())?;
    let (mut free, mut total) = (0, 0);
    let ok = unsafe { GetDiskFreeSpaceExW(wide(there).as_ptr(), &mut free, &mut total, null_mut()) };
    (ok != 0).then_some((free, total))
}

/* ------------------------------------------------------------ listing */
/// "\\?\Volume{...}\" of every volume
fn volume_names() -> Vec<String> {
    let mut all = vec![];
    let mut name = [0u16; 260];
    unsafe {
        let h = FindFirstVolumeW(name.as_mut_ptr(), 260);
        if h == INVALID_HANDLE_VALUE {
            return all;
        }
        loop {
            all.push(text(&name));
            if FindNextVolumeW(h, name.as_mut_ptr(), 260) == 0 {
                break;
            }
        }
        FindVolumeClose(h);
    }
    all
}

/// The drives that a volume lies on.
fn disks_of(volume: &str) -> Vec<u32> {
    let Ok(d) = Device::open(volume.trim_end_matches('\\'), 0) else { return vec![] };
    // room for 32 pieces; u64 for the alignment
    let mut buffer = [0u64; 1 + 3 * 32];
    let out = unsafe { std::slice::from_raw_parts_mut(buffer.as_mut_ptr() as *mut u8, size_of_val(&buffer)) };
    if d.control(IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS, &[], out).is_err() {
        return vec![];
    }
    let e = unsafe { &*(buffer.as_ptr() as *const VOLUME_DISK_EXTENTS) };
    let n = (e.NumberOfDiskExtents as usize).min(32);
    unsafe { std::slice::from_raw_parts(e.Extents.as_ptr(), n) }.iter().map(|x| x.DiskNumber).collect()
}

fn letter_of(volume: &str) -> Option<String> {
    let mut names = [0u16; 1024];
    let mut n = 0;
    let ok = unsafe { GetVolumePathNamesForVolumeNameW(wide(volume).as_ptr(), names.as_mut_ptr(), 1024, &mut n) };
    let first = text(&names);
    (ok != 0 && !first.is_empty()).then_some(first)
}

/// The drives that Windows itself runs from. Never touched.
fn system_disks() -> Option<Vec<u32>> {
    let mut dir = [0u16; 260];
    if unsafe { GetSystemWindowsDirectoryW(dir.as_mut_ptr(), 260) } == 0 {
        return None;
    }
    let mut root = [0u16; 260];
    let mut name = [0u16; 260];
    unsafe {
        if GetVolumePathNameW(dir.as_ptr(), root.as_mut_ptr(), 260) == 0 || GetVolumeNameForVolumeMountPointW(root.as_ptr(), name.as_mut_ptr(), 260) == 0 {
            return None;
        }
    }
    let d = disks_of(&text(&name));
    (!d.is_empty()).then_some(d)
}

fn look(number: u32) -> Option<Drive> {
    let d = Device::open(&format!(r"\\.\PhysicalDrive{number}"), 0).ok()?;
    let query = STORAGE_PROPERTY_QUERY { PropertyId: StorageDeviceProperty, QueryType: PropertyStandardQuery, AdditionalParameters: [0] };
    let mut buffer = [0u64; 256];
    let out = unsafe { std::slice::from_raw_parts_mut(buffer.as_mut_ptr() as *mut u8, size_of_val(&buffer)) };
    d.control(IOCTL_STORAGE_QUERY_PROPERTY, bytes_of(&query), out).ok()?;
    let p = unsafe { &*(buffer.as_ptr() as *const STORAGE_DEVICE_DESCRIPTOR) };
    let word = |at: u32| -> String {
        if at == 0 || at as usize >= out.len() {
            return String::new();
        }
        let s = &out[at as usize..];
        let n = s.iter().position(|&c| c == 0).unwrap_or(0);
        String::from_utf8_lossy(&s[..n]).trim().to_string()
    };
    #[allow(non_upper_case_globals)]
    let bus = match p.BusType {
        BusTypeUsb => Bus::Usb,
        BusTypeSd | BusTypeMmc => Bus::Card,
        // a card reader inside a laptop can say anything, but its card can be taken out
        _ if p.RemovableMedia != 0 => Bus::Card,
        // for the tests, which have only a file that acts as a drive
        BusTypeFileBackedVirtual if std::env::var_os("AFTERGLOW_TEST_VIRTUAL").is_some() => Bus::Usb,
        _ => return None,
    };
    let (vendor, product) = (word(p.VendorIdOffset), word(p.ProductIdOffset));
    let serial = word(p.SerialNumberOffset);
    let name = if vendor.is_empty() || product.starts_with(&vendor) { product } else { format!("{vendor} {product}") };
    // an empty card reader has no size
    let g: DISK_GEOMETRY_EX = d.ask(IOCTL_DISK_GET_DRIVE_GEOMETRY_EX).ok()?;
    if g.DiskSize <= 0 {
        return None;
    }
    let (mut gpt, mut parts) = (false, 0);
    let mut layout = vec![0u64; 4096];
    let out = unsafe { std::slice::from_raw_parts_mut(layout.as_mut_ptr() as *mut u8, layout.len() * 8) };
    if d.control(IOCTL_DISK_GET_DRIVE_LAYOUT_EX, &[], out).is_ok() {
        let l = unsafe { &*(layout.as_ptr() as *const DRIVE_LAYOUT_INFORMATION_EX) };
        gpt = l.PartitionStyle == PARTITION_STYLE_GPT as u32;
        let all = unsafe { std::slice::from_raw_parts(l.PartitionEntry.as_ptr(), (l.PartitionCount as usize).min(200)) };
        // Windows puts an empty part of its own ("reserved", E3C9E316-...) on many drives. It never holds files.
        parts = all.iter().filter(|p| p.PartitionLength > 0 && unsafe { if gpt { p.Anonymous.Gpt.PartitionType.data1 != 0xE3C9_E316 } else { p.Anonymous.Mbr.PartitionType != 0 } }).count() as u32;
    }
    Some(Drive { number, name, serial, bus, size: g.DiskSize as u64, sector: g.Geometry.BytesPerSector, gpt, volumes: vec![], parts })
}

/// Every drive that can be unplugged. Never one that Windows runs from.
pub fn drives() -> Vec<Drive> {
    let Some(system) = system_disks() else { return vec![] };
    let mut all: Vec<Drive> = (0..64).filter(|n| !system.contains(n)).filter_map(look).collect();
    if all.is_empty() {
        return all;
    }
    for name in volume_names() {
        let Some(root) = letter_of(&name) else { continue };
        let on = disks_of(&name);
        let [disk] = on[..] else { continue };
        let Some(d) = all.iter_mut().find(|d| d.number == disk) else { continue };
        let (mut label, mut kind) = ([0u16; 260], [0u16; 64]);
        let w = wide(&root);
        let ok = unsafe { GetVolumeInformationW(w.as_ptr(), label.as_mut_ptr(), 260, null_mut(), null_mut(), null_mut(), kind.as_mut_ptr(), 64) };
        let (free, total) = space(Path::new(&root)).unwrap_or((0, 0));
        d.volumes.push(if ok != 0 {
            Volume { root: root.into(), label: text(&label), kind: text(&kind), total, free }
        } else {
            Volume { root: root.into(), label: String::new(), kind: String::new(), total: 0, free: 0 }
        });
    }
    for d in &mut all {
        d.volumes.sort_by(|a, b| a.root.cmp(&b.root));
    }
    all
}

/* ------------------------------------------------------------ formatting, as an administrator */
const CODES: [(i32, &str); 8] = [
    (10, "That drive isn't there any more, or it isn't the one that was shown. Nothing was changed."),
    (11, "Another program is using the drive. Close its windows and files and try again. Nothing was changed."),
    (12, "Windows didn't let the installer write to the drive. If the SD card has a small lock switch, slide it up. Nothing was changed."),
    (13, "The drive could not be written. It is probably empty now. Try again, in another USB port if you can. If that doesn't help, the drive may be broken."),
    (14, "The drive was formatted, but Windows doesn't show it yet. Unplug it and plug it in again."),
    (15, "This drive can't be formatted for a Wii."),
    (16, "Windows didn't accept the new partition. The drive is empty now. Unplug it, plug it in again and try once more."),
    (17, "The formatting part was started in the wrong way. Nothing was changed."),
];

/// What the second copy of this program does. Gives its exit code.
pub fn format_worker(args: &[String]) -> i32 {
    let [number, mark, label] = args else { return 17 };
    let (Ok(number), Ok(mark)) = (number.parse::<u32>(), mark.parse::<u32>()) else { return 17 };
    match format_now(number, mark, label) {
        Ok(()) => 0,
        Err(code) => code,
    }
}

fn volumes_on(number: u32) -> Vec<String> {
    volume_names().into_iter().filter(|v| disks_of(v).contains(&number)).collect()
}

/// Takes the drive away from everyone else. The volumes stay locked while the handles live.
fn lock_all(number: u32, seconds: u64) -> std::result::Result<Vec<Device>, i32> {
    let mut held = vec![];
    for v in volumes_on(number) {
        let from = Instant::now();
        let d = match Device::open(v.trim_end_matches('\\'), GENERIC_READ | GENERIC_WRITE) {
            Ok(d) => d,
            Err(_) => return Err(12),
        };
        while d.control(FSCTL_LOCK_VOLUME, &[], &mut []).is_err() {
            if from.elapsed() > Duration::from_secs(seconds) {
                return Err(11);
            }
            std::thread::sleep(Duration::from_millis(250));
        }
        let _ = d.control(FSCTL_DISMOUNT_VOLUME, &[], &mut []);
        held.push(d);
    }
    Ok(held)
}

fn format_now(number: u32, mark: u32, label: &str) -> std::result::Result<(), i32> {
    // look at everything again: in the meantime another drive may have got this number
    let system = system_disks().ok_or(10)?;
    if system.contains(&number) {
        return Err(10);
    }
    let drive = look(number).ok_or(10)?;
    if drive.mark() != mark {
        return Err(10);
    }
    if drive.sector != 512 {
        return Err(15);
    }
    let l = fat32::layout(drive.size).ok_or(15)?;
    let mut disk = Device::open(&format!(r"\\.\PhysicalDrive{number}"), GENERIC_READ | GENERIC_WRITE).map_err(|_| 12)?;
    if disk.control(IOCTL_DISK_IS_WRITABLE, &[], &mut []).is_err() {
        return Err(12);
    }
    let held = lock_all(number, 10)?;

    // from here on the old contents are gone
    let signature = unsafe { GetTickCount64() } as u32 ^ mark | 1;
    let mut new: CREATE_DISK = unsafe { zeroed() };
    new.PartitionStyle = PARTITION_STYLE_MBR;
    new.Anonymous.Mbr = CREATE_DISK_MBR { Signature: signature };
    disk.control(IOCTL_DISK_CREATE_DISK, bytes_of(&new), &mut []).map_err(|_| 13)?;
    let _ = disk.control(IOCTL_DISK_UPDATE_PROPERTIES, &[], &mut []);
    drop(held);
    // a stick without partitions can come back as one large volume, and Windows guards those
    std::thread::sleep(Duration::from_millis(500));
    let held = lock_all(number, 5).unwrap_or_default();

    // first the file system, where nobody sees it yet, then the partition around it
    fat32::write(&mut disk, &l, label, signature.rotate_left(13), |_, _| {}).map_err(|_| 13)?;
    drop(held);
    let mut layout: DRIVE_LAYOUT_INFORMATION_EX = unsafe { zeroed() };
    layout.PartitionStyle = PARTITION_STYLE_MBR as u32;
    layout.PartitionCount = 4;
    layout.Anonymous.Mbr = DRIVE_LAYOUT_INFORMATION_MBR { Signature: signature, CheckSum: 0 };
    let mut all: [PARTITION_INFORMATION_EX; 4] = unsafe { zeroed() };
    for p in &mut all {
        p.PartitionStyle = PARTITION_STYLE_MBR;
        p.RewritePartition = 1;
    }
    all[0].StartingOffset = (fat32::START * 512) as i64;
    all[0].PartitionLength = l.sectors as i64 * 512;
    all[0].PartitionNumber = 1;
    all[0].Anonymous.Mbr.PartitionType = 0x0C;
    all[0].Anonymous.Mbr.RecognizedPartition = 1;
    all[0].Anonymous.Mbr.HiddenSectors = fat32::START as u32;
    let head = std::mem::offset_of!(DRIVE_LAYOUT_INFORMATION_EX, PartitionEntry);
    let mut input = bytes_of(&layout)[..head].to_vec();
    input.extend_from_slice(bytes_of(&all));
    let mut ok = false;
    for _ in 0..8 {
        if disk.control(IOCTL_DISK_SET_DRIVE_LAYOUT_EX, &input, &mut []).is_ok() {
            ok = true;
            break;
        }
        std::thread::sleep(Duration::from_millis(500));
    }
    if !ok {
        return Err(16);
    }
    let _ = disk.control(IOCTL_DISK_UPDATE_PROPERTIES, &[], &mut []);
    drop(disk);

    // Windows gives it a letter by itself, usually
    let from = Instant::now();
    while from.elapsed() < Duration::from_secs(25) {
        std::thread::sleep(Duration::from_millis(500));
        let Some(v) = volumes_on(number).into_iter().next() else { continue };
        if let Some(root) = letter_of(&v) {
            let mut kind = [0u16; 64];
            let ok = unsafe { GetVolumeInformationW(wide(&root).as_ptr(), null_mut(), 0, null_mut(), null_mut(), null_mut(), kind.as_mut_ptr(), 64) };
            if ok != 0 && text(&kind) == "FAT32" {
                return Ok(());
            }
        } else if from.elapsed() > Duration::from_secs(5) {
            let used = unsafe { GetLogicalDrives() };
            if let Some(i) = (4..26).find(|i| used >> i & 1 == 0) {
                let root = format!("{}:\\", (b'A' + i as u8) as char);
                unsafe { SetVolumeMountPointW(wide(root).as_ptr(), wide(&v).as_ptr()) };
            }
        }
    }
    Err(14)
}

/// Starts the second copy. Windows asks the person whether that is all right.
pub fn format(drive: &Drive, label: &str) -> Result<()> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let label = String::from_utf8_lossy(&fat32::label(label)).trim().to_string();
    let args = format!("--format-drive {} {} \"{label}\"", drive.number, drive.mark());
    let (verb, file, args) = (wide("runas"), wide(&exe), wide(args));
    let mut info: SHELLEXECUTEINFOW = unsafe { zeroed() };
    info.cbSize = size_of::<SHELLEXECUTEINFOW>() as u32;
    info.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC;
    info.lpVerb = verb.as_ptr();
    info.lpFile = file.as_ptr();
    info.lpParameters = args.as_ptr();
    unsafe {
        if ShellExecuteExW(&mut info) == 0 {
            return Err(match GetLastError() {
                ERROR_CANCELLED => "Windows didn't get your permission, so nothing was changed.".into(),
                _ => format!("Windows could not start the formatting part: {}", io::Error::last_os_error()),
            });
        }
        WaitForSingleObject(info.hProcess, INFINITE);
        let mut code = 0;
        GetExitCodeProcess(info.hProcess, &mut code);
        CloseHandle(info.hProcess);
        answer(code as i32)
    }
}

pub fn answer(code: i32) -> Result<()> {
    match code {
        0 => Ok(()),
        c => Err(CODES.iter().find(|x| x.0 == c).map(|x| x.1.to_string()).unwrap_or(format!("Formatting stopped with code {c}. Please look at the drive before you go on."))),
    }
}

/// The window's title in the color of the evening sky (Windows 11; dark on Windows 10).
pub fn dark_title() {
    use windows_sys::Win32::Foundation::{HWND, LPARAM};
    use windows_sys::Win32::Graphics::Dwm::{DWMWA_CAPTION_COLOR, DWMWA_USE_IMMERSIVE_DARK_MODE, DwmSetWindowAttribute};
    use windows_sys::Win32::UI::WindowsAndMessaging::EnumThreadWindows;
    unsafe extern "system" fn one(w: HWND, _: LPARAM) -> i32 {
        for (what, v) in [(DWMWA_USE_IMMERSIVE_DARK_MODE, 1u32), (DWMWA_CAPTION_COLOR, 0x002e_0b14)] {
            unsafe { DwmSetWindowAttribute(w, what as _, (&raw const v).cast(), 4) };
        }
        1
    }
    unsafe { EnumThreadWindows(windows_sys::Win32::System::Threading::GetCurrentThreadId(), Some(one), 0) };
}

/// It can have been moved to another drive.
pub fn downloads() -> Option<std::path::PathBuf> {
    use windows_sys::Win32::{System::Com::CoTaskMemFree, UI::Shell::{FOLDERID_Downloads, SHGetKnownFolderPath}};
    use std::os::windows::ffi::OsStringExt;
    unsafe {
        let mut p = null_mut();
        let r = SHGetKnownFolderPath(&FOLDERID_Downloads, 0, null_mut(), &mut p);
        let out = (r >= 0 && !p.is_null()).then(|| {
            let n = (0..).take_while(|i| *p.add(*i) != 0).count();
            std::ffi::OsString::from_wide(std::slice::from_raw_parts(p, n)).into()
        });
        CoTaskMemFree(p as _);
        out
    }
}
