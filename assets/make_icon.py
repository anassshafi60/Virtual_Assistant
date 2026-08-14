import math
import struct
from pathlib import Path

from PIL import Image

ASSET_DIR = Path(__file__).resolve().parent
ICO_PATH = ASSET_DIR / "icon.ico"

SIZES = (16, 32, 48, 256)
CENTER = (128, 148)
RADIUS = 120
CYAN = (0, 229, 255)
VIOLET = (138, 43, 226)


def _lerp(a: tuple, b: tuple, t: float) -> tuple:
    """Linearly interpolate two RGB triples by factor `t` in [0, 1]."""
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _render_256() -> Image.Image:
    """Render the 256px base icon: a radial cyan-to-violet orb on transparent."""
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    pixels = img.load()
    for y in range(256):
        dy = y - CENTER[1]
        for x in range(256):
            dx = x - CENTER[0]
            dist = math.sqrt(dx * dx + dy * dy)
            if dist > RADIUS:
                continue
            pixels[x, y] = _lerp(CYAN, VIOLET, dist / RADIUS) + (255,)
    return img


def main() -> None:
    """Generate jarvis/assets/icon.ico at multiple sizes and verify it."""
    base = _render_256()
    images = {
        size: base if size == 256 else base.resize((size, size), Image.LANCZOS)
        for size in SIZES
    }
    images[SIZES[-1]].save(
        ICO_PATH,
        format="ICO",
        sizes=[(s, s) for s in SIZES],
        append_images=[images[s] for s in SIZES[1:]],
    )

    with ICO_PATH.open("rb") as fh:
        data = fh.read()
    count = struct.unpack_from("<H", data, 4)[0]
    found = []
    for i in range(count):
        w, h = struct.unpack_from("<BB", data, 6 + i * 16)
        found.append((w or 256, h or 256))
    print(f"Wrote {ICO_PATH} with sizes: {found}")


if __name__ == "__main__":
    main()