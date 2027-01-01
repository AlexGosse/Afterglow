#!/usr/bin/env python3
"""Packs the start menu's pictures so that they unpack straight into the graphics chip's own layout.
Usage: pack-pictures.py loader/data     (each picture NAME.png there becomes NAME.bin)

NAME.bin: width and height (16 bits each), size of the unpacked data (32 bits), then an LZ4 block of 4x4 RGBA8 tiles.
4 zero bytes follow, because ag_unpack reads whole words. All numbers but those inside the block are big endian."""
import struct
import sys
import zlib
from pathlib import Path

PICTURES = ('home_bg', 'home_on0', 'home_on2', 'home_on3', 'home_on4', 'home_on5', 'ui_font', 'ui_glow', 'ui_shadow',
            'ui_pill', 'ui_saver', 'ui_word', 'settings_art', 'pointer1', 'pointer2', 'pointer3', 'pointer4')
CHAIN = 48      # places looked at for each match; more packs hardly better


def pixels(png):
    """Width, height and the RGBA bytes of an 8 bit RGBA picture."""
    assert png[:8] == b'\x89PNG\r\n\x1a\n'
    at, data = 8, b''
    while at < len(png):
        size, kind = struct.unpack_from('>I4s', png, at)
        if kind == b'IHDR':
            w, h, *kinds = struct.unpack_from('>IIBBBBB', png, at + 8)
            assert kinds == [8, 6, 0, 0, 0], 'only 8 bit RGBA without interlacing'
        elif kind == b'IDAT':
            data += png[at + 8:at + 8 + size]
        at += size + 12
    raw, n = zlib.decompress(data), w * 4
    assert len(raw) == (n + 1) * h
    out, up = bytearray(), bytearray(n)
    for y in range(h):
        kind, row = raw[y * (n + 1)], bytearray(raw[y * (n + 1) + 1:(y + 1) * (n + 1)])
        for i in range(n if kind else 0):
            a, b, c = row[i - 4] if i >= 4 else 0, up[i], up[i - 4] if i >= 4 else 0
            if kind == 1:
                add = a
            elif kind == 2:
                add = b
            elif kind == 3:
                add = (a + b) >> 1
            else:
                assert kind == 4
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                add = a if pa <= pb and pa <= pc else b if pb <= pc else c
            row[i] = row[i] + add & 255
        out += row
        up = row
    return w, h, bytes(out)


def tiles(w, h, rgba):
    """16 pairs of alpha and red, then 16 of green and blue, for each 4x4 pixels."""
    assert w % 4 == 0 and h % 4 == 0
    out = bytearray()
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            block = b''.join(rgba[((y + i) * w + x) * 4:((y + i) * w + x + 4) * 4] for i in range(4))
            one, two = bytearray(32), bytearray(32)
            one[0::2], one[1::2] = block[3::4], block[0::4]
            two[0::2], two[1::2] = block[1::4], block[2::4]
            out += one + two
    return bytes(out)


def length(n):
    out = bytearray()
    while n >= 255:
        out.append(255)
        n -= 255
    out.append(n)
    return out


def pack(data):
    """An LZ4 block; the last sequence has no match."""
    n, out, last, at = len(data), bytearray(), 0, 0
    head, before = {}, [-1] * n

    def remember(i):
        key = data[i:i + 4]
        before[i] = head.get(key, -1)
        head[key] = i

    def longest(i):
        best, far = 0, 0
        place, tries = head.get(data[i:i + 4], -1), CHAIN
        while place >= 0 and i - place < 65536 and tries:
            if data[place + best:place + best + 1] == data[i + best:i + best + 1]:
                size = 4
                while i + size + 64 <= n and data[place + size:place + size + 64] == data[i + size:i + size + 64]:
                    size += 64
                while i + size < n and data[place + size] == data[i + size]:
                    size += 1
                if size > best:
                    best, far = size, i - place
                    if size >= 512:
                        break
            place, tries = before[place], tries - 1
        return best, far

    def put(until, size, far):
        nonlocal last
        many = until - last
        out.append(min(many, 15) << 4 | (min(size - 4, 15) if size else 0))
        if many >= 15:
            out.extend(length(many - 15))
        out.extend(data[last:until])
        if size:
            out.extend(struct.pack('<H', far))
            if size - 4 >= 15:
                out.extend(length(size - 19))
        last = until + size

    while at + 4 <= n:
        size, far = longest(at)
        if not size:
            remember(at)
            at += 1
            continue
        remember(at)
        if size < 64 and at + 5 <= n:       # a longer one may begin at the next byte
            size2, far2 = longest(at + 1)
            if size2 > size + 1:
                at += 1
                size, far = size2, far2
                remember(at)
        put(at, size, far)
        for i in range(at + 1, min(at + size, n - 3)):
            remember(i)
        at += size
    put(n, 0, 0)
    return bytes(out)


def unpack(src, size):
    def longer(many, at):
        while src[at] == 255:
            many, at = many + 255, at + 1
        return many + src[at], at + 1

    out, at = bytearray(), 0
    while True:
        token, at = src[at], at + 1
        many = token >> 4
        if many == 15:
            many, at = longer(many, at)
        out += src[at:at + many]
        at += many
        if at == len(src):
            break
        far, at = src[at] | src[at + 1] << 8, at + 2
        many = token & 15
        if many == 15:
            many, at = longer(many, at)
        assert 0 < far <= len(out)
        for _ in range(many + 4):
            out.append(out[-far])
    assert len(out) == size
    return bytes(out)


def picture(png):
    w, h, rgba = pixels(png)
    data = tiles(w, h, rgba)
    block = pack(data)
    return struct.pack('>HHI', w, h, len(data)) + block + bytes(4), data


def main():
    folder = Path(sys.argv[1])
    before = after = 0
    for name in PICTURES:
        png = folder / (name + '.png')
        old = png.read_bytes()
        new, data = picture(old)
        assert unpack(new[8:-4], len(data)) == data, name
        assert not (folder / (name + '.bin')).exists(), name
        (folder / (name + '.bin')).write_bytes(new)
        png.unlink()
        before, after = before + len(old), after + len(new)
    print(f'{len(PICTURES)} pictures packed for the graphics chip: {before} -> {after} bytes')


if __name__ == '__main__':
    main()
