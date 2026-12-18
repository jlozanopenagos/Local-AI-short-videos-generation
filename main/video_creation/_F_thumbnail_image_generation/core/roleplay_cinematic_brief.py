"""
roleplay_cinematic_brief.py — Cinematic Editorial Storytelling brief generator for ROLEPLAY.

Builds an animated-episode poster art brief grounded in the script's real characters, skin tones,
wardrobe (`assets.character_anchors`), and setting (`assets.general_prompt`), paired with a concise
narrative headline or dialogue hook and a fresh cinematic ComfyUI prompt.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

# pyrefly: ignore[missing-import]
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
    split_highlight_headline,
)
from video_creation._F_thumbnail_image_generation.core.thumbnail_renderer import (
    clean_thumbnail_title,
)

logger = logging.getLogger("core.roleplay_cinematic_brief")

ROLEPLAY_CATEGORY_LABELS: Dict[str, str] = {
    "english": "DIALOGUE",
    "french": "DIALOGUE",
    "italian": "DIALOGO",
    "spanish": "DIÁLOGO",
}

ROLEPLAY_PALETTE: Dict[str, str] = {
    "navy": "#071C40",
    "orange": "#FF7900",
    "cream": "#FFF4E5",
    "terracotta": "#C96B50",
    "warm_sand": "#EAC6A5",
    "petrol_teal": "#457D7B",
    "evening_blue": "#273D55",
    "golden_sun": "#F2B84B",
    "vibrant_coral": "#EC705A",
    "adventure_blue": "#498AC7",
    "fresh_green": "#83B86B",
    "dusty_violet": "#847395",
    "sage": "#B8D1C3",
    "soft_coral": "#E9B5A8",
    "golden_hour": "#DCA55A",
}

CINEMATIC_FAMILIES: Tuple[str, ...] = (
    "emotional_close_up",
    "over_the_shoulder",
    "interaction_shot",
    "context_shot",
    "medium_two_shot",
    "object_storytelling",
    "narrative_action",
)

TEXT_FAMILIES: Tuple[str, ...] = (
    "narrative_headline",
    "dialogue_hook",
    "speech_bubble",
    "situational_headline",
    "emotional_hook",
)

LAYOUT_MODES: Tuple[str, ...] = (
    "cinematic_scrim",
    "floating_bubble",
    "tactile_floating_card",
    "framed_episode_panel",
)

_LEGACY_LAYOUT_ALIASES: Dict[str, str] = {
    "bottom_bar": "cinematic_scrim",
    "top_bar": "cinematic_scrim",
    "speech_bubble": "floating_bubble",
}


def normalize_roleplay_layout_mode(raw: str) -> str:
    """Normalizes ROLEPLAY layout mode names and maps retired flat-bar names cleanly."""
    clean = str(raw or "").strip().lower()
    if clean in LAYOUT_MODES:
        return clean
    return _LEGACY_LAYOUT_ALIASES.get(clean, "cinematic_scrim")

# Dedicated ComfyUI negative prompt for cinematic animated poster backgrounds & characters:
# forbids blank voids, text artifacts, 3D, photorealism, childish proportions, dot eyes, and stage curtains.
ROLEPLAY_NEGATIVE_PROMPT: str = (
    "text, words, letters, unintended text, random lettering, caption, subtitle, typography, font, "
    "percentage, percent sign, three people, third person, trio, group of three, duplicate person, twin clone, cloned character, narrator figure, extra child in foreground, younger kid, photobomb, "
    "watermark, logo, signature, speech bubble drawn in image, comic speech bubble, word balloon, dialogue box, caption box, "
    "movie poster title, poster text, subtitle bar, black caption bar, anime subtitles, "
    "split screen, horizontal split, two frames, two panels, comic panels, comic strip, diptych, collage, stacked frames, crowd of people, many people, "
    "3d render, cgi, octane render, blender, photorealism, photorealistic, photograph, photography, real life, dslr, "
    "missing hand, missing arm, deformed hands, extra fingers, "
    "mature adult wrinkles, elderly, young child, toddler, elementary kid, childish proportions, "
    "child, kid, little boy, little girl, preteen, chibi, big head, oversized head, round baby face, squat body, short limbs, "
    "generic casual t-shirt, plain hoodie, dot eyes, minimalist face, featureless face, blank eyes, "
    "bulging eyes, bug eyes, staring unblinking eyes, excessively open rounded eyes, deadpan blank face, "
    "emotionless expression, stiff mannequin pose, gaunt, emaciated, stick-figure proportions, "
    "blank background, empty background, solid color void, theatrical stage, stage curtains, school chalkboard"
)

_CORE_ROLEPLAY_ART_STYLE: str = (
    "Clean modern 2D cartoon narrative illustration, stylized 2D animation art style, "
    "single unified full-bleed 2D cartoon animation frame, clean 2D animated series still, "
    "vibrant flat colors, bold clean outlines, "
    "two 19-20-year-old young adult protagonists in a focused two-character duo composition, "
    "with tall, slender, mature adult proportions, defined jawlines, and long balanced limbs, "
    "expressive stylized cartoon eyes with visible white sclera and expressive gaze matching the scene emotion, "
    "authentic facial emotions, dynamic storytelling poses, rich detailed environmental background "
    "with atmospheric lighting and controlled visual depth, vertical 9:16 mobile framing."
)

_CURATED_ROLEPLAY_ACCENTS: Tuple[str, ...] = (
    "#FF7900",  # Tito Orange
    "#F2B84B",  # Golden Sun
    "#EC705A",  # Vibrant Coral
    "#DCA55A",  # Golden Hour
    "#83B86B",  # Fresh Green
)

# Curated editorial scrim / backdrop & pill accent themes inspired by the 4 Roleplay atmospheres
_CURATED_ROLEPLAY_BAR_THEMES: Tuple[Dict[str, str], ...] = (
    {"bar_bg_hex": "#071C40", "bar_text_hex": "#FFF4E5", "pill_bg_hex": "#FFF4E5", "pill_text_hex": "#071C40", "accent_hex": "#FF7900"},
    {"bar_bg_hex": "#273D55", "bar_text_hex": "#FFF4E5", "pill_bg_hex": "#FFF4E5", "pill_text_hex": "#071C40", "accent_hex": "#F2B84B"},
    {"bar_bg_hex": "#1B2E4B", "bar_text_hex": "#FFF4E5", "pill_bg_hex": "#071C40", "pill_text_hex": "#FFF4E5", "accent_hex": "#EC705A"},
    {"bar_bg_hex": "#233642", "bar_text_hex": "#FFF4E5", "pill_bg_hex": "#FFF4E5", "pill_text_hex": "#071C40", "accent_hex": "#DCA55A"},
    {"bar_bg_hex": "#0F2940", "bar_text_hex": "#FFF4E5", "pill_bg_hex": "#FFF4E5", "pill_text_hex": "#071C40", "accent_hex": "#83B86B"},
    {"bar_bg_hex": "#1C2541", "bar_text_hex": "#FFF4E5", "pill_bg_hex": "#FFF4E5", "pill_text_hex": "#071C40", "accent_hex": "#F2B84B"},
    {"bar_bg_hex": "#19324A", "bar_text_hex": "#FFF4E5", "pill_bg_hex": "#FFF4E5", "pill_text_hex": "#071C40", "accent_hex": "#FF7900"},
)

_CINEMATIC_CAMERA_HINTS: Dict[str, str] = {
    "emotional_close_up": "Dramatic waist-up / close-up cinematic framing capturing intense facial reaction and expressive eyes.",
    "over_the_shoulder": "Cinematic over-the-shoulder perspective framing the conversation partner's reaction in clear focus.",
    "interaction_shot": "Two-character medium interaction shot across a key prop or counter, lively expressive gesture and dynamic tension.",
    "context_shot": "Cinematic wide-medium storytelling shot showcasing both the detailed atmospheric setting and the protagonist's posture.",
    "first_person": "Subtle subjective point-of-view framing drawing the viewer directly into the scene moment.",
    "medium_two_shot": "Seamless single-camera medium two-shot with both characters interacting in the same room depth (single continuous uncropped scene).",
    "split_narrative": "Seamless single-camera medium two-shot with foreground-and-background depth in one continuous uncropped scene.",
    "object_storytelling": "Expressive framing highlighting a key narrative object held or placed at center-foreground while showing character emotion.",
    "narrative_action": "Dynamic energetic motion framing with natural body lean and storytelling momentum.",
}


def resolve_roleplay_category_pill_label(language: str) -> str:
    """Returns the localized visible category label (DIALOGUE / DIALOGO / DIÁLOGO)."""
    lang = (language or "english").strip().lower()
    return ROLEPLAY_CATEGORY_LABELS.get(lang, "DIALOGUE")


def extract_roleplay_thumbnail_headline(state_data: Dict[str, Any]) -> str:
    """Resolves the display headline for a ROLEPLAY cinematic thumbnail.

    Prioritizes explicit `content_metadata.thumbnail_title`, then `script.title`
    (stripped of redundant category prefixes), then `target_expression`.
    """
    if not isinstance(state_data, dict):
        return "DIALOGUE"

    content_meta = state_data.get("content_metadata")
    if not isinstance(content_meta, dict):
        content_meta = {}

    explicit = content_meta.get("thumbnail_title")
    if explicit and str(explicit).strip():
        return _strip_emoji_keep_text(str(explicit)) or "DIALOGUE"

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
    expr = content_meta.get("target_expression") or prompt_params.get("EXPRESSION") or content_meta.get("topic") or ""
    if str(expr).strip():
        return clean_thumbnail_title(str(expr).strip(), strip_prefix=True)

    return "DIALOGUE"


def _clean_prompt_segment(raw_text: str) -> str:
    """Strips embedded negative/NO/NOT parenthetical clauses and redundant generic style suffixes."""
    text = str(raw_text or "").strip()
    if not text:
        return ""
    text = re.sub(r"\([^()]*\b(?:NO|NOT)\b[^()]*\)", "", text, flags=re.IGNORECASE).strip()
    cutoff_markers = (
        "Clean modern 2D cartoon narrative illustration",
        "Polished modern 2D cartoon narrative illustration",
        "Polished modern 2D",
        "FORMAT STAGING:",
    )
    for marker in cutoff_markers:
        if marker in text:
            text = text.split(marker, 1)[0].strip()
    return re.sub(r"\s+", " ", text).strip(" .;,")


def _normalize_speaker_gender(raw: Any) -> str:
    val = str(raw or "").strip().lower()
    if val in ("female", "f", "woman", "girl", "she", "her"):
        return "female"
    if val in ("male", "m", "man", "boy", "he", "him"):
        return "male"
    return ""


def _build_default_teen_desc(role_index: int, gender: str, skin_tone: str) -> str:
    if gender == "female":
        return (
            f"Character {role_index}: 19-20-year-old young adult woman (female) with tall, slender mature "
            f"adult proportions, {skin_tone}, long wavy hair, expressive stylized eyes, "
            "wearing a smart-casual layered outfit."
        )
    return (
        f"Character {role_index}: 19-20-year-old young adult man (male) with tall, slender mature "
        f"adult proportions, {skin_tone}, short textured hair, defined jawline, expressive stylized eyes, "
        "wearing a smart-casual layered jacket and collared shirt."
    )


_AGE_TOKEN = r"(?:ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|1\d)"
_PERSON_MENTION_RE = re.compile(
    rf"\b(?:{_AGE_TOKEN}-year-old|teen(?:age)?\s+(?:boy|girl)|young\s+(?:man|woman)|boy|girl|man|woman|"
    r"teenager|student|protagonist|positioned on the left|stands on the left|on the left,)\b",
    flags=re.IGNORECASE,
)


def _has_person_mentions(text: str) -> bool:
    return bool(text and _PERSON_MENTION_RE.search(text))


def _normalize_character_ages(text: str) -> str:
    """Unifies embedded ages/labels to mature 20-year-old young adult wording used in thumbnails,
    so the same two speakers are never described twice with conflicting ages (which spawns a third person)."""
    out = re.sub(rf"\b{_AGE_TOKEN}-year-old\b", "20-year-old", text, flags=re.IGNORECASE)
    out = re.sub(r"\bteen(?:age)?\s+boy\b", "young adult man", out, flags=re.IGNORECASE)
    out = re.sub(r"\bteen(?:age)?\s+girl\b", "young adult woman", out, flags=re.IGNORECASE)
    out = re.sub(r"\bhigh-school\s+student\b", "young adult", out, flags=re.IGNORECASE)
    return out


def _split_sentences(text: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


def _truncate_at_sentence(text: str, limit: int) -> str:
    """Truncates to `limit` chars without cutting a sentence (and thus a character description) in half."""
    if len(text) <= limit:
        return text
    kept: List[str] = []
    total = 0
    for sent in _split_sentences(text):
        if total + len(sent) + 1 > limit:
            break
        kept.append(sent)
        total += len(sent) + 1
    return " ".join(kept) if kept else text[:limit]


def _strip_character_sentences(text: str) -> str:
    """Keeps only environment sentences (drops any sentence describing people or pronoun actions)."""
    return " ".join(
        s
        for s in _split_sentences(text)
        if not _has_person_mentions(s) and not re.match(r"^(?:he|she|his|her)\b", s, re.IGNORECASE)
    )


def _strip_anchor_pose_and_position(raw_desc: str, limit: int = 520) -> str:
    """Strips stage positions (On the LEFT/RIGHT), standing height/action poses, and cuts cleanly at word boundaries
    so Character Continuity specifies appearance + wardrobe only and never spawns a pose-clone third person."""
    text = _clean_prompt_segment(raw_desc)
    if not text:
        return ""
    text = _normalize_character_ages(text)
    text = re.sub(r"^(?:Character\s+[12]\s*(?:\([^)]*\))?\s*:\s*)+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^(?:On the (?:LEFT|RIGHT)\s*,?\s*)", "", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\bstanding\s+(?:(?:visibly|noticeably)\s+(?:taller|shorter)\s+(?:at\s+)?)?\d'\d+\"\s*(?:\([^)]*\))?\s*,?\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"\bstanding\s+(?:visibly|noticeably)\s+(?:taller|shorter)\s+at\s+[^,—–]+(?:[—–][^—–]+[—–])?\s*,?\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\bstands\s+on\s+the\s+(?:left|right)\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"[—–][^—–]*(?:reaching|eye level|chin)[^—–]*[—–]\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\bmature\s+young-adult\s+proportions\s*,?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(
        r"(?:,\s*|\s+)(?:leans\s+against|(?:he|she)\s+holds\s+(?:his|her)\b).*$",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r",\s+(?:(?:slightly|casually|awkwardly|nervously|eagerly|calmly|playfully)\s+)?"
        r"(?:leaning|attentively|looking|gesturing|offering|hunched|sitting|seated|"
        r"crouched|kneeling|standing|pointing|clutching|smiling|grimacing|wincing)\b.*$",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\s+", " ", text).strip(" .;,")
    text = re.sub(r"\s+,", ",", text)
    if len(text) > limit:
        clipped = text[:limit]
        last_sep = max(clipped.rfind(","), clipped.rfind(" "))
        if last_sep > limit // 2:
            clipped = clipped[:last_sep]
        text = re.sub(r"\b(?:with|and|or|a|an|the)\s*$", "", clipped.strip(" .;,")).strip(" .;,")
    return text


_EXACTLY_TWO_PEOPLE_RULE = (
    "Two-character duo scene featuring only Character 1 and Character 2 together in the frame."
)


def extract_roleplay_visual_continuity(script_data: Dict[str, Any]) -> Dict[str, str]:
    """Extracts background, wardrobe, and character appearance continuity (with explicit gender) from script state."""
    assets = script_data.get("assets") if isinstance(script_data.get("assets"), dict) else {}
    meta = script_data.get("content_metadata") if isinstance(script_data.get("content_metadata"), dict) else {}
    params = script_data.get("prompt_params") if isinstance(script_data.get("prompt_params"), dict) else {}
    anchors = assets.get("character_anchors") if isinstance(assets.get("character_anchors"), dict) else {}
    if not anchors and isinstance(meta.get("character_anchors"), dict):
        anchors = meta.get("character_anchors") or {}

    speakers_gender = meta.get("speakers_gender") if isinstance(meta.get("speakers_gender"), dict) else {}
    g1 = _normalize_speaker_gender(speakers_gender.get("PERSON_ONE"))
    g2 = _normalize_speaker_gender(speakers_gender.get("PERSON_TWO"))
    if not g1 and anchors:
        if anchors.get("p1_is_female") is True or str(anchors.get("gender_word1") or "").lower() in ("girl", "woman"):
            g1 = "female"
        elif anchors.get("p1_is_female") is False or str(anchors.get("gender_word1") or "").lower() in ("boy", "man"):
            g1 = "male"
    if not g2 and anchors:
        if anchors.get("p2_is_female") is True or str(anchors.get("gender_word2") or "").lower() in ("girl", "woman"):
            g2 = "female"
        elif anchors.get("p2_is_female") is False or str(anchors.get("gender_word2") or "").lower() in ("boy", "man"):
            g2 = "male"
    g1 = g1 or "male"
    g2 = g2 or ("female" if g1 == "male" else "male")
    speakers_gender_summary = (
        f"PERSON_ONE={g1} ({'young adult woman' if g1 == 'female' else 'young adult man'}), "
        f"PERSON_TWO={g2} ({'young adult woman' if g2 == 'female' else 'young adult man'})"
    )

    # Background / environment continuity from anchor_world_title + anchor_environment + general_prompt
    gp_clean = _clean_prompt_segment(str(assets.get("general_prompt") or ""))
    env_hint = _clean_prompt_segment(str(meta.get("anchor_environment") or ""))
    world_title = str(assets.get("anchor_world_title") or "").strip()
    scenario = str(params.get("ROLEPLAY_SCENARIO") or params.get("SCENARIO") or meta.get("story_scenario") or "").strip()

    continuity_sum = str(anchors.get("continuity_summary") or "").strip()
    c1 = str(anchors.get("char1_desc") or "").strip()
    c2 = str(anchors.get("char2_desc") or "").strip()
    has_explicit_anchors = bool(c1 or c2 or continuity_sum)
    gp_has_chars = _has_person_mentions(gp_clean)
    env_has_chars = _has_person_mentions(env_hint)
    embedded_chars_src = ""
    if not has_explicit_anchors:
        if gp_has_chars:
            embedded_chars_src = gp_clean
        elif env_has_chars:
            embedded_chars_src = env_hint

    extracted_embedded_pair = False
    if not has_explicit_anchors and embedded_chars_src:
        from video_creation._C_image_generation.visual.common.cast import build_character_cast

        cast = build_character_cast(
            embedded_chars_src,
            speakers_gender=speakers_gender,
            video_type="ROLEPLAY",
        )
        c1_cand = str(cast.char1_desc or "").strip()
        c2_cand = str(cast.char2_desc or "").strip()
        c2_is_real = bool(c2_cand and "realistic late-teen 1:7 head-to-body proportions" not in c2_cand)
        if c1_cand and c2_is_real:
            c1 = c1_cand
            c2 = c2_cand
            extracted_embedded_pair = True

    bg_parts = []
    if world_title:
        bg_parts.append(f"Setting world: {world_title}.")
    if embedded_chars_src and not extracted_embedded_pair:
        # Fallback when both embedded characters live in a single semicolon-joined sentence.
        bg_parts.append(_truncate_at_sentence(_normalize_character_ages(embedded_chars_src), 1500))
    else:
        # Characters come from anchors/cast/defaults: keep ONLY environment sentences so people are never described twice.
        raw_bg = env_hint or gp_clean
        bg_env_only = _strip_character_sentences(raw_bg)
        if bg_env_only:
            bg_parts.append(_truncate_at_sentence(bg_env_only, 420))
    background_continuity = " ".join(p for p in bg_parts if p).strip()
    gp_has_chars = bool(embedded_chars_src) and not extracted_embedded_pair

    # Character continuity from character_anchors, embedded general_prompt characters, or speakers_gender fallback
    char_parts: List[str] = []
    if c1 or c2:
        if c1:
            clean_c1 = _strip_anchor_pose_and_position(c1, limit=520)
            if clean_c1:
                char_parts.append(f"Character 1: {clean_c1}.")
        if c2:
            clean_c2 = _strip_anchor_pose_and_position(c2, limit=520)
            if clean_c2:
                char_parts.append(f"Character 2: {clean_c2}.")
    elif continuity_sum:
        char_parts.append(_strip_anchor_pose_and_position(continuity_sum, limit=760))
    elif gp_has_chars:
        g1_lbl = "female young adult woman" if g1 == "female" else "male young adult man"
        g2_lbl = "female young adult woman" if g2 == "female" else "male young adult man"
        char_parts.append(
            f"Preserve exact character appearances and outfits described in the setting below "
            f"(Character 1: {g1_lbl}; Character 2: {g2_lbl}), "
            "keeping tall, slender 19-20-year-old mature adult proportions."
        )
    else:
        script_id = str(script_data.get("id") or "ER00").strip().upper()
        skin_pairs = (
            ("warm olive skin", "fair peach skin"),
            ("warm tan skin", "fair porcelain skin"),
            ("rich warm brown skin", "warm olive skin"),
        )
        idx = hashlib.md5(script_id.encode("utf-8")).digest()[0] % len(skin_pairs)
        skin1, skin2 = skin_pairs[idx]
        char_parts.append(_build_default_teen_desc(1, g1, skin1))
        char_parts.append(_build_default_teen_desc(2, g2, skin2))

    char_parts.append(_EXACTLY_TWO_PEOPLE_RULE)
    character_continuity = " ".join(char_parts).strip()

    return {
        "background_continuity": background_continuity,
        "character_continuity": character_continuity,
        "speakers_gender_summary": speakers_gender_summary,
        "scenario": scenario,
    }


_EMOTION_TRANSLATIONS: Dict[str, str] = {
    "preoccupato": "anxious worried",
    "ansioso": "anxious tense",
    "scherzoso": "playful teasing",
    "asombrado": "wide-eyed amazed",
    "aterrado": "terrified wide-eyed",
    "atónito": "stunned open-mouthed",
    "baffled": "baffled bewildered",
    "bromeando": "playful teasing",
    "calm": "calm composed",
    "calme": "calm composed",
    "chiaro": "earnest explaining",
    "chuckling": "amused chuckling",
    "confident": "confident bold",
    "confrontativo": "skeptical confrontational",
    "confundido": "puzzled frowning",
    "confuso": "puzzled frowning",
    "curieux": "curious intrigued",
    "deadpan": "deadpan unimpressed with a raised eyebrow",
    "desconcertado": "bewildered wide-eyed",
    "determined": "determined focused",
    "divertido": "amused grinning",
    "divertito": "amused grinning",
    "enthousiaste": "eager enthusiastic",
    "entusiasta": "eager enthusiastic",
    "épuisé": "exhausted drained",
    "exasperated": "exasperated throwing hands up",
    "excited": "excited animated",
    "fier": "comically proud chest puffed",
    "fiero": "comically proud chest puffed",
    "frustrado": "frustrated exasperated",
    "frustré": "frustrated exasperated",
    "grimaçant": "wincing grimacing",
    "agobiado": "overwhelmed stressed",
    "hambriento": "eager hungry",
    "intrigado": "intrigued squinting",
    "médusé": "stunned speechless",
    "moqueur": "mocking smug eyebrow raised",
    "nervous": "nervous uneasy",
    "ottimista": "upbeat encouraging",
    "panicked": "panicked wide-eyed",
    "perplexe": "perplexed frowning",
    "proud": "comically proud",
    "relieved": "relieved exhaling",
    "serio": "deadpan serious",
    "shocked": "shocked open-mouthed",
    "skeptical": "skeptical dubious eyebrow raised",
    "smirking": "smirking sideways",
    "sonriendo": "warmly smiling",
    "souriant": "smiling knowingly",
    "stressato": "stressed tense",
    "stressed": "stressed tense",
    "surpris": "surprised eyes wide",
    "triste": "downcast glum",
}


def _normalize_emotion_cue(raw_tag: str) -> str:
    clean = re.sub(r"\s+", " ", str(raw_tag or "").strip()).strip(" .,:;!")
    if not clean or len(clean.split()) > 3:
        return ""
    low = clean.lower()
    if low in _EMOTION_TRANSLATIONS:
        return _EMOTION_TRANSLATIONS[low]
    return clean.lower()


def _extract_script_emotions(dialogue: Dict[str, str]) -> Dict[str, str]:
    """Extracts Character 1 and Character 2 visual emotion cues from dialogue_part_1/dialogue_part_2."""
    text = f"{dialogue.get('p1', '')}\n{dialogue.get('p2', '')}"
    p1_tags = re.findall(r"PERSON_ONE\s*\(([^)]+)\)", text)
    p2_tags = re.findall(r"PERSON_TWO\s*\(([^)]+)\)", text)
    e1 = next((cue for t in p1_tags if (cue := _normalize_emotion_cue(t))), "")
    e2 = next((cue for t in p2_tags if (cue := _normalize_emotion_cue(t))), "")
    parts = []
    if e1:
        parts.append(f"Character 1 ({e1})")
    if e2:
        parts.append(f"Character 2 ({e2})")
    return {
        "c1_emotion": e1,
        "c2_emotion": e2,
        "summary": ", ".join(parts),
    }


def _extract_dialogue_lines(script_data: Dict[str, Any]) -> Dict[str, str]:
    meta = script_data.get("content_metadata") if isinstance(script_data.get("content_metadata"), dict) else {}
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
        "hook": str(script_obj.get("hook") or "")[:220],
        "p1": str(script_obj.get("dialogue_part_1") or "")[:260],
        "p2": str(script_obj.get("dialogue_part_2") or "")[:260],
        "p3": str(script_obj.get("dialogue_part_3") or "")[:260],
        "payoff": str(script_obj.get("payoff") or "")[:200],
    }


def _sanitize_roleplay_moment(raw_moment: str) -> str:
    """Strips quoted dialogue, script directions, and spoken-line clauses so ComfyUI never paints speech bubbles or captions."""
    cleaned = str(raw_moment or "").strip()
    if not cleaned:
        return ""
    cleaned = re.sub(r"\b(?:Mandatory|NOTE)\s*:.*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bPERSON_(?:ONE|TWO)\b\s*(?:\([^)]*\))?\s*:?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'["“”«»][^"“”«»]{1,240}["“”«»]', "", cleaned)
    cleaned = re.sub(r"(?<!\w)'(?:[^']|(?<=\w)'(?=\w)){3,240}'(?!\w)", "", cleaned)
    cleaned = re.sub(r"(?<!\w)'(?:[^']|(?<=\w)'(?=\w)){3,}$", "", cleaned)
    cleaned = re.sub(
        r"\b(?:saying|says|asks|asking|shouting|shouts|replies|replying|yells|yelling|whispers|exclaims|declares|diciendo|preguntando)\s+[^.;!]*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\ben\s+riant\s*:\s*[^.;!]*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"\b(?:slumped(?:\s+over)?|collapsed|lying|fainted)\s+on\s+the\s+[^,.;]{0,35}(?:floor|mat|ground)\b",
        "swaying unsteadily while pressing one hand to their forehead",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.;:-")
    return cleaned


def compose_roleplay_comfy_prompt(
    *,
    cinematic_family: str,
    layout_mode: str,
    moment_description: str,
    background_continuity: str,
    character_continuity: str,
    framing_direction: str = "",
) -> str:
    """Composes the modular 4-part ComfyUI poster prompt preserving characters and setting."""
    cam_hint = framing_direction.strip() or _CINEMATIC_CAMERA_HINTS.get(
        cinematic_family, _CINEMATIC_CAMERA_HINTS["interaction_shot"]
    )
    norm_layout = normalize_roleplay_layout_mode(layout_mode)
    if norm_layout == "cinematic_scrim":
        safe_zone_hint = (
            "Keep main expressive faces, eyes, and upper bodies cleanly in the upper-middle frame, "
            "with calmer foreground props, tables, or clothing in the lower third "
            "so a subtle lower title overlay never covers any face."
        )
    elif norm_layout in ("floating_bubble", "tactile_floating_card"):
        safe_zone_hint = (
            "Frame expressive faces and actions cleanly in the middle-to-lower zone, "
            "leaving uncluttered wall, ceiling, or sky headroom across the upper third for a floating title."
        )
    else:
        safe_zone_hint = (
            "Frame expressive faces and story action cleanly centered so heads are never cropped."
        )

    pure_visual_moment = _sanitize_roleplay_moment(moment_description)
    pure_bg = _sanitize_roleplay_moment(background_continuity)
    parts = [
        _CORE_ROLEPLAY_ART_STYLE,
        f"Setting & Background Continuity: {pure_bg}" if pure_bg else "",
        f"Character Continuity: {character_continuity}" if character_continuity else "",
        f"Action (between Character 1 and Character 2 only, no spoken words): {pure_visual_moment}." if pure_visual_moment else "",
        f"Thumbnail Art Direction: {cam_hint} {safe_zone_hint}",
        "Single continuous edge-to-edge text-free 2D animation frame.",
    ]
    return " ".join(p for p in parts if p).strip()


def build_fallback_roleplay_brief(script_data: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic, continuity-preserving Cinematic Editorial Storytelling brief without LLM."""
    script_id = str(script_data.get("id") or "ER00").strip().upper()
    lang_key = resolve_script_language(script_data)
    category_label = resolve_roleplay_category_pill_label(lang_key)
    headline = extract_roleplay_thumbnail_headline(script_data)
    continuity = extract_roleplay_visual_continuity(script_data)
    dialogue = _extract_dialogue_lines(script_data)
    emotions = _extract_script_emotions(dialogue)

    meta = script_data.get("content_metadata") if isinstance(script_data.get("content_metadata"), dict) else {}
    has_override = bool(str(meta.get("thumbnail_title") or "").strip())

    digest = hashlib.md5(f"{script_id}:{headline}".encode("utf-8")).digest()
    family = CINEMATIC_FAMILIES[digest[0] % len(CINEMATIC_FAMILIES)]
    theme = _CURATED_ROLEPLAY_BAR_THEMES[digest[1] % len(_CURATED_ROLEPLAY_BAR_THEMES)]

    layout_mode = "cinematic_scrim"
    words = headline.split()
    text_family = "dialogue_hook" if ("?" in headline or "!" in headline or len(words) <= 4) else "narrative_headline"
    use_uppercase = False
    _, highlight_word = split_highlight_headline(headline)

    palette = ensure_high_contrast(
        bg_hex=theme["bar_bg_hex"],
        text_hex=theme["bar_text_hex"],
        accent_hex=theme.get("accent_hex") or _CURATED_ROLEPLAY_ACCENTS[digest[2] % len(_CURATED_ROLEPLAY_ACCENTS)],
        pill_bg_hex=theme["pill_bg_hex"],
        pill_text_hex=theme["pill_text_hex"],
    )

    raw_moment = (
        continuity["scenario"]
        or dialogue["p1"]
        or dialogue["hook"]
        or ""
    )
    _EXTRA_PERSON_MOMENT_RE = re.compile(
        r"\b(?:un\s+joueur|coéquipier|blessé|un\s+ami|partenaire|dos\s+amigos|due\s+amici|"
        r"two\s+(?:friends|musicians|players|teammates)|his\s+teammate|her\s+friend)\b",
        re.IGNORECASE,
    )
    moment_clean = _sanitize_roleplay_moment(raw_moment)
    moment_clean = re.sub(r'["\'`]', "", moment_clean)[:220].strip()
    emotions = _extract_script_emotions(dialogue)
    if len(moment_clean) < 12 or lang_key != "english" or _EXTRA_PERSON_MOMENT_RE.search(moment_clean):
        e1 = emotions.get("c1_emotion") or "expressive startled"
        e2 = emotions.get("c2_emotion") or "incredulous raised-eyebrow"
        moment_clean = (
            f"Character 1 shows a {e1} facial expression with natural hand gestures "
            f"while Character 2 reacts with a {e2} expression across from them"
        )

    illustration_prompt = compose_roleplay_comfy_prompt(
        cinematic_family=family,
        layout_mode=layout_mode,
        moment_description=moment_clean,
        background_continuity=continuity["background_continuity"],
        character_continuity=continuity["character_continuity"],
    )

    return {
        "style": "cinematic_tactile_storytelling",
        "language": lang_key,
        "category_label": category_label,
        "cinematic_family": family,
        "composition_family": family,
        "text_family": text_family,
        "layout_mode": layout_mode,
        "headline": headline,
        "highlight_word": highlight_word,
        "use_uppercase": use_uppercase,
        "requires_illustration": True,
        "moment_description": moment_clean,
        "illustration_prompt": illustration_prompt,
        "bar_bg_hex": palette["bg_hex"],
        "bar_text_hex": palette["text_hex"],
        "pill_bg_hex": palette["pill_bg_hex"],
        "pill_text_hex": palette["pill_text_hex"],
        "bg_hex": palette["bg_hex"],
        "text_hex": palette["text_hex"],
        "accent_hex": palette["accent_hex"],
    }


