"""Small QR maker: bytes, error correction level L, versions 1 to 6 (134 letters). Returns rows of 0 and 1."""
DATA = [0, 19, 34, 55, 80, 108, 136]          # data bytes per version
ECC = [0, (7, 1), (10, 1), (15, 1), (20, 1), (26, 1), (18, 2)]  # check bytes per block, blocks
EXP, LOG = [0] * 512, [0] * 256
_x = 1
for _i in range(255):
    EXP[_i], LOG[_x] = _x, _i
    _x = _x << 1 ^ (0x11D if _x & 128 else 0)
for _i in range(255, 512):
    EXP[_i] = EXP[_i - 255]


def _mul(a, b):
    return EXP[LOG[a] + LOG[b]] if a and b else 0


def _check(data, n):
    gen = [1]
    for i in range(n):
        gen = [a ^ b for a, b in zip([_mul(g, 1) for g in gen] + [0], [0] + [_mul(g, EXP[i]) for g in gen])]
    rest = list(data) + [0] * n
    for i in range(len(data)):
        f = rest[i]
        for j, g in enumerate(gen):
            rest[i + j] ^= _mul(g, f)
    return rest[-n:]


def make(text):
    d = text.encode()
    v = next((v for v in range(1, 7) if len(d) + 2 <= DATA[v]), None)
    if not v:
        raise ValueError('too long')
    bits = '0100' + f'{len(d):08b}' + ''.join(f'{b:08b}' for b in d) + '0000'
    bits += '0' * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)][:DATA[v]]
    words += [0xEC, 0x11] * DATA[v]
    words = words[:DATA[v]]
    n, blocks = ECC[v]
    size = DATA[v] // blocks
    parts = [words[i * size:(i + 1) * size] for i in range(blocks)]
    checks = [_check(p, n) for p in parts]
    out = [p[i] for i in range(size) for p in parts] + [c[i] for i in range(n) for c in checks]
    stream = ''.join(f'{b:08b}' for b in out)
    s = 17 + 4 * v
    m, fixed = [[0] * s for _ in range(s)], [[False] * s for _ in range(s)]

    def put(r, c, x):
        if 0 <= r < s and 0 <= c < s:
            m[r][c], fixed[r][c] = int(x), True
    for r0, c0 in ((3, 3), (3, s - 4), (s - 4, 3)):
        for r in range(-4, 5):
            for c in range(-4, 5):
                put(r0 + r, c0 + c, max(abs(r), abs(c)) not in (2, 4))
    if v > 1:
        for r in range(-2, 3):
            for c in range(-2, 3):
                put(s - 7 + r, s - 7 + c, max(abs(r), abs(c)) != 1)
    for i in range(8, s - 8):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for i in range(9):
        for r, c in ((8, i), (i, 8)):
            if not fixed[r][c]:
                put(r, c, 0)
    for i in range(8):
        put(8, s - 1 - i, 0)
        put(s - 1 - i, 8, 0)
    k, c, up = 0, s - 1, True
    while c > 0:
        if c == 6:
            c -= 1
        for r in (range(s - 1, -1, -1) if up else range(s)):
            for cc in (c, c - 1):
                if not fixed[r][cc]:
                    m[r][cc] = int(stream[k]) if k < len(stream) else 0
                    k += 1
        up, c = not up, c - 2
    masks = [lambda r, c: (r + c) % 2, lambda r, c: r % 2, lambda r, c: c % 3, lambda r, c: (r + c) % 3,
             lambda r, c: (r // 2 + c // 3) % 2, lambda r, c: r * c % 2 + r * c % 3, lambda r, c: (r * c % 2 + r * c % 3) % 2,
             lambda r, c: ((r + c) % 2 + r * c % 3) % 2]
    best = None
    for i, f in enumerate(masks):
        t = [[m[r][c] ^ (not fixed[r][c] and f(r, c) == 0) for c in range(s)] for r in range(s)]
        code = 1 << 3 | i                      # level L
        rest = code << 10
        for b in range(14, 9, -1):
            if rest >> b & 1:
                rest ^= 0x537 << (b - 10)
        code = (code << 10 | rest) ^ 0x5412
        for b in range(15):
            x = code >> b & 1
            r, c = (b, 8) if b < 6 else (b + 1, 8) if b < 8 else (s - 15 + b, 8)
            t[r][c] = x
            r, c = (8, s - 1 - b) if b < 8 else (8, 7) if b == 8 else (8, 14 - b)
            t[r][c] = x
        t[s - 8][8] = 1
        score = abs(sum(map(sum, t)) * 20 // (s * s) - 10) * 10
        for g in (t, list(zip(*t))):
            for row in g:
                run = 1
                for a, b in zip(row, row[1:]):
                    run = run + 1 if a == b else 1
                    score += 3 if run == 5 else run > 5
                line = ''.join('01'[bool(x)] for x in row)
                score += 40 * (line.count('10111010000') + line.count('00001011101'))
        score += 3 * sum(t[r][c] == t[r + 1][c] == t[r][c + 1] == t[r + 1][c + 1] for r in range(s - 1) for c in range(s - 1))
        if best is None or score < best[0]:
            best = score, t
    return [[int(x) for x in row] for row in best[1]]
