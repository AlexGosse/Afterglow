"""X25519 (RFC 7748) with whole numbers; used once per log in, so speed doesn't matter."""
P = 2 ** 255 - 19


def x25519(k, u=b'\x09' + bytes(31)):
    k = bytearray(k)
    k[0] &= 248
    k[31] = (k[31] & 127) | 64
    k = int.from_bytes(k, 'little')
    x1 = (int.from_bytes(u, 'little') & (2 ** 255 - 1)) % P
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    for t in range(254, -1, -1):
        b = (k >> t) & 1
        if swap ^ b:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = b
        a, c = (x2 + z2) % P, (x2 - z2) % P
        aa, cc = a * a % P, c * c % P
        e = (aa - cc) % P
        d, f = (x3 - z3) * a % P, (x3 + z3) * c % P
        x3, z3 = (d + f) ** 2 % P, x1 * (d - f) ** 2 % P
        x2, z2 = aa * cc % P, e * (aa + 121665 * e) % P
    if swap:
        x2, z2 = x3, z3
    return (x2 * pow(z2, P - 2, P) % P).to_bytes(32, 'little')