def _build_roleplay_art_director_messages(
    script_id: str,
    lang_key: str,
    continuity: Dict[str, str],
    dialogue: Dict[str, str],
    target_expression: str,
    custom_override: str,
    diversity_context: Optional[Dict[str, Any]] = None,
    emotions: Optional[Dict[str, str]] = None,
) -> List[Dict[str, str]]:
    palette_desc = ", ".join(f"{name}={hx}" for name, hx in ROLEPLAY_PALETTE.items())
    cin_desc = ", ".join(CINEMATIC_FAMILIES)
    txt_desc = ", ".join(TEXT_FAMILIES)

    system_msg = (
        "You are an Editorial Art Director for LingoVerse animated Roleplay episode posters.\n"
        "Visual Identity: Cinematic Tactile Storytelling — a compelling 2D cartoon full-bleed episode poster "
        "preserving the exact characters (skin tones, hair, wardrobe) and world from the video.\n"
        "Actively vary camera framing across all 7 cinematic families (emotional_close_up, over_the_shoulder, "
        "context_shot, medium_two_shot, object_storytelling, narrative_action, interaction_shot) "
        "instead of repeating interaction_shot (NEVER use subjective POV / foreground extra heads).\n"
        "Use layout_mode='cinematic_scrim' (full-bleed 2D cartoon scene with a smooth dark lower gradient scrim "
        "in the YouTube Shorts safe zone + bold headline + tactile highlighted keyword pill; NEVER flat solid bars).\n"
        "IMPORTANT for `moment_description`: describe ONLY physical body language, facial emotion, props, and spatial action — "
        "NEVER quote spoken dialogue lines, speech, shouting, or speech bubbles. "
        "CRITICAL TWO-CHARACTER ANTI-CLONE RULE: Refer to the two speakers STRICTLY as 'Character 1' and 'Character 2' "
        "(NEVER re-introduce 'the teenage young man', 'the teenage young woman', 'the boy', or 'the girl' in `moment_description`, "
        "as repeating generic character nouns causes ComfyUI to clone a 3rd person). Keep BOTH characters upright waist-up "
        "at the same eye level (NEVER put anyone lying, slumped, or collapsed on the floor or mat; for dizziness/fainting, "
        "show Character 1 swaying unsteadily with one hand on their forehead while Character 2 steadies them).\n"
        "EMOTION FIDELITY RULE: Depict the exact contrasting facial reactions from the script (e.g. wide-eyed shock, "
        "deadpan disbelief, comic overconfident pride vs skepticism, mutual confusion, or awkward embarrassment) instead of "
        "defaulting to a generic 'one worried + one happily smiling' cliché.\n"
        f"Available palette colors: {palette_desc}.\n"
        f"7 cinematic families: {cin_desc}.\n"
        f"5 text families: {txt_desc}.\n"
        "Return ONLY valid JSON with these exact keys:\n"
        "{\n"
        '  "cinematic_family": "one of the 7 families",\n'
        '  "text_family": "one of the 5 text families",\n'
        '  "layout_mode": "cinematic_scrim",\n'
        '  "headline": "2-6 words in channel language: intriguing dialogue hook or narrative headline",\n'
        '  "highlight_word": "single most impactful 1-2 word hook from headline to emphasize in tactile pill",\n'
        '  "use_uppercase": false,\n'
        '  "bar_bg_hex": "#071C40 or #273D55 dark scrim color",\n'
        '  "bar_text_hex": "#FFF4E5",\n'
        '  "accent_hex": "#FF7900 | #F2B84B | #EC705A | #DCA55A | #83B86B",\n'
        '  "moment_description": "concise English visual description of poses, facial expressions and physical props (STRICTLY NO quoted dialogue or speech)",\n'
        '  "framing_direction": "1 short English sentence describing single-frame cinematic camera angle"\n'
        "}"
    )

    override_note = (
        f"USER CUSTOM HEADLINE OVERRIDE (MUST RETURN THIS EXACT TEXT IN 'headline'): {custom_override}\n"
        if custom_override
        else ""
    )
    diversity_note = format_diversity_directive(diversity_context, bg_key="bar_bg_hex", include_layout=True)

    emo_line = f"Script Emotions: {emotions['summary']}\n" if (emotions and emotions.get("summary")) else ""
    user_msg = (
        f"Script ID: {script_id}\n"
        f"Channel Language: {lang_key}\n"
        f"Target Expression: {target_expression}\n"
        f"{override_note}"
        f"Scenario: {continuity['scenario']}\n"
        f"Character Genders: {continuity.get('speakers_gender_summary', '')}\n"
        f"{emo_line}"
        f"Background Continuity: {continuity['background_continuity'][:700]}\n"
        f"Character Continuity: {continuity['character_continuity'][:900]}\n"
        f"Hook: {dialogue['hook']}\n"
        f"Dialogue snippet: {dialogue['p1']} / {dialogue['p2']}\n\n"
        f"{diversity_note}"
        "Design a unique, curiosity-sparking poster brief that preserves the story's real setting and characters. "
        "Keep headline in the channel's language (2-6 words)."
    )
    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg},
    ]


