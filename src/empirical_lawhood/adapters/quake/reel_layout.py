# SPDX-License-Identifier: MPL-2.0
"""The EL Blog's Inter and editorial hierarchy in a 1080p, 4:3-game master."""

from functools import lru_cache
from importlib.resources import files
import subprocess

from PIL import Image, ImageDraw, ImageFont

SURFACE, INK, MUTED, GOLD, CONTROL = (
    "#091117",
    "#f4f0e9",
    "#a6afb5",
    "#e5bb80",
    "#111c26",
)
RULE = "#35424b"
SIZE = (1920, 1080)


def prepare_font(work):
    asset = files("empirical_lawhood").joinpath("workbench/assets/InterVariable.woff2")
    compressed = work / "InterVariable.woff2"
    compressed.write_bytes(asset.read_bytes())
    subprocess.run(
        ["woff2_decompress", compressed], cwd=work, capture_output=True, check=True
    )
    return compressed.with_suffix(".ttf")


@lru_cache(maxsize=48)
def font(path, size):
    return ImageFont.truetype(str(path), size)


def lines(text, face, width):
    result = []
    line = ""
    for word in text.split():
        candidate = f"{line} {word}".strip()
        if face.getlength(candidate) > width and line:
            result.append(line)
            line = word
        else:
            line = candidate
        if face.getlength(line) > width:
            raise ValueError(f"word exceeds the reel text measure: {word}")
    return result + [line] if line else result


def label(draw, xy, text, face):
    x, y = xy
    for char in text.upper():
        draw.text((x, y), char, font=face, fill=GOLD, anchor="lt")
        x += face.getlength(char) + 1.7


def panel(path, chapter, source, scene):
    def paragraph(x, y, text, size, leading, color, width=548):
        face = font(path, size)
        for line in lines(text, face, width):
            draw.text((x, y), line, font=face, fill=color, anchor="lt")
            y += leading
        return y

    image = Image.new("RGB", SIZE, SURFACE)
    draw = ImageDraw.Draw(image)
    draw.line((44, 82, 594, 82), fill=RULE)
    draw.rectangle((44, 39, 48, 62), fill=GOLD)
    draw.text((63, 38), "Empirical Lawhood", font=font(path, 28), fill=INK, anchor="lt")
    draw.rectangle((640, 0, 1919, 59), fill=CONTROL)
    draw.rectangle((640, 1020, 1919, 1079), fill=CONTROL)
    y = 114
    for heading, text, size, step, color in (
        ("Question", chapter["question"], 44, 49, INK),
        ("Finding", chapter["finding"], 30, 37, INK),
        (scene["title"], scene["observation"], 27, 34, INK),
        ("Scope", chapter["scope"], 23, 29, MUTED),
    ):
        if sum(font(path, 16).getlength(ch) + 1.7 for ch in heading.upper()) > 548:
            raise ValueError(f"scene heading exceeds the available measure: {heading}")
        label(draw, (44, y), heading, font(path, 16))
        y = paragraph(44, y + 32, text, size, step, color) + 27
    if y - 27 > 1040:
        raise ValueError(f"{scene['id']} editorial copy exceeds the available height")
    header = f"{source['label']}   /   {source['map'].upper()}   /   {source['player']}"
    if font(path, 24).getlength(header) > 730:
        raise ValueError("encounter and player header exceeds the available measure")
    draw.text((674, 30), header, font=font(path, 24), fill=INK, anchor="lm")
    return image


def caption(path, text):
    area = Image.new("RGB", (1280, 60), CONTROL)
    draw = ImageDraw.Draw(area)
    for size in (26, 23, 21):
        face = font(path, size)
        wrapped = lines(text, face, 1212)
        if len(wrapped) <= (1 if size == 26 else 2):
            for j, line in enumerate(wrapped):
                draw.text(
                    (34, 30 + (j - (len(wrapped) - 1) / 2) * 26),
                    line,
                    font=face,
                    fill=INK,
                    anchor="lm",
                )
            return area
    raise ValueError("timed observation exceeds two caption lines")


def clock_text(image, path, body, seconds):
    draw = ImageDraw.Draw(image)
    draw.rectangle((1430, 0, 1919, 59), fill=CONTROL)
    tenths = int(seconds * 10)
    text = f"Body {body}     ·     Demo {tenths // 600:02}:{(tenths // 10) % 60:02}.{tenths % 10}"
    draw.text((1885, 30), text, font=font(path, 23), fill=GOLD, anchor="rm")


def gameplay(path):
    with Image.open(path) as frame:
        if frame.size != (1152, 864):
            raise ValueError("unexpected native gameplay dimensions")
        image = frame.convert("RGB")
    return image.resize((1280, 960), Image.Resampling.BILINEAR).point(GAMMA)


# Lift shadow detail for the dark Quake palette, uniformly across sources.
GAMMA = [round(255 * (i / 255) ** (1 / 1.43)) for i in range(256)] * 3
