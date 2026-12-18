"""
game_challenge_renderer.py — High-resolution (1080x1920) Pillow compositor for GAME thumbnails.

Implements LingoVerse's Playful Challenge Design across 8 dynamic composition families
(choice, missing_word, versus, spot_the_error, guess_it, match_it, true_or_false, word_puzzle)
using 2x supersampled geometric vector components, bundled commercial-safe Bricolage Grotesque
/ Outfit fonts, localized top-left pill (GAME/JEU/GIOCO/JUEGO), and Tito's official isotipo.
"""

from __future__ import annotations

import logging
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# pyrefly: ignore [missing-import]
from PIL import Image, ImageDraw, ImageFont

from video_creation._F_thumbnail_image_generation.core.editorial_brief import (
    EDITORIAL_OUTPUT_SIZE,
    hex_to_rgb,
    relative_luminance,
    wcag_contrast_ratio,
)
from video_creation._F_thumbnail_image_generation.core.editorial_renderer import (
    _add_dot_grid,
    _add_paper_grain,
    _cover_crop_resize,
    _draw_centered_block,
    _draw_top_branding,
    _fit_text_block,
    _load_font,
    _pick_pill_text_hex,
    _rounded_image,
    format_editorial_display_text,
)
from video_creation._F_thumbnail_image_generation.core.game_challenge_brief import (
    LOCALIZED_MECHANIC_HEADERS,
    LOCALIZED_TRUE_FALSE_OPTIONS,
    resolve_game_category_pill_label,
)

logger = logging.getLogger("core.game_challenge_renderer")

_NAVY_RGBA = (7, 28, 64, 255)
_CREAM_RGBA = (255, 244, 229, 255)