def generate_roleplay_cinematic_brief(
    script_data: Dict[str, Any],
    *,
    use_llm: bool = True,
    client: Any = None,
    diversity_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generates a continuity-grounded Cinematic Editorial Storytelling brief for ROLEPLAY."""
    fallback = build_fallback_roleplay_brief(script_data)
    if not use_llm:
        return fallback

    script_id = str(script_data.get("id") or "ER00").strip().upper()
    lang_key = resolve_script_language(script_data)
    continuity = extract_roleplay_visual_continuity(script_data)
    dialogue = _extract_dialogue_lines(script_data)
    emotions = _extract_script_emotions(dialogue)

    meta = script_data.get("content_metadata") if isinstance(script_data.get("content_metadata"), dict) else {}
    params = script_data.get("prompt_params") if isinstance(script_data.get("prompt_params"), dict) else {}
    target_expr = str(meta.get("target_expression") or params.get("EXPRESSION") or "").strip()

    custom_override = ""
    if str(meta.get("thumbnail_title") or "").strip():
        custom_override = _strip_emoji_keep_text(str(meta["thumbnail_title"]))

    messages = _build_roleplay_art_director_messages(
        script_id,
        lang_key,
        continuity,
        dialogue,
        target_expr,
        custom_override,
        diversity_context=diversity_context,
        emotions=emotions,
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
            logger.warning("[%s] Roleplay brief LLM returned non-JSON; using fallback.", script_id)
            return fallback
    except Exception as exc:
        logger.warning("[%s] Roleplay brief LLM error (%s); using fallback.", script_id, exc)
        return fallback

    cin_family = str(parsed.get("cinematic_family") or fallback["cinematic_family"]).strip().lower()
    if cin_family not in CINEMATIC_FAMILIES:
        cin_family = fallback["cinematic_family"]

    txt_family = str(parsed.get("text_family") or fallback["text_family"]).strip().lower()
    if txt_family not in TEXT_FAMILIES:
        txt_family = fallback["text_family"]

    # Lock default layout_mode to cinematic_scrim so ROLEPLAY maintains a unique poster identity
    # (never drifting into top cards like EXPRESSION or framed panels like FUN_FACTS unless explicitly overridden)
    layout_mode = "cinematic_scrim"

    headline = custom_override or _strip_emoji_keep_text(str(parsed.get("headline") or fallback["headline"]))
    if not headline:
        headline = fallback["headline"]

    use_uppercase = parsed.get("use_uppercase")
    if custom_override:
        # Respect user's explicit casing when they typed a custom headline
        use_uppercase = False
    elif not isinstance(use_uppercase, bool):
        use_uppercase = False

    _, default_hi = split_highlight_headline(headline)
    raw_hi = _strip_emoji_keep_text(str(parsed.get("highlight_word") or "")).strip()
    highlight_word = raw_hi if (raw_hi and raw_hi.lower() in headline.lower()) else default_hi

    raw_accent = str(parsed.get("accent_hex") or fallback["accent_hex"]).strip().upper()
    if not re.match(r"^#[0-9A-F]{6}$", raw_accent):
        raw_accent = fallback["accent_hex"]

    palette = ensure_high_contrast(
        bg_hex=str(parsed.get("bar_bg_hex") or fallback["bar_bg_hex"]),
        text_hex=str(parsed.get("bar_text_hex") or fallback["bar_text_hex"]),
        accent_hex=raw_accent,
        pill_bg_hex=fallback["pill_bg_hex"],
        pill_text_hex=fallback["pill_text_hex"],
    )

    moment = str(parsed.get("moment_description") or fallback["moment_description"]).strip()
    framing = str(parsed.get("framing_direction") or "").strip()

    if isinstance(diversity_context, dict) and diversity_context:
        avoid_fams = set(diversity_context.get("avoid_families") or [])
        suggested_fam = str(diversity_context.get("suggested_family") or "").strip().lower()
        if cin_family in avoid_fams and suggested_fam in CINEMATIC_FAMILIES:
            cin_family = suggested_fam
            framing = ""

        avoid_layouts = {normalize_roleplay_layout_mode(m) for m in (diversity_context.get("avoid_layout_modes") or [])}
        raw_suggested_layout = str(diversity_context.get("suggested_layout_mode") or "").strip().lower()
        if raw_suggested_layout and (layout_mode in avoid_layouts or raw_suggested_layout == "cinematic_scrim"):
            cand_layout = normalize_roleplay_layout_mode(raw_suggested_layout)
            if cand_layout != "floating_bubble" or len(headline.split()) <= 5:
                layout_mode = cand_layout

        avoid_bgs = {str(c).upper() for c in (diversity_context.get("avoid_bg_colors") or []) if c}
        preferred_cs = diversity_context.get("preferred_color_set")
        if isinstance(preferred_cs, dict) and palette["bg_hex"].upper() in avoid_bgs:
            pref_accent = str(preferred_cs.get("accent_hex") or raw_accent)
            palette = ensure_high_contrast(
                bg_hex=str(preferred_cs.get("bar_bg_hex") or preferred_cs.get("bg_hex") or fallback["bar_bg_hex"]),
                text_hex=str(preferred_cs.get("bar_text_hex") or preferred_cs.get("text_hex") or fallback["bar_text_hex"]),
                accent_hex=pref_accent,
                pill_bg_hex=str(preferred_cs.get("pill_bg_hex") or fallback["pill_bg_hex"]),
                pill_text_hex=str(preferred_cs.get("pill_text_hex") or fallback["pill_text_hex"]),
            )

    illustration_prompt = compose_roleplay_comfy_prompt(
        cinematic_family=cin_family,
        layout_mode=layout_mode,
        moment_description=moment,
        background_continuity=continuity["background_continuity"],
        character_continuity=continuity["character_continuity"],
        framing_direction=framing,
    )

    return {
        "style": "cinematic_tactile_storytelling",
        "language": lang_key,
        "category_label": resolve_roleplay_category_pill_label(lang_key),
        "cinematic_family": cin_family,
        "composition_family": cin_family,
        "text_family": txt_family,
        "layout_mode": layout_mode,
        "headline": headline,
        "highlight_word": highlight_word,
        "use_uppercase": use_uppercase,
        "requires_illustration": True,
        "moment_description": moment[:260],
        "illustration_prompt": illustration_prompt,
        "bar_bg_hex": palette["bg_hex"],
        "bar_text_hex": palette["text_hex"],
        "pill_bg_hex": palette["pill_bg_hex"],
        "pill_text_hex": palette["pill_text_hex"],
        "bg_hex": palette["bg_hex"],
        "text_hex": palette["text_hex"],
        "accent_hex": palette["accent_hex"],
    }
