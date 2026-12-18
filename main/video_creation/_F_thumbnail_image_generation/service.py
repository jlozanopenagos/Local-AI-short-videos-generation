import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from config import (
    BASE_DIR,
    COMFY_API_URL,
    IMAGE_DEFAULT_HEIGHT,
    IMAGE_DEFAULT_WIDTH,
    IMAGE_WORKFLOW_PATH,
    INPUT_DIR,
    INPUT_IMAGES_DIR,
    THUMBNAIL_MODELS_DIR,
    get_script_output_dir,
    resolve_script_language,
    resolve_script_video_type,
)
from core.state_manager import StateManager
from video_creation._F_thumbnail_image_generation.core.editorial_brief import (
    EDITORIAL_COMFY_SIZE,
    EDITORIAL_NEGATIVE_PROMPT,
    EDITORIAL_OUTPUT_SIZE,
    build_fallback_editorial_brief,
    extract_expression_thumbnail_headline,
    generate_editorial_thumbnail_brief,
    split_highlight_headline,
)
from video_creation._F_thumbnail_image_generation.core.editorial_renderer import (
    render_editorial_thumbnail,
)
from video_creation._F_thumbnail_image_generation.core.fun_facts_discovery_brief import (
    FUN_FACTS_NEGATIVE_PROMPT,
    build_fallback_fun_facts_brief,
    extract_fun_facts_thumbnail_headline,
    generate_fun_facts_discovery_brief,
)
from video_creation._F_thumbnail_image_generation.core.fun_facts_discovery_renderer import (
    render_fun_facts_discovery_thumbnail,
)
from video_creation._F_thumbnail_image_generation.core.game_challenge_brief import (
    build_fallback_game_brief,
    extract_game_thumbnail_headline,
    generate_game_challenge_brief,
)
from video_creation._F_thumbnail_image_generation.core.game_challenge_renderer import (
    render_game_challenge_thumbnail,
)
from video_creation._F_thumbnail_image_generation.core.roleplay_cinematic_brief import (
    ROLEPLAY_NEGATIVE_PROMPT,
    build_fallback_roleplay_brief,
    extract_roleplay_thumbnail_headline,
    generate_roleplay_cinematic_brief,
)
from video_creation._F_thumbnail_image_generation.core.roleplay_cinematic_renderer import (
    render_roleplay_cinematic_thumbnail,
)
from video_creation._F_thumbnail_image_generation.core.thumbnail_renderer import (
    extract_thumbnail_title,
    render_thumbnail_chalkboard,
)

logger = logging.getLogger("video_creation.thumbnail_service")

_SPANISH_VARIANTS = ("latam", "spain")
_EDITORIAL_CATEGORIES = ("expression", "expressions", "idiom")
_GAME_CATEGORIES = ("game", "games", "quiz")
_ROLEPLAY_CATEGORIES = ("roleplay", "role_play", "dialogue")
_FUN_FACTS_CATEGORIES = ("fun_facts", "fun_fact", "funfacts", "funfact")


def is_editorial_expression_category(video_type: str) -> bool:
    """Returns True when the script belongs to the Playful Editorial EXPRESSION pipeline."""
    norm = (video_type or "").strip().lower().replace("-", "_").replace(" ", "_")
    return norm in _EDITORIAL_CATEGORIES


def is_game_challenge_category(video_type: str) -> bool:
    """Returns True when the script belongs to the Playful Challenge GAME pipeline."""
    norm = (video_type or "").strip().lower().replace("-", "_").replace(" ", "_")
    return norm in _GAME_CATEGORIES


def is_roleplay_cinematic_category(video_type: str) -> bool:
    """Returns True when the script belongs to the Cinematic Storytelling ROLEPLAY pipeline."""
    norm = (video_type or "").strip().lower().replace("-", "_").replace(" ", "_")
    return norm in _ROLEPLAY_CATEGORIES


def is_fun_facts_discovery_category(video_type: str) -> bool:
    """Returns True when the script belongs to the Illustrated Discovery FUN_FACTS pipeline."""
    norm = (video_type or "").strip().lower().replace("-", "_").replace(" ", "_")
    return norm in _FUN_FACTS_CATEGORIES


def _category_dir_candidates(video_type: str) -> List[str]:
    norm = (video_type or "expression").strip().lower().replace("-", "_").replace(" ", "_")
    if norm in ("fun_facts", "fun_fact", "funfacts", "funfact"):
        return ["fun_facts", "fun_fact"]
    if norm in ("expressions", "idiom"):
        return ["expression"]
    if norm in ("games", "quiz"):
        return ["game"]
    if norm in ("role_play", "dialogue"):
        return ["roleplay"]
    return [norm or "expression"]


