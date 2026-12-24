# File receiver

A small program that the Homebrew Channel starts over the network, with an access word you choose as its argument. It then accepts files from `sdsend.py` on a PC. Every file is written beside the old one, read back and checked before it takes its place. Only the SD card is opened, never a USB drive.

    from sdsend import Wii
    w = Wii("<address shown on the TV>", "<your access word>")
    w.put("local-file", "/path/on/card")

The access word and files travel unencrypted, so use it only on a home network you trust.
