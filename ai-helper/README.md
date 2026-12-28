# Afterglow AI, the PC side

You write a wish on the Wii. This helper gives it to Claude Code or Codex on a Windows PC, builds the result, and the Wii installs it only when you press Install there. You sign in to Claude Code or Codex yourself, on the PC. The helper never sees that sign-in, and it isn't part of this repository.

The Wii and the PC compare six digits once. After that every message carries a check value made with a key that only those two have.

This folder is the helper's source only. To run it needs a folder `afterglow` with the patched sources of `nintendont/` and `menu/`, plus `pages/`, a folder `shared` with one copy each of `calm.h`, `pipes.h`, `sky.h` and `waves.h`, the engines' sources from `nintendont/cores/`, and a copy of devkitPPC. `rules.md` is what the AI is told. `base.json` lists which program files the helper knows. It describes the author's build of update 27, whose files differ from those of the release, so make it again for yours.

It has been tried in an emulator with a stand-in for the AI, not yet with a real wish on a real Wii.