def resolve_thumbnail_templates(
    lang_key: str,
    video_type: str,
    models_dir: Path,
) -> List[Tuple[Optional[str], Path]]:
    """Resolves matching master thumbnail templates for `(lang_key, video_type)`.

    - For `spanish`: returns `[("latam", ...), ("spain", ...)]` (all existing region variants).
    - For `english`, `french`, `italian`: returns `[(None, <category>/template.png)]`.
    - Falls back to legacy `<lang>/<lang>_thumbnail_model.png` (then `english/english_thumbnail_model.png`)
      when category subfolders are absent in isolated fixture workspaces.
    """
    lang = (lang_key or "english").strip().lower()
    cat_candidates = _category_dir_candidates(video_type)
    lang_dir = models_dir / lang

    for cat_name in cat_candidates:
        cat_dir = lang_dir / cat_name
        if not cat_dir.is_dir():
            continue

        if lang == "spanish":
            variants: List[Tuple[Optional[str], Path]] = []
            for variant in _SPANISH_VARIANTS:
                cand = cat_dir / f"{variant}.png"
                if cand.is_file():
                    variants.append((variant, cand))
            if variants:
                return variants

        tpl = cat_dir / "template.png"
        if tpl.is_file():
            return [(None, tpl)]

        pngs = sorted(cat_dir.glob("*.png"))
        if pngs:
            return [(None, pngs[0])]

    # Legacy single-template fallback (e.g. minimal test workspaces)
    legacy_lang = lang_dir / f"{lang}_thumbnail_model.png"
    if legacy_lang.is_file():
        return [(None, legacy_lang)]

    legacy_en = models_dir / "english" / "english_thumbnail_model.png"
    if legacy_en.is_file():
        return [(None, legacy_en)]

    raise FileNotFoundError(
        f"Thumbnail model image not found for language='{lang}', category='{cat_candidates[0]}' under {models_dir}"
    )


def _resolve_editorial_assets(b_dir: Path) -> Tuple[Path, Path]:
    """Resolves bundled commercial fonts dir and Tito isotipo PNG with BASE_DIR fallback."""
    fonts_dir = b_dir / "input" / "fonts"
    if not fonts_dir.is_dir():
        fonts_dir = INPUT_DIR / "fonts"

    isotipo_path = b_dir / "input" / "images" / "branding" / "tito_isotipo.png"
    if not isotipo_path.is_file():
        isotipo_path = INPUT_IMAGES_DIR / "branding" / "tito_isotipo.png"

    return fonts_dir, isotipo_path


def _resolve_modern_category_spec(video_type: str) -> Optional[Tuple[str, str, Any, str]]:
    """Returns `(category_key, brief_state_key, fallback_builder, negative_prompt)` for modern categories."""
    if is_editorial_expression_category(video_type):
        return ("EXPRESSION", "thumbnail_editorial_brief", build_fallback_editorial_brief, EDITORIAL_NEGATIVE_PROMPT)
    if is_game_challenge_category(video_type):
        return ("GAME", "thumbnail_game_brief", build_fallback_game_brief, EDITORIAL_NEGATIVE_PROMPT)
    if is_roleplay_cinematic_category(video_type):
        return ("ROLEPLAY", "thumbnail_roleplay_brief", build_fallback_roleplay_brief, ROLEPLAY_NEGATIVE_PROMPT)
    if is_fun_facts_discovery_category(video_type):
        return ("FUN_FACTS", "thumbnail_fun_facts_brief", build_fallback_fun_facts_brief, FUN_FACTS_NEGATIVE_PROMPT)
    return None


