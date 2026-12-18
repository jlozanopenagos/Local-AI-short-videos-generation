"""
editorial_renderer.py — High-resolution (1080x1920) Pillow compositor for EXPRESSION thumbnails.

Combines unique flat editorial illustrations (or pure typographic canvases) with LingoVerse's
bundled commercial-safe Bricolage Grotesque / Outfit typography, localized top-left category pill,
and official Tito isotipo badge in the top-right corner.
"""

from __future__ import annotations

import logging
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# pyrefly: ignore [missing-import]
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from config.settings import INPUT_DIR, INPUT_IMAGES_DIR
from video_creation._C_image_generation.core.chalkboard_renderer import wrap_words_to_width
from video_creation._F_thumbnail_image_generation.core.editorial_brief import (
    EDITORIAL_OUTPUT_SIZE,
    ensure_high_contrast,
    extract_contrast_items,
    hex_to_rgb,
    relative_luminance,
    resolve_category_pill_label,
    split_highlight_headline,
    wcag_contrast_ratio,
)

logger = logging.getLogger("core.editorial_renderer")

DEFAULT_FONTS_DIR: Path = INPUT_DIR / "fonts"
DEFAULT_ISOTIPO_PATH: Path = INPUT_IMAGES_DIR / "branding" / "tito_isotipo.png"
_NAVY = "#071C40"
_PAPER_GRAIN_TILE: Optional[Image.Image] = None


def _resolve_font_path(
    preferred_names: Tuple[str, ...],
    fonts_dir: Optional[Path] = None,
) -> Optional[Path]:
    search_dirs: List[Path] = []
    if fonts_dir is not None:
        search_dirs.append(Path(fonts_dir))
    if DEFAULT_FONTS_DIR not in search_dirs:
        search_dirs.append(DEFAULT_FONTS_DIR)

    for folder in search_dirs:
        for fname in preferred_names:
            cand = folder / fname
            if cand.is_file():
                return cand
    return None


def _load_font(
    size: int,
    *,
    fonts_dir: Optional[Path] = None,
    preferred: Tuple[str, ...] = (
        "BricolageGrotesque-ExtraBold.ttf",
        "BricolageGrotesque-Bold.ttf",
        "Outfit-Bold.ttf",
    ),
) -> ImageFont.FreeTypeFont:
    font_path = _resolve_font_path(preferred, fonts_dir=fonts_dir)
    if font_path is not None:
        try:
            return ImageFont.truetype(str(font_path), size)
        except Exception as exc:
            logger.warning("Could not load font %s: %s", font_path, exc)

    # Graceful Windows system fallback if bundled fonts are missing in an isolated test workspace
    for fallback_name in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(fallback_name, size)
        except Exception:
            continue

    return ImageFont.load_default()


def _has_intentional_stress_casing(text: str) -> bool:
    """Detects intentional syllable-stress capitalization such as `PREsent vs preSENT`."""
    for token in re.findall(r"[A-Za-zÀ-ÿ]+", text or ""):
        if len(token) < 3:
            continue
        has_upper = any(c.isupper() for c in token)
        has_lower = any(c.islower() for c in token)
        if not (has_upper and has_lower):
            continue
        # Normal TitleCase has only token[0] uppercase and token[1:] lowercase
        if not (token[0].isupper() and token[1:].islower()):
            return True
    return False


def _protect_french_punctuation(text: str) -> str:
    """Binds high punctuation (`!`, `?`, `:`, `;`, `»`, `«`) with NBSP so wrapping never orphans `!`."""
    protected = re.sub(r"\s+([!?:;»])", "\u00A0\\1", text or "")
    protected = re.sub(r"«\s+", "«\u00A0", protected)
    return protected


def format_editorial_display_text(text: str) -> str:
    """Formats headline text for editorial display while preserving heteronym stress cues."""
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return "EXPRESSION"
    if _has_intentional_stress_casing(clean):
        return clean
    return clean.upper()


