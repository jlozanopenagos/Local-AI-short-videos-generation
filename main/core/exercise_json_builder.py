"""
core/exercise_json_builder.py — Hybrid deterministic + local-LLM builder for external
language-learning exercise JSON exports.
"""

from __future__ import annotations

import copy
import csv
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
# pyrefly: ignore[missing-import]
from openai import OpenAI

from config.settings import BASE_DIR, LLM_API_BASE_URL, LLM_API_KEY, LLM_MODEL_NAME, OUTPUT_DIR
from core.state_manager import resolve_lang_and_type

logger = logging.getLogger("core.exercise_json_builder")

ALLOWED_EXPRESSION_TYPES = (
    "idiomatic",
    "false_friend",
    "syllable_stress",
    "homophone",
    "pronunciation",
    "grammar_contrast",
    "preposition_usage",
    "register_nuance",
    "slang",
    "etymology_fact",
    "silent_letters",
    "cultural_phrase",
    "vocabulary_nuance",
)

DEFAULT_FORMATS_BY_VIDEO_TYPE: Dict[str, List[str]] = {
    "ROLEPLAY": ["dialogue_completion", "meaning_in_context", "register_or_situation_match"],
    "GAME": ["context_fill_in", "error_spotting", "distractor_contrast"],
    "EXPRESSION": ["meaning_in_context", "nuance_comparison", "sentence_completion"],
    "FUN_FACTS": ["concept_recall", "spot_the_pattern", "true_or_false_explanation"],
}

EXPRESSION_TYPE_ALIASES: Dict[str, str] = {
    "false_friend_trap": "false_friend",
    "preposition_sniper": "preposition_usage",
    "register_clash": "register_nuance",
    "syntax_trap": "grammar_contrast",
    "gender_agreement": "grammar_contrast",
    "word_confusion": "vocabulary_nuance",
    "odd_one_out": "vocabulary_nuance",
    "word_stress": "syllable_stress",
    "stress": "syllable_stress",
    "phonetic": "pronunciation",
}

PILLAR_DISPLAY_LABELS: Dict[str, str] = {
    "ETYMOLOGY": "Etymology",
    "LANGUAGE_HISTORY": "Language History",
    "WORD_CURIOSITIES": "Word Curiosities",
    "GRAMMAR_CURIOSITIES": "Grammar Curiosities",
    "LANGUAGE_CURIOSITIES": "Language Curiosities",
    "PRONUNCIATION_CURIOSITIES": "Pronunciation Curiosities",
    "CULTURAL_DIFFERENCES": "Cultural Differences",
    "CULTURAL_MYSTERIES": "Cultural Mysteries",
    "EXTREMES": "Language Extremes",
}