def resolve_thumbnail_prompt_info(
    script_data: Dict[str, Any],
    video_type: Optional[str] = None,
) -> Dict[str, Any]:
    """Resolves the active ComfyUI thumbnail image prompt, source, and layout metadata across all categories."""
    vtype = str(video_type or resolve_script_video_type(script_data) or "").strip()
    spec = _resolve_modern_category_spec(vtype)
    if spec is None:
        return {
            "thumbnail_prompt": "",
            "has_custom_thumbnail_prompt": False,
            "thumbnail_prompt_source": "none",
            "thumbnail_requires_illustration": False,
            "thumbnail_composition_family": "legacy_template",
            "thumbnail_negative_prompt": "",
        }

    category_key, brief_state_key, fallback_builder, neg_prompt = spec
    meta = script_data.get("content_metadata") if isinstance(script_data.get("content_metadata"), dict) else {}
    assets = script_data.get("assets") if isinstance(script_data.get("assets"), dict) else {}
    custom_prompt = str(meta.get("thumbnail_prompt") or "").strip()
    saved_brief = assets.get(brief_state_key)

    if (
        category_key == "EXPRESSION"
        and isinstance(saved_brief, dict)
        and saved_brief.get("composition_family") == "bento_contrast"
    ):
        saved_brief = None

    if isinstance(saved_brief, dict) and saved_brief:
        effective_brief = saved_brief
        base_source = "generated"
    else:
        effective_brief = fallback_builder(script_data)
        base_source = "preview"

    active_prompt = custom_prompt or str(effective_brief.get("illustration_prompt") or "").strip()
    source = "custom" if custom_prompt else base_source
    requires_illus = True if custom_prompt else bool(effective_brief.get("requires_illustration", False))
    comp_family = str(effective_brief.get("composition_family") or "")

    if custom_prompt:
        if category_key == "EXPRESSION" and comp_family == "bento_contrast":
            comp_family = "magazine_cover"
        elif category_key == "GAME" and comp_family != "guess_it":
            comp_family = "guess_it"

    return {
        "thumbnail_prompt": active_prompt,
        "has_custom_thumbnail_prompt": bool(custom_prompt),
        "thumbnail_prompt_source": source,
        "thumbnail_requires_illustration": requires_illus,
        "thumbnail_composition_family": comp_family,
        "thumbnail_negative_prompt": neg_prompt,
    }


def apply_custom_thumbnail_prompt_override(
    brief: Dict[str, Any],
    script_data: Dict[str, Any],
    video_type: Optional[str] = None,
) -> Dict[str, Any]:
    """Applies user-saved `content_metadata.thumbnail_prompt` and headline sync onto a thumbnail brief."""
    meta = script_data.get("content_metadata") if isinstance(script_data.get("content_metadata"), dict) else {}
    custom_prompt = str(meta.get("thumbnail_prompt") or "").strip()
    if not custom_prompt:
        return brief

    vtype = str(video_type or resolve_script_video_type(script_data) or "").strip()
    out = dict(brief)
    out["illustration_prompt"] = custom_prompt
    out["requires_illustration"] = True
    out["custom_prompt_override"] = True

    has_custom_title = bool(str(meta.get("thumbnail_title") or "").strip())
    if is_editorial_expression_category(vtype):
        headline = extract_expression_thumbnail_headline(script_data)
        lead_text, highlight_text = split_highlight_headline(headline)
        out["headline"] = headline
        out["lead_text"] = lead_text
        out["highlight_text"] = highlight_text
        out["composition_family"] = "magazine_cover"
        out["headline_zone"] = "top"
    elif is_game_challenge_category(vtype):
        if has_custom_title:
            out["prompt_headline"] = extract_game_thumbnail_headline(script_data)
        if out.get("composition_family") != "guess_it":
            out["composition_family"] = "guess_it"
    elif is_roleplay_cinematic_category(vtype):
        hl = extract_roleplay_thumbnail_headline(script_data)
        out["headline"] = hl
        out["layout_mode"] = "cinematic_scrim"
        cur_hi = str(out.get("highlight_word") or "").strip()
        if not cur_hi or cur_hi.lower() not in hl.lower():
            out["highlight_word"] = split_highlight_headline(hl)[1]
    elif is_fun_facts_discovery_category(vtype):
        if has_custom_title:
            out["headline_top"] = extract_fun_facts_thumbnail_headline(script_data)

    return out