def _fit_text_block(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_w: int,
    max_h: int,
    *,
    fonts_dir: Optional[Path] = None,
    max_font_size: int = 132,
    min_font_size: int = 44,
    max_lines: int = 3,
    preserve_case: bool = False,
) -> Tuple[List[str], ImageFont.FreeTypeFont, int, int, int]:
    """Finds the largest crisp font size so wrapped `text` fits inside `(max_w, max_h)`.

    Returns `(lines, font, font_size, line_step, block_height)`.
    """
    display = re.sub(r"\s+", " ", (text or "").strip()) if preserve_case else format_editorial_display_text(text)
    display = _protect_french_punctuation(display)

    for size in range(max_font_size, min_font_size - 1, -4):
        font = _load_font(size, fonts_dir=fonts_dir)
        lines, cleanly_wrapped = wrap_words_to_width(display, font, max_w, draw)
        if not lines or not cleanly_wrapped:
            continue
        if len(lines) > max_lines and size > min_font_size + 12:
            continue

        line_step = int(round(size * 1.12))
        first_bbox = draw.textbbox((0, 0), lines[0], font=font)
        last_bbox = draw.textbbox((0, 0), lines[-1], font=font)
        block_h = (len(lines) - 1) * line_step + (last_bbox[3] - first_bbox[1])

        widths_ok = all(
            (draw.textbbox((0, 0), ln, font=font)[2] - draw.textbbox((0, 0), ln, font=font)[0]) <= max_w
            for ln in lines
        )
        if block_h <= max_h and widths_ok:
            return lines, font, size, line_step, block_h

    font = _load_font(min_font_size, fonts_dir=fonts_dir)
    lines, _ = wrap_words_to_width(display, font, max_w, draw)
    lines = lines or [display]
    line_step = int(round(min_font_size * 1.12))
    first_bbox = draw.textbbox((0, 0), lines[0], font=font)
    last_bbox = draw.textbbox((0, 0), lines[-1], font=font)
    block_h = (len(lines) - 1) * line_step + (last_bbox[3] - first_bbox[1])
    return lines, font, min_font_size, line_step, block_h


def _sample_region_hex(img: Image.Image, box: Tuple[int, int, int, int]) -> str:
    x1, y1, x2, y2 = box
    x1 = max(0, min(img.width - 1, x1))
    y1 = max(0, min(img.height - 1, y1))
    x2 = max(x1 + 1, min(img.width, x2))
    y2 = max(y1 + 1, min(img.height, y2))
    crop = img.crop((x1, y1, x2, y2)).convert("RGB").resize((12, 12), Image.Resampling.BILINEAR)
    pixels = list(crop.get_flattened_data() if hasattr(crop, "get_flattened_data") else crop.getdata())
    avg_r = sum(p[0] for p in pixels) // len(pixels)
    avg_g = sum(p[1] for p in pixels) // len(pixels)
    avg_b = sum(p[2] for p in pixels) // len(pixels)
    return f"#{avg_r:02X}{avg_g:02X}{avg_b:02X}"


def _ensure_region_readability(
    canvas: Image.Image,
    box: Tuple[int, int, int, int],
    preferred_text_hex: str,
    bg_hex: str,
) -> Tuple[Image.Image, Tuple[int, int, int, int]]:
    """Checks pixel contrast beneath a headline region; flips or adds a soft bg wash if needed."""
    sampled = _sample_region_hex(canvas, box)
    if wcag_contrast_ratio(sampled, preferred_text_hex) >= 4.2:
        r, g, b = hex_to_rgb(preferred_text_hex)
        return canvas, (r, g, b, 255)

    # Try flipping between dark navy, cream, and crisp white first without adding any blurry scrim
    for candidate in ("#071C40", "#FFF4E5", "#FFFFFF"):
        if wcag_contrast_ratio(sampled, candidate) >= 4.2:
            r, g, b = hex_to_rgb(candidate)
            return canvas, (r, g, b, 255)

    # Artwork beneath text is visually noisy: add a feathered soft wash in brief bg_hex
    x1, y1, x2, y2 = box
    pad_x = 40
    pad_y = 26
    rx1 = max(0, x1 - pad_x)
    ry1 = max(0, y1 - pad_y)
    rx2 = min(canvas.width, x2 + pad_x)
    ry2 = min(canvas.height, y2 + pad_y)

    wash = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    wdraw = ImageDraw.Draw(wash)
    br, bg_c, bb = hex_to_rgb(bg_hex)
    wdraw.rounded_rectangle((rx1, ry1, rx2, ry2), radius=36, fill=(br, bg_c, bb, 220))
    wash = wash.filter(ImageFilter.GaussianBlur(radius=18))
    canvas = Image.alpha_composite(canvas, wash)

    checked = ensure_high_contrast(bg_hex, preferred_text_hex, bg_hex)
    tr, tg, tb = hex_to_rgb(checked["text_hex"])
    return canvas, (tr, tg, tb, 255)


