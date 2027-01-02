"""Slippi Online's cover in the games list: sky.ppm from background.c and the name. Afterglow's own drawing, no logo.
    python3 cover.py sky.ppm outfit-bold.ttf cover.png online_cover.bin
The second file is what the graphics chip wants: 112 x 156, RGB565 in tiles of 4 x 4. GPLv2; the font (Outfit) is OFL."""
import struct
import sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sky, font, png, out = sys.argv[1:]
W, H, K = 112, 156, 4
# the sun (421, 246) in the middle, and above it
art = Image.open(sky).convert('RGB').crop((281, 20, 561, 410)).resize((W * K, H * K), Image.LANCZOS)
words = Image.new('L', art.size, 0)
draw = ImageDraw.Draw(words)
for text, size, y in (('Slippi', 31, 28), ('Online', 24, 61)):
    draw.text((W * K / 2, y * K), text, font=ImageFont.truetype(font, size * K), fill=255, anchor='mm')
shadow = words.filter(ImageFilter.GaussianBlur(3 * K)).point(lambda v: min(255, int(v * 1.1)))
art.paste((30, 8, 48), (0, 0), shadow)
art.paste((255, 244, 226), (0, 0), words)
art = art.resize((W, H), Image.LANCZOS)
art.save(png)
px = art.load()
with open(out, 'wb') as f:
    for ty in range(0, H, 4):
        for tx in range(0, W, 4):
            for y in range(ty, ty + 4):
                for x in range(tx, tx + 4):
                    r, g, b = px[x, y]
                    f.write(struct.pack('>H', (r >> 3) << 11 | (g >> 2) << 5 | b >> 3))