def _generate_modern_thumbnail(
    script_data: Dict[str, Any],
    *,
    script_id: str,
    output_dir: Path,
    b_dir: Path,
    sm: StateManager,
    brief_generator: Any,
    renderer: Any,
    brief_state_key: str,
    default_requires_illustration: bool,
    filename_prefix_root: str,
    negative_prompt: str = EDITORIAL_NEGATIVE_PROMPT,
    editorial_brief: Optional[Dict[str, Any]] = None,
    comfy_client: Any = None,
    manage_llama: bool = True,
    use_comfy: bool = True,
    seed: Optional[int] = None,
    isotipo_path: Optional[Path] = None,
    fonts_dir: Optional[Path] = None,
) -> bool:
    """Shared 1080x1920 pipeline for modern categories (EXPRESSION, GAME, ROLEPLAY, FUN_FACTS):
    Gemma Art Director brief -> stop Gemma to free VRAM -> optional ComfyUI illustration -> Pillow render.
    """
    meta = script_data.get("content_metadata") if isinstance(script_data.get("content_metadata"), dict) else {}
    custom_prompt = str(meta.get("thumbnail_prompt") or "").strip()
    assets_existing = script_data.get("assets") if isinstance(script_data.get("assets"), dict) else {}

    brief = editorial_brief
    if brief is None:
        if custom_prompt:
            saved_brief = assets_existing.get(brief_state_key)
            if isinstance(saved_brief, dict) and saved_brief:
                brief = dict(saved_brief)
            else:
                brief = brief_generator(script_data, use_llm=False)
        else:
            use_llm = True
            llama_started = False
            try:
                if manage_llama:
                    from core.llama_manager import ensure_llama_running

                    llama_started = ensure_llama_running(timeout=180)
                    if not llama_started:
                        logger.warning(
                            "[%s] Local AI (Gemma) offline; using deterministic fallback brief.",
                            script_id,
                        )
                        use_llm = False
                brief = brief_generator(script_data, use_llm=use_llm)
            finally:
                if manage_llama and llama_started:
                    try:
                        from core.llama_manager import ensure_llama_stopped

                        ensure_llama_stopped()
                    except Exception as exc:
                        logger.warning("[%s] Could not stop llama-server cleanly: %s", script_id, exc)

    assert brief is not None
    brief = apply_custom_thumbnail_prompt_override(brief, script_data)

    raw_illus_path: Optional[Path] = None
    if brief.get("requires_illustration", default_requires_illustration) and brief.get("illustration_prompt") and use_comfy:
        client = comfy_client
        if client is None:
            from video_creation._C_image_generation.core.comfy_client import ImageComfyClient

            client = ImageComfyClient(COMFY_API_URL, IMAGE_WORKFLOW_PATH)

        raw_dest = output_dir / "thumbnail_illustration_raw.png"
        client.generate_image(
            prompt_text=brief["illustration_prompt"],
            filename_prefix=f"{filename_prefix_root}/{script_id}",
            dest_path=raw_dest,
            seed=seed,
            steps=6,
            width=EDITORIAL_COMFY_SIZE[0],
            height=EDITORIAL_COMFY_SIZE[1],
            negative_prompt=negative_prompt,
        )
        raw_illus_path = raw_dest

    resolved_fonts, resolved_isotipo = _resolve_editorial_assets(b_dir)
    dest_path = output_dir / "thumbnail.png"
    renderer(
        dest_path=dest_path,
        brief=brief,
        illustration_path=raw_illus_path,
        isotipo_path=isotipo_path or resolved_isotipo,
        fonts_dir=fonts_dir or resolved_fonts,
        target_size=EDITORIAL_OUTPUT_SIZE,
    )

    assets = script_data.setdefault("assets", {})
    assets["thumbnail_path"] = str(dest_path)
    assets.pop("thumbnail_variants", None)
    assets[brief_state_key] = brief
    script_data.setdefault("status", {})["thumbnail_generation"] = "done"
    sm.save_script_state(script_id, script_data)
    return True


