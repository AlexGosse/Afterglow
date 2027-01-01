"""Directional lights for N64 vertices against the formula in gSP.cpp."""
from pathlib import Path
import math
import random
import struct
import tempfile

from unicorn.ppc_const import UC_PPC_REG_FPR0, UC_PPC_REG_MSR

from n64_graphics import GFX, model_paired_transfers
from nes_engine import SRC, DST, build, invoke


def expected(normal, lights):
    size = math.sqrt(sum(v*v for v in normal))
    unit = [v/size for v in normal] if size else [0.0]*3
    color = list(lights[-1][:3])
    for light in lights[:-1]:
        power = max(0.0, sum(a*b for a, b in zip(unit, light[3:])))
        color = [c + power*l for c, l in zip(color, light)]
    return unit + [min(1.0, c) for c in color]


def standing(unit, position, lights):
    """ag_shade_vertex with G_POINT_LIGHTING"""
    color = list(lights[-1][:3])
    for light in lights[:-1]:
        ca, la, qa = light[9:12]
        if ca:
            way = [a-b for a, b in zip(light[6:9], position)]
            distance = math.sqrt(way[0]**2 + way[1]**2 + 2*way[2]**2)
            way = [max(-1, min(1, 4*v/distance)) if distance else v for v in way]
            power = max(0, min(1, sum(a*b for a, b in zip(unit, way))))
            power /= (distance*la*2 + distance*distance*qa*.125)/65536 + 1
        else:
            power = max(0, sum(a*b for a, b in zip(unit, light[3:6])))
        color = [c + power*l for c, l in zip(color, light)]
    return [min(1, c) for c in color]


def check_standing(state, rng):
    checked = bright = 0
    for case in range(300):
        n, count, stride = case % 32 + 1, case % 8, (10, 12, 16)[case % 3]
        lights = []
        for i in range(count+1):
            way = [rng.gauss(0, 1) for _ in range(3)]
            size = math.sqrt(sum(v*v for v in way))
            lights.append([rng.randrange(256)/256*rng.choice((1, .4)) for _ in range(3)] + [v/size for v in way] +
                          [float(rng.randrange(-3000, 3000)) for _ in range(3)] +
                          [float(rng.choice((0, 8, 255))), float(rng.randrange(256)), float(rng.choice((0, 1, 9, 255)))])
        matrix = [rng.uniform(-1, 1) for _ in range(12)] + [rng.uniform(-2000, 2000) for _ in range(3)] + [1]
        places = [[rng.randrange(-32768 if case % 4 == 0 else -500, 500) for _ in range(3)] for _ in range(n)]
        if count and case % 5 == 0:             # a vertex where the light is
            matrix = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
            places[-1] = [int(v) for v in lights[0][6:9]]
        source = bytearray(rng.randbytes(stride*n))
        before = bytearray(rng.randbytes(56*(n+1)))
        for i in range(n):
            struct.pack_into(">3h", source, i*stride, *places[i])
            way = [rng.gauss(0, 1) for _ in range(3)]
            size = math.sqrt(sum(v*v for v in way))
            struct.pack_into(">6f", before, i*56+16, *(v/size for v in way), *lights[-1][:3])
        table = b"".join(struct.pack(">12f", *l) for l in lights)
        packed = table + struct.pack(">16f", *matrix) + bytes(source)
        kept = {UC_PPC_REG_FPR0+i: int.from_bytes(struct.pack(">d", i*.75), "big") for i in range(14, 32)}
        for reg, value in kept.items():
            state[0].reg_write(reg, value)
        after = invoke(state, "ag_point_vertices",
                       (DST, n, SRC, count, SRC+len(table)+64, stride, SRC+len(table)),
                       {DST: bytes(before), SRC: packed}, False)[0][DST]
        assert all(state[0].reg_read(reg) == value for reg, value in kept.items())
        for i, place in enumerate(places):
            row, was = after[i*56:i*56+56], before[i*56:i*56+56]
            assert row[:28] == was[:28] and row[40:] == was[40:], (case, i)
            eye = [sum(place[k]*matrix[k*4+j] for k in range(3)) + matrix[12+j] for j in range(3)]
            want = standing(struct.unpack_from(">3f", was, 16), eye, lights)
            got = struct.unpack_from(">3f", row, 28)
            assert all(abs(a-b) < 2e-4 for a, b in zip(want, got)), (case, i, n, count, want, got)
            checked += 1
            bright += any(a > b+.01 for a, b in zip(got, lights[-1]))
        assert after[n*56:] == before[n*56:]
    assert bright > checked/3
    print("PASS", checked, "vertices with standing lights,", bright, "brighter than without")


