"""
fun_facts_discovery_brief.py — Illustrated Discovery Design brief generator for FUN_FACTS.

Transforms a FUN_FACTS script (`FACT_DETAILS`, `PILLAR`, `TOPIC`, `hook`, `discovery`) into a
factually accurate visual discovery brief across 8 composition families: 4 pure graphic /
monumental-typography families (`big_fact`, `then_and_now`, `hidden_detail`, `unexpected_link`)
and 4 illustrated Cartoon Knowledge families (`discovery`, `knowledge_collage`, `artifact_focus`,
`cultural_atlas`).
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx
# pyrefly: ignore [missing-import]
from openai import OpenAI

from config.settings import (
    LLM_API_BASE_URL,
    LLM_API_KEY,
    LLM_MODEL_NAME,
    resolve_script_language,
)
from video_creation._F_thumbnail_image_generation.core.editorial_brief import (
    _parse_json_response,
    _strip_emoji_keep_text,
    ensure_high_contrast,
    format_diversity_directive,
    hex_to_rgb,
    split_highlight_headline,
    wcag_contrast_ratio,
)
from video_creation._F_thumbnail_image_generation.core.thumbnail_renderer import (
    clean_thumbnail_title,
)

logger = logging.getLogger("core.fun_facts_discovery_brief")

FUN_FACTS_CATEGORY_LABELS: Dict[str, str] = {
    "english": "FUN FACT",
    "french": "CURIOSITÉ",
    "italian": "CURIOSITÀ",
    "spanish": "CURIOSIDAD",
}

FUN_FACTS_PALETTE: Dict[str, str] = {
    "navy": "#071C40",
    "orange": "#FF7900",
    "cream": "#FFF4E5",
    "discovery_teal": "#168B8A",
    "discovery_gold": "#D4A52E",
    "deep_ocean": "#143D52",
    "parchment": "#EED9A5",
    "sunburst": "#F8C94E",
    "paprika": "#D6573C",
    "aqua_mist": "#B8DDD9",
    "botanical_green": "#C9DDB7",
    "clay_pink": "#E8B6A1",
    "archive_cream": "#E9D4B8",
    "atlas_blue": "#498AC7",
    "dusty_violet": "#847395",
}

GRAPHIC_DISCOVERY_FAMILIES: Tuple[str, ...] = (
    "big_fact",
    "then_and_now",
    "hidden_detail",
    "unexpected_link",
)

ILLUSTRATED_DISCOVERY_FAMILIES: Tuple[str, ...] = (
    "discovery",
    "knowledge_collage",
    "artifact_focus",
    "cultural_atlas",
)

DISCOVERY_FAMILIES: Tuple[str, ...] = GRAPHIC_DISCOVERY_FAMILIES + ILLUSTRATED_DISCOVERY_FAMILIES

ATLAS_LAYOUT_MODE: str = "atlas_split_header"

FUN_FACTS_TEXT_FAMILIES: Tuple[str, ...] = (
    "revelation_hook",
    "specific_question",
    "transformation",
    "cultural_contrast",
    "linguistic_mystery",
    "remarkable_fact",
)

# Dedicated negative prompt for Cartoon Knowledge Illustrations: forbids accidental text, 3D,
# photorealism, chaotic clutter, repetitive museum/chalkboard props, and conversational roleplay framing.
FUN_FACTS_NEGATIVE_PROMPT: str = (
    "text, words, letters, numbers, digits, unintended text, random lettering, typography, font, "
    "percentage, percent sign, readable book text, gibberish letters on pages, "
    "floating alphabet letters, isolated letter, random letters, "
    "caption, subtitle, watermark, logo, signature, chalkboard, blackboard, school classroom, "
    "white border, white background box, framed inset, clipart, icon grid, icon collage, grid of icons, duplicated objects, map labels, floating word, "
    "3d render, cgi, octane render, blender, photorealism, photorealistic, photograph, photography, dslr, "
    "childish clip art, childish proportions, young child, cluttered messy collage, excessive tiny objects, "
    "chaotic infographic text, speech bubble, two people talking across cafe table"
)

_CURATED_DISCOVERY_COLOR_SETS: Tuple[Dict[str, str], ...] = (
    # Deep Ocean & Discovery Teal + Sunburst Gold (e.g. LOST LETTERS)
    {
        "bg_hex": "#143D52",
        "text_hex": "#FFF4E5",
        "accent_hex": "#168B8A",
        "secondary_accent_hex": "#F8C94E",
        "pill_bg_hex": "#FFF4E5",
        "pill_text_hex": "#071C40",
    },
    # Parchment Gold + Navy + Discovery Teal (e.g. SILENT K?)
    {
        "bg_hex": "#EED9A5",
        "text_hex": "#071C40",
        "accent_hex": "#D4A52E",
        "secondary_accent_hex": "#168B8A",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    # Clay Pink + Navy + Discovery Gold (e.g. FROM THIS -> TH)
    {
        "bg_hex": "#E8B6A1",
        "text_hex": "#071C40",
        "accent_hex": "#D6573C",
        "secondary_accent_hex": "#143D52",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    # Sunburst Yellow + Paprika + Navy (e.g. FRENCH 80 = 4 x 20)
    {
        "bg_hex": "#F8C94E",
        "text_hex": "#071C40",
        "accent_hex": "#D6573C",
        "secondary_accent_hex": "#071C40",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    # Rich Discovery Teal (deepened slightly from #168B8A so #FFF4E5 exceeds 4.5:1 WCAG AA)
    {
        "bg_hex": "#127675",
        "text_hex": "#FFF4E5",
        "accent_hex": "#F8C94E",
        "secondary_accent_hex": "#B8DDD9",
        "pill_bg_hex": "#FFF4E5",
        "pill_text_hex": "#071C40",
    },
    # Aqua Mist + Discovery Gold + Navy (e.g. THE STORY BEHIND OK)
    {
        "bg_hex": "#B8DDD9",
        "text_hex": "#071C40",
        "accent_hex": "#D4A52E",
        "secondary_accent_hex": "#143D52",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    # Botanical Green + Discovery Teal + Cream (e.g. THE ORIGIN OF Ñ)
    {
        "bg_hex": "#C9DDB7",
        "text_hex": "#071C40",
        "accent_hex": "#168B8A",
        "secondary_accent_hex": "#FFF4E5",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    # Archive Cream + Navy + Terracotta/Gold (e.g. DICTIONARY ORIGINS)
    {
        "bg_hex": "#E9D4B8",
        "text_hex": "#071C40",
        "accent_hex": "#168B8A",
        "secondary_accent_hex": "#D4A52E",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
)


def resolve_fun_facts_category_pill_label(language: str) -> str:
    """Returns the localized uppercase FUN_FACTS category pill label."""
    lang = (language or "english").strip().lower()
    return FUN_FACTS_CATEGORY_LABELS.get(lang, "FUN FACT")


def extract_fun_facts_thumbnail_headline(state_data: Dict[str, Any]) -> str:
    """Resolves the primary headline for a FUN_FACTS editorial discovery thumbnail.

    Prioritizes explicit `content_metadata.thumbnail_title`, then `script.title`
    (stripped of generic category prefixes), then `topic` / `target_expression`.
    """
    if not isinstance(state_data, dict):
        return "DISCOVERY"

    content_meta = state_data.get("content_metadata")
    if not isinstance(content_meta, dict):
        content_meta = {}

    explicit = content_meta.get("thumbnail_title")
    if explicit and str(explicit).strip():
        return _strip_emoji_keep_text(str(explicit)) or "DISCOVERY"

    script_obj = content_meta.get("script")
    if not isinstance(script_obj, dict) and isinstance(state_data.get("script_text"), str):
        raw = state_data["script_text"].strip()
        if raw.startswith("{"):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    script_obj = parsed
            except Exception:
                pass

    if isinstance(script_obj, dict) and script_obj.get("title"):
        return clean_thumbnail_title(str(script_obj["title"]), strip_prefix=True)

    prompt_params = state_data.get("prompt_params")
    if not isinstance(prompt_params, dict):
        prompt_params = {}
    topic = (
        content_meta.get("topic")
        or content_meta.get("target_expression")
        or prompt_params.get("TOPIC")
        or prompt_params.get("EXPRESSION")
        or ""
    )
    if str(topic).strip():
        return clean_thumbnail_title(str(topic).strip(), strip_prefix=True)

    return "DISCOVERY"


def _extract_fun_facts_fields(script_data: Dict[str, Any]) -> Dict[str, str]:
    meta = script_data.get("content_metadata") if isinstance(script_data.get("content_metadata"), dict) else {}
    params = script_data.get("prompt_params") if isinstance(script_data.get("prompt_params"), dict) else {}
    assets = script_data.get("assets") if isinstance(script_data.get("assets"), dict) else {}
    script_obj = meta.get("script")

    if not isinstance(script_obj, dict) and isinstance(script_data.get("script_text"), str):
        raw = script_data["script_text"].strip()
        if raw.startswith("{"):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    script_obj = parsed
            except Exception:
                script_obj = {}
    if not isinstance(script_obj, dict):
        script_obj = {}

    return {
        "pillar": str(params.get("PILLAR") or meta.get("fun_fact_pillar") or "").strip(),
        "format": str(params.get("FORMAT") or meta.get("fun_fact_format") or "").strip(),
        "topic": str(params.get("TOPIC") or meta.get("topic") or meta.get("target_expression") or "").strip(),
        "fact_details": str(params.get("FACT_DETAILS") or "")[:450].strip(),
        "hook_angle": str(params.get("HOOK_ANGLE") or "")[:240].strip(),
        "hook": str(script_obj.get("hook") or "")[:240].strip(),
        "setup": str(script_obj.get("setup") or "")[:220].strip(),
        "discovery": str(script_obj.get("discovery") or "")[:360].strip(),
        "explanation": str(script_obj.get("explanation") or "")[:240].strip(),
        "world_title": str(assets.get("anchor_world_title") or "").strip(),
    }


def _compose_discovery_comfy_prompt(
    visual_concept: str,
    bg_hex: str,
    composition_family: str,
) -> str:
    """Formats a clean 2D Cartoon Knowledge Illustration prompt for ComfyUI `atlas_split_header`."""
    concept_clean = re.sub(r'["\'`]', "", (visual_concept or "conceptual linguistic discovery artifact")).strip()
    concept_clean = re.sub(
        r"\b(?:filled|covered|printed)\s+with\s+(?:stylized,?\s*|hand-?drawn\s+|written\s+|tiny\s+|neat\s+|countable\s+|italian\s+|french\s+|spanish\s+|english\s+|alphabet\s+)*(?:letters|characters|words|alphabet|text|symbols)[^.;]*",
        "adorned with decorative wordless ink line strokes",
        concept_clean,
        flags=re.IGNORECASE,
    )
    family_hints = {
        "discovery": "expressive central visual discovery concept with atmospheric lighting and focused depth",
        "knowledge_collage": "curated editorial narrative knowledge scene pairing 2 to 3 clean symbolic objects with clear focal hierarchy",
        "artifact_focus": "detailed stylized cultural or historical artifact showcased cleanly as the unmistakable centerpiece",
        "cultural_atlas": "stylized contemporary illustrated celestial/cultural globe with warm hand-crafted landforms and scenic sky backdrop (NO text, NO map labels, NO white box)",
        "big_fact": "dramatic narrative 2D cartoon scene vividly illustrating the historical scale or cultural origin of the fact without any numbers or text",
        "then_and_now": "cohesive symbolic 2D cartoon storytelling scene uniting ancient manuscript or artifact heritage with its modern cultural object (NO split screen)",
        "hidden_detail": "charismatic 2D cartoon scene showcasing the real-world subject or historic object behind the hidden linguistic secret",
        "unexpected_link": "inventive 2D cartoon visual metaphor connecting two symbolic historical objects in one harmonious frame",
    }
    cam_hint = family_hints.get(composition_family, family_hints["discovery"])
    return (
        "Clean modern 2D cartoon knowledge illustration, stylized 2D animation art style, "
        "vibrant flat colors, bold clean outlines, contemporary illustrated editorial discovery artwork. "
        f"Subject: {concept_clean}. Composition: {cam_hint}. "
        f"Full-bleed edge-to-edge 2D cartoon illustration filling the entire frame seamlessly "
        f"with rich atmospheric background harmonized with {bg_hex} "
        "(NO white borders, NO white rectangle box, NO clipart icon grid, NO map labels, NO frame-in-frame). "
        "Center the main hero subject inside the middle-upper vertical band above the bottom margin so its bottom edge stays clear. "
        "Any open book pages, scrolls, or manuscripts must show purely wordless decorative horizontal line strokes with zero letters or characters. "
        "Strict rule: ZERO text, zero letters, zero words, zero numbers, zero digits, zero captions, zero watermarks, no 3D, no photorealism."
    )


def _pick_fun_facts_highlight(headline_top: str) -> str:
    """Picks a punchy 1-2 word suffix for `atlas_split_header` keyword pills."""
    clean = re.sub(r"\s+", " ", (headline_top or "").strip())
    _, hi = split_highlight_headline(clean)
    if len(clean.split()) >= 4 and len(hi.split()) >= 3:
        tokens: List[str] = []
        for tok in clean.split():
            if tokens and re.fullmatch(r"[^\wÀ-ÿ]+", tok):
                tokens[-1] = f"{tokens[-1]} {tok}"
            else:
                tokens.append(tok)
        if tokens and re.search(r"[A-Za-zÀ-ÿ]{3,}", tokens[-1]):
            return tokens[-1]
        if len(tokens) >= 2:
            return " ".join(tokens[-2:])
    return hi


_SPECIAL_SINGLE_CHIPS = {"Ñ", "Þ", "Æ", "¿", "¡"}


def _is_informative_chip(val: str) -> bool:
    clean = (val or "").strip()
    if not clean or len(clean) > 18:
        return False
    if len(clean) == 1 and clean.upper() not in _SPECIAL_SINGLE_CHIPS:
        return False
    return True


def _resolve_specimen_chip(
    fields: Dict[str, str],
    headline_top: str,
    headline_bottom: str,
    hero_symbol: str,
    secondary_symbol: str,
) -> str:
    """Resolves a short, informative, non-redundant factual chip (`<= 18` chars) for `atlas_split_header`."""
    head_low = (headline_top or "").strip().lower()

    for cand in (headline_bottom, secondary_symbol):
        clean = (cand or "").strip()
        if _is_informative_chip(clean) and clean.lower() != head_low:
            # Skip unverified 2-letter invented fragments like 'KH'
            letters_only = re.sub(r"[^A-Za-zÀ-ÿ]", "", clean)
            if len(letters_only) == 2 and not re.search(
                rf"\b{re.escape(clean)}\b",
                f"{fields.get('fact_details', '')} {fields.get('discovery', '')} {fields.get('setup', '')} {fields.get('topic', '')}",
                flags=re.IGNORECASE,
            ):
                continue
            return clean

    silent_corpus = f"{headline_top} {fields.get('topic', '')}".lower()
    if hero_symbol and any(kw in silent_corpus for kw in ("silent", "muda", "muette", "muta", "hidden", "oculta")):
        real_word = _resolve_real_example_word(fields, hero_symbol)
        if _is_informative_chip(real_word) and real_word.lower() != head_low:
            return real_word

    facts_corpus = f"{fields.get('topic', '')} {fields.get('fact_details', '')} {fields.get('discovery', '')}"
    year_match = re.search(r"\b(1[0-9]{3}|20[0-2][0-9])\b", facts_corpus)
    if year_match and year_match.group(1) not in (headline_top or ""):
        return year_match.group(1)

    if _is_informative_chip(hero_symbol) and hero_symbol.strip().lower() not in head_low:
        return hero_symbol.strip()

    return ""


def _normalize_discovery_colors(raw: Dict[str, Optional[str]]) -> Dict[str, str]:
    base = ensure_high_contrast(
        bg_hex=str(raw.get("bg_hex") or "#143D52"),
        text_hex=str(raw.get("text_hex") or "#FFF4E5"),
        accent_hex=str(raw.get("accent_hex") or "#168B8A"),
        pill_bg_hex=raw.get("pill_bg_hex"),
        pill_text_hex=raw.get("pill_text_hex"),
    )
    sec = str(raw.get("secondary_accent_hex") or "#F8C94E").upper()
    if wcag_contrast_ratio(base["bg_hex"], sec) < 1.8:
        sec = base["text_hex"]
    return {
        **base,
        "secondary_accent_hex": sec,
    }


def build_fallback_fun_facts_brief(script_data: Dict[str, Any]) -> Dict[str, Any]:
    """Builds a deterministic, fact-accurate Illustrated Discovery brief without LLM."""
    script_id = str(script_data.get("id") or "EF00").strip().upper()
    lang_key = resolve_script_language(script_data)
    category_label = resolve_fun_facts_category_pill_label(lang_key)
    fields = _extract_fun_facts_fields(script_data)

    meta = script_data.get("content_metadata") if isinstance(script_data.get("content_metadata"), dict) else {}
    has_override = bool(str(meta.get("thumbnail_title") or "").strip())
    headline = extract_fun_facts_thumbnail_headline(script_data)

    digest = hashlib.md5(f"{script_id}:{headline}".encode("utf-8")).digest()
    color_set = _CURATED_DISCOVERY_COLOR_SETS[digest[0] % len(_CURATED_DISCOVERY_COLOR_SETS)]
    palette = _normalize_discovery_colors(color_set)

    combined_facts = f"{headline} {fields['topic']} {fields['fact_details']}"
    combined_low = combined_facts.lower()

    family = ILLUSTRATED_DISCOVERY_FAMILIES[digest[1] % len(ILLUSTRATED_DISCOVERY_FAMILIES)]
    headline_top = headline
    headline_bottom = ""
    hero_symbol = ""
    secondary_symbol = ""
    text_family = "revelation_hook"

    if has_override and ":" in headline:
        left, right = headline.split(":", 1)
        headline_top = left.strip()
        headline_bottom = right.strip()

    # Always detect verified fact anchors (`hero_symbol`, `hidden_detail`, `big_fact`) for chip/prompt accuracy
    num_match = re.search(r"\b(\d{2,4})\b", combined_facts)
    if ("silent" in combined_low or "muda" in combined_low or "muet" in combined_low) and re.search(
        r"\b([A-Za-zÀ-ÿ])\b", headline_top
    ):
        m_let = re.search(r"\b([A-Za-zÀ-ÿ])\b", headline_top)
        family = "hidden_detail"
        hero_symbol = m_let.group(1).upper() if m_let else "K"
        text_family = "specific_question"
    elif num_match and not has_override:
        family = "big_fact"
        hero_symbol = num_match.group(1)
        text_family = "remarkable_fact"
    elif not has_override and fields["pillar"] == "ETYMOLOGY":
        family = "artifact_focus" if digest[2] % 2 == 0 else "knowledge_collage"
        text_family = "linguistic_mystery"

    requires_illus = True
    concept_subject = fields["topic"] or fields["fact_details"] or headline
    visual_concept = f"2D cartoon editorial discovery visual representing: {concept_subject[:180]}"
    if family == "hidden_detail" and hero_symbol and not secondary_symbol:
        secondary_symbol = _resolve_real_example_word(fields, hero_symbol)

    highlight_word = _pick_fun_facts_highlight(headline_top)
    specimen_chip = _resolve_specimen_chip(fields, headline_top, headline_bottom, hero_symbol, secondary_symbol)

    return {
        "style": "tactile_illustrated_discovery",
        "layout_mode": ATLAS_LAYOUT_MODE,
        "language": lang_key,
        "category_label": category_label,
        "composition_family": family,
        "text_family": text_family,
        "headline_top": headline_top,
        "headline_bottom": headline_bottom,
        "highlight_word": highlight_word,
        "specimen_chip": specimen_chip,
        "hero_symbol": hero_symbol,
        "secondary_symbol": secondary_symbol,
        "requires_illustration": requires_illus,
        "visual_concept": visual_concept[:240],
        "illustration_prompt": _compose_discovery_comfy_prompt(visual_concept, palette["bg_hex"], family),
        **palette,
    }


def _build_fun_facts_art_director_messages(
    script_id: str,
    lang_key: str,
    fields: Dict[str, str],
    custom_override: str,
    diversity_context: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, str]]:
    palette_pairs = [
        ("discovery_teal", "#127675"),
        ("parchment", FUN_FACTS_PALETTE["parchment"]),
        ("deep_ocean", FUN_FACTS_PALETTE["deep_ocean"]),
        ("sunburst", FUN_FACTS_PALETTE["sunburst"]),
        ("clay_pink", FUN_FACTS_PALETTE["clay_pink"]),
        ("aqua_mist", FUN_FACTS_PALETTE["aqua_mist"]),
        ("botanical_green", FUN_FACTS_PALETTE["botanical_green"]),
        ("archive_cream", FUN_FACTS_PALETTE["archive_cream"]),
        ("paprika", FUN_FACTS_PALETTE["paprika"]),
        ("atlas_blue", FUN_FACTS_PALETTE["atlas_blue"]),
        ("dusty_violet", FUN_FACTS_PALETTE["dusty_violet"]),
        ("discovery_gold", FUN_FACTS_PALETTE["discovery_gold"]),
        ("navy", FUN_FACTS_PALETTE["navy"]),
    ]
    palette_desc = ", ".join(f"{name}={hx}" for name, hx in palette_pairs)
    graphic_desc = ", ".join(GRAPHIC_DISCOVERY_FAMILIES)
    illus_desc = ", ".join(ILLUSTRATED_DISCOVERY_FAMILIES)
    text_desc = ", ".join(FUN_FACTS_TEXT_FAMILIES)

    system_msg = (
        "You are an Editorial Knowledge Art Director designing LingoVerse FUN FACTS thumbnails.\n"
        "Visual Identity: Tactile Illustrated Discovery (`atlas_split_header`) — punchy split header with highlighted pill "
        "above a rounded 2D cartoon ComfyUI illustration window and an optional concise bottom specimen chip.\n"
        "CRITICAL FACTUAL ACCURACY RULE: Only display numbers, letters, historical symbols, dates, or etymologies "
        "explicitly supported by the provided script facts. NEVER invent facts or use clichés like 'Did you know?'.\n"
        "For silent or hidden letters, ALWAYS use composition_family='hidden_detail', and if you provide "
        "secondary_symbol / specimen_chip use ONLY a real example word verbatim from the script facts (e.g. 'KNIGHT'), NEVER invented phonetic fragments like 'KH'.\n"
        "SELF-EXPLANATORY SPECIMEN CHIP RULE: `headline_bottom` / `secondary_symbol` MUST make immediate sense on its own next to `headline_top` "
        "(e.g., 'KNIGHT' under 'Why is the K silent?', '1754' under '¿Por qué existe el «¿»?', or 'J K W X Y' / 'A – Z' under 'Solo 21 lettere?!'). "
        "NEVER pick an unrelated tangential example word from a loanword list like 'JEANS', 'TAXI', or 'YOGURT' — leave `headline_bottom` and `secondary_symbol` empty '' when unsure.\n"
        "ALL FUN_FACTS thumbnails require a bespoke ComfyUI 2D cartoon illustration (`visual_concept` ALWAYS non-empty, "
        "describing evocative tangible objects/historical scenes with STRICTLY ZERO text, zero letters, zero digits inside the image — "
        "NEVER ask for 'pages filled with letters', 'hand-drawn letters', or readable alphabets inside books).\n"
        "Do NOT default to #071C40; actively rotate rich Discovery backgrounds (discovery_teal=#127675, parchment=#EED9A5, deep_ocean=#143D52, sunburst=#F8C94E, botanical_green=#C9DDB7, aqua_mist=#B8DDD9).\n"
        f"Palette colors: {palette_desc}.\n"
        f"All 8 discovery families: {graphic_desc}, {illus_desc}.\n"
        f"6 text families: {text_desc}.\n"
        "Return ONLY valid JSON with these exact keys:\n"
        "{\n"
        '  "composition_family": "one of the 8 families",\n'
        '  "text_family": "one of the 6 text families",\n'
        '  "headline_top": "2-5 punchy words in channel language",\n'
        '  "highlight_word": "1-2 key words at the end of headline_top to emphasize in tactile pill",\n'
        '  "headline_bottom": "optional self-explanatory anchor <= 16 chars (e.g. KNIGHT, 1754, 4 x 20, J K W X Y) NOT a random loanword like JEANS, or empty string",\n'
        '  "hero_symbol": "optional key number/letter/symbol like 80, Ñ, Þ, K supported by script facts",\n'
        '  "secondary_symbol": "optional self-explanatory anchor verbatim from script facts (e.g. KNIGHT, 1754, J K W X Y); else empty",\n'
        '  "bg_hex": "#HEX from palette",\n'
        '  "text_hex": "#071C40 or #FFF4E5",\n'
        '  "accent_hex": "#HEX accent",\n'
        '  "secondary_accent_hex": "#HEX secondary accent",\n'
        '  "visual_concept": "REQUIRED English description of clean 2D cartoon objects/scene for the artwork window with ZERO text, letters, or numbers"\n'
        "}"
    )

    override_note = (
        f"USER CUSTOM HEADLINE OVERRIDE (MUST USE AS headline_top): {custom_override}\n"
        if custom_override
        else ""
    )
    diversity_note = format_diversity_directive(diversity_context)

    user_msg = (
        f"Script ID: {script_id}\n"
        f"Channel Language: {lang_key}\n"
        f"Pillar: {fields['pillar']}\n"
        f"Topic: {fields['topic']}\n"
        f"{override_note}"
        f"Verified Fact Details: {fields['fact_details']}\n"
        f"Hook: {fields['hook']}\n"
        f"Discovery: {fields['discovery']}\n\n"
        f"{diversity_note}"
        "Design a tactile magazine-poster brief with a rich, concrete 2D cartoon `visual_concept` (zero text in artwork) "
        "and a sharp curiosity-gap headline."
    )
    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg},
    ]


def _resolve_real_example_word(fields: Dict[str, str], hero_symbol: str) -> str:
    """Finds a real unhyphenated example word from verified script facts starting with `hero_symbol`."""
    facts_corpus = (
        f"{fields.get('discovery', '')} {fields.get('setup', '')} {fields.get('explanation', '')} "
        f"{fields.get('fact_details', '')} {fields.get('hook', '')} {fields.get('topic', '')}"
    )
    anchor = re.sub(r"[^A-Za-zÀ-ÿ]", "", hero_symbol or "").lower()
    if anchor:
        candidates = re.findall(
            rf"(?<![-A-Za-zÀ-ÿ])({re.escape(anchor[0])}[A-Za-zÀ-ÿ]{{3,}})(?![-A-Za-zÀ-ÿ])",
            facts_corpus,
            flags=re.IGNORECASE,
        )
        for cand in candidates:
            return cand.upper()
    return ""


def generate_fun_facts_discovery_brief(
    script_data: Dict[str, Any],
    *,
    use_llm: bool = True,
    client: Any = None,
    diversity_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generates a factually accurate Illustrated Discovery Design brief for FUN_FACTS."""
    fallback = build_fallback_fun_facts_brief(script_data)
    if not use_llm:
        return fallback

    script_id = str(script_data.get("id") or "EF00").strip().upper()
    lang_key = resolve_script_language(script_data)
    fields = _extract_fun_facts_fields(script_data)

    meta = script_data.get("content_metadata") if isinstance(script_data.get("content_metadata"), dict) else {}
    custom_override = ""
    if str(meta.get("thumbnail_title") or "").strip():
        custom_override = _strip_emoji_keep_text(str(meta["thumbnail_title"]))

    messages = _build_fun_facts_art_director_messages(
        script_id,
        lang_key,
        fields,
        custom_override,
        diversity_context=diversity_context,
    )

    try:
        llm_client = client or OpenAI(
            base_url=LLM_API_BASE_URL,
            api_key=LLM_API_KEY,
            timeout=httpx.Timeout(120.0, connect=10.0),
        )
        response = llm_client.chat.completions.create(
            model=LLM_MODEL_NAME,
            messages=messages,
            temperature=0.65,
            max_tokens=1024,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        raw_content = response.choices[0].message.content or ""
        parsed = _parse_json_response(raw_content)
        if not parsed:
            logger.warning("[%s] Fun Facts brief LLM returned non-JSON; using fallback.", script_id)
            return fallback
    except Exception as exc:
        logger.warning("[%s] Fun Facts brief LLM error (%s); using fallback.", script_id, exc)
        return fallback

    family = str(parsed.get("composition_family") or fallback["composition_family"]).strip().lower()
    if family not in DISCOVERY_FAMILIES:
        family = fallback["composition_family"]

    txt_family = str(parsed.get("text_family") or fallback["text_family"]).strip().lower()
    if txt_family not in FUN_FACTS_TEXT_FAMILIES:
        txt_family = fallback["text_family"]

    headline_top = custom_override or _strip_emoji_keep_text(str(parsed.get("headline_top") or fallback["headline_top"]))
    if not headline_top:
        headline_top = fallback["headline_top"]

    headline_bottom = "" if custom_override else _strip_emoji_keep_text(str(parsed.get("headline_bottom") or ""))
    if custom_override and ":" in custom_override:
        p1, p2 = custom_override.split(":", 1)
        if p1.strip() and p2.strip():
            headline_top = p1.strip()
            headline_bottom = p2.strip()

    hero_symbol = _strip_emoji_keep_text(str(parsed.get("hero_symbol") or fallback["hero_symbol"]))[:14]
    secondary_symbol = _strip_emoji_keep_text(str(parsed.get("secondary_symbol") or fallback["secondary_symbol"]))[:18]

    # Deterministic factual & family quality guards for silent/hidden letters
    silent_corpus = f"{headline_top} {fields['topic']}".lower()
    if family == "big_fact" and any(
        kw in silent_corpus for kw in ("silent", "muda", "muette", "muta", "hidden", "oculta")
    ):
        family = "hidden_detail"

    if family == "hidden_detail":
        facts_corpus = (
            f"{fields['fact_details']} {fields['discovery']} {fields['explanation']} "
            f"{fields['hook']} {fields['topic']}"
        )
        if not secondary_symbol or (len(secondary_symbol.strip()) == 1 and secondary_symbol.strip().upper() not in _SPECIAL_SINGLE_CHIPS):
            secondary_symbol = _resolve_real_example_word(fields, hero_symbol)
        else:
            sec_clean = re.sub(r"[^A-Za-zÀ-ÿ]", "", secondary_symbol)
            is_standalone = bool(
                sec_clean
                and re.search(rf"\b{re.escape(secondary_symbol.strip())}\b", facts_corpus, flags=re.IGNORECASE)
            )
            if len(sec_clean) <= 2 and not is_standalone:
                secondary_symbol = _resolve_real_example_word(fields, hero_symbol)

    requires_illus = True
    if family in GRAPHIC_DISCOVERY_FAMILIES and not hero_symbol:
        hero_symbol = fallback["hero_symbol"] or headline_top.split()[0]

    palette = _normalize_discovery_colors(
        {
            "bg_hex": parsed.get("bg_hex") or fallback["bg_hex"],
            "text_hex": parsed.get("text_hex") or fallback["text_hex"],
            "accent_hex": parsed.get("accent_hex") or fallback["accent_hex"],
            "secondary_accent_hex": parsed.get("secondary_accent_hex") or fallback["secondary_accent_hex"],
            "pill_bg_hex": fallback["pill_bg_hex"],
            "pill_text_hex": fallback["pill_text_hex"],
        }
    )

    if isinstance(diversity_context, dict) and diversity_context:
        avoid_bgs = {str(c).upper() for c in (diversity_context.get("avoid_bg_colors") or []) if c}
        preferred_cs = diversity_context.get("preferred_color_set")
        if isinstance(preferred_cs, dict) and (
            palette["bg_hex"].upper() in avoid_bgs or palette["bg_hex"].upper() == "#071C40"
        ):
            palette = _normalize_discovery_colors(preferred_cs)

    visual_concept = str(parsed.get("visual_concept") or "").strip()
    if not visual_concept:
        visual_concept = f"2D cartoon editorial discovery visual representing {fields['topic'] or headline_top}"

    default_hi = _pick_fun_facts_highlight(headline_top)
    raw_hi = _strip_emoji_keep_text(str(parsed.get("highlight_word") or "")).strip()
    highlight_word = (
        raw_hi
        if (raw_hi and len(raw_hi) < len(headline_top) and headline_top.lower().endswith(raw_hi.lower()))
        else default_hi
    )
    specimen_chip = _resolve_specimen_chip(fields, headline_top, headline_bottom, hero_symbol, secondary_symbol)

    return {
        "style": "tactile_illustrated_discovery",
        "layout_mode": ATLAS_LAYOUT_MODE,
        "language": lang_key,
        "category_label": resolve_fun_facts_category_pill_label(lang_key),
        "composition_family": family,
        "text_family": txt_family,
        "headline_top": headline_top,
        "headline_bottom": headline_bottom,
        "highlight_word": highlight_word,
        "specimen_chip": specimen_chip,
        "hero_symbol": hero_symbol,
        "secondary_symbol": secondary_symbol,
        "requires_illustration": requires_illus,
        "visual_concept": visual_concept[:240],
        "illustration_prompt": _compose_discovery_comfy_prompt(visual_concept, palette["bg_hex"], family),
        **palette,
    }