def generate_thumbnail_for_script(
    script_data: dict,
    state_mgr: StateManager | None = None,
    base_dir: Path | None = None,
    input_images_dir: Path | None = None,
    *,
    editorial_brief: Optional[Dict[str, Any]] = None,
    comfy_client: Any = None,
    manage_llama: bool = True,
    use_comfy: bool = True,
    seed: Optional[int] = None,
    isotipo_path: Optional[Path] = None,
    fonts_dir: Optional[Path] = None,
) -> bool:
    """Renders category-specific thumbnail(s) for a single script and updates state.

    - EXPRESSION: Playful Editorial Design (1080x1920 single `thumbnail.png` across all 4 languages).
    - GAME: Playful Challenge Design (1080x1920 single `thumbnail.png` across all 4 languages).
    - ROLEPLAY / FUN_FACTS: retains the master template renderer (LatAm + Spain for Spanish).
    """
    b_dir = base_dir or BASE_DIR
    sm = state_mgr or StateManager(base_dir=b_dir)

    script_id = script_data.get("id")
    if not script_id:
        return False

    lang_key = resolve_script_language(script_data)
    video_type = resolve_script_video_type(script_data)

    output_dir = get_script_output_dir(script_id, lang_key, b_dir, video_type=video_type)
    output_dir.mkdir(parents=True, exist_ok=True)

    if is_editorial_expression_category(video_type):
        return _generate_modern_thumbnail(
            script_data,
            script_id=script_id,
            output_dir=output_dir,
            b_dir=b_dir,
            sm=sm,
            brief_generator=generate_editorial_thumbnail_brief,
            renderer=render_editorial_thumbnail,
            brief_state_key="thumbnail_editorial_brief",
            default_requires_illustration=True,
            filename_prefix_root="EditorialThumb",
            editorial_brief=editorial_brief,
            comfy_client=comfy_client,
            manage_llama=manage_llama,
            use_comfy=use_comfy,
            seed=seed,
            isotipo_path=isotipo_path,
            fonts_dir=fonts_dir,
        )

    if is_game_challenge_category(video_type):
        return _generate_modern_thumbnail(
            script_data,
            script_id=script_id,
            output_dir=output_dir,
            b_dir=b_dir,
            sm=sm,
            brief_generator=generate_game_challenge_brief,
            renderer=render_game_challenge_thumbnail,
            brief_state_key="thumbnail_game_brief",
            default_requires_illustration=False,
            filename_prefix_root="GameThumb",
            editorial_brief=editorial_brief,
            comfy_client=comfy_client,
            manage_llama=manage_llama,
            use_comfy=use_comfy,
            seed=seed,
            isotipo_path=isotipo_path,
            fonts_dir=fonts_dir,
        )

    if is_roleplay_cinematic_category(video_type):
        return _generate_modern_thumbnail(
            script_data,
            script_id=script_id,
            output_dir=output_dir,
            b_dir=b_dir,
            sm=sm,
            brief_generator=generate_roleplay_cinematic_brief,
            renderer=render_roleplay_cinematic_thumbnail,
            brief_state_key="thumbnail_roleplay_brief",
            default_requires_illustration=True,
            filename_prefix_root="RoleplayThumb",
            negative_prompt=ROLEPLAY_NEGATIVE_PROMPT,
            editorial_brief=editorial_brief,
            comfy_client=comfy_client,
            manage_llama=manage_llama,
            use_comfy=use_comfy,
            seed=seed,
            isotipo_path=isotipo_path,
            fonts_dir=fonts_dir,
        )

    if is_fun_facts_discovery_category(video_type):
        return _generate_modern_thumbnail(
            script_data,
            script_id=script_id,
            output_dir=output_dir,
            b_dir=b_dir,
            sm=sm,
            brief_generator=generate_fun_facts_discovery_brief,
            renderer=render_fun_facts_discovery_thumbnail,
            brief_state_key="thumbnail_fun_facts_brief",
            default_requires_illustration=False,
            filename_prefix_root="FunFactsThumb",
            negative_prompt=FUN_FACTS_NEGATIVE_PROMPT,
            editorial_brief=editorial_brief,
            comfy_client=comfy_client,
            manage_llama=manage_llama,
            use_comfy=use_comfy,
            seed=seed,
            isotipo_path=isotipo_path,
            fonts_dir=fonts_dir,
        )

    in_dir = input_images_dir or (
        THUMBNAIL_MODELS_DIR if b_dir == BASE_DIR else b_dir / "input" / "images" / "thumbnail_models"
    )
    if not in_dir.exists():
        in_dir = Path(__file__).parent / "input_images"

    has_explicit_thumb_title = bool(str((script_data.get("content_metadata") or {}).get("thumbnail_title") or "").strip())
    title_text = extract_thumbnail_title(script_data)
    templates = resolve_thumbnail_templates(lang_key, video_type, in_dir)
    target_size = (IMAGE_DEFAULT_WIDTH, IMAGE_DEFAULT_HEIGHT)

    assets = script_data.setdefault("assets", {})
    if len(templates) == 1 and templates[0][0] is None:
        _variant, template_path = templates[0]
        dest_path = output_dir / "thumbnail.png"
        render_thumbnail_chalkboard(
            reference_image_path=template_path,
            title_text=title_text,
            dest_path=dest_path,
            target_size=target_size,
            category=video_type,
            strip_prefix=not has_explicit_thumb_title,
        )
        assets["thumbnail_path"] = str(dest_path)
        assets.pop("thumbnail_variants", None)
    else:
        variant_paths = {}
        for variant, template_path in templates:
            v_key = variant or "default"
            dest_path = output_dir / f"thumbnail_{v_key}.png"
            render_thumbnail_chalkboard(
                reference_image_path=template_path,
                title_text=title_text,
                dest_path=dest_path,
                target_size=target_size,
                category=video_type,
                strip_prefix=not has_explicit_thumb_title,
            )
            variant_paths[v_key] = str(dest_path)

        assets["thumbnail_variants"] = variant_paths
        assets["thumbnail_path"] = variant_paths.get("latam") or next(iter(variant_paths.values()))

    script_data.setdefault("status", {})["thumbnail_generation"] = "done"
    sm.save_script_state(script_id, script_data)
    return True
