"""Subscribe ending for the Kerala Church Stories.

Why the old ending showed empty boxes: the Malayalam font (Noto Sans Malayalam) has NO English letters, so
"Christian Melody Hub" and "SUBSCRIBE" were drawn as boxes. Here English text is drawn with an English font and
Malayalam text with the Malayalam font. The spoken line uses only Malayalam letters so the cloned voice reads the
channel name clearly.
"""

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
GOLD = (255, 236, 170, 255)

# Spoken AND captioned. Pure Malayalam letters (no English) so IndicF5 pronounces it properly.
OUTRO_SPOKEN = "കേരളത്തിലെ പൈതൃക ദേവാലയങ്ങളുടെ കൂടുതൽ കഥകൾക്കായി, ക്രിസ്ത്യൻ മെലഡി ഹബ് ചാനൽ സബ്സ്ക്രൈബ് ചെയ്യൂ."

_LATIN = [
    r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
_MALAYALAM = [
    os.getenv("MALAYALAM_FONT", ""), r"C:\Windows\Fonts\NirmalaB.ttf", r"C:\Windows\Fonts\Nirmala.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf",
]


def _load(paths, size, raqm=False):
    for p in paths:
        if p and Path(p).is_file():
            try:
                if raqm:
                    return ImageFont.truetype(p, size, layout_engine=ImageFont.Layout.RAQM)
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    raise RuntimeError("Font not found: " + " | ".join(p for p in paths if p))


def latin_font(size):
    return _load(_LATIN, size)


def malayalam_font(size):
    return _load(_MALAYALAM, size, raqm=True)


def _centered(d, text, font, y, fill):
    d.text(((W - d.textlength(text, font=font)) / 2, y), text, font=font, fill=fill,
           stroke_width=2, stroke_fill=(0, 0, 0, 255))


def outro_card_png(out_path):
    """Transparent 1080x1920 overlay: channel name (English + Malayalam) and a SUBSCRIBE button."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    top, bottom = 560, 1090
    d.rounded_rectangle((90, top, W - 90, bottom), radius=48, fill=(8, 18, 38, 232), outline=GOLD, width=4)
    _centered(d, "Christian Melody Hub", latin_font(70), top + 70, GOLD)
    _centered(d, "ക്രിസ്ത്യൻ മെലഡി ഹബ്", malayalam_font(54), top + 175, (255, 255, 255, 255))
    d.line((260, top + 270, W - 260, top + 270), fill=(255, 236, 170, 140), width=2)
    _centered(d, "കേരളത്തിലെ പൈതൃക ദേവാലയ കഥകൾ", malayalam_font(46), top + 305, (235, 235, 235, 255))
    d.rounded_rectangle((250, top + 395, W - 250, top + 490), radius=48, fill=(214, 40, 40, 255))
    _centered(d, "SUBSCRIBE", latin_font(52), top + 417, (255, 255, 255, 255))
    img.save(out_path)
    return out_path


if __name__ == "__main__":
    print(outro_card_png("outro_card.png"))
