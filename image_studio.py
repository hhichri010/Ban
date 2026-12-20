"""Pillow-powered Image Studio for BanShield AI v13.

Provides clean, fast image utilities with graceful fallback if optional
Arabic shaping libraries or system fonts are missing.
"""

from __future__ import annotations

import io
import textwrap
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

    HAS_PILLOW = True
except ImportError:
    HAS_PILLOW = False

try:
    import arabic_reshaper
    from bidi.algorithm import get_display

    HAS_ARABIC_SHAPING = True
except ImportError:
    HAS_ARABIC_SHAPING = False


def shape_text(text: str) -> str:
    """Reshape Arabic text and apply BiDi ordering when libraries are available."""
    if not text:
        return ""
    if HAS_ARABIC_SHAPING and any("\u0600" <= ch <= "\u06ff" for ch in text):
        try:
            reshaped = arabic_reshaper.reshape(text)
            return get_display(reshaped)
        except Exception:
            return text
    return text


_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf",
)


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if not HAS_PILLOW:
        raise RuntimeError("Pillow is not installed")
    for path in _FONT_CANDIDATES:
        if bold and "Bold" not in path:
            continue
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    for path in _FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _make_circular_avatar(avatar_bytes: bytes, diameter: int) -> Image.Image:
    im = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
    im = ImageOps.fit(im, (diameter, diameter), method=Image.Resampling.LANCZOS)
    mask = Image.new("L", (diameter * 4, diameter * 4), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((0, 0, diameter * 4 - 1, diameter * 4 - 1), fill=255)
    mask = mask.resize((diameter, diameter), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (diameter, diameter), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def _draw_initial_avatar(name: str, diameter: int, accent: tuple[int, int, int]) -> Image.Image:
    out = Image.new("RGBA", (diameter, diameter), (0, 0, 0, 0))
    draw = ImageDraw.Draw(out)
    draw.ellipse((0, 0, diameter - 1, diameter - 1), fill=(*accent, 255))
    letter = (name.strip()[:1] or "U").upper()
    font = _load_font(int(diameter * 0.48), bold=True)
    bbox = draw.textbbox((0, 0), letter, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((diameter - tw) / 2, (diameter - th) / 2 - bbox[1]), letter, fill=(255, 255, 255, 255), font=font)
    return out


def make_quote_card(
    author_name: str,
    text: str,
    avatar_bytes: bytes | None = None,
    signature: str = "BanShield AI",
) -> bytes:
    """Create a sleek dark quote card PNG from a message."""
    if not HAS_PILLOW:
        raise RuntimeError("Pillow is not installed")
    w, h = 960, 500
    bg = Image.new("RGBA", (w, h), (13, 17, 26, 255))
    draw = ImageDraw.Draw(bg)

    # Outer card panel
    draw.rounded_rectangle((28, 28, w - 28, h - 28), radius=32, fill=(20, 26, 38, 255), outline=(56, 74, 108, 255), width=2)
    # Left cyan/emerald accent strip
    draw.rounded_rectangle((56, 64, 66, h - 64), radius=5, fill=(34, 211, 238, 255))

    # Circular avatar
    av_size = 112
    av_x, av_y = 92, 68
    if avatar_bytes:
        try:
            av = _make_circular_avatar(avatar_bytes, av_size)
        except Exception:
            av = _draw_initial_avatar(author_name, av_size, (14, 165, 233))
    else:
        av = _draw_initial_avatar(author_name, av_size, (14, 165, 233))
    # Subtle ring around avatar
    draw.ellipse((av_x - 4, av_y - 4, av_x + av_size + 4, av_y + av_size + 4), outline=(34, 211, 238, 220), width=3)
    bg.paste(av, (av_x, av_y), av)

    # Author name
    name_font = _load_font(34, bold=True)
    author_disp = shape_text(author_name.strip()[:38] or "Member")
    draw.text((av_x + av_size + 26, av_y + 26), author_disp, fill=(241, 245, 249, 255), font=name_font)

    # Subtle subtitle
    sub_font = _load_font(20, bold=False)
    draw.text((av_x + av_size + 26, av_y + 72), "QUOTE", fill=(56, 189, 248, 220), font=sub_font)

    # Wrapped quote body
    body_font = _load_font(30, bold=False)
    clean_body = " ".join(text.strip().split())[:260] or "..."
    wrapped_lines = textwrap.wrap(clean_body, width=38)[:6]
    y = 212
    for line in wrapped_lines:
        draw.text((92, y), shape_text(line), fill=(226, 232, 240, 255), font=body_font)
        y += 42

    # Footer signature
    sig_font = _load_font(20, bold=True)
    sig_text = shape_text(signature)
    bbox = draw.textbbox((0, 0), sig_text, font=sig_font)
    draw.text((w - 60 - (bbox[2] - bbox[0]), h - 72), sig_text, fill=(100, 116, 139, 230), font=sig_font)

    buf = io.BytesIO()
    bg.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def make_sticker_webp(image_bytes: bytes) -> bytes:
    """Fit any image inside a 512x512 transparent canvas and export WebP."""
    if not HAS_PILLOW:
        raise RuntimeError("Pillow is not installed")
    im = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    im.thumbnail((512, 512), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    x = (512 - im.width) // 2
    y = (512 - im.height) // 2
    canvas.paste(im, (x, y), im)
    buf = io.BytesIO()
    canvas.save(buf, format="WEBP", quality=92, method=4)
    return buf.getvalue()


def sticker_to_png(image_bytes: bytes) -> bytes:
    """Convert a static sticker (WebP) to PNG."""
    if not HAS_PILLOW:
        raise RuntimeError("Pillow is not installed")
    im = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def apply_blur(image_bytes: bytes, radius: int = 14) -> bytes:
    """Apply Gaussian blur to protect privacy before sharing screenshots."""
    if not HAS_PILLOW:
        raise RuntimeError("Pillow is not installed")
    r = max(2, min(int(radius), 45))
    im = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    out = im.filter(ImageFilter.GaussianBlur(radius=r))
    buf = io.BytesIO()
    out.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def apply_bw(image_bytes: bytes) -> bytes:
    """Convert image to high-contrast cinematic black & white."""
    if not HAS_PILLOW:
        raise RuntimeError("Pillow is not installed")
    im = Image.open(io.BytesIO(image_bytes)).convert("L")
    im = ImageEnhance.Contrast(im).enhance(1.22)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def apply_circle_crop(image_bytes: bytes) -> bytes:
    """Crop an image into a clean anti-aliased transparent circle PNG."""
    if not HAS_PILLOW:
        raise RuntimeError("Pillow is not installed")
    im = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    side = min(im.width, im.height, 1024)
    out = _make_circular_avatar(image_bytes, side)
    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def apply_watermark(image_bytes: bytes, text: str) -> bytes:
    """Overlay a clean translucent watermark pill in the bottom-right corner."""
    if not HAS_PILLOW:
        raise RuntimeError("Pillow is not installed")
    im = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    label = shape_text(text.strip()[:36] or "DICTATOR")
    font_size = max(20, min(52, im.width // 22))
    font = _load_font(font_size, bold=True)
    bbox = draw.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = 22, 12
    x2 = im.width - 24
    y2 = im.height - 24
    x1 = x2 - tw - pad_x * 2
    y1 = y2 - th - pad_y * 2
    draw.rounded_rectangle((x1, y1, x2, y2), radius=16, fill=(10, 14, 24, 155), outline=(255, 255, 255, 90), width=2)
    draw.text((x1 + pad_x, y1 + pad_y - bbox[1]), label, fill=(248, 250, 252, 235), font=font)
    combined = Image.alpha_composite(im, overlay).convert("RGB")
    buf = io.BytesIO()
    combined.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def make_verify_badge(
    user_name: str,
    status: str = "free",
    group_title: str = "BanShield AI",
    avatar_bytes: bytes | None = None,
) -> bytes:
    """Create a verification certificate PNG card."""
    if not HAS_PILLOW:
        raise RuntimeError("Pillow is not installed")
    is_free = status.lower() in {"free", "clean", "verified", "ok"}
    accent = (16, 185, 129) if is_free else (239, 68, 68)
    badge_word = "VERIFIED • FREE" if is_free else "LIMITED • BAN"

    w, h = 920, 420
    bg = Image.new("RGBA", (w, h), (11, 15, 25, 255))
    draw = ImageDraw.Draw(bg)
    draw.rounded_rectangle((24, 24, w - 24, h - 24), radius=30, fill=(18, 24, 38, 255), outline=(*accent, 190), width=3)

    # Top pill badge
    pill_font = _load_font(22, bold=True)
    pb = draw.textbbox((0, 0), badge_word, font=pill_font)
    pw = pb[2] - pb[0] + 44
    draw.rounded_rectangle((64, 58, 64 + pw, 104), radius=23, fill=(*accent, 235))
    draw.text((86, 68), badge_word, fill=(255, 255, 255, 255), font=pill_font)

    # Avatar on right
    av_size = 172
    av_x, av_y = w - av_size - 70, (h - av_size) // 2
    if avatar_bytes:
        try:
            av = _make_circular_avatar(avatar_bytes, av_size)
        except Exception:
            av = _draw_initial_avatar(user_name, av_size, accent)
    else:
        av = _draw_initial_avatar(user_name, av_size, accent)
    draw.ellipse((av_x - 6, av_y - 6, av_x + av_size + 6, av_y + av_size + 6), outline=(*accent, 240), width=4)
    bg.paste(av, (av_x, av_y), av)

    # Text block
    name_font = _load_font(42, bold=True)
    sub_font = _load_font(26, bold=False)
    foot_font = _load_font(20, bold=True)

    draw.text((64, 150), shape_text(user_name.strip()[:26] or "Member"), fill=(248, 250, 252, 255), font=name_font)
    draw.text((64, 214), shape_text(group_title.strip()[:32] or "BanShield AI"), fill=(148, 163, 184, 255), font=sub_font)
    draw.text((64, 318), "BanShield AI • @SpamBot Check", fill=(*accent, 220), font=foot_font)

    buf = io.BytesIO()
    bg.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()
