//! What the Afterglow installer does, apart from its window.
pub mod drives;
pub mod extras;
pub mod fat32;
pub mod files;
pub mod games;
pub mod install;
pub mod job;
pub mod mods;
pub mod slippi;
pub mod package;
pub mod reformat;
#[cfg(windows)]
pub mod windows;
