# Afterglow updates

A Wii with Afterglow 23 or newer loads its updates from here: Settings, Updates, "Get an update from GitHub". `afterglow.txt` is the signed list, and the Wii checks the signature and every file before it changes anything.

**Update 25** (folder `25`):

- Wii Remotes stop shaking while the HOME menu of a Wii game is open.
- Downloads from GitHub try a second server when the first one fails, keep the files that already arrived, and show the error number.
- GameCube games show that a tap of the Wii's power button brings Afterglow back.

It has only been tested in an emulator, **not on a real Wii**. "Remote order" in the HOME menu of Wii games is untested there too, so save your game before you try it. "Undo the last change" brings the version from before back.

The source code is on the branch `main`. Update 25 was built from commit [`fd23db9`](https://github.com/AlexGosse/Afterglow/tree/fd23db968ef30e19051c21ca879bf2bbde6c209c). Licenses are in [LICENSES.md](https://github.com/AlexGosse/Afterglow/blob/fd23db968ef30e19051c21ca879bf2bbde6c209c/LICENSES.md).

This is a fan project, not affiliated with or endorsed by Nintendo or Project Slippi.