SUBJECT_TO_THEME: Dict[str, str] = {
    # Idioms & figurative expressions
    "popular english idioms": "idioms_expressions",
    "everyday english idioms": "idioms_expressions",
    "expressions idiomatiques françaises": "idioms_expressions",
    "espressioni idiomatiche italiane": "idioms_expressions",
    "modismos populares en español": "idioms_expressions",
    # False friends
    "tricky english false friends": "false_friends",
    "false friends trap": "false_friends",
    "faux-amis anglais-français": "false_friends",
    "falsi amici inglese-italiano": "false_friends",
    "falsi amici spagnolo-italiano": "false_friends",
    "falsi amici francese-italiano": "false_friends",
    "falsos amigos en español": "false_friends",
    # Pronunciation, homophones, minimal pairs & orthography
    "easily confused words & minimal pairs": "pronunciation_minimal_pairs",
    "easily confused english words & homophones": "pronunciation_minimal_pairs",
    "minimal pairs pronunciation quiz": "pronunciation_minimal_pairs",
    "homophone & vocabulary challenge": "pronunciation_minimal_pairs",
    "pronuncia e doppie consonanti": "pronunciation_minimal_pairs",
    "ortografía y acentuación en español": "pronunciation_minimal_pairs",
    "pronunciation_curiosities": "pronunciation_minimal_pairs",
    # Word stress & heteronyms
    "english word stress & heteronyms": "word_stress_heteronyms",
    "word stress challenge": "word_stress_heteronyms",
    "word stress distinction": "word_stress_heteronyms",
    # Grammar & structures
    "common english grammar pitfalls": "grammar_structures",
    "grammar trap challenge": "grammar_structures",
    "grammaire et structures françaises": "grammar_structures",
    "verbes et constructions": "grammar_structures",
    "place et accord des adjectifs": "grammar_structures",
    "genre et accords des noms français": "grammar_structures",
    "grammatica e costrutti italiani": "grammar_structures",
    "genere e particolarità dei sostantivi": "grammar_structures",
    "verbi pronominali e perifrasi": "grammar_structures",
    "gramática y estructuras en español": "grammar_structures",
    "verbos y perífrasis verbales": "grammar_structures",
    "género y particularidades de los sustantivos": "grammar_structures",
    "grammar_curiosities": "grammar_structures",
    # Prepositions & verb government
    "english prepositions & collocations": "prepositions_collocations",
    "preposition & collocation quiz": "prepositions_collocations",
    "prépositions et expressions de lieu": "prepositions_collocations",
    "preposizioni e reggenze verbali": "prepositions_collocations",
    "preposiciones y régimen verbal": "prepositions_collocations",
    # Everyday phrases, collocations & discourse markers
    "français pratique et expressions": "everyday_phrases_collocations",
    "collocations et tournures courantes": "everyday_phrases_collocations",
    "expressions temporelles françaises": "everyday_phrases_collocations",
    "espressioni comuni e formule comunicative": "everyday_phrases_collocations",
    "avverbi e marcatori temporali": "everyday_phrases_collocations",
    "frases cotidianas y colocaciones": "everyday_phrases_collocations",
    "adverbios y marcadores temporales": "everyday_phrases_collocations",
    # Vocabulary nuances & word curiosities
    "nuances de vocabulaire français": "vocabulary_nuances",
    "vocabolario e sfumature d'uso": "vocabulary_nuances",
    "vocabulario y diferencias sutiles": "vocabulary_nuances",
    "word_curiosities": "vocabulary_nuances",
    "extremes": "vocabulary_nuances",
    # Fun-fact history, etymology & cultural nuances
    "etymology": "etymology_word_origin",
    "language_history": "language_history",
    "language_curiosities": "language_history",
    "cultural_mysteries": "cultural_nuances",
    "cultural_differences": "cultural_nuances",
}

_TRIPLET_ID_RE = re.compile(r"^([EFIS])[EGR](\d+)$", re.IGNORECASE)
_TITLE_PREFIX_RE = re.compile(
    r"^(?:quiz|origin|origine|fun\s*facts?|roleplay|game|expression|in\s+action)\s*:\s*",
    re.IGNORECASE,
)
_CSV_PEDAGOGY_CACHE: Dict[str, Tuple[Dict[str, Dict[str, str]], Dict[str, str]]] = {}

_SYSTEM_PROMPT = """\
You are a language-learning curriculum designer.
Given a structured JSON payload representing one short educational video script, return ONLY a valid JSON object (no markdown fences, no prose, no explanations) with these 6 keys:
1. "expression_type": short snake_case linguistic classification. Strictly choose one of:
   "idiomatic", "false_friend", "syllable_stress", "homophone", "pronunciation", "grammar_contrast", "preposition_usage", "register_nuance", "slang", "etymology_fact", "silent_letters", "cultural_phrase", "vocabulary_nuance".
2. "learning_objective": concise 1-sentence objective in English explaining what the learner masters from this Short.
3. "related_content": array of 3 to 5 closely related words, expressions, or contrast pairs in the target language.
4. "scenario": concise 1-sentence real-world situation description if relevant (or null if abstract).
5. "example_sentence": clean, complete target-language model sentence illustrating natural usage (no "___" blanks and no parenthetical glosses/notes; or null if none fits cleanly).
6. "recommended_formats": array of 3 snake_case exercise formats tailored to the video_type and expression_type (for example: "dialogue_completion", "meaning_in_context", "register_or_situation_match", "stress_identification", "minimal_pair_choice", "context_fill_in", "error_spotting", "nuance_comparison", "spot_the_pattern").

IMPORTANT: Do NOT output "difficulty", "level", or "learner_ui_language". Return ONLY valid JSON.
"""


