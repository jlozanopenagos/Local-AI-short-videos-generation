"""
webui/jobs/adapters/thumbnails.py — Stage F (Thumbnail Generation) adapter.

Routes EXPRESSION, GAME, ROLEPLAY, and FUN_FACTS scripts through the unified
1080x1920 Phase 1 (Gemma Art Director with batch visual diversity) -> stop Gemma to
free VRAM -> Phase 2 (conditional ComfyUI illustration + Pillow composition) pipeline.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from config import COMFY_API_URL, IMAGE_WORKFLOW_PATH, resolve_script_video_type
from core.llama_manager import ensure_llama_running, ensure_llama_stopped
from core.state_manager import StateManager
from video_creation._F_thumbnail_image_generation.core.editorial_brief import (
    COMPOSITION_FAMILIES,
    CURATED_EDITORIAL_COLOR_SETS,
    generate_editorial_thumbnail_brief,
)
from video_creation._F_thumbnail_image_generation.core.fun_facts_discovery_brief import (
    _CURATED_DISCOVERY_COLOR_SETS,
    generate_fun_facts_discovery_brief,
)
from video_creation._F_thumbnail_image_generation.core.game_challenge_brief import (
    _CURATED_GAME_COLOR_SETS,
    generate_game_challenge_brief,
)
from video_creation._F_thumbnail_image_generation.core.roleplay_cinematic_brief import (
    _CURATED_ROLEPLAY_BAR_THEMES,
    CINEMATIC_FAMILIES,
    generate_roleplay_cinematic_brief,
)
from video_creation._F_thumbnail_image_generation.service import (
    apply_custom_thumbnail_prompt_override,
    generate_thumbnail_for_script,
    is_editorial_expression_category,
    is_fun_facts_discovery_category,
    is_game_challenge_category,
    is_roleplay_cinematic_category,
)
from webui.jobs.adapters.base import BaseStageAdapter


_EXPRESSION_ARCHETYPE_ROTATION: Tuple[str, ...] = ("magazine_cover",)

_CATEGORY_COLOR_SETS: Dict[str, Tuple[Dict[str, str], ...]] = {
    "EXPRESSION": CURATED_EDITORIAL_COLOR_SETS,
    "GAME": _CURATED_GAME_COLOR_SETS,
    "ROLEPLAY": _CURATED_ROLEPLAY_BAR_THEMES,
    "FUN_FACTS": _CURATED_DISCOVERY_COLOR_SETS,
}


def _pick_rotated(items: Tuple[Any, ...], idx: int, avoid: set[str], *, key: Optional[str] = None) -> Any:
    n = len(items)
    for offset in range(n):
        cand = items[(idx + offset) % n]
        val = str(cand.get(key) or cand.get("bg_hex") or "") if isinstance(cand, dict) and key else str(cand)
        if val.upper() not in avoid and val not in avoid:
            return cand
    return items[idx % n]


class ThumbnailsAdapter(BaseStageAdapter):
    """Executes Stage F thumbnail generation with category-aware VRAM management."""

    def __init__(self, base_dir: Path | None = None):
        self.base_dir = base_dir or BASE_DIR

    def run(
        self,
        script_ids: List[str],
        options: Dict[str, Any],
        emit_log: Callable[[str], None],
        emit_progress: Callable[[int, int, str], None],
        check_cancelled: Callable[[], bool],
    ) -> Dict[str, Any]:
        sm = StateManager(base_dir=self.base_dir)
        force = bool(options.get("force", False))

        total = len(script_ids)
        success_count = 0
        failed_ids: List[str] = []

        emit_log(f"Starting Thumbnail Generation for {total} script(s)...")

        # Partition actionable scripts into modern Gemma-assisted categories vs legacy template categories
        pending_modern: List[Tuple[str, Dict[str, Any], str]] = []
        pending_legacy: List[Tuple[str, Dict[str, Any]]] = []

        for script_id in script_ids:
            if not sm.script_exists(script_id):
                emit_log(f"[{script_id}] ERROR: Script state does not exist in state/.")
                failed_ids.append(script_id)
                continue

            state_data = sm.get_script_state(script_id)
            status = state_data.get("status", {})
            if not force and status.get("thumbnail_generation") == "done":
                emit_log(f"[{script_id}] Thumbnail already exists — skipping (use force to overwrite).")
                success_count += 1
                continue

            vtype = resolve_script_video_type(state_data)
            if is_editorial_expression_category(vtype):
                pending_modern.append((script_id, state_data, "EXPRESSION"))
            elif is_game_challenge_category(vtype):
                pending_modern.append((script_id, state_data, "GAME"))
            elif is_roleplay_cinematic_category(vtype):
                pending_modern.append((script_id, state_data, "ROLEPLAY"))
            elif is_fun_facts_discovery_category(vtype):
                pending_modern.append((script_id, state_data, "FUN_FACTS"))
            else:
                pending_legacy.append((script_id, state_data))

        processed = success_count + len(failed_ids)
        max_attempts = int(options.get("max_attempts", 3))

        # ── Category Group A: EXPRESSION, GAME, ROLEPLAY, FUN_FACTS (Gemma Brief -> stop Gemma -> optional ComfyUI -> 1080x1920) ──
        if pending_modern and not check_cancelled():
            briefs: Dict[str, Dict[str, Any]] = {}
            any_needs_llm = any(
                not str((sd.get("content_metadata") or {}).get("thumbnail_prompt") or "").strip()
                for _, sd, _ in pending_modern
            )
            if any_needs_llm:
                emit_log(
                    f"Phase 1 (Art Director): Preparing Local AI (Gemma) for "
                    f"{len(pending_modern)} brief(s)..."
                )
                llama_ready = ensure_llama_running(timeout=180)
            else:
                emit_log(
                    f"Phase 1 (Art Director): Using custom thumbnail prompts for all "
                    f"{len(pending_modern)} script(s) (skipping Gemma)."
                )
                llama_ready = False
            try:
                if any_needs_llm and not llama_ready:
                    emit_log("WARNING: Local AI (Gemma) offline; using deterministic fallback briefs.")
                recent_bgs: Dict[str, List[str]] = {k: [] for k in _CATEGORY_COLOR_SETS}
                recent_families: Dict[str, List[str]] = {k: [] for k in _CATEGORY_COLOR_SETS}
                cat_idx: Dict[str, int] = {k: 0 for k in _CATEGORY_COLOR_SETS}

                for script_id, state_data, kind in pending_modern:
                    if check_cancelled():
                        emit_log(f"Job cancelled by user while preparing brief for {script_id}.")
                        break

                    idx = cat_idx[kind]
                    avoid_bgs = list(dict.fromkeys(recent_bgs[kind][-4:]))
                    if kind in ("EXPRESSION", "GAME", "FUN_FACTS") and "#071C40" in recent_bgs[kind][-6:]:
                        if "#071C40" not in avoid_bgs:
                            avoid_bgs.append("#071C40")

                    avoid_set_upper = {c.upper() for c in avoid_bgs}
                    bg_field = "bar_bg_hex" if kind == "ROLEPLAY" else "bg_hex"
                    pref_color_set = _pick_rotated(
                        _CATEGORY_COLOR_SETS[kind],
                        idx,
                        avoid_set_upper,
                        key=bg_field,
                    )

                    fam_win = 3 if kind == "ROLEPLAY" else (1 if kind == "EXPRESSION" else 2)
                    avoid_fams = list(dict.fromkeys(recent_families[kind][-fam_win:]))
                    suggested_fam = ""
                    if kind == "EXPRESSION":
                        suggested_fam = _pick_rotated(_EXPRESSION_ARCHETYPE_ROTATION, idx, set(avoid_fams))
                    elif kind == "ROLEPLAY":
                        suggested_fam = _pick_rotated(CINEMATIC_FAMILIES, idx, set(avoid_fams))

                    diversity_context: Dict[str, Any] = {
                        "avoid_bg_colors": avoid_bgs,
                        "preferred_color_set": pref_color_set,
                        "avoid_families": avoid_fams,
                        "suggested_family": suggested_fam,
                    }
                    if kind == "ROLEPLAY":
                        diversity_context["avoid_layout_modes"] = []
                        diversity_context["suggested_layout_mode"] = "cinematic_scrim"

                    has_custom_prompt = bool(
                        str((state_data.get("content_metadata") or {}).get("thumbnail_prompt") or "").strip()
                    )
                    brief_use_llm = llama_ready and not has_custom_prompt

                    if kind == "GAME":
                        brief = generate_game_challenge_brief(
                            state_data, use_llm=brief_use_llm, diversity_context=diversity_context
                        )
                    elif kind == "ROLEPLAY":
                        brief = generate_roleplay_cinematic_brief(
                            state_data, use_llm=brief_use_llm, diversity_context=diversity_context
                        )
                    elif kind == "FUN_FACTS":
                        brief = generate_fun_facts_discovery_brief(
                            state_data, use_llm=brief_use_llm, diversity_context=diversity_context
                        )
                    else:
                        brief = generate_editorial_thumbnail_brief(
                            state_data, use_llm=brief_use_llm, diversity_context=diversity_context
                        )

                    if has_custom_prompt:
                        brief = apply_custom_thumbnail_prompt_override(brief, state_data, kind)

                    recent_bgs[kind].append(str(brief.get("bg_hex") or "").upper())
                    fam_used = str(brief.get("composition_family") or "")
                    if kind != "EXPRESSION" or fam_used != "bento_contrast":
                        recent_families[kind].append(fam_used)
                    cat_idx[kind] = idx + 1

                    briefs[script_id] = brief
                    headline_preview = (
                        brief.get("prompt_headline")
                        or brief.get("headline")
                        or brief.get("headline_top")
                        or ""
                    )
                    custom_tag = " [custom prompt]" if has_custom_prompt else ""
                    emit_log(
                        f"[{script_id}] {kind} brief -> family={brief['composition_family']}, "
                        f"bg={brief['bg_hex']}, comfy={bool(brief.get('requires_illustration'))}, "
                        f"headline='{headline_preview}'{custom_tag}"
                    )
            finally:
                if llama_ready:
                    emit_log("Stopping Local AI (Gemma) to release VRAM before ComfyUI...")
                    ensure_llama_stopped()

            if not check_cancelled():
                comfy_client = None
                needs_comfy = any(
                    bool(b.get("requires_illustration", False) and b.get("illustration_prompt"))
                    for b in briefs.values()
                )
                if needs_comfy:
                    if llama_ready:
                        time.sleep(2.0)
                        try:
                            import requests as _requests

                            _requests.post(
                                f"{COMFY_API_URL.rstrip('/')}/free",
                                json={"unload_models": False, "free_memory": True},
                                timeout=4.0,
                            )
                        except Exception:
                            pass
                    try:
                        from config.health import prevent_windows_throttling

                        prevent_windows_throttling(verbose=False)
                    except Exception:
                        pass
                    from video_creation._C_image_generation.core.comfy_client import ImageComfyClient

                    comfy_client = ImageComfyClient(COMFY_API_URL, IMAGE_WORKFLOW_PATH)

                for script_id, state_data, kind in pending_modern:
                    if check_cancelled():
                        emit_log(f"Job cancelled by user at script {script_id}.")
                        break

                    emit_progress(processed, total, script_id)
                    brief = briefs.get(script_id)
                    label = (
                        "Playful Challenge Design thumbnail"
                        if kind == "GAME"
                        else "Cinematic Storytelling thumbnail"
                        if kind == "ROLEPLAY"
                        else "Illustrated Discovery thumbnail"
                        if kind == "FUN_FACTS"
                        else "Playful Editorial thumbnail"
                    )
                    ok = self._render_with_retries(
                        script_id=script_id,
                        state_data=state_data,
                        sm=sm,
                        max_attempts=max_attempts,
                        emit_log=emit_log,
                        check_cancelled=check_cancelled,
                        render_label=label,
                        extra_kwargs={
                            "editorial_brief": brief,
                            "comfy_client": comfy_client,
                            "manage_llama": False,
                        },
                    )
                    processed += 1
                    if ok:
                        success_count += 1
                    elif not check_cancelled():
                        failed_ids.append(script_id)

        # ── Category Group B: GAME / ROLEPLAY / FUN_FACTS (CPU template renderer) ──
        for script_id, state_data in pending_legacy:
            if check_cancelled():
                emit_log(f"Job cancelled by user at script {script_id}.")
                break

            emit_progress(processed, total, script_id)
            ok = self._render_with_retries(
                script_id=script_id,
                state_data=state_data,
                sm=sm,
                max_attempts=max_attempts,
                emit_log=emit_log,
                check_cancelled=check_cancelled,
                render_label="template thumbnail",
                extra_kwargs={},
            )
            processed += 1
            if ok:
                success_count += 1
            elif not check_cancelled():
                failed_ids.append(script_id)

        emit_progress(total, total, None)
        emit_log(f"Thumbnail job finished: {success_count}/{total} successful.")
        return {
            "success_count": success_count,
            "failed_ids": failed_ids,
            "total": total,
        }

    def _render_with_retries(
        self,
        *,
        script_id: str,
        state_data: Dict[str, Any],
        sm: StateManager,
        max_attempts: int,
        emit_log: Callable[[str], None],
        check_cancelled: Callable[[], bool],
        render_label: str,
        extra_kwargs: Dict[str, Any],
    ) -> bool:
        last_err = ""
        for attempt in range(1, max_attempts + 1):
            if check_cancelled():
                emit_log(f"Job cancelled by user at script {script_id}.")
                return False

            try:
                emit_log(f"[{script_id}] Rendering {render_label} (attempt {attempt}/{max_attempts})...")
                t0 = time.time()
                ok = generate_thumbnail_for_script(
                    state_data,
                    state_mgr=sm,
                    base_dir=self.base_dir,
                    **extra_kwargs,
                )
                dur = time.time() - t0
                if ok:
                    emit_log(f"[{script_id}] ✓ Thumbnail successfully rendered in {dur:.1f}s.")
                    return True
                last_err = f"Process returned false after {dur:.1f}s"
                emit_log(f"[{script_id}] Thumbnail attempt {attempt}/{max_attempts} failed.")
                if attempt < max_attempts:
                    time.sleep(1.0)
            except Exception as exc:
                last_err = str(exc)
                emit_log(f"[{script_id}] Thumbnail attempt {attempt}/{max_attempts} exception: {last_err}")
                if attempt < max_attempts:
                    time.sleep(1.0)

        if not check_cancelled():
            emit_log(f"[{script_id}] ERROR: Thumbnail generation failed after {max_attempts} attempts: {last_err}")
        return False

