//! What the pages explain.
use installer::games::System;

pub const GUIDE: &str = "https://wii.hacks.guide";
pub const GUIDE_CIOS: &str = "https://wii.hacks.guide/cios";
pub const GUIDE_POWER: &str = "https://wii.hacks.guide/priiloader-usage";
pub const PROJECT: &str = "https://github.com/AlexGosse/Afterglow";

pub struct Kind {
    pub systems: &'static [System],
    pub name: &'static str,
    /// work as they are
    pub good: &'static str,
    /// this program makes them work
    pub made: &'static str,
    pub not: &'static str,
    pub text: &'static str,
}

pub const KINDS: [Kind; 6] = [
    Kind {
        systems: &[System::Wii],
        name: "Wii",
        good: ".wbfs",
        made: ".iso  .rvz  .wia  .ciso  .gcz",
        not: ".wad  .nkit.iso",
        text: "A .wbfs leaves out the empty parts of the disc, so it is smaller than an .iso and works the same. This installer makes one from the other kinds, and cuts it in two when it is too big for FAT32.",
    },
    Kind {
        systems: &[System::GameCube],
        name: "GameCube",
        good: ".iso  .gcm",
        made: ".rvz  .ciso  .gcz  .wia  .tgc",
        not: ".nkit.iso  .dol",
        text: "All are copies of the same disc, packed in different ways. The installer unpacks them to an .iso of up to 1.5 GB. A game on two discs needs both files: drop them in together. Melee's competitive settings are for the American version 1.02.",
    },
    Kind {
        systems: &[System::Nes],
        name: "NES",
        good: ".nes  .unf",
        made: ".zip",
        not: ".fds  .7z  .rar",
        text: "One small file for each game.",
    },
    Kind {
        systems: &[System::Snes],
        name: "Super Nintendo",
        good: ".sfc  .smc  .fig  .swc",
        made: ".zip",
        not: ".bs  .7z  .rar",
        text: "The endings only tell which device made the copy. A few games with special chips in the cartridge don't run.",
    },
    Kind {
        systems: &[System::N64],
        name: "Nintendo 64",
        good: ".z64  .n64  .v64",
        made: ".zip",
        not: ".ndd  .7z  .rar",
        text: "The three endings are the same data in another order. Not every game runs at full speed on a Wii.",
    },
    Kind {
        systems: &[System::GameBoy, System::GameBoyColor, System::Gba],
        name: "Game Boy, Color and Advance",
        good: ".gb  .gbc  .gba",
        made: ".zip",
        not: ".nds  .7z  .rar",
        text: "One small file for each game. Nintendo DS games (.nds) are for another console.",
    },
];

/// Words that people meet when they look for help.
pub const WORDS: [(&str, &str); 7] = [
    (".iso", "A full copy of a disc. Wii ones are 4.4 or 7.9 GB, GameCube ones 1.4 GB."),
    (".wbfs", "A Wii disc without the empty parts. Big ones have a second file, .wbf1, which belongs to it."),
    (".rvz", "A tightly packed disc copy for the emulator Dolphin. A real Wii can't read it."),
    (".nkit.iso", "A disc copy with parts cut out. Turn it back into a full .iso with the NKit program first."),
    (".7z, .rar, .zip", "Packed files. Unpack .7z and .rar yourself. A .zip with one older game in it can be dropped in as it is."),
    (".wad", "A channel that gets installed into the Wii itself. Afterglow doesn't use those."),
    ("FAT32", "The way files are arranged on a drive that the Wii understands. Other ways are exFAT and NTFS, which Windows often uses. No file on FAT32 can be 4 GB or bigger."),
];

pub const CIOS_STEPS: [&str; 6] = [
    "Put the card into the Wii. The Wii needs Wi-Fi for this. Without it, follow the guide instead.",
    "Open the Homebrew Channel and start \"d2x cIOS installer\".",
    "Set: cIOS d2x-v11-beta3, base 56, slot 249, revision 65535.",
    "Press A, and A again on the map of slots. Wait until slot 249 is green. Don't turn the Wii off.",
    "Press A, set base 57 and slot 250, and do the same once more.",
    "Press B to leave. Then run the check again if you want to be sure.",
];

pub const CHECK_STEPS: [&str; 4] = [
    "Put the card into the Wii, open the Homebrew Channel and start \"SysCheck ModMii Edition\".",
    "Press A at \"This IOS will be tested: All\" and wait a few minutes.",
    "When it says Success, leave with HOME. You don't have to send the report to anyone.",
    "Put the card back into this PC. The result shows up here by itself.",
];

pub const PRIILOADER_STEPS: [&str; 6] = [
    "Make a backup of your Wii with BootMii first, if you have it. This step changes the Wii's own start-up program.",
    "Open the Homebrew Channel, start \"Priiloader Installer\" and press + to install it.",
    "Turn the Wii off. Hold RESET on the Wii while you turn it on, until Priiloader shows up.",
    "Choose Load/Install file, pick \"Afterglow starter\" and press A.",
    "Go back with B, open Settings, set Autoboot to \"Installed file\" and choose save settings. Never choose \"BootMii IOS\" there: the Wii would go in circles.",
    "Restart. To stop it later, hold RESET at power-on and set Autoboot to \"System Menu\".",
];
