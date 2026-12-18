"""
visual/common/cast.py — Structured CharacterCast model, centralized gender defaults (Q6),
hairstyle sanitization, and character anchor extraction/persistence (Phase 6).
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Dict

DEFAULT_P1_GENDER = "male"
DEFAULT_P2_GENDER = "female"

FEMALE_HAIRSTYLE_TERMS = [
    "bun", "bob", "ponytail", "pigtail", "braid", "braided", "chignon",
    "hairband", "headband", "flowing", "shoulder-length", "hair clip"
]
MALE_HAIRSTYLE_TERMS = [
    "quiff", "buzz", "crew-cut", "crew cut", "fade", "pompadour",
    "sideburns", "flat-top", "undercut"
]

_SKIN_TONE_WORD = (
    r"(?:fair|peach|warm|cool|olive|tan|tanned|sun-kissed|sunkissed|golden|light|medium|"
    r"deep|rich|dark|pale|ivory|porcelain|rosy|freckled|caramel|honey|bronze|espresso|"
    r"ebony|mahogany|cocoa|almond|sienna|amber|chestnut|copper|sand|beige|brown|natural|"
    r"white|black)"
)
_SKIN_TONE_RE = re.compile(
    rf"\b({_SKIN_TONE_WORD}(?:[-\s]+{_SKIN_TONE_WORD}){{0,3}}[-\s]+(?:skin\s+tone|skin|complexion))\b",
    re.IGNORECASE,
)
_SKINNED_RE = re.compile(
    rf"\b({_SKIN_TONE_WORD}(?:[-\s]+{_SKIN_TONE_WORD})?)-skinned\b",
    re.IGNORECASE,
)
_CHAR_PHRASE_RE = re.compile(
    r"\b(?:(?:1[4-9]-year-old|1[4-9](?:-1[6-9])?-year-old|1[4-9]yo)\s+)?"
    r"(?:(?:Mediterranean|French|Italian|Spanish|English|British|American|European|Asian|Latin|Hispanic|Black|African|Nordic)\s+)?"
    r"(?:high-school\s+senior\s+|high-school\s+student\s+|high-school\s+|young\s+|teenage\s+|senior\s+)?"
    r"(?:young\s+woman|young\s+man|woman|man|girl|boy)\b",
    re.IGNORECASE,
)
_C2_SEGMENT_SPLIT_RE = re.compile(
    r"\b(?:on the right|to (?:his|her) right|beside (?:him|her)|next to (?:him|her))\b",
    re.IGNORECASE,
)


def extract_skin_tone(text: str) -> str:
    """Extracts an explicit skin tone / complexion phrase from a character description."""
    if not text:
        return ""
    m = _SKIN_TONE_RE.search(text)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip()
    m_skinned = _SKINNED_RE.search(text)
    if m_skinned:
        adj = re.sub(r"\s+", " ", m_skinned.group(1)).strip()
        return f"{adj} skin"
    return ""


def has_explicit_skin_tone(text: str) -> bool:
    """Returns True when text explicitly specifies a skin tone or complexion."""
    return bool(extract_skin_tone(text))


def _insert_skin_after_match(text: str, match: re.Match, skin: str) -> str:
    """Inserts `with {skin}` cleanly after a matched character demographic phrase."""
    end = match.end()
    after = text[end:]
    paren = re.match(
        r"\s*\((?:realistic|tall\s+mature|late-teen|young-adult|expressive)[^)]*\)",
        after,
        re.IGNORECASE,
    )
    if paren:
        end += paren.end()
        after = text[end:]
    if re.match(r"^\s+with\b", after, re.IGNORECASE):
        rest = re.sub(r"^\s+with\b", "", after, count=1, flags=re.IGNORECASE)
        return f"{text[:end]} with {skin} and{rest}"
    return f"{text[:end]} with {skin}{after}"


def _apply_skin_to_segment(seg: str, skin: str, allow_append: bool = True) -> str:
    """Replaces any drifted skin tone or injects the locked skin tone into a character segment."""
    if not skin or not seg:
        return seg

    skin_low = skin.lower()

    def _replace_match(m: re.Match) -> str:
        found = re.sub(r"\s+", " ", m.group(1)).strip()
        return m.group(0) if found.lower() == skin_low else skin

    updated = _SKIN_TONE_RE.sub(_replace_match, seg)
    if skin_low not in updated.lower():
        updated = _SKINNED_RE.sub("", updated)
        updated = re.sub(r"\s{2,}", " ", updated).strip()

    if skin_low in updated.lower():
        return updated

    m_char = _CHAR_PHRASE_RE.search(updated)
    if m_char:
        return _insert_skin_after_match(updated, m_char, skin)

    if allow_append:
        return f"{updated.rstrip('. ')}. The character has {skin}."
    return updated


def enforce_skin_tone_continuity(prompt_str: str, anchors: Dict[str, Any], scene_key: str = "") -> str:
    """
    Deterministically enforces locked General Prompt skin tones on every scene prompt
    so Z-Image-Turbo never drifts a character's skin tone across scenes.
    """
    if not prompt_str or not isinstance(anchors, dict):
        return prompt_str

    c1_skin = str(anchors.get("char1_skin") or "").strip()
    c2_skin = str(anchors.get("char2_skin") or "").strip()
    if not c1_skin and not c2_skin:
        return prompt_str

    has_two = anchors.get("has_two_characters") in (True, "True")
    scene_low = (scene_key or "").strip().lower()

    if not has_two or scene_low in ("dialogue_part_1", "dialogue_part_4"):
        return _apply_skin_to_segment(prompt_str, c1_skin)

    if scene_low == "dialogue_part_2":
        if not c2_skin:
            return prompt_str
        return _apply_skin_to_segment(prompt_str, c2_skin)

    # Duo / multi-character scenes: prefer splitting at the 2nd character phrase first
    # so trailing placement phrases like "on the right" at the end of Character 2 never split after Character 2.
    char_matches = list(_CHAR_PHRASE_RE.finditer(prompt_str))
    split_idx = char_matches[1].start() if len(char_matches) >= 2 else -1
    if split_idx <= 0:
        split_match = _C2_SEGMENT_SPLIT_RE.search(prompt_str)
        if split_match and _CHAR_PHRASE_RE.search(prompt_str[split_match.start():]):
            split_idx = split_match.start()

    if split_idx > 0:
        seg1 = prompt_str[:split_idx]
        seg2 = prompt_str[split_idx:]

        skin1, skin2 = c1_skin, c2_skin
        g1 = str(anchors.get("gender_word1") or "").lower()
        g2 = str(anchors.get("gender_word2") or "").lower()
        if g1 and g2 and g1 != g2:
            seg1_has_g1 = bool(re.search(rf"\b(?:{g1}|{'woman' if g1 == 'girl' else 'man'})\b", seg1, re.I))
            seg1_has_g2 = bool(re.search(rf"\b(?:{g2}|{'woman' if g2 == 'girl' else 'man'})\b", seg1, re.I))
            if seg1_has_g2 and not seg1_has_g1:
                skin1, skin2 = c2_skin, c1_skin

        # Apply C2 segment first, then C1 segment
        seg2_fixed = _apply_skin_to_segment(seg2, skin2, allow_append=bool(skin2))
        seg1_fixed = _apply_skin_to_segment(seg1, skin1, allow_append=bool(skin1))
        return f"{seg1_fixed}{seg2_fixed}"

    # Fallback when duo scene prompt mentions at most one character
    res = _apply_skin_to_segment(prompt_str, c1_skin, allow_append=True)
    if c2_skin and c2_skin.lower() not in res.lower():
        res = f"{res.rstrip('. ')}. Companion character has {c2_skin}."
    return res


@dataclass
class CharacterCast:
    """
    Structured representation of a script's visual character ensemble.
    Can be serialized directly into `content_metadata.character_anchors` and `assets.character_anchors`.
    """
    has_two_characters: bool
    char1_desc: str
    char2_desc: str
    char1_hair: str = ""
    char2_hair: str = ""
    char1_skin: str = ""
    char2_skin: str = ""
    char1_attire: str = ""
    char2_attire: str = ""
    gender_word1: str = "boy"
    gender_word2: str = "girl"
    p1_is_female: bool = False
    p2_is_female: bool = True
    continuity_summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "has_two_characters": str(self.has_two_characters),
            "char1_desc": self.char1_desc,
            "char2_desc": self.char2_desc,
            "char1_hair": self.char1_hair,
            "char2_hair": self.char2_hair,
            "char1_skin": self.char1_skin,
            "char2_skin": self.char2_skin,
            "char1_attire": self.char1_attire,
            "char2_attire": self.char2_attire,
            "gender_word1": self.gender_word1,
            "gender_word2": self.gender_word2,
            "p1_is_female": self.p1_is_female,
            "p2_is_female": self.p2_is_female,
            "continuity_summary": self.continuity_summary,
        }


def get_speaker_gender_safe(speakers_gender: dict, role: str, default: str = "") -> str:
    """
    Safely retrieves a speaker's gender from speakers_gender dictionary
    handling any case variations (e.g. 'Narrator', 'NARRATOR', 'narrator',
    'PERSON_ONE', 'person_one', 'Person_1', etc.) or named speakers.
    """
    if not speakers_gender or not isinstance(speakers_gender, dict):
        return default

    # 1. Exact match
    if role in speakers_gender and speakers_gender[role]:
        return str(speakers_gender[role]).strip()

    role_norm = role.lower().replace(" ", "").replace("_", "")

    # 2. Case-insensitive / normalized match
    for k, v in speakers_gender.items():
        if not v:
            continue
        k_norm = str(k).lower().replace(" ", "").replace("_", "")
        if k_norm == role_norm:
            return str(v).strip()

    # 3. Fuzzy role matching
    if role_norm in ("narrator", "personone", "person1", "p1", "protagonist"):
        for k, v in speakers_gender.items():
            if not v:
                continue
            k_lower = str(k).lower()
            if "narrator" in k_lower or "one" in k_lower or k_lower in ("p1", "lead"):
                return str(v).strip()
        # Single-speaker fallback: if exactly 1 speaker exists, use it
        if len(speakers_gender) == 1:
            return str(next(iter(speakers_gender.values()))).strip()
        if speakers_gender:
            return str(next(iter(speakers_gender.values()))).strip()

    elif role_norm in ("persontwo", "person2", "p2", "counterpart", "companion"):
        for k, v in speakers_gender.items():
            if not v:
                continue
            k_lower = str(k).lower()
            if "two" in k_lower or k_lower in ("p2", "companion", "peer"):
                return str(v).strip()
        # If there are 2 or more speakers, return the second speaker's gender
        if len(speakers_gender) >= 2:
            vals = list(speakers_gender.values())
            return str(vals[1]).strip()

    return default


def resolve_default_speakers_gender(speakers_gender: dict = None, video_type: str = "EXPRESSION") -> Dict[str, str]:
    """
    Centralizes default gender resolution (Q6) across `_C/main.py`, `prompt_builder.py`, and `image_modifier.py`.
    Default when unspecified: PERSON_ONE / NARRATOR = male, PERSON_TWO = female.
    """
    sg = dict(speakers_gender) if isinstance(speakers_gender, dict) else {}
    vt = (video_type or "EXPRESSION").strip().upper()
    if vt in ("ROLEPLAY", "ROLE_PLAY"):
        p1 = get_speaker_gender_safe(sg, "PERSON_ONE", DEFAULT_P1_GENDER)
        p1_is_f = "f" in str(p1).lower() or "girl" in str(p1).lower()
        default_p2 = DEFAULT_P1_GENDER if p1_is_f else DEFAULT_P2_GENDER
        p2 = get_speaker_gender_safe(sg, "PERSON_TWO", default_p2)
        sg["PERSON_ONE"] = p1
        sg["PERSON_TWO"] = p2
    else:
        p1 = (
            get_speaker_gender_safe(sg, "NARRATOR", "")
            or get_speaker_gender_safe(sg, "PERSON_ONE", DEFAULT_P1_GENDER)
        )
        if not sg:
            sg["NARRATOR"] = p1
    return sg


def sanitize_character_hair(raw_hair: str, is_female: bool, is_primary: bool = True) -> str:
    """
    Enforces 100% gender-accurate hairstyles.
    Prevents male characters from receiving feminine hairstyles (buns, bobs, ponytails, chignons)
    and female characters from receiving masculine haircuts (quiffs, buzz cuts).
    """
    hair_lower = raw_hair.lower().strip()

    if not is_female:  # MALE CHARACTER
        if any(trig in hair_lower for trig in FEMALE_HAIRSTYLE_TERMS) or not hair_lower:
            if is_primary or "dark" in hair_lower or "black" in hair_lower:
                return "short textured dark hair with clean tapered sides and a neat side-part"
            else:
                return "short textured chestnut-brown hair with clean-cut neckline and defined sideburns"
        if "short" not in hair_lower and "tapered" not in hair_lower and "crew" not in hair_lower:
            return f"short {raw_hair.strip()}"
        return raw_hair.strip()

    else:  # FEMALE CHARACTER
        if any(trig in hair_lower for trig in MALE_HAIRSTYLE_TERMS) or not hair_lower:
            if is_primary or "dark" in hair_lower or "black" in hair_lower:
                return "dark wavy hair tied in an elegant high ponytail with soft face-framing strands"
            else:
                return "textured caramel-brown hair styled in soft shoulder-length waves"
        return raw_hair.strip()


def _split_sentences_safe(text: str) -> list[str]:
    """Splits text into sentences while protecting abbreviations (approx., e.g., i.e., vs.)."""
    protected = re.sub(r'\b(approx|e\.g|i\.e|vs)\.', r'\1_DOT_', text, flags=re.IGNORECASE)
    parts = re.split(r'(?<=[.!?])\s+', protected)
    return [p.replace('_DOT_', '.').strip() for p in parts if p.strip()]


def _clean_character_clause(text: str) -> str:
    """Strips negative prompt shields and style boilerplate from a character clause."""
    t = re.sub(r'\(.*?(?:no\s+|thematic\s+setting|high-school\s+student\s+protagonist|explicit\s+footwear).*?\)', '', text, flags=re.IGNORECASE)
    t = re.sub(r'\bclean modern 2d cartoon narrative illustration.*', '', t, flags=re.IGNORECASE)
    t = re.sub(r'\bstylized 2d animation art style.*', '', t, flags=re.IGNORECASE)
    t = re.sub(r'\s+', ' ', t).strip(' ,.;')
    return t


def build_character_cast(
    general_prompt: str,
    speakers_gender: dict = None,
    video_type: str = "EXPRESSION",
    character_anchors: dict = None,
) -> CharacterCast:
    """
    Builds a structured `CharacterCast` from the General Prompt or pre-extracted anchors.
    """
    speakers_gender = speakers_gender or {}
    video_type_upper = (video_type or "EXPRESSION").strip().upper()
    from ..types import get_visual_profile

    profile = get_visual_profile(video_type_upper)
    type_is_duo = profile.has_two_characters_default if profile is not None else video_type_upper in ("ROLEPLAY", "ROLE_PLAY")

    # GAME and FUN_FACTS are solo formats unless PERSON_TWO is explicitly in speakers_gender
    if video_type_upper in ("GAME", "QUIZ", "FUN_FACTS", "FUNFACTS", "FUNFACT", "FACTS"):
        has_two_characters = bool(
            isinstance(speakers_gender, dict)
            and any("two" in str(k).lower() and v for k, v in speakers_gender.items())
        )
    else:
        has_two_characters = (
            type_is_duo
            or bool(re.search(r'\b(companion|peer|friend|two characters|both characters|char_2|person_two|counterpart|on the right stands)\b', general_prompt, re.I))
            or bool(isinstance(speakers_gender, dict) and any("two" in str(k).lower() for k in speakers_gender))
        )

    sents = _split_sentences_safe(general_prompt)

    HUMAN_WORD_PATTERN = re.compile(
        r'\b(?:student|senior|boy|girl|protagonist|peer|companion|teen|teenager|teenage|'
        r'14-year|15-year|16-year|17-year|14-16|15yo|16yo|17yo|high-school senior|young man|young woman|male|female|'
        r'chico|chica|hombre|mujer|muchacho|muchacha|char_1|char_2|character 1|character 2|'
        r'primary character|secondary character)\b',
        re.IGNORECASE,
    )
    CLOTHING_WORDS = [
        'wears', 'wearing', 'dressed', 'attire', 'shoes', 'vest', 'jacket', 'shirt', 'pants',
        'chinos', 'jeans', 'apron', 'coat', 'suit', 'uniform', 'boots', 'sneakers', 'hoodie',
        'sweater', 'outfit', 'costume', 'blouse', 'gown', 'doublet', 'lleva', 'pantalones', 'falda', 'vestido'
    ]

    c1_sents: list[str] = []
    c2_sents: list[str] = []

    C1_MARKERS = ('on the left', 'char_1', 'character 1', 'primary character')
    C2_MARKERS = (
        'companion', 'peer', 'char_2', 'character 2', 'counterpart',
        'on the right', 'to his right', 'to her right', 'second character', 'secondary character',
        'beside him', 'beside her', 'next to him', 'next to her',
    )
    _FOLLOWUP_TRAIT_RE = re.compile(
        r"^(?:he|she|they)\s+(?:has|have|wears|wear|is\s+wearing|sports?)\b|"
        r"\b(?:hair|ponytail|braid|curls|side-part|sideburns|tapered|eyebrows)\b",
        re.IGNORECASE,
    )
    _NEW_INTRO_RE = re.compile(
        r"^\s*(?:on the (?:left|right)\b|across from|beside\s+(?:him|her)\b)|\bis a \d{2}-year-old\b",
        re.IGNORECASE,
    )

    def _collect_followups(target_list: list[str], start_idx: int, other_markers: tuple[str, ...]) -> None:
        for j in range(start_idx + 1, min(len(sents), start_idx + 4)):
            nxt = _clean_character_clause(sents[j])
            nxt_low = nxt.lower()
            if any(w in nxt_low for w in other_markers) or _NEW_INTRO_RE.search(nxt):
                break
            if any(w in nxt_low for w in CLOTHING_WORDS) or _FOLLOWUP_TRAIT_RE.search(nxt):
                target_list.append(nxt)
            else:
                break

    for idx, s in enumerate(sents):
        s_clean = _clean_character_clause(s)
        s_low = s_clean.lower()
        if not HUMAN_WORD_PATTERN.search(s_low):
            continue

        if any(w in s_low for w in C2_MARKERS):
            if not c2_sents:
                c2_sents.append(s_clean)
                _collect_followups(c2_sents, idx, C1_MARKERS)
        else:
            if not c1_sents:
                c1_sents.append(s_clean)
                _collect_followups(c1_sents, idx, C2_MARKERS)

    c1_text = ' '.join(c1_sents).strip()
    c2_text = ' '.join(c2_sents).strip()

    # 2. Authoritative Gender Detection
    # If c1_text was extracted, score ONLY c1_text; if c2_text was extracted, score ONLY c2_text.
    # Never fall back to scoring the entire general_prompt for c2 when c2_text is empty, otherwise
    # c2 inherits c1's gender!
    search_target_c1 = c1_text or general_prompt
    c1_male_score = len(re.findall(
        r'\b(boy|male|guy|young man|man|chico|muchacho|hombre|he wears|he stands|his hair|his build)\b',
        search_target_c1.lower()
    ))
    c1_female_score = len(re.findall(
        r'\b(girl|female|young woman|woman|lady|chica|muchacha|mujer|she wears|she stands|her hair|her build)\b',
        search_target_c1.lower()
    ))

    if c1_male_score > c1_female_score:
        p1_is_female = False
    elif c1_female_score > c1_male_score:
        p1_is_female = True
    else:
        p1_raw = (
            get_speaker_gender_safe(speakers_gender, "PERSON_ONE", "")
            or get_speaker_gender_safe(speakers_gender, "NARRATOR", "")
        ).lower()
        p1_is_female = "f" in p1_raw or "girl" in p1_raw or "woman" in p1_raw

    c2_male_score = len(re.findall(
        r'\b(boy|male|guy|young man|man|chico|muchacho|hombre|he wears|he stands|his hair|his build)\b',
        c2_text.lower()
    )) if c2_text else 0
    c2_female_score = len(re.findall(
        r'\b(girl|female|young woman|woman|lady|chica|muchacha|mujer|she wears|she stands|her hair|her build)\b',
        c2_text.lower()
    )) if c2_text else 0

    if c2_male_score > c2_female_score:
        p2_is_female = False
    elif c2_female_score > c2_male_score:
        p2_is_female = True
    else:
        p2_raw = get_speaker_gender_safe(speakers_gender, "PERSON_TWO", "").lower()
        if p2_raw:
            p2_is_female = "f" in p2_raw or "girl" in p2_raw or "woman" in p2_raw
        else:
            p2_is_female = not p1_is_female

    # For ROLEPLAY, if speakers_gender explicitly specifies PERSON_ONE and PERSON_TWO genders,
    # enforce them when c1_text or c2_text failed to isolate a single gender.
    if video_type_upper in ("ROLEPLAY", "ROLE_PLAY"):
        p1_sg = get_speaker_gender_safe(speakers_gender, "PERSON_ONE", "").lower()
        p2_sg = get_speaker_gender_safe(speakers_gender, "PERSON_TWO", "").lower()
        if p1_sg and not c1_text:
            p1_is_female = "f" in p1_sg or "girl" in p1_sg or "woman" in p1_sg
        if p2_sg and not c2_text:
            p2_is_female = "f" in p2_sg or "girl" in p2_sg or "woman" in p2_sg

    # If the General Prompt described two characters in the opposite order of speakers_gender
    # (e.g. boy first, girl second, while PERSON_ONE/Narrator is female), swap c1 and c2 so
    # Character 1 (Protagonist / PERSON_ONE) always matches the primary speaker's gender!
    expected_p1_raw = (
        get_speaker_gender_safe(speakers_gender, "PERSON_ONE", "")
        or get_speaker_gender_safe(speakers_gender, "NARRATOR", "")
    ).lower()
    if expected_p1_raw and c1_text and c2_text and (p1_is_female != p2_is_female):
        expected_p1_female = "f" in expected_p1_raw or "girl" in expected_p1_raw or "woman" in expected_p1_raw
        if p1_is_female != expected_p1_female and p2_is_female == expected_p1_female:
            c1_text, c2_text = c2_text, c1_text
            p1_is_female, p2_is_female = p2_is_female, p1_is_female

    gender_word1 = "girl" if p1_is_female else "boy"
    gender_word2 = "girl" if p2_is_female else "boy"

    # 3. Use pre-extracted structured character anchors ONLY IF consistent with General Prompt
    if isinstance(character_anchors, dict) and character_anchors.get("char1_desc"):
        c1_desc = character_anchors["char1_desc"]
        c1_desc_lower = c1_desc.lower()
        anchor_is_female = bool(re.search(r'\b(girl|female|woman|chica|muchacha|mujer)\b', c1_desc_lower))
        if anchor_is_female == p1_is_female:
            c2_desc = character_anchors.get("char2_desc") or (c2_text if c2_text else f"17-year-old high-school senior {gender_word2} (realistic late-teen 1:7 head-to-body proportions, defined jawline, proportional shoulders, lean athletic teenage build)")
            c1_skin = character_anchors.get("char1_skin") or extract_skin_tone(c1_desc)
            c2_skin = character_anchors.get("char2_skin") or extract_skin_tone(c2_desc)
            cont_summary = character_anchors.get("continuity_summary") or (
                f"Character appearance continuity: Character 1 is a {c1_desc}; Character 2 is a {c2_desc}."
                if has_two_characters else f"Character appearance continuity: The protagonist is a {c1_desc}."
            )
            return CharacterCast(
                has_two_characters=has_two_characters,
                char1_desc=c1_desc,
                char2_desc=c2_desc,
                char1_hair=character_anchors.get("char1_hair", ""),
                char2_hair=character_anchors.get("char2_hair", ""),
                char1_skin=c1_skin,
                char2_skin=c2_skin,
                char1_attire=character_anchors.get("char1_attire", ""),
                char2_attire=character_anchors.get("char2_attire", ""),
                gender_word1=gender_word1,
                gender_word2=gender_word2,
                p1_is_female=p1_is_female,
                p2_is_female=p2_is_female,
                continuity_summary=cont_summary,
            )

    # 4. Check for [CHARACTER_ANCHORS] block embedded inside general_prompt
    anchor_block_match = re.search(r'\[CHARACTER_ANCHORS\](.*?)\[/CHARACTER_ANCHORS\]', general_prompt, re.DOTALL | re.IGNORECASE)
    if anchor_block_match:
        # pyrefly: ignore[missing-import]
        from core.gemini_auditor import extract_character_anchors_from_output
        _, parsed = extract_character_anchors_from_output(general_prompt)
        if parsed and parsed.get("char1_desc"):
            return CharacterCast(
                has_two_characters=has_two_characters,
                char1_desc=parsed["char1_desc"],
                char2_desc=parsed.get("char2_desc", f"17-year-old high-school senior {gender_word2} (realistic late-teen 1:7 head-to-body proportions, defined jawline, proportional shoulders, lean athletic teenage build)"),
                char1_hair=parsed.get("char1_hair", ""),
                char2_hair=parsed.get("char2_hair", ""),
                char1_skin=parsed.get("char1_skin") or extract_skin_tone(parsed.get("char1_desc", "")),
                char2_skin=parsed.get("char2_skin") or extract_skin_tone(parsed.get("char2_desc", "")),
                char1_attire=parsed.get("char1_attire", ""),
                char2_attire=parsed.get("char2_attire", ""),
                gender_word1=gender_word1,
                gender_word2=gender_word2,
                p1_is_female=p1_is_female,
                p2_is_female=p2_is_female,
                continuity_summary=parsed.get("continuity_summary", ""),
            )

    # 5. Build coherent character description directly from General Prompt prose
    if c1_text:
        char1_desc = c1_text
    else:
        garments = r"(?:blazer|vest|coat|smock|apron|jacket|robe|dress|sweater|shirt|suit|cardigan|hoodie|uniform|tunic|jersey|overshirt|jeans|trousers|sneakers|boots|loafers)"
        hair_matches = re.findall(
            r"(\b(?:dark|jet-black|black|brown|chestnut|auburn|blonde|caramel|brunette|red|copper|amber)?\s*[^,\.]{0,25}?\b(?:hair|curls|fade|bob|undercut|braid|braided|ponytail|quiff|buzz)\b[^,\.]*)",
            general_prompt,
            re.IGNORECASE,
        )
        raw_h1 = hair_matches[0].strip() if len(hair_matches) >= 1 else ""
        char1_hair = sanitize_character_hair(raw_h1, is_female=p1_is_female, is_primary=True)

        attire_pattern = re.compile(rf"(?:in|wearing|wears|dressed in)\s+([^,\.]{{3,50}}?\b{garments}\b[^,\.]*?)", re.IGNORECASE)
        attire_matches = attire_pattern.findall(general_prompt)
        char1_attire = attire_matches[0].strip() if attire_matches else "an authentic thematic costume matching this setting"
        if not p1_is_female:
            char1_attire = re.sub(r"\b(?:bodice|corset|kirtle|skirt|gown|dress)\b", "doublet and tailored trousers", char1_attire, flags=re.IGNORECASE)
        char1_desc = f"17-year-old high-school senior {gender_word1} (realistic late-teen 1:7 head-to-body proportions, defined jawline, proportional shoulders, lean athletic teenage build) with {char1_hair} wearing {char1_attire}"

    if c2_text:
        char2_desc = c2_text
    else:
        char2_desc = f"17-year-old high-school senior {gender_word2} (realistic late-teen 1:7 head-to-body proportions, defined jawline, proportional shoulders, lean athletic teenage build)"

    c1_skin = extract_skin_tone(c1_text)
    c2_skin = extract_skin_tone(c2_text)

    if has_two_characters:
        continuity_summary = (
            f"Character appearance continuity: Character 1 is {char1_desc}; "
            f"Character 2 is {char2_desc}."
        )
    else:
        continuity_summary = (
            f"Character appearance continuity: The protagonist is {char1_desc}."
        )

    return CharacterCast(
        has_two_characters=has_two_characters,
        char1_desc=char1_desc,
        char2_desc=char2_desc,
        char1_skin=c1_skin,
        char2_skin=c2_skin,
        gender_word1=gender_word1,
        gender_word2=gender_word2,
        p1_is_female=p1_is_female,
        p2_is_female=p2_is_female,
        continuity_summary=continuity_summary,
    )


def extract_or_build_character_anchors(
    general_prompt: str,
    speakers_gender: dict = None,
    video_type: str = "EXPRESSION",
    character_anchors: dict = None,
) -> dict[str, str]:
    """
    Extracts or establishes consistent, locked character traits (hair color, hairstyle, wardrobe)
    from the General Prompt or structured character anchors so they can be repeated verbatim
    in every scene prompt.
    """
    return build_character_cast(
        general_prompt=general_prompt,
        speakers_gender=speakers_gender,
        video_type=video_type,
        character_anchors=character_anchors,
    ).to_dict()


def persist_character_anchors_in_state(
    script_data: Dict[str, Any],
    general_prompt: str,
    speakers_gender: dict = None,
    video_type: str = "EXPRESSION",
) -> Dict[str, Any]:
    """
    Extracts structured character anchors from the authoritative General Prompt and stores them
    in both `script_data['assets']['character_anchors']` and `script_data['content_metadata']['character_anchors']`.
    """
    existing = (
        (script_data.get("content_metadata") or {}).get("character_anchors")
        or (script_data.get("assets") or {}).get("character_anchors")
    )
    anchors = extract_or_build_character_anchors(
        general_prompt=general_prompt,
        speakers_gender=speakers_gender,
        video_type=video_type,
        character_anchors=existing,
    )
    script_data.setdefault("assets", {})["character_anchors"] = anchors
    script_data.setdefault("content_metadata", {})["character_anchors"] = anchors
    return anchors
