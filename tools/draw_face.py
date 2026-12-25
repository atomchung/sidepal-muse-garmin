#!/usr/bin/env python3
"""Draw watch face screens as PNG files without opening the Connect IQ simulator.

Usage: [FACE_LANG=zht|zhs|jpn|fre] python3 -B tools/draw_face.py OUT_DIR [scene ...]
The shared scenes are in wrist-scenes.json, the same talk on every face, and its own in scenes.json, both in
the tests folder. The same file for every face: tools/core.json says where its parts are. Text uses the fonts of the installed Connect IQ SDK. Drawing is
close to the watch but not pixel exact: check a release once in the simulator.
"""
from functools import lru_cache
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(os.environ.get("FACE_ROOT") or Path(__file__).resolve().parents[1])
FOLDERS = json.loads((ROOT / "tools/core.json").read_text())["folders"]
RESOURCES, TESTS = ROOT / FOLDERS["resources"], ROOT / FOLDERS["tests"]
FONTS = Path.home() / "Library/Application Support/Garmin/ConnectIQ/Fonts"
FACES = {"condensed": "RobotoCondensed-Bold.ttf", "regular": "Roboto-Regular.ttf",
         "cjk": "NotoSansSC-Medium.ttf"}
if os.environ.get("FACE_LANG") == "jpn":
    FACES["cjk"] = "Kosugi-Regular.ttf"
SIZE, SCALE = 454, 3


def font(name: str, scale: int = 1) -> ImageFont.FreeTypeFont:
    """A vector font's size is the height of its line, not of its em square."""
    face, size = name.split(":")
    path = str(FONTS / FACES[face])
    # The system fonts of one watch share their em size, so Japanese is measured by the Chinese font.
    probe = ImageFont.truetype(str(FONTS / "NotoSansSC-Medium.ttf") if face == "cjk" else path, 1000)
    return ImageFont.truetype(path, int(size) * scale * 1000 / sum(probe.getmetrics()))


@lru_cache(None)
def own_font(name):
    folder = RESOURCES.with_name(RESOURCES.name + "-round-454x454")
    if not (folder / f"{name}.fnt").exists():
        folder = RESOURCES
    text = (folder / f"{name}.fnt").read_text()
    cells = {chr(int(c[0])): [int(v) for v in c[1:]] for c in re.findall(
        r"char id=(\d+) x=(\d+) y=(\d+) width=(\d+) height=(\d+) xoffset=(-?\d+) yoffset=(-?\d+) xadvance=(\d+)", text)}
    sheet = Image.open(folder / f"{name}.png")
    return sheet if sheet.mode == "L" else sheet.convert("RGBA").getchannel("A" if sheet.mode in ("RGBA", "LA", "P") else "R"), int(re.search(r"lineHeight=(\d+)", text)[1]), cells


def write(image, x, y, name, text, just, ink, k) -> None:
    """Text in one of the face's own bitmap fonts, as the watch puts it together."""
    sheet, line, cells = own_font(name)
    if just & 1:
        x -= sum(cells[c][6] for c in text) / 2
    elif not just & 2:
        x -= sum(cells[c][6] for c in text)
    if just & 4:
        y -= line / 2
    for c in text:
        left, top, width, height, offset, down, advance = cells[c]
        if width and height:
            glyph = sheet.crop((left, top, left + width, top + height)).resize((width * k, height * k), Image.Resampling.BICUBIC if k == SCALE else 0)
            image.paste(ink, (round((x + offset) * k), round((y + down) * k)), glyph)
        x += advance


def runtime(*arguments: str, **options) -> subprocess.CompletedProcess:
    names = [f"condensed:{n}" for n in (22, 27, 33, 44, 76, 90, 105)] + [f"regular:{n}" for n in (27, 35, 44, 49, 55, 61, 75, 100, 120)]
    widths = {n: {chr(c): font(n).getlength(chr(c)) for c in [*range(32, 127), 176]} for n in names}
    used = "".join(p.read_text() for p in [*RESOURCES.parent.glob(RESOURCES.name + "*/*strings.xml"), *TESTS.glob("*scenes.json")])
    for name in ("cjk:34", "cjk:43", "cjk:49"):
        cjk = font(name)
        widths[name] = {c: cjk.getlength(c) for c in {*map(chr, range(32, 127)), *used} if c.isprintable()}
    return subprocess.run(["node", "--expose-internals", Path(__file__).with_name("face-runtime.cjs"), *arguments],
                          env={**os.environ, "FACE_FONTS": json.dumps(widths)}, text=True, **options)