def main():
    source = (GFX/"gSP.cpp").read_text()
    assert "ag_light_vertices(&gSP.vertices[v0], n, gSP.lights, gSP.numLights);" in source
    with tempfile.TemporaryDirectory() as tmp:
        state = build(Path(tmp), False, lambda: 'extern "C" void ag_light_vertices(); extern "C" void ag_mirror_vertices(); extern "C" void ag_point_vertices();\n'
                      'extern "C" void entry() { ag_light_vertices(); ag_mirror_vertices(); ag_point_vertices(); }\n', "entry",
                      GFX/"lights.S", "ag_light_vertices")
    state[0].reg_write(UC_PPC_REG_MSR, state[0].reg_read(UC_PPC_REG_MSR) | 0x2000)
    model_paired_transfers(state, ["ag_light_vertices", "ag_mirror_vertices", "ag_point_vertices"])
    rng = random.Random(77)
    checked = clamped = 0
    for case in range(400):
        n = case+1 if case < 33 else rng.randrange(1, 33)
        count = case % 8
        lights = []
        for i in range(count+1):
            way = [rng.gauss(0, 1) for _ in range(3)]
            size = math.sqrt(sum(v*v for v in way))
            bright = rng.choice((1, .3))
            lights.append([rng.randrange(256)/256*bright for _ in range(3)] + [v/size for v in way])
        table = b"".join(struct.pack(">6f", *l) + rng.randbytes(24) for l in lights)
        scale = 10**rng.uniform(-3, 4)
        normals = [[rng.randrange(-128, 128)*scale for _ in range(3)] for _ in range(n)]
        if case % 5 == 0:
            normals[rng.randrange(n)] = [0.0]*3
        before = bytearray(rng.randbytes(56*(n+2)))
        for i, normal in enumerate(normals):
            struct.pack_into(">3f", before, i*56+16, *normal)
        after = invoke(state, "ag_light_vertices", (DST, n, SRC, count),
                       {DST: bytes(before), SRC: table}, False)[0][DST]
        for i, normal in enumerate(normals):
            row = after[i*56:i*56+56]
            assert row[:16] == before[i*56:i*56+16] and row[40:] == before[i*56+40:i*56+56], (case, i)
            want = expected(normal, lights)
            got = struct.unpack_from(">6f", row, 16)
            assert all(abs(a-b) < 2e-6 for a, b in zip(want, got)), (case, i, n, count, want, got)
            assert max(got[3:]) <= 1
            clamped += max(got[3:]) == 1
            checked += 1
        assert after[n*56:] == before[n*56:]

        ways = [rng.uniform(-1, 1) for _ in range(6)] if case % 3 else [1, 0, 0, 0, 1, 0]
        mirror = invoke(state, "ag_mirror_vertices", (DST, n, SRC),
                        {DST: bytes(after), SRC: struct.pack(">6f", *ways)}, False)[0][DST]
        for i in range(n):
            row = mirror[i*56:i*56+56]
            assert row[:44] == after[i*56:i*56+44] and row[52:] == after[i*56+52:i*56+56]
            normal = struct.unpack_from(">3f", row, 16)
            want = [(sum(a*b for a, b in zip(normal, ways[j:j+3]))+1)*512 for j in (0, 3)]
            assert all(abs(a-b) < 1e-3 for a, b in zip(want, struct.unpack_from(">2f", row, 44))), (case, i)
        assert mirror[n*56:] == after[n*56:]
    assert clamped > 100
    check_standing(state, rng)
    print("PASS", checked, "lit vertices with 0 to 7 lights,", clamped, "at full brightness")


if __name__ == "__main__":
    main()
