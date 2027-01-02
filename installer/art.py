"""Draws the installer's pictures: the logo, the sunset at the side, and the icons. Needs Pillow and NumPy. Run it here."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = Path(__file__).resolve().parent
FONT = HERE / '../power-on/Outfit.ttf'
WARM = [(0, (255, 216, 128)), (.45, (255, 146, 96)), (1, (255, 104, 150))]
SKY = [(0, (18, 10, 40)), (.35, (48, 22, 78)), (.62, (122, 40, 96)), (.78, (222, 86, 88)), (.84, (255, 150, 100)), (1, (255, 190, 120))]


def ramp(t, colors):
    t = np.clip(t, 0, 1)[..., None]
    out = np.zeros(t.shape[:-1] + (3,))
    for (a, c), (b, d) in zip(colors, colors[1:]):
        k = np.clip((t - a) / (b - a), 0, 1)
        out = np.where(t >= a, np.array(c) * (1 - k) + np.array(d) * k, out)
    return out


def sun(size):
    """The sun with its two cuts, in the evening colors, on nothing."""
    k = 4
    n = size * k
    m = Image.new('L', (n, n), 0)
    d = ImageDraw.Draw(m)
    d.ellipse((0, 0, n - 1, n - 1), fill=255)
    for a, b in ((.16, .32), (.52, .68)):
        d.rectangle((0, n / 2 + n / 2 * a, n, n / 2 + n / 2 * b - 1), fill=0)
    m = m.resize((size, size), Image.LANCZOS)
    t = np.mgrid[0:size, 0:size][0] / size
    return Image.fromarray(np.dstack([ramp(t, WARM), np.asarray(m)]).round().astype('uint8'), 'RGBA')


def name(height):
    k = 4
    f = ImageFont.truetype(str(FONT), height * k)
    f.set_variation_by_axes([700])
    a, b, c, d = f.getbbox('Afterglow')
    m = Image.new('L', ((c // k + 2) * k, (d // k + 2) * k), 0)
    ImageDraw.Draw(m).text((0, 0), 'Afterglow', font=f, fill=255)
    m = m.resize((m.width // k, m.height // k), Image.BOX)
    t = np.mgrid[0:m.height, 0:m.width][1] / m.width
    i = Image.fromarray(np.dstack([ramp(t, WARM), np.asarray(m)]).round().astype('uint8'), 'RGBA')
    return i.crop(i.getbbox())


def logo(height):
    s, w = sun(round(height * .92)), name(height)
    i = Image.new('RGBA', (s.width + height // 3 + w.width, max(s.height, w.height + height // 6)), (0, 0, 0, 0))
    i.alpha_composite(s, (0, (i.height - s.height) // 2))
    i.alpha_composite(w, (s.width + height // 3, (i.height - w.height) // 2 + height // 12))
    return i


def evening(w, h, horizon=.8):
    """Sky, mountains and water."""
    y = np.mgrid[0:h, 0:w][0] / h
    rng = np.random.default_rng(4)
    a = ramp(np.clip(y / horizon, 0, 1) * .84, SKY)
    below = y > horizon
    a = np.where(below[..., None], ramp(.84 - (y - horizon) / (1 - horizon) * .7, SKY) * .45, a)
    i = Image.fromarray((a + rng.uniform(-1, 1, a.shape)).clip(0, 255).astype('uint8')).convert('RGBA')
    d = ImageDraw.Draw(i, 'RGBA')
    for _ in range(w * h // 5000):
        x, s = rng.integers(0, w), rng.integers(0, int(h * .5))
        d.point((x, s), fill=(255, 240, 230, int(rng.integers(60, 200))))
    for base, high, color in ((horizon, .07, (88, 32, 92, 255)), (horizon, .045, (48, 20, 66, 255))):
        x = np.arange(w + 1)
        line = sum(np.sin(x / w * f * 6.28 + p) * q for f, p, q in ((1.3, rng.uniform(0, 6), .5), (3.1, rng.uniform(0, 6), .3), (7.3, rng.uniform(0, 6), .14)))
        pts = [(int(q), h * (base - high * (.75 + line[q] * .5))) for q in x]
        d.polygon([(0, h * base), *pts, (w, h * base)], fill=color)
    for _ in range(h // 22):
        s = rng.uniform(horizon + .01, 1)
        x, l = rng.uniform(0, w), rng.uniform(.1, .4) * w
        d.line((x - l, h * s, x + l, h * s), fill=(255, 150, 110, 46), width=1)
    return i


def smooth(n, points, rng):
    """Random heights with soft steps between them, that join at the ends."""
    v = np.append(v0 := rng.uniform(0, 1, points), v0[0])
    x = np.linspace(0, points, n, endpoint=False)
    k = x % 1
    k = k * k * (3 - 2 * k)
    i = x.astype(int)
    return v[i] * (1 - k) + v[i + 1] * k


def clouds(w, h):
    """Long evening clouds, as white with more or less see-through. The left and right ends join."""
    rng = np.random.default_rng(11)
    y = np.mgrid[0:h, 0:w][0].astype(float)
    a = np.zeros((h, w))
    for _ in range(26):
        mid = rng.uniform(.12, .88) * h + (smooth(w, 4, rng) - .5) * 40
        thick = (smooth(w, 6, rng) * .8 + .2) * rng.uniform(5, 20)
        there = np.clip(smooth(w, 5, rng) * 2.2 - .95, 0, 1) * rng.uniform(.3, .8)
        d = (y - mid) / thick
        # a sharp upper edge and a long soft lower one
        a = np.maximum(a, np.where(d < 0, np.exp(-(d * 2.4) ** 2), np.exp(-(d * .8) ** 2)) * there)
    a = np.pad(a, ((0, 0), (40, 40)), 'wrap')
    m = Image.fromarray((a * 255).astype('uint8')).filter(ImageFilter.GaussianBlur(1.6))
    m = m.crop((40, 0, 40 + w, h))
    return Image.merge('LA', (Image.new('L', m.size, 255), m))


def mountains(w, h, seed, parts, top, low, rim):
    """One row of mountains, with the last light on its edge."""
    rng = np.random.default_rng(seed)
    k = 3
    line = sum(smooth(w * k, n, rng) * q for n, q in parts) / sum(q for _, q in parts)
    line = h * k * (.92 - line * .86)
    y = np.mgrid[0:h * k, 0:w * k][0]
    a = np.clip(y - line + .5, 0, 1)
    depth = np.clip((y - line) / (h * k * .8), 0, 1)
    c = np.array(top) * (1 - depth[..., None]) + np.array(low) * depth[..., None]
    light = np.exp(-np.clip(y - line, 0, None) / (k * 2.2))[..., None] * .55
    c = c * (1 - light) + np.array(rim) * light
    f = np.dstack([c, a * 255]).round().clip(0, 255).astype('uint8')
    return Image.fromarray(f, 'RGBA').resize((w, h), Image.LANCZOS)


def glow():
    y, x = (np.mgrid[0:256, 0:256] - 127.5) / 127.5
    r = np.clip(1 - np.sqrt(x * x + y * y), 0, 1)
    m = Image.fromarray((r * r * (3 - 2 * r) * 255).round().astype('uint8'))
    return Image.merge('LA', (Image.new('L', m.size, 255), m))


def gradient():
    y, x = np.mgrid[0:64, 0:64] / 63
    return Image.fromarray(ramp(x * .6 + y * .4, [(0, (255, 168, 92)), (.5, (255, 112, 108)), (1, (222, 52, 132))]).round().astype('uint8'))


def case(kind):
    """A game without a picture: one of three patterns in gray, which gets its color when drawn."""
    k = 3
    w, h = 160 * k, 224 * k
    y, x = np.mgrid[0:h, 0:w] / k
    v = 205 - y * .38
    if kind == 0:
        r = np.hypot(x - 90, y - 120)
        v = v + np.select([r < 22, r < 42, r < 64, r < 90], [50, 34, 20, 9], 0)
    elif kind == 1:
        v = v + np.where((x + y * .55) % 48 < 22, 26, 0)
    else:
        v = np.where(np.hypot(x - 112, y - 66) < 20, 250, v)
        for top, mid, width, dark in ((96, 62, .62, .62), (132, 122, .75, .5)):
            v = np.where(y > top + abs(x - mid) / width, 205 * dark - y * .12, v)
    v = np.where(x < 11, v * .72, np.where(x < 13, v * 1.15, v))
    return Image.fromarray(v.clip(0, 255).astype('uint8')).resize((160, 224), Image.LANCZOS)


def icon(name):
    """White signs for the pages, on a field of 24 x 24."""
    k = 16
    m = Image.new('L', (24 * k, 24 * k), 0)
    d = ImageDraw.Draw(m)
    box = lambda a, b, c, e, r, f=255: d.rounded_rectangle((a * k, b * k, c * k, e * k), r * k, fill=f)
    dot = lambda x, y, r, f=255: d.ellipse(((x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k), fill=f)
    def line(points, wide, f=255):
        d.line([(x * k, y * k) for x, y in points], fill=f, width=round(wide * k), joint='curve')
        for x, y in points:
            dot(x, y, wide / 2, f)
    if name == 'need':
        for y in (6, 12, 18):
            line([(3, y), (4.6, y + 1.6), (7.4, y - 1.6)], 1.9)
            line([(11.5, y), (21, y)], 2.2)
    elif name == 'drives':
        d.polygon([(x * k, y * k) for x, y in ((5, 4), (14.5, 4), (19, 8.5), (19, 21), (5, 21))], fill=255)
        box(5, 2.5, 14, 8, 1.5)
        box(5, 16, 19, 22, 1.8)
        for x in (7.4, 10.4, 13.4):
            box(x, 5, x + 1.6, 9.4, .6, 0)
    elif name == 'install':
        line([(12, 3.2), (12, 11)], 2.8)
        d.polygon([(x * k, y * k) for x, y in ((6.2, 9), (17.8, 9), (12, 15.6))], fill=255)
        line([(3.6, 15), (3.6, 20.4), (20.4, 20.4), (20.4, 15)], 2.4)
    elif name == 'games':
        box(1.5, 6, 22.5, 18.5, 6)
        box(5, 11.2, 10.6, 13.2, .5, 0)
        box(6.8, 9.4, 8.8, 15, .5, 0)
        dot(15.4, 13.8, 1.5, 0)
        dot(18.6, 10.8, 1.5, 0)
    elif name == 'mod':
        d.polygon([((12 + np.sin(i * np.pi / 5) * (10.6 if i % 2 == 0 else 4.9)) * k, (12.8 - np.cos(i * np.pi / 5) * (10.6 if i % 2 == 0 else 4.9)) * k) for i in range(10)], fill=255)
    elif name == 'types':
        box(4.5, 2, 19.5, 22, 2.4)
        for y, e in ((8, 15.8), (12, 15.8), (16, 12.6)):
            line([(8.2, y), (e, y)], 1.7, 0)
    m = m.resize((96, 96), Image.LANCZOS)
    return Image.merge('LA', (Image.new('L', m.size, 255), m))


(HERE / 'assets/side.png').unlink(missing_ok=True)
A = HERE / 'assets'
clouds(1600, 460).save(A / 'clouds.png', optimize=True)
mountains(1600, 210, 5, ((5, 1), (11, .6), (29, .22), (71, .07)), (150, 46, 104), (70, 24, 82), (255, 140, 130)).save(A / 'far.png', optimize=True)
mountains(1600, 150, 9, ((4, 1), (13, .5), (37, .2), (90, .07)), (64, 22, 78), (26, 11, 44), (214, 84, 126)).save(A / 'near.png', optimize=True)
glow().save(A / 'glow.png', optimize=True)
gradient().save(A / 'gradient.png', optimize=True)
sun(420).save(A / 'sun.png', optimize=True)
for n in range(3):
    case(n).save(A / f'case{n}.png', optimize=True)
for n in ('need', 'drives', 'install', 'games', 'mod', 'types'):
    icon(n).save(A / f'page-{n}.png', optimize=True)
logo(112).save(A / 'logo.png', optimize=True)

i = evening(512, 512, .74)
mask = Image.new('L', (512, 512), 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, 511, 511), 112, fill=255)
s = sun(300)
glow = Image.new('RGBA', i.size, (0, 0, 0, 0))
glow.alpha_composite(s, (106, 100))
i.alpha_composite(glow.filter(ImageFilter.GaussianBlur(30)))
i.alpha_composite(s, (106, 100))
i.putalpha(mask)
i.resize((256, 256), Image.LANCZOS).save(HERE / 'assets/icon.png', optimize=True)
i.save(HERE / 'assets/icon.ico', sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])

# what the Homebrew Channel shows: 128 x 48
i = evening(256, 96, .78)
l = logo(40)
l = l.resize((212, round(l.height * 212 / l.width)), Image.LANCZOS)
i.alpha_composite(l, (22, (96 - l.height) // 2 - 4))
i.resize((128, 48), Image.LANCZOS).convert('RGB').save(HERE / 'card/icon.png', optimize=True)