def rgb(value: int) -> tuple:
    """A screen without burn-in shows the nearest of its 64 colours."""
    parts = (value >> 16 & 255, value >> 8 & 255, value & 255)
    return tuple(round(p / 85) * 85 for p in parts) if os.environ.get("FACE_MIP") == "1" else parts


def paint(operations: list, files: dict) -> Image.Image:
    image = Image.new("RGB", (SIZE * SCALE, SIZE * SCALE))
    run(image, operations, files, SCALE)
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).ellipse([0, 0, *image.size], fill=255)
    image = Image.composite(image, Image.new("RGB", image.size), mask)
    return image.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def run(image: Image.Image, operations: list, files: dict, k: int) -> None:
    """Draws on the picture, k pixels for one of the watch."""
    draw = ImageDraw.Draw(image)
    ink, back, pen = (255, 255, 255), (0, 0, 0), 1
    whole = None  # the picture outside a clip

    def box(x, y, w, h):
        return [x * k, y * k, (x + w) * k - 1, (y + h) * k - 1]

    for name, *a in operations:
        if name == "setColor":
            ink = rgb(a[0])
            back = back if a[1] < 0 else rgb(a[1])
        elif name == "setPenWidth":
            pen = max(1, a[0])
        elif name == "clear":
            draw.rectangle([0, 0, *image.size], fill=back)
        elif name == "drawText":
            x, y, face, text = a[:4]
            if face.startswith("own:"):
                write(image, x, y, face[4:], text, a[4], ink, k)
                continue
            draw.text((x * k, y * k), text, font=font(face, k), fill=ink, anchor="mm" if a[4] & 1 else "lm")
        elif name == "drawLine":
            draw.line([v * k for v in a], fill=ink, width=int(pen * k))
            for x, y in (a[:2], a[2:]):
                draw.ellipse([(x - pen / 2) * k, (y - pen / 2) * k, (x + pen / 2) * k, (y + pen / 2) * k], fill=ink)
        elif name in ("fillCircle", "drawCircle"):
            x, y, r = a
            grow = r + (pen / 2 if name == "drawCircle" else 0)
            draw.ellipse([(x - grow) * k, (y - grow) * k, (x + grow) * k, (y + grow) * k],
                         **({"fill": ink} if name == "fillCircle" else {"outline": ink, "width": int(pen * k)}))
        elif name == "drawArc":  # Garmin counts degrees counter-clockwise, Pillow clockwise
            x, y, r, _, begin, end = a
            grow = r + pen / 2
            draw.arc([(x - grow) * k, (y - grow) * k, (x + grow) * k, (y + grow) * k], -end, -begin, ink, int(pen * k))
        elif name == "fillEllipse":
            x, y, w, h = a
            draw.ellipse([(x - w) * k, (y - h) * k, (x + w) * k, (y + h) * k], fill=ink)
        elif name == "drawEllipse":
            x, y, w, h = a
            draw.ellipse([(x - w) * k, (y - h) * k, (x + w) * k, (y + h) * k], outline=ink, width=int(pen * k))
        elif name == "fillPolygon":
            draw.polygon([(x * k, y * k) for x, y in a[0]], fill=ink)
        elif name == "fillRectangle":
            draw.rectangle(box(*a), fill=ink)
        elif name == "fillRoundedRectangle":
            draw.rounded_rectangle(box(*a[:4]), a[4] * k, fill=ink)
        elif name == "drawRoundedRectangle":
            draw.rounded_rectangle(box(*a[:4]), a[4] * k, outline=ink, width=int(pen * k))
        elif name in ("drawBitmap", "drawBitmap2"):
            x, y, art = a[:3]
            scale = a[3] if name == "drawBitmap2" else 1
            if isinstance(art, dict):  # drawn before, on a bitmap of its own
                picture = Image.new("RGB", (art["width"], art["height"]))
                run(picture, art["ops"], files, 1)
                picture = picture.convert("RGBA")
            else:
                picture = Image.open(files[art]).convert("RGBA")
            if name == "drawBitmap2" and len(a) > 7 and a[7]:
                picture = picture.crop((a[7][0], a[7][1], a[7][0] + a[7][2], a[7][1] + a[7][3]))
            if name == "drawBitmap2" and len(a) > 6 and a[6]:
                m, (u, v) = a[6], a[7][:2] if a[7] else (0, 0)  # the matrix counts from the whole picture
                turned(image, picture, x, y, [*m[:2], m[2] + m[0] * u + m[1] * v, *m[3:5], m[5] + m[3] * u + m[4] * v], a[4], k)
                continue
            size = [max(1, round(v * scale * k)) for v in picture.size]
            picture = picture.resize(size, Image.Resampling.NEAREST if name == "drawBitmap2" and a[5] else Image.Resampling.BICUBIC)
            if name == "drawBitmap2" and a[4] is not None:
                picture = ImageChops.multiply(picture, Image.new("RGBA", picture.size, (*rgb(a[4]), 255)))
            image.paste(picture, (round(x * k), round(y * k)), picture)
        elif name in ("setClip", "clearClip"):
            if whole:
                whole[0].paste(image.crop(whole[1]), whole[1][:2])
                image.paste(whole[0])
            x, y, w, h = [round(v * k) for v in a] or (0, 0, 0, 0)
            edges = max(0, x), max(0, y), min(image.width, x + w), min(image.height, y + h)
            whole = (image.copy(), edges) if a else None
        elif name != "setAntiAlias":
            raise ValueError(f"cannot draw {name}")