def _clean_opt_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _clean_str_list(values: Any, *, max_items: int = 6) -> List[str]:
    if not isinstance(values, list):
        return []
    out: List[str] = []
    seen = set()
    for item in values:
        s = str(item).strip()
        if not s:
            continue
        key = s.lower()
        if key not in seen:
            seen.add(key)
            out.append(s)
        if len(out) >= max_items:
            break
    return out


def _to_snake_case(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower()).strip("_")
    return cleaned


def _normalize_expression_type(value: Optional[str]) -> str:
    norm = _to_snake_case(value or "")
    return EXPRESSION_TYPE_ALIASES.get(norm, norm)


def compute_triplet_id(script_id: str, video_type: Optional[str] = None) -> Optional[str]:
    """Returns canonical triplet key (e.g. 'E95' for EE95/EG95/ER95), or None for FUN_FACTS."""
    if (video_type or "").strip().upper() == "FUN_FACTS":
        return None
    m = _TRIPLET_ID_RE.match(str(script_id or "").strip().upper())
    if not m:
        return None
    return f"{m.group(1)}{m.group(2)}"


def _load_csv_pedagogy_index(
    base_dir: Optional[Path] = None,
) -> Tuple[Dict[str, Dict[str, str]], Dict[str, str]]:
    """
    Loads authoritative SUBJECT (from EXPRESSION CSVs, plus secondary CSVs) and
    PILLAR (from FUN_FACTS CSVs) keyed by script ID and triplet ID.
    """
    root = (Path(base_dir) if base_dir else BASE_DIR).resolve()
    cache_key = str(root)
    if cache_key in _CSV_PEDAGOGY_CACHE:
        return _CSV_PEDAGOGY_CACHE[cache_key]

    by_id: Dict[str, Dict[str, str]] = {}
    expression_subject_by_triplet: Dict[str, str] = {}
    csv_root = root / "input" / "csv"

    if csv_root.exists():
        # Read EXPRESSION and FUN_FACTS first so triplet lookup uses canonical linguistic SUBJECTs
        ordered_files = sorted(csv_root.rglob("*_READY_PROMPTS_EXPRESSION.csv"))
        ordered_files += sorted(csv_root.rglob("*_READY_PROMPTS_FUN_FACTS.csv"))
        ordered_files += sorted(csv_root.rglob("*_READY_PROMPTS_GAME.csv"))
        ordered_files += sorted(csv_root.rglob("*_READY_PROMPTS_ROLEPLAY.csv"))

        for csv_path in ordered_files:
            fname = csv_path.name.upper()
            is_expr_csv = fname.endswith("_READY_PROMPTS_EXPRESSION.CSV")
            is_ff_csv = fname.endswith("_READY_PROMPTS_FUN_FACTS.CSV")
            try:
                with open(csv_path, mode="r", encoding="utf-8-sig", errors="ignore") as fp:
                    for row in csv.DictReader(fp):
                        sid = (row.get("ID") or "").strip().upper()
                        if not sid:
                            continue
                        subj = (row.get("SUBJECT") or "").strip()
                        pillar = (row.get("PILLAR") or "").strip().upper()
                        entry = by_id.setdefault(sid, {"subject": "", "pillar": ""})
                        if subj and not entry["subject"]:
                            entry["subject"] = subj
                        if pillar and not entry["pillar"]:
                            entry["pillar"] = pillar
                        if is_expr_csv and subj:
                            t_id = compute_triplet_id(sid, "EXPRESSION")
                            if t_id:
                                expression_subject_by_triplet[t_id] = subj
                        elif is_ff_csv and pillar:
                            entry["pillar"] = pillar
            except Exception as exc:
                logger.debug("Could not index CSV %s: %s", csv_path, exc)

    _CSV_PEDAGOGY_CACHE[cache_key] = (by_id, expression_subject_by_triplet)
    return _CSV_PEDAGOGY_CACHE[cache_key]


