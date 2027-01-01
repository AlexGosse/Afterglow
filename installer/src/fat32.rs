//! Writes an empty FAT32 file system, in the way the Wii's programs like it: one partition, 32 KB clusters where the
//! size allows that, everything lined up to 1 MB. Windows' own format window has long stopped at 32 GB.
use std::io::{self, Seek, SeekFrom, Write};

pub const SECTOR: u64 = 512;
const MB: u64 = 1 << 20;
/// Where the partition starts, in sectors.
pub const START: u64 = MB / SECTOR;
/// An old-style partition table ends here.
pub const MOST: u64 = u32::MAX as u64;
pub const SMALLEST: u64 = 64 * MB;

#[derive(Debug, Clone, PartialEq)]
pub struct Layout {
    /// of the partition, in sectors
    pub sectors: u32,
    pub per_cluster: u8,
    pub reserved: u16,
    pub fat: u32,
    pub clusters: u32,
}

/// What the file system on a drive of this many bytes looks like. None: too small.
pub fn layout(bytes: u64) -> Option<Layout> {
    if bytes < SMALLEST {
        return None;
    }
    // whole megabytes, and the last one stays free: a newer partition table had its copy there
    let sectors = (bytes / MB - 1) * (MB / SECTOR) - START;
    let sectors = sectors.min(MOST - START) / 2048 * 2048;
    for per_cluster in [64u64, 32, 16, 8, 4, 2, 1] {
        // first a FAT that is surely large enough, then the reserved part takes up the rest to a whole megabyte
        let fat = (sectors / per_cluster + 2).div_ceil(128);
        let reserved = (32 + 2 * fat).next_multiple_of(2048) - 2 * fat;
        let clusters = (sectors - reserved - 2 * fat) / per_cluster;
        // fewer than 65525 would make it FAT16 in the eyes of every reader
        if clusters >= 65_600 {
            return Some(Layout {
                sectors: sectors as u32,
                per_cluster: per_cluster as u8,
                reserved: reserved as u16,
                fat: fat as u32,
                clusters: clusters as u32,
            });
        }
    }
    None
}

/// "My games!" becomes "MY GAMES": what may stand in a FAT32 name, at most 11 letters.
pub fn label(name: &str) -> [u8; 11] {
    let mut out = [b' '; 11];
    let good = name.chars().filter(|c| c.is_ascii_alphanumeric() || " -_".contains(*c));
    for (to, c) in out.iter_mut().zip(good) {
        *to = c.to_ascii_uppercase() as u8;
    }
    if out == [b' '; 11] {
        out[..3].copy_from_slice(b"WII");
    }
    out
}

fn boot_sector(l: &Layout, name: &[u8; 11], serial: u32) -> [u8; 512] {
    let mut b = [0u8; 512];
    b[..3].copy_from_slice(&[0xEB, 0x58, 0x90]);
    b[3..11].copy_from_slice(b"MSDOS5.0");
    b[11..13].copy_from_slice(&512u16.to_le_bytes());
    b[13] = l.per_cluster;
    b[14..16].copy_from_slice(&l.reserved.to_le_bytes());
    b[16] = 2;
    b[21] = 0xF8;
    b[24..26].copy_from_slice(&63u16.to_le_bytes());
    b[26..28].copy_from_slice(&255u16.to_le_bytes());
    b[28..32].copy_from_slice(&(START as u32).to_le_bytes());
    b[32..36].copy_from_slice(&l.sectors.to_le_bytes());
    b[36..40].copy_from_slice(&l.fat.to_le_bytes());
    b[44..48].copy_from_slice(&2u32.to_le_bytes());
    b[48..50].copy_from_slice(&1u16.to_le_bytes());
    b[50..52].copy_from_slice(&6u16.to_le_bytes());
    b[64] = 0x80;
    b[66] = 0x29;
    b[67..71].copy_from_slice(&serial.to_le_bytes());
    b[71..82].copy_from_slice(name);
    b[82..90].copy_from_slice(b"FAT32   ");
    // a PC that tries to start from it stops here
    b[90..93].copy_from_slice(&[0xF4, 0xEB, 0xFD]);
    b[510..].copy_from_slice(&[0x55, 0xAA]);
    b
}