def _rgba(hex_color: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    r, g, b = hex_to_rgb(hex_color)
    return (r, g, b, alpha)


def _draw_tilted_card(
    canvas: Image.Image,
    *,
    center: Tuple[int, int],
    width: int,
    height: int,
    fill_hex: str,
    border_hex: str = "#071C40",
    angle_deg: float = 0.0,
    radius: int = 44,
    border_w: int = 8,
    text: str = "",
    font: Optional[ImageFont.FreeTypeFont] = None,
    text_hex: str = "#071C40",
    fonts_dir: Optional[Path] = None,
) -> Image.Image:
    """Renders an anti-aliased (2x supersampled) rounded card with crisp outline & centered text."""
    ss = 2
    pad = 80
    cw = (width + pad * 2) * ss
    ch = (height + pad * 2) * ss
    layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    x1 = pad * ss
    y1 = pad * ss
    x2 = (pad + width) * ss
    y2 = (pad + height) * ss

    draw.rounded_rectangle(
        (x1, y1, x2, y2),
        radius=radius * ss,
        fill=_rgba(fill_hex),
        outline=_rgba(border_hex),
        width=max(2, border_w * ss),
    )

    if text:
        display = format_editorial_display_text(text)
        # Re-create font scaled for 2x supersampling if supplied, else auto-fit
        pad_x = int(width * 0.10) * ss
        pad_y = int(height * 0.14) * ss
        max_tw = max(40, (width * ss) - 2 * pad_x)
        max_th = max(40, (height * ss) - 2 * pad_y)
        if font is not None and hasattr(font, "path") and hasattr(font, "size"):
            try:
                ss_font = ImageFont.truetype(font.path, int(round(font.size * ss)))
            except Exception:
                ss_font = _fit_text_block(draw, display, max_tw, max_th, fonts_dir=fonts_dir, max_font_size=220, max_lines=2)[1]
            from video_creation._C_image_generation.core.chalkboard_renderer import wrap_words_to_width
            lines, _ = wrap_words_to_width(display, ss_font, max_tw, draw)
            lines = lines or [display]
            step = int(round(ss_font.size * 1.12))
            first_b = draw.textbbox((0, 0), lines[0], font=ss_font)
            last_b = draw.textbbox((0, 0), lines[-1], font=ss_font)
            blk_h = (len(lines) - 1) * step + (last_b[3] - first_b[1])
        else:
            lines, ss_font, _, step, blk_h = _fit_text_block(
                draw, display, max_tw, max_th, fonts_dir=fonts_dir, max_font_size=220, min_font_size=64, max_lines=2
            )
        ty = y1 + (y2 - y1 - blk_h) // 2
        _draw_centered_block(draw, lines, ss_font, step, cw // 2, ty, _rgba(text_hex))

    if abs(angle_deg) > 0.05:
        layer = layer.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=False)

    half_w = cw // (2 * ss)
    half_h = ch // (2 * ss)
    downsampled = layer.resize((half_w * 2, half_h * 2), Image.Resampling.LANCZOS)
    cx, cy = center
    canvas.alpha_composite(downsampled, (cx - half_w, cy - half_h))
    return canvas


def _draw_dashed_rounded_box(
    canvas: Image.Image,
    *,
    center: Tuple[int, int],
    size: Tuple[int, int],
    fill_hex: str,
    border_hex: str = "#071C40",
    radius: int = 56,
    border_w: int = 10,
    symbol: str = "?",
    symbol_hex: str = "#6246EA",
    fonts_dir: Optional[Path] = None,
) -> Image.Image:
    """Draws the Missing-Word dashed mystery card (`[ ? ]`) smoothly at 2x supersampling."""
    ss = 2
    w, h = size
    pad = 24
    cw, ch = (w + pad * 2) * ss, (h + pad * 2) * ss
    layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    x1, y1 = pad * ss, pad * ss
    x2, y2 = (pad + w) * ss, (pad + h) * ss
    rad = radius * ss
    draw.rounded_rectangle((x1, y1, x2, y2), radius=rad, fill=_rgba(fill_hex))

    # Draw dashed perimeter along straight edges & quarter-circle corners
    dash_len = 26 * ss
    gap_len = 18 * ss
    bw = border_w * ss
    bcol = _rgba(border_hex)

    def _draw_dashed_segment(p0: Tuple[float, float], p1: Tuple[float, float]) -> None:
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        dist = math.hypot(dx, dy)
        if dist < 1:
            return
        ux, uy = dx / dist, dy / dist
        pos = 0.0
        while pos < dist:
            end = min(dist, pos + dash_len)
            sx, sy = p0[0] + ux * pos, p0[1] + uy * pos
            ex, ey = p0[0] + ux * end, p0[1] + uy * end
            draw.line([(sx, sy), (ex, ey)], fill=bcol, width=bw)
            pos += dash_len + gap_len

    _draw_dashed_segment((x1 + rad, y1), (x2 - rad, y1))
    _draw_dashed_segment((x2, y1 + rad), (x2, y2 - rad))
    _draw_dashed_segment((x2 - rad, y2), (x1 + rad, y2))
    _draw_dashed_segment((x1, y2 - rad), (x1, y1 + rad))

    # Dashed corner arcs
    corners = [
        (x1 + rad, y1 + rad, 180, 270),
        (x2 - rad, y1 + rad, 270, 360),
        (x2 - rad, y2 - rad, 0, 90),
        (x1 + rad, y2 - rad, 90, 180),
    ]
    for ccx, ccy, a0, a1 in corners:
        for deg in range(a0, a1, 18):
            draw.arc(
                (ccx - rad - bw // 2, ccy - rad - bw // 2, ccx + rad + bw // 2, ccy + rad + bw // 2),
                start=deg,
                end=min(a1, deg + 11),
                fill=bcol,
                width=bw,
            )

    sym_font = _load_font(int(min(w, h) * 0.56) * ss, fonts_dir=fonts_dir)
    sb = draw.textbbox((0, 0), symbol, font=sym_font)
    sx = (cw - (sb[2] - sb[0])) // 2 - sb[0]
    sy = (ch - (sb[3] - sb[1])) // 2 - sb[1]
    draw.text((sx, sy), symbol, font=sym_font, fill=_rgba(symbol_hex))

    down = layer.resize((w + pad * 2, h + pad * 2), Image.Resampling.LANCZOS)
    canvas.alpha_composite(down, (center[0] - (w // 2 + pad), center[1] - (h // 2 + pad)))
    return canvas


def _draw_magnifying_glass(
    canvas: Image.Image,
    *,
    lens_center: Tuple[int, int],
    radius: int = 165,
    stroke_hex: str = "#071C40",
    rim_hex: Optional[str] = None,
) -> Image.Image:
    """Draws a crisp 2x supersampled geometric magnifying glass (supports optional golden 3D rim)."""
    ss = 2
    size = 640
    cw = size * ss
    layer = Image.new("RGBA", (cw, cw), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    lcx, lcy = int(size * 0.42) * ss, int(size * 0.40) * ss
    rad = radius * ss
    stroke = 24 * ss

    ang = math.radians(46)
    hx0 = lcx + math.cos(ang) * (rad - 4)
    hy0 = lcy + math.sin(ang) * (rad - 4)
    hx1 = lcx + math.cos(ang) * (rad + 185 * ss)
    hy1 = lcy + math.sin(ang) * (rad + 185 * ss)
    cap_r = (stroke + 8 * ss) // 2

    if rim_hex:
        ox, oy = 8 * ss, 12 * ss
        draw.line([(hx0 + ox, hy0 + oy), (hx1 + ox, hy1 + oy)], fill=_rgba("#071C40"), width=stroke + 10 * ss)
        draw.ellipse((lcx - rad + ox, lcy - rad + oy, lcx + rad + ox, lcy + rad + oy), outline=_rgba("#071C40"), width=stroke + 10 * ss)
        draw.line([(hx0, hy0), (hx1, hy1)], fill=_rgba(stroke_hex), width=stroke + 8 * ss)
        draw.ellipse((hx1 - cap_r, hy1 - cap_r, hx1 + cap_r, hy1 + cap_r), fill=_rgba(stroke_hex))
        draw.ellipse((lcx - rad, lcy - rad, lcx + rad, lcy + rad), fill=(200, 238, 234, 38))
        draw.ellipse((lcx - rad, lcy - rad, lcx + rad, lcy + rad), outline=_rgba(rim_hex), width=stroke)
        draw.ellipse(
            (lcx - rad - 8 * ss, lcy - rad - 8 * ss, lcx + rad + 8 * ss, lcy + rad + 8 * ss),
            outline=_rgba("#071C40"),
            width=7 * ss,
        )
    else:
        draw.line([(hx0, hy0), (hx1, hy1)], fill=_rgba(stroke_hex), width=stroke + 8 * ss)
        draw.ellipse((hx1 - cap_r, hy1 - cap_r, hx1 + cap_r, hy1 + cap_r), fill=_rgba(stroke_hex))
        draw.ellipse((lcx - rad, lcy - rad, lcx + rad, lcy + rad), fill=(200, 238, 234, 72))
        draw.ellipse((lcx - rad, lcy - rad, lcx + rad, lcy + rad), outline=_rgba(stroke_hex), width=stroke)

    down = layer.resize((size, size), Image.Resampling.LANCZOS)
    paste_x = lens_center[0] - int(size * 0.42)
    paste_y = lens_center[1] - int(size * 0.40)
    canvas.alpha_composite(down, (paste_x, paste_y))
    return canvas


def _add_diagonal_stripes(canvas: Image.Image, bg_hex: str, alpha: int = 16) -> Image.Image:
    """Adds subtle 6% diagonal energy stripes behind `versus` duel blocks."""
    is_dark = relative_luminance(hex_to_rgb(bg_hex)) < 0.25
    if is_dark:
        stripe_hex = "#FFF4E5"
    elif bg_hex.upper() in ("#FFD447", "#F8CF55"):
        stripe_hex = "#FF7900"
    else:
        stripe_hex = "#071C40"
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    col = _rgba(stripe_hex, alpha)
    w, h = canvas.size
    for x in range(-h, w + h, 88):
        draw.line([(x, 0), (x + h, h)], fill=col, width=32)
    return Image.alpha_composite(canvas, overlay)


def _draw_shadowed_headline(
    draw: ImageDraw.ImageDraw,
    lines: List[str],
    font: ImageFont.FreeTypeFont,
    line_step: int,
    center_x: int,
    top_y: int,
    fill_hex: str,
) -> None:
    """Draws bold headline lines, adding a crisp `#071C40` drop shadow on light text."""
    if not lines:
        return
    if relative_luminance(hex_to_rgb(fill_hex)) > 0.35:
        _draw_centered_block(draw, lines, font, line_step, center_x + 5, top_y + 8, _rgba("#071C40", 210))
    _draw_centered_block(draw, lines, font, line_step, center_x, top_y, _rgba(fill_hex))


def _draw_3d_pushable_button(
    draw: ImageDraw.ImageDraw,
    *,
    x: int,
    y: int,
    w: int,
    h: int,
    fill_hex: str,
    text: str,
    font: ImageFont.FreeTypeFont,
    text_hex: str = "#071C40",
    badge_char: Optional[str] = None,
    badge_bg_hex: str = "#FFD447",
    lip_px: int = 20,
    radius: int = 46,
    fonts_dir: Optional[Path] = None,
) -> None:
    """Draws a chunky Duolingo-style 3D pushable button with optional neutral A/B/C badge."""
    draw.rounded_rectangle((x, y + lip_px, x + w, y + h + lip_px), radius=radius, fill=_rgba("#071C40"))
    draw.rounded_rectangle(
        (x, y, x + w, y + h),
        radius=radius,
        fill=_rgba(fill_hex),
        outline=_rgba("#071C40"),
        width=8,
    )
    # Subtle top inner highlight gloss
    draw.line([(x + radius, y + 10), (x + w - radius, y + 10)], fill=_rgba("#FFFFFF", 140), width=5)

    text_cx = x + w // 2
    max_tw = int(w * 0.84)
    if badge_char:
        br = max(36, int(round(h * 0.27)))
        bcx = x + 44 + br
        bcy = y + h // 2
        draw.ellipse((bcx - br, bcy - br + 5, bcx + br, bcy + br + 5), fill=_rgba("#071C40", 75))
        draw.ellipse(
            (bcx - br, bcy - br, bcx + br, bcy + br),
            fill=_rgba(badge_bg_hex),
            outline=_rgba("#071C40"),
            width=6,
        )
        bf = _load_font(int(round(br * 0.96)), fonts_dir=fonts_dir, preferred=("Outfit-Bold.ttf", "BricolageGrotesque-ExtraBold.ttf"))
        bb = draw.textbbox((0, 0), badge_char, font=bf)
        draw.text((bcx - (bb[0] + bb[2]) // 2, bcy - (bb[1] + bb[3]) // 2), badge_char, font=bf, fill=_rgba("#071C40"))
        left_pad = 44 + br * 2 + 24
        text_cx = x + left_pad + (w - left_pad - 36) // 2
        max_tw = max(160, w - left_pad - 44)

    display = format_editorial_display_text(text)
    max_th = int(h * 0.72)
    lines, chosen_font, _, step, blk_h = _fit_text_block(
        draw,
        display,
        max_tw,
        max_th,
        fonts_dir=fonts_dir,
        max_font_size=font.size if hasattr(font, "size") else 72,
        min_font_size=36,
        max_lines=2,
    )
    ty = y + max(0, (h - blk_h) // 2)
    _draw_centered_block(draw, lines, chosen_font, step, text_cx, ty, _rgba(text_hex))


def _draw_3d_block_card(
    draw: ImageDraw.ImageDraw,
    *,
    x: int,
    y: int,
    w: int,
    h: int,
    fill_hex: str,
    text: str,
    font: ImageFont.FreeTypeFont,
    text_hex: str = "#071C40",
    lip_px: int = 22,
    radius: int = 52,
    fonts_dir: Optional[Path] = None,
) -> None:
    """Draws a tactile 3D block card with chunky bottom lip and centered text."""
    _draw_3d_pushable_button(
        draw,
        x=x,
        y=y,
        w=w,
        h=h,
        fill_hex=fill_hex,
        text=text,
        font=font,
        text_hex=text_hex,
        badge_char=None,
        lip_px=lip_px,
        radius=radius,
        fonts_dir=fonts_dir,
    )


def _draw_vs_medallion(
    canvas: Image.Image,
    *,
    center: Tuple[int, int],
    radius: int = 104,
    circle_hex: str = "#FF7900",
    text_hex: str = "#071C40",
    lip_px: int = 16,
    fonts_dir: Optional[Path] = None,
) -> Image.Image:
    ss = 2
    pad = 24
    size = (radius + pad) * 2
    cw = size * ss
    layer = Image.new("RGBA", (cw, cw), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    c = cw // 2
    r = radius * ss
    lip = lip_px * ss
    draw.ellipse((c - r, c - r + lip, c + r, c + r + lip), fill=_rgba("#071C40"))
    draw.ellipse((c - r, c - r, c + r, c + r), fill=_rgba(circle_hex), outline=_rgba("#071C40"), width=10 * ss)

    vs_font = _load_font(int(radius * 0.72) * ss, fonts_dir=fonts_dir)
    vb = draw.textbbox((0, 0), "VS", font=vs_font)
    vx = c - (vb[0] + vb[2]) // 2
    vy = c - (vb[1] + vb[3]) // 2
    draw.text((vx, vy), "VS", font=vs_font, fill=_rgba(text_hex))

    down = layer.resize((size, size), Image.Resampling.LANCZOS)
    canvas.alpha_composite(down, (center[0] - size // 2, center[1] - size // 2))
    return canvas


def _draw_3d_mystery_tile(
    canvas: Image.Image,
    *,
    center: Tuple[int, int],
    size: Tuple[int, int],
    fill_hex: str,
    accent_hex: str,
    lip_px: int = 24,
    radius: int = 60,
    outline_width: int = 10,
    inset_margin: int = 34,
    question_hex: Optional[str] = None,
    fonts_dir: Optional[Path] = None,
) -> Image.Image:
    """Draws a 2x-supersampled NYT Games / Wordle 3D mystery `?` tile with inner dashed inset."""
    ss = 2
    w, h = size
    pad = 32
    cw, ch = (w + pad * 2) * ss, (h + pad * 2) * ss
    layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    x1, y1 = pad * ss, pad * ss
    x2, y2 = (pad + w) * ss, (pad + h) * ss
    rad = radius * ss
    lip = lip_px * ss

    # Hard 3D bottom lip + card body + top highlight
    draw.rounded_rectangle((x1, y1 + lip, x2, y2 + lip), radius=rad, fill=_rgba("#071C40"))
    draw.rounded_rectangle((x1, y1, x2, y2), radius=rad, fill=_rgba(fill_hex), outline=_rgba("#071C40"), width=outline_width * ss)
    draw.line([(x1 + rad, y1 + 10 * ss), (x2 - rad, y1 + 10 * ss)], fill=_rgba("#FFFFFF", 180), width=5 * ss)

    # Inner dashed accent inset (concentric rounded corner arcs + straight edges)
    ix1, iy1 = x1 + inset_margin * ss, y1 + inset_margin * ss
    ix2, iy2 = x2 - inset_margin * ss, y2 - inset_margin * ss
    irad = max(12 * ss, rad - inset_margin * ss)
    dash_len = 24 * ss
    gap_len = 16 * ss
    bw = 6 * ss
    acol = _rgba(accent_hex)
    qcol = _rgba(question_hex) if question_hex else acol

    def _dash(p0: Tuple[float, float], p1: Tuple[float, float]) -> None:
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        dist = math.hypot(dx, dy)
        if dist < 1:
            return
        ux, uy = dx / dist, dy / dist
        pos = 0.0
        while pos < dist:
            end = min(dist, pos + dash_len)
            draw.line([(p0[0] + ux * pos, p0[1] + uy * pos), (p0[0] + ux * end, p0[1] + uy * end)], fill=acol, width=bw)
            pos += dash_len + gap_len

    _dash((ix1 + irad, iy1), (ix2 - irad, iy1))
    _dash((ix2, iy1 + irad), (ix2, iy2 - irad))
    _dash((ix2 - irad, iy2), (ix1 + irad, iy2))
    _dash((ix1, iy2 - irad), (ix1, iy1 + irad))
    for ccx, ccy, a0, a1 in [
        (ix1 + irad, iy1 + irad, 180, 270),
        (ix2 - irad, iy1 + irad, 270, 360),
        (ix2 - irad, iy2 - irad, 0, 90),
        (ix1 + irad, iy2 - irad, 90, 180),
    ]:
        draw.arc((ccx - irad, ccy - irad, ccx + irad, ccy + irad), start=a0 + 12, end=a1 - 12, fill=acol, width=bw)

    sym_font = _load_font(int(min(w, h) * 0.56) * ss, fonts_dir=fonts_dir)
    sb = draw.textbbox((0, 0), "?", font=sym_font)
    draw.text(((cw - (sb[0] + sb[2])) // 2, (ch - (sb[1] + sb[3])) // 2), "?", font=sym_font, fill=qcol)

    down = layer.resize((w + pad * 2, h + pad * 2), Image.Resampling.LANCZOS)
    canvas.alpha_composite(down, (center[0] - (w // 2 + pad), center[1] - (h // 2 + pad)))
    return canvas


def _draw_inline_blank_slot(
    canvas: Image.Image,
    *,
    center: Tuple[int, int],
    size: Tuple[int, int],
    fill_hex: str,
    lip_px: int = 16,
    fonts_dir: Optional[Path] = None,
) -> Image.Image:
    """Draws a horizontal 3D tactile mystery word-slot tile inside a sentence puzzle card."""
    fg_hex = _pick_pill_text_hex(fill_hex)
    return _draw_3d_mystery_tile(
        canvas,
        center=center,
        size=size,
        fill_hex=fill_hex,
        accent_hex=fg_hex,
        question_hex=fg_hex,
        lip_px=lip_px,
        radius=42,
        outline_width=8,
        inset_margin=26,
        fonts_dir=fonts_dir,
    )


def _pick_uniform_card_font(
    options: List[str],
    card_w: int,
    card_h: int,
    fonts_dir: Optional[Path],
    *,
    has_badge: bool = False,
) -> ImageFont.FreeTypeFont:
    """Selects ONE font size that fits every card option so no option visually stands out."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (card_w, card_h)))
    max_tw = int(card_w * (0.64 if has_badge else 0.82))
    max_th = int(card_h * 0.72)
    smallest_size = 132
    chosen_font = _load_font(smallest_size, fonts_dir=fonts_dir)
    for opt in options:
        _, font, sz, _, _ = _fit_text_block(
            tmp, opt, max_tw, max_th, fonts_dir=fonts_dir, max_font_size=128, min_font_size=36, max_lines=2
        )
        if sz < smallest_size:
            smallest_size = sz
            chosen_font = font
    return chosen_font


def render_game_challenge_thumbnail(
    dest_path: Path,
    brief: Dict[str, Any],
    illustration_path: Optional[Path] = None,
    isotipo_path: Optional[Path] = None,
    fonts_dir: Optional[Path] = None,
    target_size: Tuple[int, int] = EDITORIAL_OUTPUT_SIZE,
) -> Path:
    """Composes a 1080x1920 Tactile Playable UI thumbnail for GAME."""
    w, h = target_size
    bg_hex = str(brief.get("bg_hex") or "#6246EA").upper()
    text_hex = str(brief.get("text_hex") or "#FFF4E5").upper()
    accent_hex = str(brief.get("accent_hex") or "#FFD447").upper()
    card_1 = str(brief.get("card_primary_hex") or "#FFD447").upper()
    card_2 = str(brief.get("card_secondary_hex") or "#FFF4E5").upper()
    pill_bg = str(brief.get("pill_bg_hex") or "#FFF4E5").upper()
    pill_text = str(brief.get("pill_text_hex") or "#071C40").upper()
    lang_key = str(brief.get("language") or "english").strip().lower()
    family = str(brief.get("composition_family") or "choice").strip().lower()

    has_illus = illustration_path is not None and Path(illustration_path).is_file()
    raw_illus = Image.open(str(illustration_path)).convert("RGBA") if has_illus else None

    if family != "guess_it" and raw_illus is not None:
        canvas = _cover_crop_resize(raw_illus, w, h, y_bias=0.5)
    else:
        canvas = Image.new("RGBA", (w, h), _rgba(bg_hex))
        if family == "versus":
            canvas = _add_diagonal_stripes(canvas, bg_hex)
        else:
            canvas = _add_dot_grid(canvas, bg_hex)

    category_label = str(
        brief.get("category_label") or resolve_game_category_pill_label(lang_key)
    ).strip().upper()

    canvas = _draw_top_branding(
        canvas,
        category_label=category_label,
        pill_bg_hex=pill_bg,
        pill_text_hex=pill_text,
        isotipo_path=isotipo_path,
        fonts_dir=fonts_dir,
    )

    headline = str(brief.get("prompt_headline") or "").strip()
    options = [str(o).strip() for o in (brief.get("options") or []) if str(o).strip()]
    tricky_sentence = str(brief.get("tricky_sentence") or "").strip()
    puzzle_tiles = [str(t).strip() for t in (brief.get("puzzle_tiles") or []) if str(t).strip()]

    margin_x = int(round(w * 0.08))
    max_w = w - 2 * margin_x
    center_x = w // 2
    draw = ImageDraw.Draw(canvas)

    if family == "versus" and len(options) >= 2:
        card_themes = [
            ("#176B52", "#FFF4E5"),
            ("#FFF4E5", "#071C40"),
            ("#FFD447", "#071C40"),
            ("#FFDFCB", "#071C40"),
            ("#071C40", "#FFF4E5"),
        ]
        avail = [(bg, fg) for bg, fg in card_themes if bg.upper() != bg_hex]
        c1_bg, c1_fg = avail[0]
        c2_bg, c2_fg = avail[1]

        bx = 88
        bw = w - 2 * bx
        bh = 500
        y1, y2 = 300, 900
        shared_font = _pick_uniform_card_font(options[:2], bw, bh, fonts_dir, has_badge=False)

        _draw_3d_block_card(
            draw, x=bx, y=y1, w=bw, h=bh, fill_hex=c1_bg, text=options[0], font=shared_font, text_hex=c1_fg, lip_px=24, radius=52, fonts_dir=fonts_dir
        )
        _draw_3d_block_card(
            draw, x=bx, y=y2, w=bw, h=bh, fill_hex=c2_bg, text=options[1], font=shared_font, text_hex=c2_fg, lip_px=24, radius=52, fonts_dir=fonts_dir
        )

        vs_circle_hex = "#FF7900" if bg_hex != "#FF7900" else accent_hex
        vs_text_hex = _pick_pill_text_hex(vs_circle_hex)
        canvas = _draw_vs_medallion(
            canvas, center=(center_x, 850), radius=104, circle_hex=vs_circle_hex, text_hex=vs_text_hex, lip_px=16, fonts_dir=fonts_dir
        )

    elif family == "missing_word":
        # Unified 3D sentence puzzle card: localized mechanic header + snugly framed Cream card with inline [ ? ] slot
        kicker_txt = LOCALIZED_MECHANIC_HEADERS["missing_word"].get(lang_key, "FILL THE BLANK")
        k_lines, k_font, _, k_step, k_h = _fit_text_block(
            draw, kicker_txt, max_w, 120, fonts_dir=fonts_dir, max_font_size=76, min_font_size=44, max_lines=1
        )
        _draw_shadowed_headline(draw, k_lines, k_font, k_step, center_x, 285, text_hex)

        # Pick a vibrant slot color distinct from BOTH Cream (#FFF4E5) and Navy 3D lip (#071C40)
        slot_fill = "#FFD447"
        for cand_hex in (card_1, accent_hex, "#FFD447", "#6246EA", "#FF7900"):
            cu = str(cand_hex or "").strip().upper()
            if cu and cu not in ("#FFF4E5", "#071C40", bg_hex) and wcag_contrast_ratio("#FFF4E5", cu) >= 1.35:
                slot_fill = cu
                break

        prompt_text = headline or "FILL IN"
        parts = re.split(r"_{2,}", prompt_text, maxsplit=1)
        if len(parts) == 2:
            before = parts[0].strip()
            after = parts[1].strip()
        else:
            before = prompt_text.strip()
            after = ""
        if not before and not after:
            before = "FILL IN"

        card_x = 76
        card_w = w - 2 * card_x
        inner_w = card_w - 112
        card_rad = 58
        card_lip = 26

        if not before and after:
            slot_w, slot_h = 560, 240
            gap = 58
            disp = format_editorial_display_text(after)
            lines_a, font_a, _, step_a, h_a = _fit_text_block(
                draw, disp, inner_w, 460, fonts_dir=fonts_dir, max_font_size=150, min_font_size=56, max_lines=3
            )
            content_h = slot_h + gap + h_a
        elif before and not after:
            slot_w, slot_h = 560, 240
            gap = 58
            disp = format_editorial_display_text(before)
            lines_b, font_b, _, step_b, h_b = _fit_text_block(
                draw, disp, inner_w, 460, fonts_dir=fonts_dir, max_font_size=150, min_font_size=56, max_lines=3
            )
            content_h = h_b + gap + slot_h
        else:
            slot_w, slot_h = 520, 200
            gap = 46
            lines_b, font_b, _, step_b, h_b = _fit_text_block(
                draw, format_editorial_display_text(before), inner_w, 250, fonts_dir=fonts_dir, max_font_size=112, min_font_size=48, max_lines=2
            )
            lines_a, font_a, _, step_a, h_a = _fit_text_block(
                draw, format_editorial_display_text(after), inner_w, 250, fonts_dir=fonts_dir, max_font_size=112, min_font_size=48, max_lines=2
            )
            content_h = h_b + gap + slot_h + gap + h_a

        # Snug card height centered inside the vertical safe window (y=430..1450)
        card_h = max(620, min(980, content_h + 240))
        card_y = 430 + (1020 - card_h) // 2

        draw.rounded_rectangle(
            (card_x, card_y + card_lip, card_x + card_w, card_y + card_h + card_lip),
            radius=card_rad,
            fill=_rgba("#071C40"),
        )
        draw.rounded_rectangle(
            (card_x, card_y, card_x + card_w, card_y + card_h),
            radius=card_rad,
            fill=_rgba("#FFF4E5"),
            outline=_rgba("#071C40"),
            width=10,
        )
        draw.line(
            [(card_x + card_rad, card_y + 14), (card_x + card_w - card_rad, card_y + 14)],
            fill=_rgba("#FFFFFF", 190),
            width=5,
        )

        top_start = card_y + (card_h - content_h) // 2
        if not before and after:
            slot_cy = top_start + slot_h // 2
            text_top = top_start + slot_h + gap
            _draw_centered_block(draw, lines_a, font_a, step_a, center_x, text_top, _rgba("#071C40"))
        elif before and not after:
            slot_cy = top_start + h_b + gap + slot_h // 2
            _draw_centered_block(draw, lines_b, font_b, step_b, center_x, top_start, _rgba("#071C40"))
        else:
            slot_cy = top_start + h_b + gap + slot_h // 2
            after_top = top_start + h_b + gap + slot_h + gap
            _draw_centered_block(draw, lines_b, font_b, step_b, center_x, top_start, _rgba("#071C40"))
            _draw_centered_block(draw, lines_a, font_a, step_a, center_x, after_top, _rgba("#071C40"))

        canvas = _draw_inline_blank_slot(
            canvas, center=(center_x, slot_cy), size=(slot_w, slot_h), fill_hex=slot_fill, lip_px=16, fonts_dir=fonts_dir
        )

    elif family == "spot_the_error":
        header_txt = headline or LOCALIZED_MECHANIC_HEADERS["spot_the_error"].get(lang_key, "SPOT THE ERROR")
        h_lines, h_font, _, h_step, h_h = _fit_text_block(
            draw, header_txt, max_w, 320, fonts_dir=fonts_dir, max_font_size=138, min_font_size=54, max_lines=2
        )
        _draw_shadowed_headline(draw, h_lines, h_font, h_step, center_x, 405 - h_h // 2, text_hex)

        sentence = tricky_sentence or (options[0] if options else "I AM AGREE")
        bx = 84
        bw = w - 2 * bx
        bh = 460
        sent_font = _pick_uniform_card_font([sentence], bw, bh, fonts_dir, has_badge=False)
        _draw_3d_block_card(
            draw,
            x=bx,
            y=660,
            w=bw,
            h=bh,
            fill_hex="#FFF4E5",
            text=sentence,
            font=sent_font,
            text_hex="#071C40",
            lip_px=24,
            radius=52,
            fonts_dir=fonts_dir,
        )
        canvas = _draw_magnifying_glass(
            canvas,
            lens_center=(int(round(w * 0.77)), 1185),
            radius=150,
            stroke_hex="#071C40",
            rim_hex="#FFD447" if bg_hex != "#FFD447" else "#FF7900",
        )

    elif family == "guess_it":
        header_txt = headline or LOCALIZED_MECHANIC_HEADERS["guess_it"].get(lang_key, "GUESS IT")
        h_lines, h_font, _, h_step, h_h = _fit_text_block(
            draw, header_txt, max_w, 280, fonts_dir=fonts_dir, max_font_size=140, min_font_size=54, max_lines=2
        )
        _draw_shadowed_headline(draw, h_lines, h_font, h_step, center_x, 360 - h_h // 2, text_hex)

        if raw_illus is not None:
            cx1, cy1, cw_box, ch_box = 110, 540, w - 220, 800
            draw.rounded_rectangle((cx1, cy1 + 22, cx1 + cw_box, cy1 + ch_box + 22), radius=52, fill=_rgba("#071C40"))
            cropped = _cover_crop_resize(raw_illus, cw_box, ch_box, y_bias=0.45)
            canvas.alpha_composite(_rounded_image(cropped, radius=52), (cx1, cy1))
            draw = ImageDraw.Draw(canvas)
            draw.rounded_rectangle((cx1, cy1, cx1 + cw_box, cy1 + ch_box), radius=52, outline=_rgba("#071C40"), width=10)
        else:
            pts = [
                (center_x, 580),
                (center_x + 280, 745),
                (center_x + 280, 1085),
                (center_x, 1250),
                (center_x - 280, 1085),
                (center_x - 280, 745),
            ]
            draw.polygon([(px, py + 22) for px, py in pts], fill=_rgba("#071C40"))
            draw.polygon(pts, fill=_rgba(card_1), outline=_rgba("#071C40"), width=10)
            q_mid = _load_font(230, fonts_dir=fonts_dir)
            qb = draw.textbbox((0, 0), "?", font=q_mid)
            draw.text((center_x - (qb[0] + qb[2]) // 2, 915 - (qb[1] + qb[3]) // 2), "?", font=q_mid, fill=_rgba("#071C40"))

        q_font = _load_font(168, fonts_dir=fonts_dir)
        qb = draw.textbbox((0, 0), "?", font=q_font)
        _draw_shadowed_headline(draw, ["?"], q_font, 175, center_x, 1455 - (qb[3] - qb[1]) // 2, text_hex)

    elif family == "word_puzzle":
        header_txt = headline or LOCALIZED_MECHANIC_HEADERS["word_puzzle"].get(lang_key, "UNSCRAMBLE")
        h_lines, h_font, _, h_step, h_h = _fit_text_block(
            draw, header_txt, max_w, 250, fonts_dir=fonts_dir, max_font_size=126, min_font_size=50, max_lines=2
        )
        _draw_shadowed_headline(draw, h_lines, h_font, h_step, center_x, 360 - h_h // 2, text_hex)

        tiles = (puzzle_tiles or ["E", "K", "A", "M"])[:6]
        cols = 2 if len(tiles) <= 4 else 3
        rows = math.ceil(len(tiles) / cols)
        tile_sz = 280 if cols == 2 else 235
        gap = 40
        grid_w = cols * tile_sz + (cols - 1) * gap
        grid_h = rows * tile_sz + (rows - 1) * gap
        start_x = center_x - grid_w // 2
        start_y = 920 - grid_h // 2
        tile_font = _load_font(132 if cols == 2 else 112, fonts_dir=fonts_dir)

        for idx, tile in enumerate(tiles):
            r_idx, c_idx = divmod(idx, cols)
            tx = start_x + c_idx * (tile_sz + gap)
            ty = start_y + r_idx * (tile_sz + gap)
            _draw_3d_block_card(
                draw,
                x=tx,
                y=ty,
                w=tile_sz,
                h=tile_sz,
                fill_hex="#FFF4E5" if idx % 2 == 0 else card_1,
                text=tile,
                font=tile_font,
                text_hex="#071C40",
                lip_px=18,
                radius=40,
                fonts_dir=fonts_dir,
            )

        q_font = _load_font(168, fonts_dir=fonts_dir)
        qb = draw.textbbox((0, 0), "?", font=q_font)
        _draw_shadowed_headline(draw, ["?"], q_font, 175, center_x, 1425 - (qb[3] - qb[1]) // 2, text_hex)

    elif family == "match_it" and len(options) >= 4:
        header_txt = headline or LOCALIZED_MECHANIC_HEADERS["match_it"].get(lang_key, "MATCH IT")
        h_lines, h_font, _, h_step, h_h = _fit_text_block(
            draw, header_txt, max_w, 250, fonts_dir=fonts_dir, max_font_size=128, min_font_size=50, max_lines=2
        )
        _draw_shadowed_headline(draw, h_lines, h_font, h_step, center_x, 360 - h_h // 2, text_hex)

        items = options[:4]
        left_items = items[:2]
        right_items = items[2:4]
        box_w, box_h = 370, 220
        shared_font = _pick_uniform_card_font(items, box_w, box_h, fonts_dir, has_badge=False)
        row_ys = (730, 1110)
        distinct_c1 = card_1 if card_1 != card_2 else ("#FFD447" if bg_hex != "#FFD447" else "#C8EEEA")
        for idx, ry in enumerate(row_ys):
            _draw_3d_block_card(
                draw,
                x=88,
                y=ry,
                w=box_w,
                h=box_h,
                fill_hex=distinct_c1,
                text=left_items[idx],
                font=shared_font,
                text_hex="#071C40",
                lip_px=18,
                radius=40,
                fonts_dir=fonts_dir,
            )
            _draw_3d_block_card(
                draw,
                x=w - 88 - box_w,
                y=ry,
                w=box_w,
                h=box_h,
                fill_hex=card_2,
                text=right_items[idx],
                font=shared_font,
                text_hex="#071C40",
                lip_px=18,
                radius=40,
                fonts_dir=fonts_dir,
            )
        dot_col = _rgba(text_hex)
        for ry in row_ys:
            cy_dot = ry + box_h // 2
            draw.ellipse((476, cy_dot - 12, 500, cy_dot + 12), fill=dot_col)
            draw.ellipse((w - 500, cy_dot - 12, w - 476, cy_dot + 12), fill=dot_col)
        q_mid = _load_font(140, fonts_dir=fonts_dir)
        qb = draw.textbbox((0, 0), "?", font=q_mid)
        _draw_shadowed_headline(draw, ["?"], q_mid, 145, center_x, 1030 - (qb[3] - qb[1]) // 2, accent_hex)

    elif family == "true_or_false":
        prompt_text = headline or LOCALIZED_MECHANIC_HEADERS["true_or_false"].get(lang_key, "TRUE OR FALSE?")
        p_lines, p_font, _, p_step, p_h = _fit_text_block(
            draw, prompt_text, max_w, 460, fonts_dir=fonts_dir, max_font_size=126, min_font_size=50, max_lines=3
        )
        _draw_shadowed_headline(draw, p_lines, p_font, p_step, center_x, 540 - p_h // 2, text_hex)

        tf_opts = options[:2] if len(options) >= 2 else LOCALIZED_TRUE_FALSE_OPTIONS.get(lang_key, ["TRUE", "FALSE"])
        card_w, card_h = 430, 340
        shared_font = _pick_uniform_card_font(tf_opts, card_w, card_h, fonts_dir, has_badge=False)
        distinct_c1 = card_1 if card_1 != card_2 else ("#FFD447" if bg_hex != "#FFD447" else "#C8EEEA")
        _draw_3d_block_card(
            draw,
            x=80,
            y=1020,
            w=card_w,
            h=card_h,
            fill_hex=distinct_c1,
            text=tf_opts[0],
            font=shared_font,
            text_hex="#071C40",
            lip_px=24,
            radius=50,
            fonts_dir=fonts_dir,
        )
        _draw_3d_block_card(
            draw,
            x=w - 80 - card_w,
            y=1020,
            w=card_w,
            h=card_h,
            fill_hex=card_2,
            text=tf_opts[1],
            font=shared_font,
            text_hex="#071C40",
            lip_px=24,
            radius=50,
            fonts_dir=fonts_dir,
        )

    else:
        # "choice": bold prompt + 2 or 3 chunky Duolingo 3D pushable buttons with neutral A/B/C badges
        prompt_text = headline or "CHOOSE ONE"
        has_leading_blank = bool(re.match(r"^_{2,}\s*", prompt_text))
        clean_prompt = re.sub(r"^_{2,}\s*", "", prompt_text).strip() or prompt_text

        prompt_center_y = 435
        if has_leading_blank:
            bar_w, bar_h = 260, 56
            px1 = center_x - bar_w // 2
            draw.rounded_rectangle((px1, 235 + 12, px1 + bar_w, 235 + bar_h + 12), radius=20, fill=_rgba("#071C40"))
            draw.rounded_rectangle((px1, 235, px1 + bar_w, 235 + bar_h), radius=20, fill=_rgba("#FFF4E5"), outline=_rgba("#071C40"), width=6)
            prompt_center_y = 445

        p_lines, p_font, _, p_step, p_h = _fit_text_block(
            draw, clean_prompt, max_w, 330, fonts_dir=fonts_dir, max_font_size=128, min_font_size=48, max_lines=3
        )
        _draw_shadowed_headline(draw, p_lines, p_font, p_step, center_x, prompt_center_y - p_h // 2, text_hex)

        cards = (options or ["OPTION A", "OPTION B"])[:3]
        n_cards = len(cards)
        bx = 88
        card_w = w - 2 * bx
        card_h = 270 if n_cards <= 2 else 210
        gap = 64 if n_cards <= 2 else 54
        first_y = 755 if n_cards <= 2 else 685
        badge_letters = ("A", "B", "C")
        badge_tints = ("#FFD447", "#C8EEEA", "#FFD447")
        btn_fill = "#FFF4E5" if bg_hex != "#FFF4E5" else "#F8CF55"

        shared_font = _pick_uniform_card_font(cards, card_w, card_h, fonts_dir, has_badge=True)
        for idx, opt_text in enumerate(cards):
            by = first_y + idx * (card_h + gap)
            _draw_3d_pushable_button(
                draw,
                x=bx,
                y=by,
                w=card_w,
                h=card_h,
                fill_hex=btn_fill,
                text=opt_text,
                font=shared_font,
                text_hex="#071C40",
                badge_char=badge_letters[idx],
                badge_bg_hex=badge_tints[idx],
                lip_px=20,
                radius=46,
                fonts_dir=fonts_dir,
            )

    canvas = _add_paper_grain(canvas)

    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(str(dest), format="PNG")
    return dest