def _resolve_theme(
    *,
    subcategory: Optional[str],
    pillar: Optional[str],
    expression_type: str,
    category: Optional[str] = None,
) -> str:
    """Maps canonical CSV SUBJECT / PILLAR to one unified cross-language snake_case theme slug."""
    for candidate in (pillar, subcategory, category):
        if not candidate:
            continue
        key = str(candidate).strip().lower()
        if key in SUBJECT_TO_THEME:
            return SUBJECT_TO_THEME[key]

    et = _normalize_expression_type(expression_type)
    fallback_by_expr = {
        "idiomatic": "idioms_expressions",
        "false_friend": "false_friends",
        "homophone": "pronunciation_minimal_pairs",
        "pronunciation": "pronunciation_minimal_pairs",
        "syllable_stress": "word_stress_heteronyms",
        "grammar_contrast": "grammar_structures",
        "preposition_usage": "prepositions_collocations",
        "cultural_phrase": "cultural_nuances",
        "etymology_fact": "etymology_word_origin",
        "silent_letters": "language_history",
    }
    return fallback_by_expr.get(et, "vocabulary_nuances")


def _clean_script_title(title: str) -> str:
    cleaned = str(title or "").strip()
    for _ in range(2):
        nxt = _TITLE_PREFIX_RE.sub("", cleaned).strip()
        if nxt == cleaned:
            break
        cleaned = nxt
    return cleaned or "Untitled"


def _strip_markdown_formatting(text: str) -> str:
    cleaned = re.sub(r"\*\*([^\n*]+?)\*\*", r"\1", text)
    cleaned = re.sub(r"__([^\n_]+?)__", r"\1", cleaned)
    cleaned = re.sub(r"(?<!\*)\*([^\n*]+?)\*(?!\*)", r"\1", cleaned)
    return cleaned


def _has_topic_script_mismatch(
    target_expression: str,
    title: str,
    sections: Dict[str, str],
) -> bool:
    """Detects stale metadata topics that have zero lexical overlap with the actual script."""
    words = [
        w for w in re.findall(r"[a-zA-ZÀ-ÿ]{5,}", (target_expression or "").lower())
        if w not in {"every", "single", "which", "these", "there", "about", "where", "should"}
    ]
    if len(words) < 3:
        return False
    haystack = " ".join([title or "", sections.get("hook", ""), sections.get("setup", ""), sections.get("discovery", "")[:350]]).lower()
    return not any(w in haystack for w in words)


def _is_placeholder_example(sentence: Optional[str]) -> bool:
    """Returns True if an example sentence is missing, contains quiz blanks, or includes author glosses."""
    if not sentence:
        return True
    s = str(sentence).strip()
    if not s or re.search(r"_{2,}", s):
        return True
    return bool(re.search(r"\([^)]*(?:=|vs\b|noun:|verb:)[^)]*\)", s, re.IGNORECASE))


def _is_stress_lesson(payload: Dict[str, Any]) -> bool:
    ped = payload.get("pedagogy") or {}
    if ped.get("expression_type") == "syllable_stress":
        return True
    target = str(ped.get("target_expression") or "")
    if re.search(r"\b(?:[A-Z]{2,}[a-z]{2,}|[a-z]{2,}[A-Z]{2,})\b", target):
        return True
    blob = " ".join(
        str(ped.get(k) or "")
        for k in ("target_expression", "subject", "subcategory", "lexical_field", "learning_objective")
    ).lower()
    return any(tok in blob for tok in ("word stress", "syllable stress", "stress shift", "heteronym"))


