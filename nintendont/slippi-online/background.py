"""The background of slippi-online's screens: sky.ppm from background.c, darkened for text, with Afterglow's name.
    python3 background.py sky.ppm <menu>/loader/data/home_bg.png background.png
GPLv2."""
import sys
from PIL import Image

sky, home, out = sys.argv[1:]
picture = Image.open(sky).convert('RGB')
shade = Image.new('L', picture.size)
# darker where the lines of text are, lighter towards the horizon
shade.putdata([int(255 * (.66 - .16 * min(1, y / 480))) for y in range(480) for _ in range(640)])
picture = Image.composite(Image.new('RGB', picture.size, (12, 6, 26)), picture, shade)
name = Image.open(home).convert('RGBA').crop((44, 8, 210, 50))   # the sun and the name from the home screen
picture.paste(name, (455, 428), name)
picture.convert('RGBA').save(out, optimize=True)
