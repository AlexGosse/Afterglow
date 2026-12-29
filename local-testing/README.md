# Afterglow menu smoke test

## One-time update from 28 to 29

Use a trusted home network. This transfer sends the TV code and files unencrypted. Back up the SD card before testing. The installer requires the original update 28 menu and four cores. Do not use it on a custom build.

1. In a full clone with Python 3.10+ and Node.js 20+, run `git fetch origin updates:refs/remotes/origin/updates` and `node local-testing/prepare.cjs` from the project root. This checks both signed releases and stages the files on the PC.
2. On the Wii, choose Settings → Updates → Get an update from a PC. Run `python local-testing/install29.py` on the PC. Enter the displayed address and six digits in the local prompt.
3. Keep both devices on until DONE. If interrupted, leave the Wii on and run the installer again. The installer saves the original five files in `local-testing/Backup-28`. If recovery from the SD card is necessary, restore `start-menu.dol` as `/apps/wiiflow/boot.dol` and all four cores under `/apps/wiiflow/cores/` together.
4. Restart after DONE. Use Settings → Covers → Look again now.

Run `python local-testing/check-transfer.py` to simulate the transfer locally and `python local-testing/check-covers.py` for the offline C worker tests.

## Dolphin

Run from the Afterglow checkout with Python 3.10+ and a recent desktop Dolphin with Wii SD folder sync.

1. In a separate clean Slippi Nintendont checkout, follow [the pinned build instructions](../nintendont/README.md), including assets and cores. For the final build use `make EXTRA=-DDOLPHIN_TEST`. Use a fresh build directory for release builds. The test flag skips hardware startup steps and enables tracing.
2. Prepare a small local fixture directory if testing Games. Copy test data only, including a valid `wiiflow/shelf.txt`, matching folders and owned test games, one existing cover and one known missing cover. Leave account data, private saves and credentials out. A blank fixture is suitable for basic startup only.
3. Run the following checks, substituting real paths.

```powershell
python local-testing/dolphin.py
python local-testing/dolphin.py --dolphin "C:\Tools\Dolphin\Dolphin.exe" --loader "C:\Build\Nintendont\loader" --fixture "C:\Tests\AfterglowSD"
```

The first command reports prerequisites and exits nonzero without a build. Add `--launch` to the second command to run. Build tools are informational when a compiled test build exists. Each launch gets a new profile and a copied SD folder under ignored `local-testing/runs/`. Configure a controller in the test profile if needed. Allow enough disk space for the SD image. Close Dolphin normally to sync changes, then inspect the printed run directory.

## Checklist

- [ ] Record Git revision, build version, Dolphin version and fixture. Check startup, input, Settings and Games. Verify the existing cover appears with downloads off.
- [ ] Enable covers and select **Look again now** while missing covers are queued. Record status and elapsed time. Check for a saved PNG and thumbnail after exiting. Verify cached artwork on a subsequent run using the prior run's copied SD folder as the fixture.
- [ ] With networking unavailable, verify the menu remains responsive and transient failures do not add entries to `wiiflow/no_covers.txt`. Retry with connectivity restored. Check both GameTDB and a retro title where available.
- [ ] Report unverified network behavior separately. Repeat on a real Wii for console Wi-Fi, IOS and game launch behavior. Dolphin cannot validate Melee startup. Never publish a test DOL.

[Dolphin command-line options](https://github.com/dolphin-emu/dolphin/blob/master/Source/Core/UICommon/CommandLineParse.cpp) and [SD settings](https://github.com/dolphin-emu/dolphin/blob/master/Source/Core/Core/Config/MainSettings.cpp).