def _apply_stress_tailoring(payload: Dict[str, Any]) -> None:
    if not _is_stress_lesson(payload):
        return
    ped = payload["pedagogy"]
    if ped.get("expression_type") in ("", "pronunciation"):
        ped["expression_type"] = "syllable_stress"

    current = list(payload["exercise_config"].get("recommended_formats") or [])
    prioritized = ["stress_identification", "minimal_pair_choice"]
    for fmt in current:
        if fmt not in prioritized:
            prioritized.append(fmt)
            break
    if len(prioritized) < 3 and "context_fill_in" not in prioritized:
        prioritized.append("context_fill_in")
    payload["exercise_config"]["recommended_formats"] = prioritized[:3]


def _extract_script_title_and_sections(state: Dict[str, Any]) -> tuple[str, Dict[str, str]]:
    """Extracts clean title and ordered script sections from state dict."""
    content_meta = state.get("content_metadata") if isinstance(state.get("content_metadata"), dict) else {}
    raw_meta = state.get("metadata") if isinstance(state.get("metadata"), dict) else {}

    parsed_dict: Dict[str, Any] = {}
    meta_script = content_meta.get("script")
    if isinstance(meta_script, dict) and meta_script:
        parsed_dict = meta_script
    else:
        raw_script = state.get("script_text")
        if isinstance(raw_script, dict):
            parsed_dict = raw_script
        elif isinstance(raw_script, str) and raw_script.strip():
            try:
                loaded = json.loads(raw_script)
                if isinstance(loaded, dict):
                    parsed_dict = loaded
            except json.JSONDecodeError:
                parsed_dict = {"body": raw_script.strip()}

    title = _clean_script_title(
        _clean_opt_str(parsed_dict.get("title"))
        or _clean_opt_str(raw_meta.get("TITLE"))
        or _clean_opt_str(content_meta.get("topic"))
        or _clean_opt_str(state.get("id"))
        or "Untitled"
    )

    sections: Dict[str, str] = {}
    for k, v in parsed_dict.items():
        if str(k).strip().lower() == "title":
            continue
        if v is None:
            continue
        val_str = _strip_markdown_formatting(str(v).strip())
        if val_str:
            sections[str(k).strip()] = val_str

    return title, sections


def _infer_base_expression_type(
    video_type: str,
    special_treatment: Optional[str],
    game_archetype: Optional[str],
    subcategory: Optional[str],
) -> str:
    if special_treatment:
        return _normalize_expression_type(special_treatment)
    if game_archetype:
        return _normalize_expression_type(game_archetype)
    if subcategory:
        sub_low = subcategory.lower()
        if "idiom" in sub_low or "slang" in sub_low:
            return "idiomatic"
        if "false friend" in sub_low:
            return "false_friend"
        if "stress" in sub_low:
            return "syllable_stress"
        if "pronunciation" in sub_low or "phonetic" in sub_low:
            return "pronunciation"
        if "contrast" in sub_low or "grammar" in sub_low:
            return "grammar_contrast"
        if "vocabulary" in sub_low:
            return "vocabulary_nuance"
    if video_type == "FUN_FACTS":
        return "etymology_fact"
    return ""


