"""
fun_facts_discovery_renderer.py — High-resolution (1080x1920) compositor for FUN_FACTS thumbnails.

Implements the Tactile Illustrated Discovery (`atlas_split_header`) layout: Dot-Grid backdrop,
bold shadowed split header with highlighted keyword pill, commanding rounded 2D cartoon
illustration window, optional tactile lower specimen chip strictly inside YouTube Shorts safe
zones (y <= 81%), and subtle risograph Paper Grain.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

# pyrefly: ignore [missing-import]
from PIL import Image, ImageDraw

from video_creation._F_thumbnail_image_generation.core.editorial_brief import (
    EDITORIAL_OUTPUT_SIZE,
    hex_to_rgb,
    relative_luminance,
    wcag_contrast_ratio,
)
from video_creation._F_thumbnail_image_generation.core.editorial_renderer import (
    _NAVY,
    _add_dot_grid,
    _add_paper_grain,
    _cover_crop_resize,
    _draw_centered_block,
    _draw_highlighter_block,
    _draw_top_branding,
    _fit_text_block,
    _load_font,
    _rounded_image,
)
from video_creation._F_thumbnail_image_generation.core.fun_facts_discovery_brief import (
    resolve_fun_facts_category_pill_label,
)
from video_creation._F_thumbnail_image_generation.core.roleplay_cinematic_renderer import (
    _draw_shadowed_headline,
    _measure_highlighter_height,
    _resolve_roleplay_headline_parts,
)

logger = logging.getLogger("core.fun_facts_discovery_renderer")

_CREAM = "#FFF4E5"
_GOLD = "#F8C94E"
_ORANGE = "#FF7900"
_PAPRIKA = "#D6573C"
_TEAL = "#168B8A"
_DEEP_OCEAN = "#143D52"


def _rgba(hex_color: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    r, g, b = hex_to_rgb(hex_color)
    return (r, g, b, alpha)


def _pick_vibrant_pill_fill(bg_hex: str, accent_hex: str, sec_accent_hex: str) -> str:
    """Selects a vibrant keyword-pill color with strong separation against `bg_hex`."""
    is_dark_bg = relative_luminance(hex_to_rgb(bg_hex)) < 0.28
    candidates = (
        [sec_accent_hex, _GOLD, _ORANGE, accent_hex, _CREAM]
        if is_dark_bg
        else [accent_hex, _PAPRIKA, _ORANGE, _TEAL, sec_accent_hex, _NAVY]
    )
    for cand in candidates:
        c = str(cand or "").strip().upper()
        if not c or c == bg_hex.upper():
            continue
        if is_dark_bg and c == _NAVY:
            continue
        if wcag_contrast_ratio(bg_hex, c) >= 2.2:
            return c
    return _GOLD if is_dark_bg else _PAPRIKA


def _pick_specimen_chip_fill(bg_hex: str) -> str:
    """Selects a high-contrast chip background for the optional bottom specimen pill."""
    if wcag_contrast_ratio(bg_hex, _CREAM) >= 1.75:
        return _CREAM
    return _GOLD if wcag_contrast_ratio(bg_hex, _GOLD) >= 1.75 else _NAVY


def _render_no_image_specimen_fallback(
    canvas: Image.Image,
    *,
    fx1: int,
    fy1: int,
    fw: int,
    fh: int,
    rad: int,
    bg_hex: str,
    accent_hex: str,
    symbol_text: str,
    fonts_dir: Optional[Path],
) -> Image.Image:
    """Clean editorial tactile card fallback inside the window when illustration is absent."""
    panel_hex = _DEEP_OCEAN if relative_luminance(hex_to_rgb(bg_hex)) >= 0.28 else _CREAM
    fg_hex = _GOLD if panel_hex == _DEEP_OCEAN else _TEAL

    panel = Image.new("RGBA", (fw, fh), _rgba(panel_hex))
    pd = ImageDraw.Draw(panel)
    pcx, pcy = fw // 2, fh // 2
    ring_r = min(fw, fh) // 3
    for deg in range(0, 360, 18):
        pd.arc(
            (pcx - ring_r, pcy - ring_r, pcx + ring_r, pcy + ring_r),
            start=deg,
            end=deg + 9,
            fill=_rgba(accent_hex, 170),
            width=7,
        )

    sym = (symbol_text or "?").strip()
    sym_font = _load_font(
        min(420, int(round(fw * 0.44))),
        fonts_dir=fonts_dir,
        preferred=("BricolageGrotesque-ExtraBold.ttf", "DejaVuSans-Bold.ttf"),
    )
    tb = pd.textbbox((0, 0), sym, font=sym_font)
    tx = pcx - (tb[0] + tb[2]) // 2
    ty = pcy - (tb[1] + tb[3]) // 2
    pd.text((tx + 12, ty + 14), sym, font=sym_font, fill=_rgba(_NAVY))
    pd.text((tx, ty), sym, font=sym_font, fill=_rgba(fg_hex), stroke_width=8, stroke_fill=_rgba(_NAVY))

    canvas.alpha_composite(_rounded_image(panel, rad), (fx1, fy1))
    return canvas


def render_fun_facts_discovery_thumbnail(
    dest_path: Path,
    brief: Dict[str, Any],
    illustration_path: Optional[Path] = None,
    isotipo_path: Optional[Path] = None,
    fonts_dir: Optional[Path] = None,
    target_size: Tuple[int, int] = EDITORIAL_OUTPUT_SIZE,
) -> Path:
    """Composes a 1080x1920 `atlas_split_header` FUN_FACTS thumbnail."""
    w, h = target_size
    lang_key = str(brief.get("language") or "english").strip().lower()
    bg_hex = str(brief.get("bg_hex") or _DEEP_OCEAN).upper()
    text_hex = str(brief.get("text_hex") or _CREAM).upper()
    accent_hex = str(brief.get("accent_hex") or _TEAL).upper()
    sec_accent_hex = str(brief.get("secondary_accent_hex") or _GOLD).upper()
    pill_bg = str(brief.get("pill_bg_hex") or _CREAM).upper()
    pill_text = str(brief.get("pill_text_hex") or _NAVY).upper()

    headline_top = str(brief.get("headline_top") or brief.get("headline") or "DISCOVERY").strip()
    chip_text = str(
        brief.get("specimen_chip")
        or brief.get("headline_bottom")
        or brief.get("secondary_symbol")
        or ""
    ).strip()
    if chip_text.lower() == headline_top.lower():
        chip_text = ""

    category_label = str(
        brief.get("category_label") or resolve_fun_facts_category_pill_label(lang_key)
    ).strip().upper()

    canvas = Image.new("RGBA", (w, h), _rgba(bg_hex))
    canvas = _add_dot_grid(canvas, bg_hex, spacing=44, alpha=24)
    canvas = _draw_top_branding(
        canvas,
        category_label=category_label,
        pill_bg_hex=pill_bg,
        pill_text_hex=pill_text,
        isotipo_path=isotipo_path,
        fonts_dir=fonts_dir,
    )

    draw = ImageDraw.Draw(canvas)
    max_w = int(round(w * 0.86))
    cx = w // 2
    lead_text, highlight_text = _resolve_roleplay_headline_parts(headline_top, brief)
    pill_fill = _pick_vibrant_pill_fill(bg_hex, accent_hex, sec_accent_hex)
    is_dark_bg = relative_luminance(hex_to_rgb(bg_hex)) < 0.28

    lead_y = int(round(h * 0.102))
    if lead_text:
        max_pill_h = 148
        pill_h = _measure_highlighter_height(
            draw, highlight_text, max_w, max_pill_h, fonts_dir=fonts_dir, max_font_size=90, min_font_size=42
        )
        lead_avail_h = max(68, int(round(h * 0.258)) - lead_y - pill_h - 18)
        lines, font, _, step, blk_h = _fit_text_block(
            draw,
            lead_text,
            max_w,
            lead_avail_h,
            fonts_dir=fonts_dir,
            max_font_size=80,
            min_font_size=38,
            max_lines=2,
        )
        if is_dark_bg:
            _draw_shadowed_headline(draw, lines, font, step, cx, lead_y, text_hex, shadow_hex=_NAVY, offset=(5, 7))
        else:
            _draw_centered_block(draw, lines, font, step, cx, lead_y, _rgba(_NAVY))

        pill_y = lead_y + blk_h + 18
        _, drawn_pill_h = _draw_highlighter_block(
            draw,
            cx,
            pill_y,
            highlight_text,
            pill_fill,
            max_w,
            max_pill_h,
            fonts_dir=fonts_dir,
            max_font_size=90,
            min_font_size=42,
        )
        header_bottom = pill_y + drawn_pill_h
    else:
        pill_y = int(round(h * 0.112))
        _, drawn_pill_h = _draw_highlighter_block(
            draw,
            cx,
            pill_y,
            highlight_text,
            pill_fill,
            max_w,
            165,
            fonts_dir=fonts_dir,
            max_font_size=98,
            min_font_size=46,
        )
        header_bottom = pill_y + drawn_pill_h

    # Commanding rounded 2D cartoon illustration window strictly inside Shorts safe zone
    fx1 = int(round(w * 0.058))
    fx2 = w - fx1
    fy1 = header_bottom + 34
    fy2 = int(round(h * 0.748)) if chip_text else int(round(h * 0.798))
    fw = fx2 - fx1
    fh = max(420, fy2 - fy1)
    rad = 42

    draw.rounded_rectangle((fx1 + 16, fy1 + 18, fx2 + 16, fy1 + fh + 18), radius=rad, fill=_rgba(_NAVY))
    if illustration_path is not None and Path(illustration_path).is_file():
        raw_illus = Image.open(str(illustration_path)).convert("RGBA")
        art = _cover_crop_resize(raw_illus, fw, fh, y_bias=0.38)
        canvas.alpha_composite(_rounded_image(art, rad), (fx1, fy1))
    else:
        canvas = _render_no_image_specimen_fallback(
            canvas,
            fx1=fx1,
            fy1=fy1,
            fw=fw,
            fh=fh,
            rad=rad,
            bg_hex=bg_hex,
            accent_hex=pill_fill,
            symbol_text=str(brief.get("hero_symbol") or highlight_text),
            fonts_dir=fonts_dir,
        )

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((fx1, fy1, fx2, fy1 + fh), radius=rad, outline=_rgba(_NAVY), width=10)

    # Optional bottom tactile specimen chip straddling lower border strictly <= 81%
    if chip_text:
        chip_max_h = 140
        chip_h = _measure_highlighter_height(
            draw, chip_text, max_w, chip_max_h, fonts_dir=fonts_dir, max_font_size=84, min_font_size=40
        )
        safe_bot = int(round(h * 0.806))
        chip_y = min(safe_bot - chip_h - 14, (fy1 + fh) - chip_h // 2)
        chip_fill = _pick_specimen_chip_fill(bg_hex)
        _draw_highlighter_block(
            draw,
            cx,
            chip_y,
            chip_text,
            chip_fill,
            max_w,
            chip_max_h,
            fonts_dir=fonts_dir,
            max_font_size=84,
            min_font_size=40,
        )

    canvas = _add_paper_grain(canvas)
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(str(dest), format="PNG")
    return dest