def _draw_centered_block(
    draw: ImageDraw.ImageDraw,
    lines: List[str],
    font: ImageFont.FreeTypeFont,
    line_step: int,
    center_x: int,
    top_y: int,
    fill: Tuple[int, int, int, int],
) -> None:
    if not lines:
        return
    first_top = draw.textbbox((0, 0), lines[0], font=font)[1]
    baseline_cursor = top_y - first_top
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        lx = center_x - (bbox[0] + bbox[2]) // 2
        draw.text((lx, baseline_cursor), line, font=font, fill=fill)
        baseline_cursor += line_step


def _draw_top_branding(
    canvas: Image.Image,
    *,
    category_label: str,
    pill_bg_hex: str,
    pill_text_hex: str,
    isotipo_path: Optional[Path],
    fonts_dir: Optional[Path],
) -> Image.Image:
    w, h = canvas.size
    margin_x = int(round(w * 0.056))
    top_y = int(round(h * 0.040))

    # 1. Localized discreet category pill (top-left)
    pill_font_size = max(26, int(round(w * 0.034)))
    pill_font = _load_font(
        pill_font_size,
        fonts_dir=fonts_dir,
        preferred=("Outfit-Bold.ttf", "BricolageGrotesque-Bold.ttf", "BricolageGrotesque-ExtraBold.ttf"),
    )
    draw = ImageDraw.Draw(canvas)
    tb = draw.textbbox((0, 0), category_label, font=pill_font)
    tw = tb[2] - tb[0]
    th = tb[3] - tb[1]
    pad_x = int(round(w * 0.030))
    pad_y = int(round(w * 0.016))
    pill_w = tw + 2 * pad_x
    pill_h = th + 2 * pad_y

    pr, pg, pb = hex_to_rgb(pill_bg_hex)
    tr, tg, tb_c = hex_to_rgb(pill_text_hex)

    # Slight contrast check against pixels directly behind the top-left corner
    corner_sample = _sample_region_hex(canvas, (margin_x, top_y, margin_x + pill_w, top_y + pill_h))
    if wcag_contrast_ratio(corner_sample, pill_bg_hex) < 2.0:
        alt_pill = "#071C40" if wcag_contrast_ratio(corner_sample, "#071C40") > wcag_contrast_ratio(corner_sample, "#FFF4E5") else "#FFF4E5"
        alt_txt = "#FFF4E5" if alt_pill == "#071C40" else "#071C40"
        pr, pg, pb = hex_to_rgb(alt_pill)
        tr, tg, tb_c = hex_to_rgb(alt_txt)

    draw.rounded_rectangle(
        (margin_x, top_y, margin_x + pill_w, top_y + pill_h),
        radius=pill_h // 2,
        fill=(pr, pg, pb, 255),
    )
    tx = margin_x + pad_x - tb[0]
    ty = top_y + (pill_h - th) // 2 - tb[1]
    draw.text((tx, ty), category_label, font=pill_font, fill=(tr, tg, tb_c, 255))

    # 2. Tito isotipo badge (top-right, enlarged for clear visibility alongside YouTube Shorts UI)
    badge_size = int(round(w * 0.145))
    badge_x = w - margin_x - badge_size
    badge_y = top_y + (pill_h - badge_size) // 2
    badge_y = max(int(round(h * 0.018)), badge_y)

    iso_file = Path(isotipo_path) if isotipo_path else DEFAULT_ISOTIPO_PATH
    if iso_file.is_file():
        badge_img = Image.open(str(iso_file)).convert("RGBA").resize(
            (badge_size, badge_size),
            Image.Resampling.LANCZOS,
        )
        canvas.alpha_composite(badge_img, (badge_x, badge_y))
    else:
        draw = ImageDraw.Draw(canvas)
        draw.ellipse(
            (badge_x, badge_y, badge_x + badge_size, badge_y + badge_size),
            fill=(255, 121, 0, 255),
            outline=(255, 244, 229, 255),
            width=max(2, badge_size // 24),
        )

    return canvas


def _rgba(hex_c: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    r, g, b = hex_to_rgb(hex_c)
    return (r, g, b, alpha)


def _get_paper_grain_tile(tile_size: int = 256, max_alpha: int = 12) -> Image.Image:
    """Builds and caches a deterministic risograph paper-grain RGBA tile."""
    global _PAPER_GRAIN_TILE
    if _PAPER_GRAIN_TILE is not None and _PAPER_GRAIN_TILE.size == (tile_size, tile_size):
        return _PAPER_GRAIN_TILE

    rng = random.Random(42)
    tile = Image.new("RGBA", (tile_size, tile_size))
    px = tile.load()
    for y in range(0, tile_size, 2):
        for x in range(0, tile_size, 2):
            v = rng.randint(0, 255)
            a = rng.randint(4, max_alpha)
            c = (v, v, v, a)
            px[x, y] = c
            px[x + 1, y] = c
            px[x, y + 1] = c
            px[x + 1, y + 1] = c
    _PAPER_GRAIN_TILE = tile
    return tile


def _add_paper_grain(canvas: Image.Image) -> Image.Image:
    """Applies subtle tactile paper grain across the entire thumbnail canvas."""
    tile = _get_paper_grain_tile()
    w, h = canvas.size
    overlay = Image.new("RGBA", (w, h))
    for y in range(0, h, tile.height):
        for x in range(0, w, tile.width):
            overlay.paste(tile, (x, y))
    return Image.alpha_composite(canvas, overlay)


def _add_dot_grid(canvas: Image.Image, bg_hex: str, spacing: int = 44, alpha: int = 20) -> Image.Image:
    """Adds a subtle architectural dot-grid backdrop matched to background luminance."""
    dot_hex = "#FFF4E5" if relative_luminance(hex_to_rgb(bg_hex)) < 0.25 else _NAVY
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    col = _rgba(dot_hex, alpha)
    for y in range(spacing // 2, canvas.height, spacing):
        for x in range(spacing // 2, canvas.width, spacing):
            draw.ellipse((x - 2, y - 2, x + 2, y + 2), fill=col)
    return Image.alpha_composite(canvas, overlay)


def _cover_crop_resize(img: Image.Image, target_w: int, target_h: int, *, y_bias: float = 0.5) -> Image.Image:
    """Resizes and crops `img` to cover `(target_w, target_h)` without distortion."""
    sw, sh = img.size
    if sw <= 0 or sh <= 0:
        return Image.new("RGBA", (target_w, target_h), (255, 244, 229, 255))
    src_ratio = sw / sh
    dst_ratio = target_w / target_h
    if src_ratio > dst_ratio:
        nh = target_h
        nw = max(target_w, int(round(sw * (target_h / sh))))
    else:
        nw = target_w
        nh = max(target_h, int(round(sh * (target_w / sw))))
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = max(0, (nw - target_w) // 2)
    y0 = max(0, min(nh - target_h, int(round((nh - target_h) * y_bias))))
    return resized.crop((x0, y0, x0 + target_w, y0 + target_h))


def _rounded_image(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((0, 0, img.width, img.height), radius=radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def _circle_masked_image(img: Image.Image, diameter: int) -> Image.Image:
    cropped = _cover_crop_resize(img, diameter, diameter, y_bias=0.45)
    mask = Image.new("L", (diameter, diameter), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse((0, 0, diameter - 1, diameter - 1), fill=255)
    out = cropped.convert("RGBA")
    out.putalpha(mask)
    return out


def _pick_pill_text_hex(block_hex: str) -> str:
    return _NAVY if wcag_contrast_ratio(block_hex, _NAVY) >= 4.5 else "#FFF4E5"


def _draw_highlighter_block(
    draw: ImageDraw.ImageDraw,
    cx: int,
    y: int,
    text: str,
    block_hex: str,
    max_w: int,
    max_h: int,
    *,
    fonts_dir: Optional[Path] = None,
    max_font_size: int = 112,
    min_font_size: int = 44,
) -> Tuple[int, int]:
    """Draws a tactile keyword pill with hard navy offset shadow; returns `(top_y, height)`."""
    inner_max_w = max(220, max_w - 84)
    lines, font, f_sz, step, blk_h = _fit_text_block(
        draw,
        text,
        inner_max_w,
        max(72, max_h - 48),
        fonts_dir=fonts_dir,
        max_font_size=max_font_size,
        min_font_size=min_font_size,
        max_lines=1 if len(text.strip()) <= 18 else 2,
    )
    max_line_w = max(draw.textbbox((0, 0), ln, font=font)[2] - draw.textbbox((0, 0), ln, font=font)[0] for ln in lines)
    pad_x = max(36, int(round(f_sz * 0.42)))
    pad_y = max(22, int(round(f_sz * 0.24)))
    bw = min(max_w, max_line_w + 2 * pad_x)
    bh = blk_h + 2 * pad_y
    x1 = cx - bw // 2
    rad = min(30, max(18, bh // 5))

    draw.rounded_rectangle((x1 + 12, y + 14, x1 + bw + 12, y + bh + 14), radius=rad, fill=_rgba(_NAVY))
    draw.rounded_rectangle(
        (x1, y, x1 + bw, y + bh),
        radius=rad,
        fill=_rgba(block_hex),
        outline=_rgba(_NAVY),
        width=8,
    )
    pill_fg = _pick_pill_text_hex(block_hex)
    _draw_centered_block(draw, lines, font, step, cx, y + pad_y, _rgba(pill_fg))
    return y, bh


def _draw_headline_with_highlight(
    draw: ImageDraw.ImageDraw,
    *,
    cx: int,
    top_y: int,
    max_w: int,
    max_h: int,
    lead_text: str,
    highlight_text: str,
    text_hex: str,
    block_hex: str,
    fonts_dir: Optional[Path] = None,
) -> None:
    """Centers `lead_text` (if any) + tactile highlighted keyword block inside `[top_y, top_y + max_h]`."""
    lead_clean = (lead_text or "").strip()
    hi_clean = (highlight_text or lead_clean or "EXPRESSION").strip()

    if not lead_clean:
        # Single-word expression rendered prominently inside the highlighter pill
        inner_max_w = max(220, max_w - 84)
        lines, font, f_sz, step, blk_h = _fit_text_block(
            draw, hi_clean, inner_max_w, max_h - 48, fonts_dir=fonts_dir, max_font_size=132, min_font_size=52, max_lines=1
        )
        bh = blk_h + 2 * max(24, int(round(f_sz * 0.24)))
        start_y = top_y + max(0, (max_h - bh) // 2)
        _draw_highlighter_block(
            draw, cx, start_y, hi_clean, block_hex, max_w, max_h, fonts_dir=fonts_dir, max_font_size=132, min_font_size=52
        )
        return

    lead_lines, lead_font, _, lead_step, lead_h = _fit_text_block(
        draw, lead_clean, max_w, int(round(max_h * 0.44)), fonts_dir=fonts_dir, max_font_size=108, min_font_size=42, max_lines=2
    )
    hi_lines, hi_font, hi_sz, hi_step, hi_blk_h = _fit_text_block(
        draw,
        hi_clean,
        max(220, max_w - 84),
        int(round(max_h * 0.44)),
        fonts_dir=fonts_dir,
        max_font_size=106,
        min_font_size=42,
        max_lines=1 if len(hi_clean) <= 13 else 2,
    )
    pad_x = max(34, int(round(hi_sz * 0.40)))
    pad_y = max(20, int(round(hi_sz * 0.22)))
    gap = 24
    hi_box_h = hi_blk_h + 2 * pad_y
    total_h = lead_h + gap + hi_box_h
    start_y = top_y + max(0, (max_h - total_h) // 2)

    _draw_centered_block(draw, lead_lines, lead_font, lead_step, cx, start_y, _rgba(text_hex))

    hi_max_w = max(draw.textbbox((0, 0), ln, font=hi_font)[2] - draw.textbbox((0, 0), ln, font=hi_font)[0] for ln in hi_lines)
    bw = min(max_w, hi_max_w + 2 * pad_x)
    bx = cx - bw // 2
    by = start_y + lead_h + gap
    rad = min(28, max(18, hi_box_h // 5))
    draw.rounded_rectangle((bx + 11, by + 13, bx + bw + 11, by + hi_box_h + 13), radius=rad, fill=_rgba(_NAVY))
    draw.rounded_rectangle(
        (bx, by, bx + bw, by + hi_box_h),
        radius=rad,
        fill=_rgba(block_hex),
        outline=_rgba(_NAVY),
        width=8,
    )
    _draw_centered_block(draw, hi_lines, hi_font, hi_step, cx, by + pad_y, _rgba(_pick_pill_text_hex(block_hex)))


def _resolve_render_archetype(brief: Dict[str, Any], contrast_items: List[str]) -> str:
    raw = str(brief.get("composition_family") or "").strip().lower()
    if raw in ("magazine_cover", "editorial_card", "bento_contrast", "sticker_pop"):
        if raw == "bento_contrast" and len(contrast_items) < 2:
            return "editorial_card"
        return raw
    if len(contrast_items) >= 2:
        return "bento_contrast"
    zone = str(brief.get("headline_zone") or "").strip().lower()
    legacy_map = {
        "center": "sticker_pop",
        "top": "editorial_card",
        "bottom": "sticker_pop",
        "split_top_bottom": "magazine_cover",
    }
    return legacy_map.get(zone, "magazine_cover")


def _render_bento_contrast(
    canvas: Image.Image,
    *,
    bg_hex: str,
    accent_hex: str,
    items: List[str],
    symbol: str,
    fonts_dir: Optional[Path],
) -> Image.Image:
    w, h = canvas.size
    cx = w // 2
    draw = ImageDraw.Draw(canvas)

    card_themes = [
        ("#176B52", "#FFF4E5"),
        ("#F8CF55", "#071C40"),
        ("#FFF4E5", "#071C40"),
        ("#FFDFCB", "#071C40"),
        ("#071C40", "#FFF4E5"),
    ]
    available = [(c, fg) for c, fg in card_themes if c.upper() != bg_hex.upper()]
    med_hex = accent_hex.upper()
    if med_hex == bg_hex.upper() or med_hex in {c for c, _ in available[: len(items)]}:
        med_hex = "#FF7900" if bg_hex.upper() != "#FF7900" else "#F8CF55"
    med_fg = _pick_pill_text_hex(med_hex)

    cards = items[:3]
    n = len(cards)
    bx = 84
    bw = w - 2 * bx
    max_tw = bw - 96

    if n == 2:
        bh = 500
        ys = [310, 910]
        med_centers = [(cx, 860)]
        med_r = 96
        med_font_sz = 72
    else:
        bh = 340
        ys = [260, 670, 1080]
        med_centers = [(cx, 635), (cx, 1045)]
        med_r = 66
        med_font_sz = 50

    # Symmetric anti-distortion font size across all Bento cards
    shared_sz = 128 if n == 2 else 102
    tmp_draw = ImageDraw.Draw(canvas)
    for item in cards:
        _, fit_font, sz, _, _ = _fit_text_block(
            tmp_draw, item, max_tw, bh - 90, fonts_dir=fonts_dir, max_font_size=shared_sz, min_font_size=44, max_lines=2
        )
        shared_sz = min(shared_sz, fit_font.size if hasattr(fit_font, "size") else sz)

    for idx, item in enumerate(cards):
        card_bg, card_fg = available[idx % len(available)]
        by = ys[idx]
        draw.rounded_rectangle((bx + 16, by + 18, bx + bw + 16, by + bh + 18), radius=52, fill=_rgba(_NAVY))
        draw.rounded_rectangle(
            (bx, by, bx + bw, by + bh),
            radius=52,
            fill=_rgba(card_bg),
            outline=_rgba(_NAVY),
            width=10,
        )
        lines, font, _, step, blk_h = _fit_text_block(
            draw, item, max_tw, bh - 90, fonts_dir=fonts_dir, max_font_size=shared_sz, min_font_size=40, max_lines=2
        )
        ty = by + max(0, (bh - blk_h) // 2)
        _draw_centered_block(draw, lines, font, step, cx, ty, _rgba(card_fg))

    # Overlapping VS / ≠ medallions
    sym_txt = (symbol or "VS").upper() if (symbol or "").lower() == "vs" else (symbol or "VS")
    med_font = _load_font(med_font_sz, fonts_dir=fonts_dir)
    for mx, my in med_centers:
        draw.ellipse((mx - med_r + 10, my - med_r + 12, mx + med_r + 10, my + med_r + 12), fill=_rgba(_NAVY))
        draw.ellipse(
            (mx - med_r, my - med_r, mx + med_r, my + med_r),
            fill=_rgba(med_hex),
            outline=_rgba(_NAVY),
            width=10,
        )
        sb = draw.textbbox((0, 0), sym_txt, font=med_font)
        draw.text((mx - (sb[0] + sb[2]) // 2, my - (sb[1] + sb[3]) // 2), sym_txt, font=med_font, fill=_rgba(med_fg))

    return canvas


def render_editorial_thumbnail(
    dest_path: Path,
    brief: Dict[str, Any],
    illustration_path: Optional[Path] = None,
    isotipo_path: Optional[Path] = None,
    fonts_dir: Optional[Path] = None,
    target_size: Tuple[int, int] = EDITORIAL_OUTPUT_SIZE,
) -> Path:
    """Composes a 1080x1920 Tactile Editorial Card thumbnail for EXPRESSION."""
    w, h = target_size
    palette = ensure_high_contrast(
        bg_hex=str(brief.get("bg_hex") or "#FFF4E5"),
        text_hex=str(brief.get("text_hex") or _NAVY),
        accent_hex=str(brief.get("accent_hex") or "#FF7900"),
        pill_bg_hex=brief.get("pill_bg_hex"),
        pill_text_hex=brief.get("pill_text_hex"),
    )

    headline = str(brief.get("headline") or "EXPRESSION").strip()
    raw_items = [str(x).strip() for x in (brief.get("contrast_items") or []) if str(x).strip()]
    if len(raw_items) < 2:
        h_top = str(brief.get("headline_top") or "").strip()
        h_bot = str(brief.get("headline_bottom") or "").strip()
        sym = str(brief.get("center_symbol") or "").strip()
        if h_top and h_bot and sym:
            raw_items = [h_top, h_bot]
        else:
            raw_items, extracted_sym = extract_contrast_items(headline)
            if not sym:
                sym = extracted_sym
    else:
        sym = str(brief.get("center_symbol") or "VS").strip()

    family = _resolve_render_archetype(brief, raw_items)
    lead_text = str(brief.get("lead_text") or "").strip()
    highlight_text = str(brief.get("highlight_text") or "").strip()
    if not highlight_text and family != "bento_contrast":
        lead_text, highlight_text = split_highlight_headline(headline)

    has_illus = illustration_path is not None and Path(illustration_path).is_file()
    raw_illus = Image.open(str(illustration_path)).convert("RGBA") if has_illus else None

    if family == "magazine_cover" and raw_illus is not None:
        canvas = _cover_crop_resize(raw_illus, w, h, y_bias=0.55)
    else:
        canvas = Image.new("RGBA", (w, h), _rgba(palette["bg_hex"]))
        canvas = _add_dot_grid(canvas, palette["bg_hex"])

    category_label = str(
        brief.get("category_label")
        or resolve_category_pill_label(str(brief.get("language") or "english"))
    ).strip().upper()

    canvas = _draw_top_branding(
        canvas,
        category_label=category_label,
        pill_bg_hex=palette["pill_bg_hex"],
        pill_text_hex=palette["pill_text_hex"],
        isotipo_path=isotipo_path,
        fonts_dir=fonts_dir,
    )

    cx = w // 2
    block_hex = palette["accent_hex"] if palette["accent_hex"] != palette["bg_hex"] else "#FF7900"

    if family == "bento_contrast" and len(raw_items) >= 2:
        canvas = _render_bento_contrast(
            canvas,
            bg_hex=palette["bg_hex"],
            accent_hex=palette["accent_hex"],
            items=raw_items,
            symbol=sym or "VS",
            fonts_dir=fonts_dir,
        )
    elif family == "magazine_cover":
        # Floating Cream tactile card in top safe zone (y=215..615), leaving subject visible below
        draw = ImageDraw.Draw(canvas)
        cx1, cy1, cx2, cy2 = 68, 215, w - 68, 615
        draw.rounded_rectangle((cx1 + 16, cy1 + 18, cx2 + 16, cy2 + 18), radius=48, fill=_rgba(_NAVY))
        draw.rounded_rectangle(
            (cx1, cy1, cx2, cy2),
            radius=48,
            fill=_rgba("#FFF4E5"),
            outline=_rgba(_NAVY),
            width=10,
        )
        card_block = palette["accent_hex"] if palette["accent_hex"] not in ("#FFF4E5", "#DDEAFF", "#BCE7D2") else "#FF7900"
        _draw_headline_with_highlight(
            draw,
            cx=cx,
            top_y=cy1 + 24,
            max_w=(cx2 - cx1) - 80,
            max_h=(cy2 - cy1) - 48,
            lead_text=lead_text,
            highlight_text=highlight_text,
            text_hex=_NAVY,
            block_hex=card_block,
            fonts_dir=fonts_dir,
        )
    elif family == "editorial_card":
        draw = ImageDraw.Draw(canvas)
        _draw_headline_with_highlight(
            draw,
            cx=cx,
            top_y=205,
            max_w=w - 140,
            max_h=360,
            lead_text=lead_text,
            highlight_text=highlight_text,
            text_hex=palette["text_hex"],
            block_hex=block_hex,
            fonts_dir=fonts_dir,
        )
        card_x, card_y, card_w, card_h = 88, 605, w - 176, 940
        draw.rounded_rectangle(
            (card_x + 18, card_y + 20, card_x + card_w + 18, card_y + card_h + 20),
            radius=52,
            fill=_rgba(_NAVY),
        )
        if raw_illus is not None:
            cropped = _cover_crop_resize(raw_illus, card_w, card_h, y_bias=0.45)
            canvas.alpha_composite(_rounded_image(cropped, radius=52), (card_x, card_y))
            draw = ImageDraw.Draw(canvas)
        else:
            fill_inner = "#FFF4E5" if palette["bg_hex"] != "#FFF4E5" else "#F8CF55"
            draw.rounded_rectangle((card_x, card_y, card_x + card_w, card_y + card_h), radius=52, fill=_rgba(fill_inner))
        draw.rounded_rectangle(
            (card_x, card_y, card_x + card_w, card_y + card_h),
            radius=52,
            outline=_rgba(_NAVY),
            width=10,
        )
    else:
        # "sticker_pop": large circular badge with offset shadow + lower safe headline
        draw = ImageDraw.Draw(canvas)
        cy_badge = 685
        outer_r = 390
        inner_r = 358
        rim_hex = "#F8CF55" if palette["bg_hex"] != "#F8CF55" else "#FFF4E5"
        draw.ellipse(
            (cx - outer_r + 20, cy_badge - outer_r + 22, cx + outer_r + 20, cy_badge + outer_r + 22),
            fill=_rgba(_NAVY),
        )
        draw.ellipse(
            (cx - outer_r, cy_badge - outer_r, cx + outer_r, cy_badge + outer_r),
            fill=_rgba(rim_hex),
            outline=_rgba(_NAVY),
            width=10,
        )
        if raw_illus is not None:
            disc = _circle_masked_image(raw_illus, inner_r * 2)
            canvas.alpha_composite(disc, (cx - inner_r, cy_badge - inner_r))
            draw = ImageDraw.Draw(canvas)
        else:
            inner_fill = "#FFF4E5" if rim_hex != "#FFF4E5" else "#DDEAFF"
            draw.ellipse(
                (cx - inner_r, cy_badge - inner_r, cx + inner_r, cy_badge + inner_r),
                fill=_rgba(inner_fill),
            )
        draw.ellipse(
            (cx - inner_r, cy_badge - inner_r, cx + inner_r, cy_badge + inner_r),
            outline=_rgba(_NAVY),
            width=6,
        )

        _draw_headline_with_highlight(
            draw,
            cx=cx,
            top_y=1145,
            max_w=w - 140,
            max_h=410,
            lead_text=lead_text,
            highlight_text=highlight_text,
            text_hex=palette["text_hex"],
            block_hex=block_hex,
            fonts_dir=fonts_dir,
        )

    canvas = _add_paper_grain(canvas)

    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(str(dest), format="PNG")
    return dest