def build_base_exercise_payload(
    script_id: str,
    state: Dict[str, Any],
    *,
    base_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Deterministically builds the clean external-AI exercise payload from a script state dict.
    Uses canonical CSV SUBJECT / PILLAR values for triplet consistency and omits level/difficulty.
    """
    sid = str(script_id or state.get("id") or "").strip().upper()
    lang_lower, vtype_lower = resolve_lang_and_type(sid, state)

    content_meta = state.get("content_metadata") if isinstance(state.get("content_metadata"), dict) else {}
    prompt_params = state.get("prompt_params") if isinstance(state.get("prompt_params"), dict) else {}

    raw_lang = _clean_opt_str(content_meta.get("language")) or lang_lower
    language = raw_lang.strip().capitalize()

    raw_vtype = _clean_opt_str(content_meta.get("video_type")) or vtype_lower
    video_type = raw_vtype.strip().upper()
    if video_type in ("FUNFACTS", "FUN FACT", "FACTS"):
        video_type = "FUN_FACTS"

    triplet_id = compute_triplet_id(sid, video_type)
    csv_by_id, expr_subject_by_triplet = _load_csv_pedagogy_index(base_dir=base_dir)
    csv_entry = csv_by_id.get(sid, {})

    title, sections = _extract_script_title_and_sections(state)

    target_expression = (
        _clean_opt_str(content_meta.get("target_expression"))
        or _clean_opt_str(prompt_params.get("TARGET_EXPRESSION"))
        or _clean_opt_str(prompt_params.get("target_expression"))
        or _clean_opt_str(prompt_params.get("EXPRESSION"))
        or _clean_opt_str(prompt_params.get("expression"))
        or _clean_opt_str(content_meta.get("topic"))
        or _clean_opt_str(prompt_params.get("TOPIC"))
        or _clean_opt_str(prompt_params.get("topic"))
        or sid
    )
    if video_type == "FUN_FACTS" and _has_topic_script_mismatch(target_expression, title, sections):
        logger.warning(
            "[%s] Topic mismatch detected ('%s' vs title '%s'); recovering target_expression from title.",
            sid,
            target_expression,
            title,
        )
        target_expression = title

    special_treatment = (
        _clean_opt_str(prompt_params.get("SPECIAL_TREATMENT"))
        or _clean_opt_str(prompt_params.get("special_treatment"))
    )
    game_archetype = (
        _clean_opt_str(content_meta.get("game_archetype"))
        or _clean_opt_str(prompt_params.get("GAME_ARCHETYPE"))
        or _clean_opt_str(prompt_params.get("game_archetype"))
    )
    fun_fact_pillar = (
        _clean_opt_str(prompt_params.get("PILLAR"))
        or _clean_opt_str(prompt_params.get("pillar"))
        or _clean_opt_str(csv_entry.get("pillar"))
    )
    fun_fact_format = (
        _clean_opt_str(prompt_params.get("FORMAT"))
        or _clean_opt_str(prompt_params.get("format"))
    )
    category = _clean_opt_str(content_meta.get("category"))

    # Canonical CSV SUBJECT (shared across the entire triad via EXPRESSION CSV) or FUN_FACTS PILLAR
    canonical_csv_subject = (
        (expr_subject_by_triplet.get(triplet_id) if triplet_id else None)
        or _clean_opt_str(csv_entry.get("subject"))
    )
    subject = (
        canonical_csv_subject
        or _clean_opt_str(prompt_params.get("SUBJECT"))
        or _clean_opt_str(prompt_params.get("subject"))
    )
    if video_type == "FUN_FACTS":
        subcategory = (
            (PILLAR_DISPLAY_LABELS.get(fun_fact_pillar.upper()) if fun_fact_pillar else None)
            or _clean_opt_str(content_meta.get("subcategory"))
        )
    else:
        subcategory = (
            canonical_csv_subject
            or _clean_opt_str(content_meta.get("subcategory"))
            or subject
        )

    lexical_field = (
        _clean_opt_str(prompt_params.get("LEXICAL_FIELD"))
        or _clean_opt_str(prompt_params.get("lexical_field"))
    )
    learning_objective = _clean_opt_str(content_meta.get("learning_objective")) or ""
    related_content = _clean_str_list(content_meta.get("related_content"), max_items=6)

    expression_type = _infer_base_expression_type(
        video_type=video_type,
        special_treatment=special_treatment,
        game_archetype=game_archetype,
        subcategory=subcategory,
    )
    theme = _resolve_theme(
        subcategory=subcategory,
        pillar=fun_fact_pillar,
        expression_type=expression_type,
        category=category,
    )

    scenario = (
        _clean_opt_str(content_meta.get("roleplay_scenario"))
        or _clean_opt_str(prompt_params.get("ROLEPLAY_SCENARIO"))
        or _clean_opt_str(prompt_params.get("roleplay_scenario"))
        or _clean_opt_str(prompt_params.get("SCENARIO"))
        or _clean_opt_str(prompt_params.get("scenario"))
    )
    example_sentence = (
        _clean_opt_str(prompt_params.get("CONTEXT"))
        or _clean_opt_str(prompt_params.get("context"))
    )
    emotional_trigger = (
        _clean_opt_str(prompt_params.get("EMOTIONAL_TRIGGER"))
        or _clean_opt_str(prompt_params.get("emotional_trigger"))
        or _clean_opt_str(content_meta.get("emotion"))
    )

    in_video_quiz = _clean_opt_str(content_meta.get("chalkboard_exercise"))

    recommended_formats = list(
        DEFAULT_FORMATS_BY_VIDEO_TYPE.get(
            video_type,
            ["meaning_in_context", "sentence_completion", "nuance_comparison"],
        )
    )

    base_payload = {
        "id": sid,
        "language": language,
        "video_type": video_type,
        "pedagogy": {
            "triplet_id": triplet_id,
            "target_expression": target_expression,
            "expression_type": expression_type,
            "category": category,
            "subcategory": subcategory,
            "theme": theme,
            "subject": subject,
            "lexical_field": lexical_field,
            "learning_objective": learning_objective,
            "game_archetype": game_archetype,
            "fun_fact_pillar": fun_fact_pillar,
            "fun_fact_format": fun_fact_format,
            "related_content": related_content,
        },
        "context": {
            "scenario": scenario,
            "example_sentence": example_sentence,
            "emotional_trigger": emotional_trigger,
        },
        "script": {
            "title": title,
            "sections": sections,
            "in_video_quiz": in_video_quiz,
        },
        "exercise_config": {
            "avoid_repeating_in_video_quiz": True,
            "recommended_formats": recommended_formats,
        },
    }
    _apply_stress_tailoring(base_payload)
    return base_payload


def _parse_json_object(raw_text: str) -> Dict[str, Any]:
    """Parses a JSON object from an LLM response, tolerating markdown code fences."""
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*\n?", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\n?```$", "", text).strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("LLM did not return a valid JSON object.")


def enrich_exercise_payload_with_llm(
    base_payload: Dict[str, Any],
    *,
    api_base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    model_name: Optional[str] = None,
    client: Any = None,
    timeout: float = 90.0,
) -> Dict[str, Any]:
    """
    Calls the local OpenAI-compatible LLM (llama-server / Gemma) to enrich pedagogy and
    recommended exercise formats while keeping id, language, video_type, and script immutable.
    """
    enriched = copy.deepcopy(base_payload)

    llm_client = client
    if llm_client is None:
        llm_client = OpenAI(
            base_url=api_base_url or LLM_API_BASE_URL,
            api_key=(api_key if api_key is not None else LLM_API_KEY) or "llama",
            timeout=httpx.Timeout(connect=10.0, read=timeout, write=15.0, pool=15.0),
        )

    user_prompt = (
        "Enrich the pedagogical classification, concise learning objective, related content, "
        "missing context fields, and recommended exercise formats for this Short:\n\n"
        + json.dumps(base_payload, ensure_ascii=False, indent=2)
    )

    base_kwargs: Dict[str, Any] = {
        "model": model_name or LLM_MODEL_NAME,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": 2048,
        "temperature": 0.2,
    }
    extended_kwargs = {
        **base_kwargs,
        "response_format": {"type": "json_object"},
        "extra_body": {"chat_template_kwargs": {"enable_thinking": False}},
    }

    def _call_llm() -> Any:
        try:
            return llm_client.chat.completions.create(**extended_kwargs)
        except TypeError:
            return llm_client.chat.completions.create(**base_kwargs)
        except Exception as exc:
            if getattr(exc, "status_code", None) == 400 or "400" in str(exc):
                return llm_client.chat.completions.create(**base_kwargs)
            raise

    suggestions: Optional[Dict[str, Any]] = None
    last_parse_err: Optional[Exception] = None
    for attempt in range(2):
        resp = _call_llm()
        content = ""
        finish_reason = None
        if getattr(resp, "choices", None):
            choice = resp.choices[0]
            finish_reason = getattr(choice, "finish_reason", None)
            msg = choice.message
            content = (getattr(msg, "content", None) or "").strip()

        try:
            suggestions = _parse_json_object(content)
            break
        except ValueError:
            preview = content[:160].replace("\n", " ") or "<empty>"
            last_parse_err = ValueError(
                f"LLM did not return a valid JSON object "
                f"(finish_reason={finish_reason}, content={preview!r})."
            )
            logger.warning("Attempt %d/2 failed to parse LLM JSON: %s", attempt + 1, last_parse_err)

    if suggestions is None:
        raise last_parse_err or ValueError("LLM did not return a valid JSON object.")

    # Merge ONLY allowed pedagogical/context/config keys; never overwrite deterministic identity/script
    pedagogy = enriched["pedagogy"]
    expr_type = _clean_opt_str(suggestions.get("expression_type"))
    if expr_type:
        expr_norm = _normalize_expression_type(expr_type)
        if expr_norm:
            pedagogy["expression_type"] = expr_norm
    elif pedagogy.get("expression_type"):
        pedagogy["expression_type"] = _normalize_expression_type(pedagogy["expression_type"])

    objective = _clean_opt_str(suggestions.get("learning_objective"))
    if objective:
        pedagogy["learning_objective"] = objective

    related = _clean_str_list(suggestions.get("related_content"), max_items=6)
    if related:
        pedagogy["related_content"] = related

    context_block = enriched["context"]
    if not context_block.get("scenario"):
        scen = _clean_opt_str(suggestions.get("scenario"))
        if scen:
            context_block["scenario"] = scen

    if _is_placeholder_example(context_block.get("example_sentence")):
        ex = _clean_opt_str(suggestions.get("example_sentence"))
        if ex and not _is_placeholder_example(ex):
            context_block["example_sentence"] = ex

    formats_raw = _clean_str_list(suggestions.get("recommended_formats"), max_items=5)
    formats_clean = [_to_snake_case(f) for f in formats_raw if _to_snake_case(f)]
    if len(formats_clean) >= 2:
        enriched["exercise_config"]["recommended_formats"] = formats_clean

    _apply_stress_tailoring(enriched)

    if not pedagogy.get("theme"):
        pedagogy["theme"] = _resolve_theme(
            subcategory=pedagogy.get("subcategory"),
            pillar=pedagogy.get("fun_fact_pillar"),
            expression_type=pedagogy.get("expression_type", ""),
            category=pedagogy.get("category"),
        )

    # Defense in depth: ensure omitted keys are never present
    for forbidden in ("difficulty", "level", "learner_ui_language"):
        enriched.pop(forbidden, None)
        enriched["exercise_config"].pop(forbidden, None)

    return enriched


def get_exercise_json_path(
    script_id: str,
    language: str,
    video_type: str,
    output_dir: Optional[Path] = None,
) -> Path:
    """Returns canonical per-script exercise JSON output path."""
    root = Path(output_dir) if output_dir else OUTPUT_DIR
    lang_dir = str(language or "english").strip().lower()
    type_dir = str(video_type or "expression").strip().lower()
    sid = str(script_id).strip().upper()
    return root / "exercise_exports" / lang_dir / type_dir / f"{sid}_exercise.json"


def write_exercise_json(payload: Dict[str, Any], output_dir: Optional[Path] = None) -> Path:
    """Writes a single script's exercise JSON payload to disk."""
    out_path = get_exercise_json_path(
        script_id=payload["id"],
        language=payload["language"],
        video_type=payload["video_type"],
        output_dir=output_dir,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def write_batch_exercise_json(
    payloads: List[Dict[str, Any]],
    batch_id: str,
    output_dir: Optional[Path] = None,
) -> Path:
    """Writes a combined JSON array of multiple exercise payloads for batch upload to an external AI."""
    root = Path(output_dir) if output_dir else OUTPUT_DIR
    safe_id = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(batch_id or "batch")).strip("_") or "batch"
    out_path = root / "exercise_exports" / "batches" / f"batch_{safe_id}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payloads, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path
