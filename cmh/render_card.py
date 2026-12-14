#!/usr/bin/env python3
"""Render Malayalam quiz cards on Linux with Pillow's RAQM text shaper."""
import argparse
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features

W, H = 1080, 1920
ROOT = Path(__file__).resolve().parent
BG = (13, 27, 49)
GOLD = (244, 211, 151)
WHITE = (255, 255, 255)
BLUE = (29, 52, 77)
MUTED = (169, 181, 194)


def font_path():
    configured = __import__("os").environ.get("FONT_PATH")
    if configured and Path(configured).is_file():
        return configured
    result = subprocess.run(
        ["fc-match", "-f", "%{file}", "Noto Sans Malayalam:style=Bold"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if not result or not Path(result).is_file():
        raise RuntimeError("Noto Sans Malayalam is not installed on this runner.")
    return result


def make_font(path, size):
    return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)


def wrap(draw, text, font, max_width):
    lines, line = [], ""
    for word in str(text).split():
        candidate = f"{line} {word}".strip()
        if line and draw.textlength(candidate, font=font, direction="ltr", language="ml") > max_width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines or [""]


def centered(draw, text, y, size, color, max_width=990, line_gap=1.22):
    f = make_font(FONT, size)
    lines = wrap(draw, text, f, max_width)
    line_height = int(size * line_gap)
    for index, line in enumerate(lines):
        box = draw.textbbox((0, 0), line, font=f, direction="ltr", language="ml")
        x = (W - (box[2] - box[0])) / 2
        draw.text((x, y + index * line_height), line, font=f, fill=color, direction="ltr", language="ml")
    return len(lines) * line_height


def render(scene, output):
    global FONT
    FONT = font_path()
    if not features.check("raqm"):
        raise RuntimeError("Pillow was built without RAQM; Malayalam shaping is unavailable.")

    image_path = ROOT / "assets" / "quiz_christian_background.png"
    image = Image.open(image_path).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    shade = Image.new("RGBA", (W, H), (13, 27, 49, 105))
    image = Image.alpha_composite(image.convert("RGBA"), shade)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((45, 55, W - 45, H - 55), radius=40, outline=GOLD, width=4)

    kind = scene["kind"]
    if kind in ("question", "option"):
        centered(draw, scene["title"], 340, 64, GOLD)
        q_height = centered(draw, scene["question"], 470, 58, WHITE, 850, 1.25)
        top = 470 + q_height + 50
        options = scene["options"]
        labels = scene.get("labels", ["എ", "ബി", "സി", "ഡി"])
        for i, option in enumerate(options):
            y = top + i * 130
            active = scene.get("highlight") is not None and i == int(scene["highlight"])
            dim = scene.get("highlight") is not None and not active
            fill = GOLD if active else BLUE
            text_color = BG if active else (MUTED if dim else WHITE)
            draw.rounded_rectangle((95, y, W - 95, y + 100), radius=24, fill=fill, outline=(100, 125, 150), width=2)
            option_text = f"{labels[i]}. {option}"
            f = make_font(FONT, 45)
            lines = wrap(draw, option_text, f, 842)
            line_height = 55
            text_y = y + (100 - line_height * len(lines)) / 2 - 4
            for line in lines:
                box = draw.textbbox((0, 0), line, font=f, direction="ltr", language="ml")
                draw.text(((W - (box[2] - box[0])) / 2, text_y), line, font=f, fill=text_color, direction="ltr", language="ml")
                text_y += line_height
    elif kind == "count":
        centered(draw, scene["title"], 300, 56, WHITE)
        centered(draw, str(scene["number"]), 720, 300, GOLD, 990, 1.0)
    elif kind == "prompt":
        centered(draw, scene["title"], 720, 70, GOLD, 880)
        centered(draw, scene["comment"], 1140, 54, WHITE, 880)
    elif kind == "answer":
        centered(draw, scene["title"], 300, 76, GOLD)
        centered(draw, scene["answer"], 690, 70, WHITE, 850, 1.25)
        centered(draw, scene["reference"], 1170, 48, GOLD)
    else:
        centered(draw, scene["outro_question"], 650, 54, WHITE)
        centered(draw, scene["comment"], 800, 58, GOLD)
        centered(draw, scene["subscribe"], 1050, 60, WHITE)
        latin = make_font(FONT, 34)
        text = scene["brand"]
        box = draw.textbbox((0, 0), text, font=latin)
        draw.text(((W - (box[2] - box[0])) / 2, 1210), text, font=latin, fill=GOLD)

    image.convert("RGB").save(output, format="PNG")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scene", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    render(json.loads(args.scene.read_text(encoding="utf-8")), args.output)

