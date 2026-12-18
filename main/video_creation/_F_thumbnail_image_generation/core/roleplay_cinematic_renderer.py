"""
roleplay_cinematic_renderer.py — High-resolution (1080x1920) poster compositor for ROLEPLAY.

Combines a fresh full-bleed 2D cartoon cinematic ComfyUI illustration with tactile storytelling
layouts (`cinematic_scrim` primary, plus `floating_bubble`, `tactile_floating_card`, and
`framed_episode_panel`) designed strictly inside YouTube Shorts safe zones (y <= 81%).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# pyrefly: ignore [missing-import]
from PIL import Image, ImageDraw, ImageFont

from video_creation._F_thumbnail_image_generation.core.editorial_brief import (
    EDITORIAL_OUTPUT_SIZE,
    hex_to_rgb,
    relative_luminance,
    split_highlight_headline,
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
    _pick_pill_text_hex,
    _rounded_image,
)
from video_creation._F_thumbnail_image_generation.core.roleplay_cinematic_brief import (
    normalize_roleplay_layout_mode,
    resolve_roleplay_category_pill_label,
)

logger = logging.getLogger("core.roleplay_cinematic_renderer")

_CREAM = "#FFF4E5"
_ORANGE = "#FF7900"
_GOLD = "#F2B84B"


def _rgba(hex_color: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    r, g, b = hex_to_rgb(hex_color)
    return (r, g, b, alpha)


def _pick_dark_scrim_hex(candidate_hex: str) -> str:
    """Ensures gradient scrim color is deep enough for crisp light-cream typography."""
    try:
        if relative_luminance(hex_to_rgb(candidate_hex)) < 0.14:
            return candidate_hex
    except Exception:
        pass
    return _NAVY


def _draw_vertical_gradient(
    canvas: Image.Image,
    y_start: int,
    y_end: int,
    color_hex: str,
    alpha_start: int,
    alpha_end: int,
) -> Image.Image:
    """Applies a smooth vertical alpha-gradient overlay onto `canvas`."""
    w, h = canvas.size
    grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(grad)
    r, g, b = hex_to_rgb(color_hex)
    span = max(1, y_end - y_start)
    for y in range(max(0, y_start), min(h, y_end)):
        t = (y - y_start) / span
        a = int(round(alpha_start + (alpha_end - alpha_start) * t))
        draw.line([(0, y), (w, y)], fill=(r, g, b, max(0, min(255, a))))
    if y_end < h and alpha_end > 0:
        draw.rectangle((0, y_end, w, h), fill=(r, g, b, max(0, min(255, alpha_end))))
    return Image.alpha_composite(canvas, grad)


def _draw_shadowed_headline(
    draw: ImageDraw.ImageDraw,
    lines: List[str],
    font: ImageFont.FreeTypeFont,
    line_step: int,
    cx: int,
    top_y: int,
    fill_hex: str,
    shadow_hex: str = _NAVY,
    offset: Tuple[int, int] = (4, 6),
) -> None:
    _draw_centered_block(draw, lines, font, line_step, cx + offset[0], top_y + offset[1], _rgba(shadow_hex, 235))
    _draw_centered_block(draw, lines, font, line_step, cx, top_y, _rgba(fill_hex, 255))


def _resolve_roleplay_headline_parts(headline: str, brief: Dict[str, Any]) -> Tuple[str, str]:
    """Splits headline cleanly into `(lead_text, highlight_text)` without losing or duplicating words."""
    explicit_hi = str(brief.get("highlight_word") or "").strip()
    clean_head = " ".join((headline or "DIALOGUE").split())
    if explicit_hi and len(explicit_hi) < len(clean_head) and clean_head.lower().endswith(explicit_hi.lower()):
        cut = len(clean_head) - len(explicit_hi)
        lead = clean_head[:cut].strip()
        suffix = clean_head[cut:].strip()
        if lead and suffix and len(suffix) <= 18:
            return lead, suffix
    return split_highlight_headline(clean_head)


def _measure_highlighter_height(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_w: int,
    max_h: int,
    *,
    fonts_dir: Optional[Path] = None,
    max_font_size: int = 96,
    min_font_size: int = 44,
) -> int:
    inner_max_w = max(220, max_w - 84)
    _, _, f_sz, _, blk_h = _fit_text_block(
        draw,
        text,
        inner_max_w,
        max(72, max_h - 48),
        fonts_dir=fonts_dir,
        max_font_size=max_font_size,
        min_font_size=min_font_size,
        max_lines=1 if len(text.strip()) <= 13 else 2,
    )
    pad_y = max(22, int(round(f_sz * 0.24)))
    return blk_h + 2 * pad_y


def _render_cinematic_scrim(
    raw_illus: Image.Image,
    *,
    w: int,
    h: int,
    highlight_text: str,
    lead_text: str,
    scrim_hex: str,
    accent_hex: str,
    category_label: str,
    pill_bg_hex: str,
    pill_text_hex: str,
    isotipo_path: Optional[Path],
    fonts_dir: Optional[Path],
    preserve_case: bool,
) -> Image.Image:
    """Full-bleed 2D scene + smooth lower safe-zone scrim (y <= 81%) + keyword highlight pill."""
    canvas = _cover_crop_resize(raw_illus, w, h, y_bias=0.35)
    canvas = _draw_vertical_gradient(canvas, 0, int(round(h * 0.14)), _NAVY, 150, 0)
    canvas = _draw_vertical_gradient(
        canvas,
        int(round(h * 0.56)),
        int(round(h * 0.84)),
        _pick_dark_scrim_hex(scrim_hex),
        0,
        238,
    )

    canvas = _draw_top_branding(
        canvas,
        category_label=category_label,
        pill_bg_hex=pill_bg_hex,
        pill_text_hex=pill_text_hex,
        isotipo_path=isotipo_path,
        fonts_dir=fonts_dir,
    )

    draw = ImageDraw.Draw(canvas)
    max_w = int(round(w * 0.84))
    cx = int(round(w * 0.48))  # Subtle left bias keeps text clear of Shorts right-edge icons
    safe_top = int(round(h * 0.610))
    safe_bot = int(round(h * 0.808))  # Strictly above bottom 19.2% Shorts UI trap
    safe_h = safe_bot - safe_top

    if not lead_text:
        pill_h = _measure_highlighter_height(
            draw,
            highlight_text,
            max_w,
            safe_h,
            fonts_dir=fonts_dir,
            max_font_size=112,
            min_font_size=48,
        )
        pill_y = safe_top + max(0, (safe_h - pill_h) // 2)
        _draw_highlighter_block(
            draw,
            cx,
            pill_y,
            highlight_text,
            accent_hex,
            max_w,
            safe_h,
            fonts_dir=fonts_dir,
            max_font_size=112,
            min_font_size=48,
        )
        return canvas

    pill_h = _measure_highlighter_height(
        draw,
        highlight_text,
        max_w,
        168,
        fonts_dir=fonts_dir,
        max_font_size=96,
        min_font_size=44,
    )
    gap = 20
    lead_avail_h = max(72, safe_h - pill_h - gap - 14)
    lines, font, _, step, blk_h = _fit_text_block(
        draw,
        lead_text,
        max_w,
        lead_avail_h,
        fonts_dir=fonts_dir,
        max_font_size=76,
        min_font_size=36,
        max_lines=2,
        preserve_case=preserve_case,
    )
    total_h = blk_h + gap + pill_h
    lead_y = min(safe_bot - total_h, int(round(h * 0.658)))
    lead_y = max(int(round(h * 0.595)), lead_y)

    _draw_shadowed_headline(draw, lines, font, step, cx, lead_y, _CREAM, shadow_hex=_NAVY, offset=(4, 6))
    pill_y = lead_y + blk_h + gap
    _draw_highlighter_block(
        draw,
        cx,
        pill_y,
        highlight_text,
        accent_hex,
        max_w,
        max(110, safe_bot - pill_y),
        fonts_dir=fonts_dir,
        max_font_size=96,
        min_font_size=44,
    )
    return canvas


def _render_floating_bubble(
    raw_illus: Image.Image,
    *,
    w: int,
    h: int,
    lead_text: str,
    highlight_text: str,
    accent_hex: str,
    category_label: str,
    pill_bg_hex: str,
    pill_text_hex: str,
    isotipo_path: Optional[Path],
    fonts_dir: Optional[Path],
    preserve_case: bool,
) -> Image.Image:
    """Full-bleed 2D scene + tightly fitted 3D comic speech bubble pointing down at speaker."""
    canvas = _cover_crop_resize(raw_illus, w, h, y_bias=0.38)
    canvas = _draw_vertical_gradient(canvas, 0, int(round(h * 0.13)), _NAVY, 100, 0)
    canvas = _draw_top_branding(
        canvas,
        category_label=category_label,
        pill_bg_hex=pill_bg_hex,
        pill_text_hex=pill_text_hex,
        isotipo_path=isotipo_path,
        fonts_dir=fonts_dir,
    )

    x1, y1 = int(round(w * 0.056)), int(round(h * 0.110))
    x2 = int(round(w * 0.875))
    inner_w_1x = (x2 - x1) - 88
    tmp_draw = ImageDraw.Draw(canvas)

    pad_top, gap_mid, pill_pad_y, pad_bot = 28, 18, 16, 28
    if lead_text:
        _, _, _, _, blk_h_1x = _fit_text_block(
            tmp_draw,
            lead_text,
            inner_w_1x,
            116,
            fonts_dir=fonts_dir,
            max_font_size=72,
            min_font_size=36,
            max_lines=2,
            preserve_case=preserve_case,
        )
    else:
        blk_h_1x = 0

    _, _, _, _, p_bh_1x = _fit_text_block(
        tmp_draw,
        highlight_text,
        inner_w_1x - 48,
        120,
        fonts_dir=fonts_dir,
        max_font_size=88,
        min_font_size=42,
        max_lines=1 if len(highlight_text) <= 13 else 2,
    )
    body_content_h = (blk_h_1x + gap_mid if lead_text else 0) + (p_bh_1x + 2 * pill_pad_y)
    y2 = y1 + pad_top + body_content_h + pad_bot

    tail_tip = (int(round(w * 0.30)), y2 + int(round(h * 0.058)))
    tail_l = int(round(w * 0.34))
    tail_r = int(round(w * 0.425))

    ss = 2
    layer = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    sx1, sy1, sx2, sy2 = x1 * ss, y1 * ss, x2 * ss, y2 * ss
    rad = 42 * ss
    stroke = 9 * ss
    off_x, off_y = 14 * ss, 16 * ss
    seam_y = sy2 - stroke // 2
    tt = (tail_tip[0] * ss, tail_tip[1] * ss)
    tl, tr = tail_l * ss, tail_r * ss

    ld.rounded_rectangle((sx1 + off_x, sy1 + off_y, sx2 + off_x, sy2 + off_y), radius=rad, fill=_rgba(_NAVY))
    ld.polygon(
        [(tl + off_x, seam_y + off_y), (tt[0] + off_x, tt[1] + off_y), (tr + off_x, seam_y + off_y)],
        fill=_rgba(_NAVY),
    )
    ld.rounded_rectangle((sx1, sy1, sx2, sy2), radius=rad, fill=_rgba(_CREAM), outline=_rgba(_NAVY), width=stroke)
    ld.polygon([(tl, seam_y), tt, (tr, seam_y)], fill=_rgba(_CREAM))
    ld.line([(tl, seam_y), tt, (tr, seam_y)], fill=_rgba(_NAVY), width=stroke)

    cx = (sx1 + sx2) // 2
    inner_w = (sx2 - sx1) - 88 * ss
    cursor_y = sy1 + pad_top * ss
    if lead_text:
        lines, font, _, step, blk_h = _fit_text_block(
            ld,
            lead_text,
            inner_w,
            116 * ss,
            fonts_dir=fonts_dir,
            max_font_size=72 * ss,
            min_font_size=36 * ss,
            max_lines=2,
            preserve_case=preserve_case,
        )
        _draw_centered_block(ld, lines, font, step, cx, cursor_y, _rgba(_NAVY))
        cursor_y += blk_h + gap_mid * ss

    p_lines, p_font, _, p_step, p_bh = _fit_text_block(
        ld,
        highlight_text,
        inner_w - 48 * ss,
        120 * ss,
        fonts_dir=fonts_dir,
        max_font_size=88 * ss,
        min_font_size=42 * ss,
        max_lines=1 if len(highlight_text) <= 13 else 2,
    )
    max_pw = max(ld.textbbox((0, 0), ln, font=p_font)[2] - ld.textbbox((0, 0), ln, font=p_font)[0] for ln in p_lines)
    pw = min(inner_w, max_pw + 76 * ss)
    ph = p_bh + (2 * pill_pad_y) * ss
    px1 = cx - pw // 2
    prad = 24 * ss
    ld.rounded_rectangle((px1 + 10 * ss, cursor_y + 12 * ss, px1 + pw + 10 * ss, cursor_y + ph + 12 * ss), radius=prad, fill=_rgba(_NAVY))
    ld.rounded_rectangle((px1, cursor_y, px1 + pw, cursor_y + ph), radius=prad, fill=_rgba(accent_hex), outline=_rgba(_NAVY), width=7 * ss)
    _draw_centered_block(ld, p_lines, p_font, p_step, cx, cursor_y + pill_pad_y * ss, _rgba(_pick_pill_text_hex(accent_hex)))

    down = layer.resize((w, h), Image.Resampling.LANCZOS)
    return Image.alpha_composite(canvas, down)


def _render_tactile_floating_card(
    raw_illus: Image.Image,
    *,
    w: int,
    h: int,
    lead_text: str,
    highlight_text: str,
    accent_hex: str,
    category_label: str,
    pill_bg_hex: str,
    pill_text_hex: str,
    isotipo_path: Optional[Path],
    fonts_dir: Optional[Path],
    preserve_case: bool,
) -> Image.Image:
    """Full-bleed 2D scene + sleek tightly wrapped editorial floating card in top safe zone."""
    canvas = _cover_crop_resize(raw_illus, w, h, y_bias=0.28)
    canvas = _draw_vertical_gradient(canvas, 0, int(round(h * 0.13)), _NAVY, 110, 0)
    canvas = _draw_top_branding(
        canvas,
        category_label=category_label,
        pill_bg_hex=pill_bg_hex,
        pill_text_hex=pill_text_hex,
        isotipo_path=isotipo_path,
        fonts_dir=fonts_dir,
    )

    draw = ImageDraw.Draw(canvas)
    card_x1, card_y1 = int(round(w * 0.058)), int(round(h * 0.110))
    card_x2 = int(round(w * 0.875))
    inner_w = (card_x2 - card_x1) - 80

    pad_top, gap_mid, pad_bot = 28, 20, 32
    if lead_text:
        lines, font, _, step, blk_h = _fit_text_block(
            draw,
            lead_text,
            inner_w,
            116,
            fonts_dir=fonts_dir,
            max_font_size=70,
            min_font_size=36,
            max_lines=2,
            preserve_case=preserve_case,
        )
    else:
        lines, font, step, blk_h = [], None, 0, 0

    pill_h = _measure_highlighter_height(
        draw,
        highlight_text,
        inner_w,
        140,
        fonts_dir=fonts_dir,
        max_font_size=92,
        min_font_size=44,
    )
    card_y2 = card_y1 + pad_top + (blk_h + gap_mid if lead_text else 0) + pill_h + pad_bot
    rad = 38

    draw.rounded_rectangle((card_x1 + 14, card_y1 + 16, card_x2 + 14, card_y2 + 16), radius=rad, fill=_rgba(_NAVY))
    draw.rounded_rectangle((card_x1, card_y1, card_x2, card_y2), radius=rad, fill=_rgba(_CREAM), outline=_rgba(_NAVY), width=9)

    cx = (card_x1 + card_x2) // 2
    cursor_y = card_y1 + pad_top
    if lead_text and font is not None:
        _draw_centered_block(draw, lines, font, step, cx, cursor_y, _rgba(_NAVY))
        cursor_y += blk_h + gap_mid

    _draw_highlighter_block(
        draw,
        cx,
        cursor_y,
        highlight_text,
        accent_hex,
        inner_w,
        140,
        fonts_dir=fonts_dir,
        max_font_size=92,
        min_font_size=44,
    )
    return canvas


def _render_framed_episode_panel(
    raw_illus: Image.Image,
    *,
    w: int,
    h: int,
    lead_text: str,
    highlight_text: str,
    backdrop_hex: str,
    accent_hex: str,
    category_label: str,
    pill_bg_hex: str,
    pill_text_hex: str,
    isotipo_path: Optional[Path],
    fonts_dir: Optional[Path],
    preserve_case: bool,
) -> Image.Image:
    """Graphic-novel / Webtoon rounded episode window over Dot-Grid backdrop in Shorts safe zone."""
    bg_hex = _pick_dark_scrim_hex(backdrop_hex)
    canvas = Image.new("RGBA", (w, h), _rgba(bg_hex))
    canvas = _add_dot_grid(canvas, bg_hex, spacing=44, alpha=24)

    canvas = _draw_top_branding(
        canvas,
        category_label=category_label,
        pill_bg_hex=pill_bg_hex,
        pill_text_hex=pill_text_hex,
        isotipo_path=isotipo_path,
        fonts_dir=fonts_dir,
    )

    draw = ImageDraw.Draw(canvas)
    max_w = int(round(w * 0.86))
    cx = w // 2
    cursor_y = int(round(h * 0.102))

    if lead_text:
        lines, font, _, step, blk_h = _fit_text_block(
            draw,
            lead_text,
            max_w,
            110,
            fonts_dir=fonts_dir,
            max_font_size=76,
            min_font_size=40,
            max_lines=2,
            preserve_case=preserve_case,
        )
        _draw_shadowed_headline(draw, lines, font, step, cx, cursor_y, _CREAM, offset=(5, 7))
        cursor_y += blk_h + 20

    _, pill_h = _draw_highlighter_block(
        draw,
        cx,
        cursor_y,
        highlight_text,
        accent_hex,
        max_w,
        148,
        fonts_dir=fonts_dir,
        max_font_size=90,
        min_font_size=44,
    )

    fx1, fy1 = int(round(w * 0.062)), cursor_y + pill_h + 36
    fx2, fy2 = w - int(round(w * 0.062)), int(round(h * 0.818))
    fw, fh = fx2 - fx1, max(360, fy2 - fy1)
    rad = 42

    art = _cover_crop_resize(raw_illus, fw, fh, y_bias=0.45)
    art_rounded = _rounded_image(art, rad)
    draw.rounded_rectangle((fx1 + 16, fy1 + 18, fx2 + 16, fy1 + fh + 18), radius=rad, fill=_rgba(_NAVY))
    canvas.alpha_composite(art_rounded, (fx1, fy1))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((fx1, fy1, fx2, fy1 + fh), radius=rad, outline=_rgba(_NAVY), width=10)
    return canvas


def render_roleplay_cinematic_thumbnail(
    dest_path: Path,
    brief: Dict[str, Any],
    illustration_path: Optional[Path] = None,
    isotipo_path: Optional[Path] = None,
    fonts_dir: Optional[Path] = None,
    target_size: Tuple[int, int] = EDITORIAL_OUTPUT_SIZE,
) -> Path:
    """Composes a 1080x1920 Cinematic Tactile Storytelling thumbnail for ROLEPLAY."""
    w, h = target_size
    lang_key = str(brief.get("language") or "english").strip().lower()
    layout_mode = normalize_roleplay_layout_mode(str(brief.get("layout_mode") or "cinematic_scrim"))
    headline = str(brief.get("headline") or "DIALOGUE").strip()
    preserve_case = not bool(brief.get("use_uppercase", False))

    bar_bg = str(brief.get("bar_bg_hex") or brief.get("bg_hex") or _NAVY).upper()
    accent_hex = str(brief.get("accent_hex") or _ORANGE).upper()
    pill_bg = str(brief.get("pill_bg_hex") or _CREAM).upper()
    pill_text = str(brief.get("pill_text_hex") or _NAVY).upper()

    category_label = str(
        brief.get("category_label") or resolve_roleplay_category_pill_label(lang_key)
    ).strip().upper()

    if illustration_path is not None and Path(illustration_path).is_file():
        raw_illus = Image.open(str(illustration_path)).convert("RGBA")
    else:
        raw_illus = Image.new("RGBA", (w, h), _rgba(bar_bg))

    lead_text, highlight_text = _resolve_roleplay_headline_parts(headline, brief)

    if layout_mode == "floating_bubble":
        canvas = _render_floating_bubble(
            raw_illus,
            w=w,
            h=h,
            lead_text=lead_text,
            highlight_text=highlight_text,
            accent_hex=accent_hex,
            category_label=category_label,
            pill_bg_hex=pill_bg,
            pill_text_hex=pill_text,
            isotipo_path=isotipo_path,
            fonts_dir=fonts_dir,
            preserve_case=preserve_case,
        )
    elif layout_mode == "tactile_floating_card":
        canvas = _render_tactile_floating_card(
            raw_illus,
            w=w,
            h=h,
            lead_text=lead_text,
            highlight_text=highlight_text,
            accent_hex=accent_hex,
            category_label=category_label,
            pill_bg_hex=pill_bg,
            pill_text_hex=pill_text,
            isotipo_path=isotipo_path,
            fonts_dir=fonts_dir,
            preserve_case=preserve_case,
        )
    elif layout_mode == "framed_episode_panel":
        canvas = _render_framed_episode_panel(
            raw_illus,
            w=w,
            h=h,
            lead_text=lead_text,
            highlight_text=highlight_text,
            backdrop_hex=bar_bg,
            accent_hex=accent_hex,
            category_label=category_label,
            pill_bg_hex=pill_bg,
            pill_text_hex=pill_text,
            isotipo_path=isotipo_path,
            fonts_dir=fonts_dir,
            preserve_case=preserve_case,
        )
    else:
        canvas = _render_cinematic_scrim(
            raw_illus,
            w=w,
            h=h,
            highlight_text=highlight_text,
            lead_text=lead_text,
            scrim_hex=bar_bg,
            accent_hex=accent_hex,
            category_label=category_label,
            pill_bg_hex=pill_bg,
            pill_text_hex=pill_text,
            isotipo_path=isotipo_path,
            fonts_dir=fonts_dir,
            preserve_case=preserve_case,
        )

    canvas = _add_paper_grain(canvas)
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(str(dest), format="PNG")
    return dest
