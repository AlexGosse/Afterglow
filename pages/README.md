# Separate pages

Small programs for Wi-Fi (`main.c`), updates from a PC (`update/`), undoing an update (`updates/`) and Afterglow AI (`ai/`). The start menu has all of these built in, so these are spares that also start from the Homebrew Channel. `ai-helper/build.py` shows how each one is compiled.

`update/sdsend.py` sends files from a PC to the `update/` program. The Homebrew Channel starts that program over the network with an access word that you choose:

    from sdsend import Wii
    w = Wii("<address shown on the TV>", "<your access word>")
    w.put("local-file", "/path/on/card")

The access word and the files travel unencrypted, so use it only on a home network you trust.

Backups of the Wii's network settings that the Wi-Fi page makes on the card contain the Wi-Fi password. Don't share them.