def turned(image, picture, x, y, m, tint, k):
    """A picture under a whole matrix. Its corners say how much of the screen it covers."""
    p, q, r, s, t, u = m
    corners = [(p * i + q * j + r + x, s * i + t * j + u + y) for i in (0, picture.width) for j in (0, picture.height)]
    left, top = (int(min(c[n] for c in corners) * k) - 1 for n in (0, 1))
    right, bottom = (int(max(c[n] for c in corners) * k) + 2 for n in (0, 1))
    det = p * t - q * s
    if abs(det) < 1e-6:
        return
    ox, oy = left / k - x - r, top / k - y - u
    back = (t / det / k, -q / det / k, (t * ox - q * oy) / det, -s / det / k, p / det / k, (p * oy - s * ox) / det)
    picture = picture.transform((right - left, bottom - top), Image.Transform.AFFINE, back, Image.Resampling.BILINEAR)
    if tint is not None:
        picture = ImageChops.multiply(picture, Image.new("RGBA", picture.size, (*rgb(tint), 255)))
    image.paste(picture, (left, top), picture)


def draw(scenes: list) -> dict:
    """The pictures of the scenes, by name."""
    with tempfile.TemporaryDirectory() as folder:
        shots = Path(folder) / "shots.json"
        runtime("draw", str(shots), input=json.dumps(scenes), check=True)
        drawn = json.loads(shots.read_text())
    return {shot["name"]: paint(shot["ops"], drawn["files"]) for shot in drawn["shots"]}


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    scenes = [s for p in (TESTS / "wrist-scenes.json", TESTS / "scenes.json") if p.exists() for s in json.loads(p.read_text())]
    wanted = sys.argv[2:] or [s["name"] for s in scenes]
    if unknown := set(wanted) - {s["name"] for s in scenes}:
        raise SystemExit(f"no such scene: {', '.join(sorted(unknown))}")
    pictures = [*draw([s for s in scenes if s["name"] in wanted]).items()]
    columns = min(4, len(pictures))
    sheet = Image.new("RGB", (columns * 350 + 10, -(-len(pictures) // columns) * 350 + 10), (34, 34, 34))
    for i, (name, picture) in enumerate(pictures):
        picture.save(out / f"{name}.png")
        sheet.paste(picture.resize((340, 340), Image.Resampling.LANCZOS), (10 + i % columns * 350, 10 + i // columns * 350))
    sheet.save(out / "all.png")
    print(out / "all.png")


if __name__ == "__main__":
    main()
