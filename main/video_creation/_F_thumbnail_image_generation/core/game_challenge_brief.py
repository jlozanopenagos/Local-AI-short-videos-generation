"""
game_challenge_brief.py — Playful Challenge Design brief generator for GAME thumbnails.

Transforms a GAME script (challenge, pressure, archetype, target_expression) into a structured
visual challenge across 8 dynamic families while strictly obeying anti-spoiler rules and
LingoVerse's Game chromatic system.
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
    EDITORIAL_NEGATIVE_PROMPT,
    _compose_comfy_editorial_prompt,
    _parse_json_response,
    _strip_emoji_keep_text,
    ensure_high_contrast,
    format_diversity_directive,
    hex_to_rgb,
    relative_luminance,
    wcag_contrast_ratio,
)
from video_creation._F_thumbnail_image_generation.core.thumbnail_renderer import (
    clean_thumbnail_title,
)

logger = logging.getLogger("core.game_challenge_brief")

GAME_CATEGORY_LABELS: Dict[str, str] = {
    "english": "GAME",
    "french": "JEU",
    "italian": "GIOCO",
    "spanish": "JUEGO",
}

GAME_PALETTE: Dict[str, str] = {
    "navy": "#071C40",
    "orange": "#FF7900",
    "cream": "#FFF4E5",
    "electric_violet": "#6246EA",
    "power_yellow": "#FFD447",
    "electric_blue": "#306BEA",
    "lime": "#BCEB68",
    "coral": "#FF805D",
    "bubblegum": "#FFB8D4",
    "aqua": "#C8EEEA",
    "lavender": "#E5DBF7",
}

GAME_COMPOSITION_FAMILIES: Tuple[str, ...] = (
    "choice",
    "missing_word",
    "versus",
    "spot_the_error",
    "guess_it",
    "match_it",
    "true_or_false",
    "word_puzzle",
)

LOCALIZED_MECHANIC_HEADERS: Dict[str, Dict[str, str]] = {
    "missing_word": {
        "english": "FILL THE BLANK",
        "french": "COMPLÈTE LA PHRASE",
        "italian": "COMPLETA LA FRASE",
        "spanish": "COMPLETA LA FRASE",
    },
    "spot_the_error": {
        "english": "SPOT THE ERROR",
        "french": "TROUVE L'ERREUR",
        "italian": "TROVA L'ERRORE",
        "spanish": "ENCUENTRA EL ERROR",
    },
    "guess_it": {
        "english": "GUESS IT",
        "french": "DEVINE",
        "italian": "INDOVINA",
        "spanish": "ADIVINA",
    },
    "word_puzzle": {
        "english": "UNSCRAMBLE",
        "french": "DÉMÊLE",
        "italian": "RIORDINA",
        "spanish": "ORDENA",
    },
    "match_it": {
        "english": "MATCH IT",
        "french": "ASSOCIE",
        "italian": "ABBINA",
        "spanish": "RELACIONA",
    },
    "true_or_false": {
        "english": "TRUE OR FALSE?",
        "french": "VRAI OU FAUX ?",
        "italian": "VERO O FALSO?",
        "spanish": "¿VERDADERO O FALSO?",
    },
}

LOCALIZED_TRUE_FALSE_OPTIONS: Dict[str, List[str]] = {
    "english": ["TRUE", "FALSE"],
    "french": ["VRAI", "FAUX"],
    "italian": ["VERO", "FALSO"],
    "spanish": ["VERDADERO", "FALSO"],
}

# Curated high-contrast palettes inspired directly by LingoVerse Game Playful Challenge Design
_CURATED_GAME_COLOR_SETS: Tuple[Dict[str, str], ...] = (
    {
        "bg_hex": "#6246EA",
        "text_hex": "#FFF4E5",
        "accent_hex": "#FFD447",
        "card_primary_hex": "#FFD447",
        "card_secondary_hex": "#FFF4E5",
        "pill_bg_hex": "#FFF4E5",
        "pill_text_hex": "#071C40",
    },
    {
        "bg_hex": "#FFD447",
        "text_hex": "#071C40",
        "accent_hex": "#6246EA",
        "card_primary_hex": "#FFF4E5",
        "card_secondary_hex": "#C8EEEA",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    {
        "bg_hex": "#071C40",
        "text_hex": "#FFF4E5",
        "accent_hex": "#FF7900",
        "card_primary_hex": "#FFF4E5",
        "card_secondary_hex": "#FFD447",
        "pill_bg_hex": "#FFF4E5",
        "pill_text_hex": "#071C40",
    },
    {
        "bg_hex": "#BCEB68",
        "text_hex": "#071C40",
        "accent_hex": "#306BEA",
        "card_primary_hex": "#FFF4E5",
        "card_secondary_hex": "#FFD447",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    {
        "bg_hex": "#FFB8D4",
        "text_hex": "#071C40",
        "accent_hex": "#6246EA",
        "card_primary_hex": "#FFF4E5",
        "card_secondary_hex": "#C8EEEA",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    {
        "bg_hex": "#FF805D",
        "text_hex": "#071C40",
        "accent_hex": "#FFD447",
        "card_primary_hex": "#FFF4E5",
        "card_secondary_hex": "#E5DBF7",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
    {
        "bg_hex": "#306BEA",
        "text_hex": "#FFFFFF",
        "accent_hex": "#FFD447",
        "card_primary_hex": "#FFD447",
        "card_secondary_hex": "#FFF4E5",
        "pill_bg_hex": "#FFF4E5",
        "pill_text_hex": "#071C40",
    },
    {
        "bg_hex": "#C8EEEA",
        "text_hex": "#071C40",
        "accent_hex": "#FF7900",
        "card_primary_hex": "#FFF4E5",
        "card_secondary_hex": "#FFD447",
        "pill_bg_hex": "#071C40",
        "pill_text_hex": "#FFF4E5",
    },
)


def resolve_game_category_pill_label(language: str) -> str:
    """Returns the localized uppercase GAME category pill label."""
    lang = (language or "english").strip().lower()
    return GAME_CATEGORY_LABELS.get(lang, "GAME")


def extract_game_thumbnail_headline(state_data: Dict[str, Any]) -> str:
    """Resolves the primary headline / custom override for a GAME thumbnail.

    Priority:
      1. Explicit `content_metadata.thumbnail_title` saved by the user in WebUI (verbatim).
      2. Target linguistic item (`target_expression` / `prompt_params.EXPRESSION` / `topic`)
         cleaned without generic video-type prefixes.
      3. `script.title` as last resort.
    """
    if not isinstance(state_data, dict):
        return "GAME"

    content_meta = state_data.get("content_metadata")
    if not isinstance(content_meta, dict):
        content_meta = {}

    explicit = content_meta.get("thumbnail_title")
    if explicit and str(explicit).strip():
        cleaned = _strip_emoji_keep_text(str(explicit))
        return cleaned or "GAME"

    prompt_params = state_data.get("prompt_params")
    if not isinstance(prompt_params, dict):
        prompt_params = {}

    expr = (
        content_meta.get("target_expression")
        or prompt_params.get("EXPRESSION")
        or content_meta.get("topic")
        or prompt_params.get("TOPIC")
        or ""
    )
    if str(expr).strip():
        return clean_thumbnail_title(str(expr).strip(), strip_prefix=True)

    script_obj = content_meta.get("script")
    if isinstance(script_obj, dict) and script_obj.get("title"):
        return clean_thumbnail_title(str(script_obj["title"]), strip_prefix=True)

    return "CHALLENGE"


def _extract_game_script_fields(script_data: Dict[str, Any]) -> Dict[str, str]:
    content_meta = script_data.get("content_metadata")
    if not isinstance(content_meta, dict):
        content_meta = {}
    prompt_params = script_data.get("prompt_params")
    if not isinstance(prompt_params, dict):
        prompt_params = {}
    script_obj = content_meta.get("script")
    if not isinstance(script_obj, dict):
        script_obj = {}

    if not script_obj and isinstance(script_data.get("script_text"), str):
        raw = script_data["script_text"].strip()
        if raw.startswith("{"):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    script_obj = parsed
            except Exception:
                pass

    archetype = str(
        content_meta.get("game_archetype")
        or prompt_params.get("GAME_ARCHETYPE")
        or prompt_params.get("game_archetype")
        or ""
    ).strip().upper()

    return {
        "archetype": archetype,
        "target_expression": str(
            content_meta.get("target_expression")
            or prompt_params.get("EXPRESSION")
            or content_meta.get("topic")
            or ""
        ).strip(),
        "context": str(prompt_params.get("CONTEXT") or content_meta.get("context") or "").strip(),
        "hook": str(script_obj.get("hook") or "")[:240],
        "challenge": str(script_obj.get("challenge") or content_meta.get("chalkboard_exercise") or "")[:360],
        "pressure": str(script_obj.get("pressure") or "")[:240],
        "answer": str(script_obj.get("answer") or "")[:220],
        "subject": str(prompt_params.get("SUBJECT") or content_meta.get("subcategory") or "")[:120],
    }


_PLACEHOLDER_OPTION_RE = re.compile(
    r"^(?:option|choice|opci[oó]n|opzione|answer|respuesta|r[eé]ponse|risposta)\s*(?:[a-d1-4]|one|two|three)?$",
    flags=re.IGNORECASE,
)


def sanitize_anti_spoiler_options(raw_options: List[str], *, max_items: int = 3) -> List[str]:
    """Cleans option labels so every card carries neutral, equal visual status without spoilers."""
    cleaned: List[str] = []
    seen = set()
    for item in raw_options or []:
        txt = _strip_emoji_keep_text(str(item or ""))
        # Remove option markers ("A:", "B)", "1.", checkmarks, stars) and "Quiz:" prefixes
        txt = re.sub(r"^(?:[A-Da-d1-4]\s*[\)\:\.\-]\s*|[✓✔✕✖✗\*\•]\s*)", "", txt).strip()
        txt = re.sub(r"^(?:quiz|challenge|desaf[ií]o|sfida)\s*[:\-]\s*", "", txt, flags=re.IGNORECASE).strip()
        txt = re.sub(r"\s*[✓✔✕✖✗\*]+$", "", txt).strip()
        if not txt or _PLACEHOLDER_OPTION_RE.fullmatch(txt):
            continue
        has_stress = any(
            not (t.islower() or t.isupper() or (t[0].isupper() and t[1:].islower()))
            for t in re.findall(r"[A-Za-zÀ-ÿ]{2,}", txt)
        )
        dedupe_key = txt if has_stress else txt.lower()
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        # Keep concise for large crisp card typography without cutting mid-word
        if len(txt) > 32:
            cut = txt[:32]
            txt = (cut.rsplit(" ", 1)[0] if " " in cut else cut).rstrip(" ,;:-")
        cleaned.append(txt)
        if len(cleaned) >= max_items:
            break
    return cleaned


def _split_contrast_options(expr: str) -> List[str]:
    """Splits a contrast expression like 'A vs B' or 'A vs B vs C' into clean option labels."""
    raw_expr = str(expr or "").strip()
    if not raw_expr:
        return []
    if not any(tok in raw_expr.lower() for tok in (" vs ", "≠", "!=", " / ")):
        return []
    raw_parts = re.split(r"\s+(?:vs)\s+|\s*(?:≠|!=|/)\s*", raw_expr, flags=re.IGNORECASE)
    trimmed = [
        re.split(r"\s*(?:\?|—|\||-+\s+which\b|\bwhich\s+one\b)", p, maxsplit=1, flags=re.IGNORECASE)[0].strip()
        for p in raw_parts
    ]
    return sanitize_anti_spoiler_options(trimmed, max_items=3)


def _extract_or_pair(text: str) -> List[str]:
    """Extracts concise binary choices from questions like '¿La agua o el agua?' or 'Pair or pear?'."""
    raw = str(text or "").strip()
    if not raw:
        return []
    m = re.match(
        r"^[¿¡«\"'\s]*([A-Za-zÀ-ÿ0-9'\-]+(?:\s+[A-Za-zÀ-ÿ0-9'\-]+){0,2})\s+(?:or|o|ou)\s+([A-Za-zÀ-ÿ0-9'\-]+(?:\s+[A-Za-zÀ-ÿ0-9'\-]+){0,2})[\?\! »\"'\s]*$",
        raw,
        flags=re.IGNORECASE,
    )
    if not m:
        return []
    pair = sanitize_anti_spoiler_options([m.group(1), m.group(2)], max_items=2)
    return pair if len(pair) == 2 else []


def _extract_options_from_script(fields: Dict[str, str]) -> List[str]:
    combined = f"{fields['challenge']}\n{fields['pressure']}"
    # Look for A: ... B: ... C: ... or A) ... B) ... C) ...
    matches = re.findall(
        r"(?:^|[\s\(])([A-Da-d])\s*[\)\:\.]\s*([^\n\.\?!,;]{1,36}?)(?=(?:\s+[A-Da-d]\s*[\)\:\.]|\s+(?:or|o|ou)\s+[A-Da-d]\s*[\)\:\.]|[\.\?!\n]|$))",
        combined,
    )
    if len(matches) >= 2:
        opts = [m[1].strip(" '\"") for m in matches]
        sanitized = sanitize_anti_spoiler_options(opts, max_items=3)
        if len(sanitized) >= 2:
            return sanitized

    contrast_opts = _split_contrast_options(fields["target_expression"])
    if len(contrast_opts) >= 2:
        return contrast_opts

    return []


def _ensure_game_palette_contrast(palette_raw: Dict[str, Optional[str]]) -> Dict[str, str]:
    base = ensure_high_contrast(
        bg_hex=str(palette_raw.get("bg_hex") or "#6246EA"),
        text_hex=str(palette_raw.get("text_hex") or "#FFF4E5"),
        accent_hex=str(palette_raw.get("accent_hex") or "#FFD447"),
        pill_bg_hex=palette_raw.get("pill_bg_hex"),
        pill_text_hex=palette_raw.get("pill_text_hex"),
    )

    bg_norm = base["bg_hex"]
    # Card colors must contrast clearly against background AND remain super legible with navy text
    card_1 = str(palette_raw.get("card_primary_hex") or "#FFD447").upper()
    card_2 = str(palette_raw.get("card_secondary_hex") or "#FFF4E5").upper()

    if card_1 == bg_norm or relative_luminance(hex_to_rgb(card_1)) < 0.30:
        card_1 = "#FFF4E5" if bg_norm != "#FFF4E5" else "#FFD447"
    if card_2 == bg_norm or relative_luminance(hex_to_rgb(card_2)) < 0.30:
        card_2 = "#FFF4E5" if bg_norm != "#FFF4E5" else "#C8EEEA"
    if wcag_contrast_ratio(card_1, "#071C40") < 4.5:
        card_1 = "#FFF4E5"
    if wcag_contrast_ratio(card_2, "#071C40") < 4.5:
        card_2 = "#FFF4E5"

    return {
        **base,
        "card_primary_hex": card_1,
        "card_secondary_hex": card_2,
    }


def _extract_quoted_sentence(text: str) -> str:
    for qm in re.findall(r"['\"“]([^'\"”]{4,44})['\"”]", text or ""):
        cand = qm.strip()
        if len(cand.split()) >= 2:
            return cand
    return ""


def build_fallback_game_brief(script_data: Dict[str, Any]) -> Dict[str, Any]:
    """Builds a deterministic, spoiler-free Playful Challenge Design brief without LLM."""
    script_id = str(script_data.get("id") or "EG00").strip().upper()
    lang_key = resolve_script_language(script_data)
    fields = _extract_game_script_fields(script_data)

    content_meta = script_data.get("content_metadata") if isinstance(script_data, dict) else {}
    has_custom_override = bool(isinstance(content_meta, dict) and str(content_meta.get("thumbnail_title") or "").strip())
    headline = extract_game_thumbnail_headline(script_data)

    digest = hashlib.md5(f"{script_id}:{headline}".encode("utf-8")).digest()
    color_set = _CURATED_GAME_COLOR_SETS[digest[0] % len(_CURATED_GAME_COLOR_SETS)]
    palette = _ensure_game_palette_contrast(color_set)

    extracted_opts = _extract_options_from_script(fields)
    archetype = fields["archetype"]

    # Check if user override uses a 'vs' / '!=' comparison directly
    vs_pair: List[str] = []
    if has_custom_override:
        vs_pair = _split_contrast_options(headline)

    family = "choice"
    prompt_headline = headline
    options: List[str] = []
    tricky_sentence = ""
    puzzle_tiles: List[str] = []
    requires_illus = False
    visual_concept = ""

    contrast_from_expr = _split_contrast_options(fields["target_expression"])
    or_pair = _extract_or_pair(headline) or _extract_or_pair(fields["target_expression"])
    if len(vs_pair) == 2:
        family = "versus"
        options = vs_pair
        prompt_headline = ""
    elif len(vs_pair) >= 3:
        family = "choice"
        options = vs_pair[:3]
        prompt_headline = headline
    elif len(contrast_from_expr) == 2 and (" vs " in fields["target_expression"].lower() or "≠" in fields["target_expression"]):
        family = "versus"
        options = contrast_from_expr
        prompt_headline = ""
    elif len(contrast_from_expr) >= 3:
        family = "choice"
        options = contrast_from_expr[:3]
        prompt_headline = headline
    elif archetype == "SPOT_THE_MISTAKE":
        family = "spot_the_error"
        prompt_headline = headline if has_custom_override else LOCALIZED_MECHANIC_HEADERS["spot_the_error"].get(lang_key, "SPOT THE ERROR")
        tricky_sentence = _extract_quoted_sentence(fields["challenge"]) or fields["target_expression"] or headline
        if len(tricky_sentence) > 38:
            tricky_sentence = tricky_sentence[:37].rstrip()
    elif len(extracted_opts) >= 2:
        family = "choice"
        options = extracted_opts[:3]
        # Prefer compact fill-in-the-blank prompt if context contains "___"
        if not has_custom_override:
            blank_match = re.search(r"([^\.\n]{0,24}___[^\.\n]{0,24})", fields["context"] or fields["challenge"])
            if blank_match:
                prompt_headline = blank_match.group(1).strip(" .,:;'\"")
            else:
                prompt_headline = fields["target_expression"] or headline
    elif "___" in (fields["context"] or fields["challenge"]):
        family = "missing_word"
        blank_clause = (fields["context"] or fields["challenge"]).split("___")[0].strip()
        words = blank_clause.split()
        prompt_headline = headline if has_custom_override else (" ".join(words[-3:]) if words else headline)
    elif len(or_pair) == 2:
        family = "versus"
        options = or_pair
        prompt_headline = ""
    else:
        family = "true_or_false" if not has_custom_override else "missing_word"
        if family == "true_or_false":
            options = list(LOCALIZED_TRUE_FALSE_OPTIONS.get(lang_key, ("TRUE", "FALSE")))
            prompt_headline = headline

    return {
        "style": "playful_challenge_design",
        "language": lang_key,
        "category_label": resolve_game_category_pill_label(lang_key),
        "composition_family": family,
        "prompt_headline": prompt_headline,
        "options": options,
        "tricky_sentence": tricky_sentence,
        "puzzle_tiles": puzzle_tiles,
        "requires_illustration": requires_illus,
        "visual_concept": visual_concept,
        "illustration_prompt": (
            _compose_comfy_editorial_prompt(
                visual_concept=visual_concept,
                bg_hex=palette["bg_hex"],
                accent_hex=palette["accent_hex"],
                headline_zone="split_top_bottom",
            )
            if requires_illus and visual_concept
            else ""
        ),
        **palette,
    }


def _build_game_art_director_messages(
    script_id: str,
    lang_key: str,
    fields: Dict[str, str],
    custom_override: str,
    diversity_context: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, str]]:
    palette_order = (
        "electric_violet",
        "power_yellow",
        "electric_blue",
        "lime",
        "coral",
        "bubblegum",
        "aqua",
        "cream",
        "orange",
        "navy",
    )
    palette_desc = ", ".join(f"{name}={GAME_PALETTE[name]}" for name in palette_order if name in GAME_PALETTE)
    graphic_families_desc = ", ".join(f for f in GAME_COMPOSITION_FAMILIES if f != "guess_it")

    system_msg = (
        "You are an editorial Playful Graphic Designer creating clickable YouTube Shorts thumbnails "
        "for LingoVerse GAME challenges.\n"
        "Identity: Playful Challenge Design — bold modular 3D cards, puzzles, contrasts, high energy on solid dot-grid backgrounds, NEVER a classroom or TV quiz show.\n"
        "CRITICAL ANTI-SPOILER RULE: You are given the script answer ONLY so you NEVER reveal, mark, checkmark, or visually highlight the winning option! "
        "All option cards must look equally tempting.\n"
        "NEVER output generic placeholder options like 'Option 1', 'Option 2', 'Option A', or 'Option B'. Extract the REAL challenge choices verbatim from the script.\n"
        "Do NOT default to #071C40; actively rotate vibrant backgrounds (Electric Violet #6246EA, Power Yellow #FFD447, Electric Blue #306BEA, Lime #BCEB68, Coral #FF805D, Aqua #C8EEEA).\n"
        f"Available palette colors: {palette_desc}.\n"
        f"Active pure-graphic composition families (ALWAYS choose one of these): {graphic_families_desc}.\n"
        "Return ONLY valid JSON with these exact keys:\n"
        "{\n"
        '  "composition_family": "one of the 7 pure-graphic families above",\n'
        '  "prompt_headline": "short challenge headline/hook in the target language (2-5 words, e.g. \'___ A MISTAKE\', \'HIT THE\', \'SPOT THE ERROR\')",\n'
        '  "options": ["Make", "Do"],\n'
        '  "tricky_sentence": "short sentence with the trap ONLY for spot_the_error, else empty",\n'
        '  "puzzle_tiles": ["E", "K", "A", "M"] ,\n'
        '  "bg_hex": "#HEX from palette",\n'
        '  "text_hex": "#071C40 or #FFF4E5 for high contrast",\n'
        '  "accent_hex": "#HEX accent color",\n'
        '  "card_primary_hex": "#HEX card fill (FFD447, FFF4E5, C8EEEA, or E5DBF7)",\n'
        '  "card_secondary_hex": "#FFF4E5 or contrasting light card fill",\n'
        '  "requires_illustration": false,\n'
        '  "visual_concept": ""\n'
        "}\n"
        "Guidance: ALWAYS select from the 7 pure-graphic tactile families (choice, missing_word, versus, spot_the_error, match_it, true_or_false, word_puzzle) "
        "and keep requires_illustration=false and visual_concept='' so GAME maintains its unmistakable 100% crisp 3D graphic card identity."
    )

    override_note = (
        f"USER CUSTOM HEADLINE OVERRIDE (MUST USE FOR prompt_headline unless splitting into versus): {custom_override}\n"
        if custom_override
        else ""
    )
    diversity_note = format_diversity_directive(diversity_context)

    user_msg = (
        f"Script ID: {script_id}\n"
        f"Channel Language: {lang_key}\n"
        f"Game Archetype: {fields['archetype'] or 'QUIZ'}\n"
        f"Target Expression: {fields['target_expression']}\n"
        f"{override_note}"
        f"Challenge Text: {fields['challenge']}\n"
        f"Pressure Line: {fields['pressure']}\n"
        f"Secret Answer (DO NOT REVEAL ON THUMBNAIL!): {fields['answer']}\n\n"
        f"{diversity_note}"
        "Choose the best family from the 7 pure-graphic families matching this real Short's mechanic (requires_illustration=false). Keep all text in the channel's language and <= 24 chars per option card."
    )
    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg},
    ]


def generate_game_challenge_brief(
    script_data: Dict[str, Any],
    *,
    use_llm: bool = True,
    client: Any = None,
    diversity_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generates a validated Playful Challenge Design brief for a GAME script."""
    fallback = build_fallback_game_brief(script_data)
    if not use_llm:
        return fallback

    script_id = str(script_data.get("id") or "EG00").strip().upper()
    lang_key = resolve_script_language(script_data)
    fields = _extract_game_script_fields(script_data)

    content_meta = script_data.get("content_metadata") if isinstance(script_data, dict) else {}
    custom_override = ""
    if isinstance(content_meta, dict) and str(content_meta.get("thumbnail_title") or "").strip():
        custom_override = _strip_emoji_keep_text(str(content_meta["thumbnail_title"]))

    messages = _build_game_art_director_messages(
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
            temperature=0.7,
            max_tokens=1024,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        raw_content = response.choices[0].message.content or ""
        parsed = _parse_json_response(raw_content)
        if not parsed:
            logger.warning("[%s] Game brief LLM returned non-JSON; using fallback.", script_id)
            return fallback
    except Exception as exc:
        logger.warning("[%s] Game brief LLM error (%s); using fallback.", script_id, exc)
        return fallback

    family = str(parsed.get("composition_family") or fallback["composition_family"]).strip().lower()
    if family not in GAME_COMPOSITION_FAMILIES:
        family = fallback["composition_family"]

    prompt_headline = _strip_emoji_keep_text(str(parsed.get("prompt_headline") or fallback["prompt_headline"]))
    if custom_override:
        # Respect explicit user override for main challenge headline (or versus split)
        vs_match = re.split(r"\s+(?:vs|VS)\s+|≠|!=", custom_override, maxsplit=1)
        if len(vs_match) == 2 and all(p.strip() for p in vs_match):
            family = "versus"
            options = sanitize_anti_spoiler_options(vs_match, max_items=2)
            prompt_headline = ""
        else:
            prompt_headline = custom_override
            options = sanitize_anti_spoiler_options(
                [str(x) for x in (parsed.get("options") or fallback["options"])],
                max_items=4 if family == "match_it" else 3,
            )
    else:
        options = sanitize_anti_spoiler_options(
            [str(x) for x in (parsed.get("options") or fallback["options"])],
            max_items=4 if family == "match_it" else 3,
        )

    # Deterministic mechanic guards aligned with the visible challenge text
    headline_low = prompt_headline.lower()
    if "___" in prompt_headline:
        family = "missing_word"
    elif any(
        phrase in headline_low
        for phrase in ("spot the error", "trova l'errore", "trouve l'erreur", "encuentra el error")
    ):
        family = "spot_the_error"

    if isinstance(diversity_context, dict) and diversity_context:
        avoid_fams = set(diversity_context.get("avoid_families") or [])
        if (
            family == "choice"
            and "choice" in avoid_fams
            and len(options) == 2
            and re.search(r"\b(?:or|o|ou|vs)\b", headline_low)
        ):
            family = "versus"

    # Preserve stress-cased / clean binary pairs when rendering as "versus" (e.g. REcord or reCORD?, Tu o Lei al direttore?)
    if family == "versus":
        binary_src = (custom_override or prompt_headline).strip(" ¿?¡!«»\"'")
        binary_m = re.match(
            r"^([^\s,\?\!]+(?:\s+[^\s,\?\!]+)?)\s+(?:or|o|ou|vs|VS)\s+([^\s,\?\!]+(?:\s+[^\s,\?\!]+)?)(?:\s|$)",
            binary_src,
        )
        if binary_m:
            b_left, b_right = binary_m.group(1).strip(), binary_m.group(2).strip()
            # Keep only balanced short pairs when extra trailing words follow the second term
            if len(b_right.split()) > len(b_left.split()) and len(binary_src) > len(f"{b_left} vs {b_right}"):
                b_right = b_right.split()[0]
            if len(b_left.split()) <= 2 and len(b_right.split()) <= 2:
                pair = sanitize_anti_spoiler_options([b_left, b_right], max_items=2)
                if len(pair) == 2:
                    options = pair

    # Never hide a non-contrast question/quote headline inside 'versus' (which omits prompt_headline)
    if (
        family == "versus"
        and prompt_headline
        and not re.search(r"\b(?:vs|or|o|ou)\b|≠|!=", prompt_headline, flags=re.IGNORECASE)
    ):
        family = "choice"

    # Normalize family-specific requirements safely
    if family == "versus" and len(options) < 2:
        if len(fallback["options"]) >= 2:
            options = fallback["options"][:2]
        else:
            family = fallback["composition_family"]
            options = fallback["options"]
    elif family == "true_or_false":
        binary_tokens = {"true", "false", "vrai", "faux", "vero", "falso", "verdadero", "yes", "no", "oui", "non", "sì", "sí"}
        if len(options) < 2:
            options = list(LOCALIZED_TRUE_FALSE_OPTIONS.get(lang_key, ["TRUE", "FALSE"]))
        elif any(len(o) > 10 or o.strip().lower() not in binary_tokens for o in options[:2]):
            # Multi-word phrase explanations render much cleaner in full-width 'choice' 3D buttons
            family = "choice"
    elif family == "choice" and len(options) < 2:
        extracted_real = _extract_options_from_script(fields) or _extract_or_pair(prompt_headline)
        if len(extracted_real) >= 2:
            options = extracted_real[:3]
        elif len(fallback["options"]) >= 2:
            family = fallback["composition_family"] if fallback["composition_family"] in ("choice", "versus", "true_or_false") else "choice"
            options = fallback["options"][:3]
            if family == "versus":
                prompt_headline = ""
        else:
            family = "true_or_false"
            options = list(LOCALIZED_TRUE_FALSE_OPTIONS.get(lang_key, ("TRUE", "FALSE")))

    if family == "match_it" and (len(options) < 4 or any(len(o.strip()) <= 1 for o in options[:4])):
        # Downgrade incomplete match_it (e.g., stray 'A' 4th card) cleanly to choice
        valid_opts = [o for o in options if len(o.strip()) > 1]
        if len(valid_opts) >= 2:
            family = "choice"
            options = valid_opts[:3]
        else:
            family = fallback["composition_family"]
            options = fallback["options"]

    tricky_sentence = _strip_emoji_keep_text(str(parsed.get("tricky_sentence") or fallback["tricky_sentence"]))
    if family == "spot_the_error" and not tricky_sentence:
        tricky_sentence = fields["target_expression"] or prompt_headline

    # Prevent long quiz questions from masquerading as short trap sentences in spot_the_error
    if family == "spot_the_error" and (len(tricky_sentence) > 55 or tricky_sentence.strip().endswith("?")):
        candidate_opts = options if len(options) >= 2 else fallback["options"]
        if len(candidate_opts) >= 2:
            family = "choice"
            options = candidate_opts[:3]
            tricky_sentence = ""

    raw_tiles = parsed.get("puzzle_tiles") or fallback["puzzle_tiles"]
    puzzle_tiles = [
        _strip_emoji_keep_text(str(t)).upper()[:4]
        for t in raw_tiles
        if _strip_emoji_keep_text(str(t))
    ][:6]
    if family == "word_puzzle" and len(puzzle_tiles) < 3:
        letters = [ch for ch in re.sub(r"[^A-Za-zÀ-ÿ]", "", (fields["target_expression"] or "GAME").upper())]
        puzzle_tiles = letters[:6] if len(letters) >= 3 else ["G", "A", "M", "E"]

    palette = _ensure_game_palette_contrast(
        {
            "bg_hex": parsed.get("bg_hex") or fallback["bg_hex"],
            "text_hex": parsed.get("text_hex") or fallback["text_hex"],
            "accent_hex": parsed.get("accent_hex") or fallback["accent_hex"],
            "card_primary_hex": parsed.get("card_primary_hex") or fallback["card_primary_hex"],
            "card_secondary_hex": parsed.get("card_secondary_hex") or fallback["card_secondary_hex"],
            "pill_bg_hex": fallback["pill_bg_hex"],
            "pill_text_hex": fallback["pill_text_hex"],
        }
    )

    if isinstance(diversity_context, dict) and diversity_context:
        avoid_bgs = {str(c).upper() for c in (diversity_context.get("avoid_bg_colors") or []) if c}
        preferred_cs = diversity_context.get("preferred_color_set")
        if isinstance(preferred_cs, dict) and palette["bg_hex"].upper() in avoid_bgs:
            palette = _ensure_game_palette_contrast(preferred_cs)

    visual_concept = str(parsed.get("visual_concept") or "").strip()
    requires_illus = bool(parsed.get("requires_illustration", family == "guess_it"))
    if family != "guess_it":
        requires_illus = False
    elif not requires_illus:
        # Never render an empty double-'?' guess_it hexagon when ComfyUI is disabled; convert to 3D choice buttons
        candidate_opts = options if len(options) >= 2 else (_extract_options_from_script(fields) or fallback["options"])
        if len(candidate_opts) >= 2:
            family = "choice"
            options = candidate_opts[:3]
    if requires_illus and not visual_concept:
        visual_concept = f"minimalist symbolic object clue for '{fields['target_expression'] or prompt_headline}'"

    return {
        "style": "playful_challenge_design",
        "language": lang_key,
        "category_label": resolve_game_category_pill_label(lang_key),
        "composition_family": family,
        "prompt_headline": prompt_headline,
        "options": options,
        "tricky_sentence": tricky_sentence,
        "puzzle_tiles": puzzle_tiles,
        "requires_illustration": requires_illus,
        "visual_concept": visual_concept[:240],
        "illustration_prompt": (
            _compose_comfy_editorial_prompt(
                visual_concept=visual_concept,
                bg_hex=palette["bg_hex"],
                accent_hex=palette["accent_hex"],
                headline_zone="split_top_bottom",
            )
            if requires_illus and visual_concept
            else ""
        ),
        **palette,
    }