/// The partition table for it, in the first sector of the drive.
pub fn partition_table(l: &Layout, signature: u32) -> [u8; 512] {
    let mut b = [0u8; 512];
    b[440..444].copy_from_slice(&signature.to_le_bytes());
    let p = &mut b[446..462];
    p[1..4].copy_from_slice(&[0xFE, 0xFF, 0xFF]);
    p[4] = 0x0C;
    p[5..8].copy_from_slice(&[0xFE, 0xFF, 0xFF]);
    p[8..12].copy_from_slice(&(START as u32).to_le_bytes());
    p[12..16].copy_from_slice(&l.sectors.to_le_bytes());
    b[510..].copy_from_slice(&[0x55, 0xAA]);
    b
}

/// Everything of the file system, on the whole drive `to`. The partition table isn't written.
/// `step` gets how much is done and how much there is, in bytes.
pub fn write<D: Write + Seek>(to: &mut D, l: &Layout, name: &str, serial: u32, mut step: impl FnMut(u64, u64)) -> io::Result<()> {
    let at = START * SECTOR;
    let name = label(name);
    let fat_at = l.reserved as u64 * SECTOR;
    let root_at = (l.reserved as u64 + 2 * l.fat as u64) * SECTOR;
    // all of it empty, up to and with the first folder
    let total = (root_at + l.per_cluster as u64 * SECTOR).next_multiple_of(MB);
    let empty = vec![0u8; MB as usize];
    to.seek(SeekFrom::Start(at))?;
    for done in (0..total).step_by(MB as usize) {
        to.write_all(&empty)?;
        step(done + MB, total);
    }

    let mut info = [0u8; 512];
    info[..4].copy_from_slice(b"RRaA");
    info[484..488].copy_from_slice(b"rrAa");
    info[488..492].copy_from_slice(&(l.clusters - 1).to_le_bytes());
    info[492..496].copy_from_slice(&3u32.to_le_bytes());
    info[508..].copy_from_slice(&[0, 0, 0x55, 0xAA]);

    let mut fat = [0u8; 512];
    for (i, v) in [0x0FFF_FFF8u32, 0x0FFF_FFFF, 0x0FFF_FFFF].iter().enumerate() {
        fat[i * 4..i * 4 + 4].copy_from_slice(&v.to_le_bytes());
    }
    let mut root = [0u8; 512];
    root[..11].copy_from_slice(&name);
    root[11] = 8;

    let mut put = |place: u64, what: &[u8]| -> io::Result<()> {
        to.seek(SeekFrom::Start(at + place))?;
        to.write_all(what)
    };
    put(root_at, &root)?;
    put(fat_at, &fat)?;
    put(fat_at + l.fat as u64 * SECTOR, &fat)?;
    // the copy, then the one that counts
    let mut start = [0u8; 1536];
    start[..512].copy_from_slice(&boot_sector(l, &name, serial));
    start[512..1024].copy_from_slice(&info);
    start[1534..].copy_from_slice(&[0x55, 0xAA]);
    put(6 * SECTOR, &start)?;
    put(0, &start)?;
    to.flush()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sizes() {
        assert!(layout(32 * MB).is_none());
        for (gb10, cluster) in [(1, 0u8), (5, 0), (10, 16), (20, 32), (40, 64), (298, 64), (596, 64), (10_000, 64), (40_000, 64)] {
            let bytes = gb10 * 107_374_182;
            let l = layout(bytes).unwrap();
            if cluster != 0 {
                assert_eq!(l.per_cluster, cluster, "{gb10}");
            }
            assert!(l.clusters >= 65_525 && l.clusters < 0x0FFF_FFF5);
            assert!((l.clusters as u64 + 2) * 4 <= l.fat as u64 * 512, "the FAT has an entry for every cluster");
            assert_eq!((l.reserved as u64 + 2 * l.fat as u64) % 2048, 0);
            assert!(START + l.sectors as u64 <= MOST);
            assert!((START + l.sectors as u64) * 512 < bytes);
        }
    }

    #[test]
    fn labels() {
        assert_eq!(&label("My games!"), b"MY GAMES   ");
        assert_eq!(&label("???"), b"WII        ");
    }
}
