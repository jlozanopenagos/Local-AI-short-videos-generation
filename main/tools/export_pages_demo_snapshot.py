"""
export_pages_demo_snapshot.py — Exports a sanitized, lightweight static snapshot of curated scripts
for the GitHub Pages interactive portfolio demo (`main/webui/frontend/public/demo/`).

Usage:
    py main/tools/export_pages_demo_snapshot.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# pyrefly: ignore[missing-import]
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from config.settings import resolve_script_video_type  # noqa: E402
from video_creation._B_voice_generation.elevenlabs.tags import estimate_script_credits  # noqa: E402
# pyrefly: ignore[missing-import]
from webui.routers.scripts import get_script  # noqa: E402

CURATED_DEMO_IDS: List[str] = [
    "EE01", "EG01", "ER01", "EF01",
    "FE01", "FG01", "FR01", "FF04",
    "IE01", "IG01", "IR01", "IF01",
    "SE01", "SG27", "SR01", "SF01",
]

# 1 showcase full-video + audio per language & per category (keeps repo compact)
VIDEO_SHOWCASE_IDS = {"EE01", "FG01", "IR01", "SF01"}

DEMO_DIR = BASE_DIR / "webui" / "frontend" / "public" / "demo"
MEDIA_DIR = DEMO_DIR / "media"
OUTPUT_JSON = DEMO_DIR / "demo_data.json"

_FFMPEG_CANDIDATES = [
    Path(r"D:\AI_video_generation\bin\ffmpeg.exe"),
    BASE_DIR / "video_creation" / "_G_video_assembly" / "ffmpeg.exe",
]


def _resolve_ffmpeg() -> str:
    for cand in _FFMPEG_CANDIDATES:
        if cand.is_file():
            return str(cand)
    return shutil.which("ffmpeg") or "ffmpeg"


def _export_webp(src: Path, dest: Path, *, max_height: int = 720, quality: int = 82) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as img:
        im = img.convert("RGB")
        w, h = im.size
        if h > max_height:
            new_w = max(2, int(round(w * (max_height / h))))
            im = im.resize((new_w, max_height), Image.Resampling.LANCZOS)
        im.save(dest, "WEBP", quality=quality, method=6)
    return f"demo/media/{dest.name}"


def _export_mp4(ffmpeg_bin: str, src: Path, dest: Path) -> Optional[str]:
    if not src.is_file():
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i", str(src),
        "-vf", "scale=480:-2",
        "-c:v", "libx264",
        "-crf", "28",
        "-preset", "fast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "96k",
        "-movflags", "+faststart",
        str(dest),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"demo/media/{dest.name}"


def _export_mp3(ffmpeg_bin: str, src: Path, dest: Path) -> Optional[str]:
    if not src.is_file():
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i", str(src),
        "-vn",
        "-c:a", "libmp3lame",
        "-b:a", "64k",
        str(dest),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"demo/media/{dest.name}"


_ABS_PATH_RE = re.compile(r"[A-Za-z]:\\[^\s\"']+|/Users/[^\s\"']+|/home/[^\s\"']+")


def _sanitize_private_strings(obj: Any) -> Any:
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            # Keep clean relative demo/media/... strings; redact host filesystem paths
            if k in {"image_dir", "audio_path", "final_video", "final_video_path", "video_path", "thumbnail_path", "exercise_json_path"}:
                cleaned[k] = None
                continue
            cleaned[k] = _sanitize_private_strings(v)
        return cleaned
    if isinstance(obj, list):
        return [_sanitize_private_strings(x) for x in obj]
    if isinstance(obj, str):
        if obj.startswith("demo/media/") or obj.startswith("http://") or obj.startswith("https://"):
            return obj
        return _ABS_PATH_RE.sub(lambda m: f"<local-workspace>/{Path(m.group(0)).name}", obj)
    return obj


def _build_demo_jobs() -> List[Dict[str, Any]]:
    now = 1797530000.0
    return [
        {
            "job_id": "demo_job_thumb_01",
            "stage": "thumbnails",
            "status": "completed",
            "script_ids": ["EE01", "EG01", "ER01", "EF01", "SE01", "SG27"],
            "options": {"force": True},
            "progress": {"current": 6, "total": 6, "current_script": "SG27", "stage_label": "Completed (6/6)"},
            "logs": [
                "[14:23:59] Job enqueued for 6 script(s).",
                "[14:23:59] Executing stage 'thumbnails'...",
                "[14:24:01] [LlamaServer] Spawning local Gemma Art Director session...",
                "[14:24:28] [ONLINE] Gemma ready in 27.2s",
                "[14:24:31] [EE01] EXPRESSION brief -> family=magazine_cover, comfy=True, headline='Break a leg'",
                "[14:24:34] [EG01] GAME brief -> family=choice, bg=#6246EA, comfy=False, headline=\"Better than 'Good luck'?\"",
                "[14:24:37] [ER01] ROLEPLAY brief -> family=emotional_close_up, layout=cinematic_scrim, comfy=True",
                "[14:24:40] [EF01] FUN_FACTS brief -> family=artifact_focus, layout=atlas_split_header, comfy=True",
                "[14:24:42] Stopping Local AI (Gemma) to release ~2.0 GB VRAM before ComfyUI...",
                "[14:24:42] [LlamaServer] VRAM released cleanly.",
                "[14:25:18] [ComfyUI] Rendered EE01, ER01, EF01 illustrations -> Pillow 1080x1920 composited.",
                "[14:25:21] [SG27] Rendered Tactile Spot-The-Error UI in Pillow (1.1s).",
                "[14:25:22] Thumbnail job finished: 6/6 successful.",
            ],
            "error": None,
            "created_at": now - 3600,
            "started_at": now - 3598,
            "finished_at": now - 3515,
        },
        {
            "job_id": "demo_job_img_02",
            "stage": "images",
            "status": "completed",
            "script_ids": ["IR01", "FR01", "SR01"],
            "options": {"preserve_general_prompt": True},
            "progress": {"current": 3, "total": 3, "current_script": "SR01", "stage_label": "Completed (3/3)"},
            "logs": [
                "[14:10:02] [Phase 1/2] Crafting storyboard visual prompts for 3 script(s) with single LLM session...",
                "[14:10:15]   [IR01] Preserving saved General Prompt and regenerating 6 camera-first scene prompts...",
                "[14:10:22]   [IR01] ✓ Storyboard prompts saved (6/6).",
                "[14:10:31]   [FR01] ✓ Storyboard prompts saved (6/6).",
                "[14:10:39]   [SR01] ✓ Storyboard prompts saved (6/6).",
                "[14:10:40] [GPU Handoff] Stopping LLM server once to release ~2.0 GB VRAM for ComfyUI...",
                "[14:12:45] [Phase 2/2] ComfyUI Z-Image-Turbo rendered 18 vertical illustrations (seed continuity locked).",
                "[14:12:46] Stage 'images' finished: 3/3 scripts successful.",
            ],
            "error": None,
            "created_at": now - 7200,
            "started_at": now - 7198,
            "finished_at": now - 7034,
        },
        {
            "job_id": "demo_job_voice_03",
            "stage": "voice",
            "status": "completed",
            "script_ids": ["EE01", "FG01", "IR01", "SF01"],
            "options": {"voice_provider": "auto", "elevenlabs_model": "eleven_v3"},
            "progress": {"current": 4, "total": 4, "current_script": "SF01", "stage_label": "Completed (4/4)"},
            "logs": [
                "[13:45:10] Hybrid Voice Router: Auto (Roleplay/Expression/Fun Facts -> ElevenLabs v3 | Game -> Local Qwen3-TTS)",
                "[13:45:14]   [EE01] ElevenLabs eleven_v3 -> rendered master WAV (812 credits).",
                "[13:45:32]   [FG01] Local Qwen3-TTS (ComfyUI) -> rendered master WAV (0 ElevenLabs credits).",
                "[13:45:38]   [IR01] ElevenLabs eleven_v3 -> 3 speakers cast with LRU rotation (1,148 credits).",
                "[13:45:43]   [SF01] ElevenLabs eleven_v3 -> rendered master WAV (764 credits).",
                "[13:45:44] Voice stage finished: 4/4 tracks exported.",
            ],
            "error": None,
            "created_at": now - 10800,
            "started_at": now - 10799,
            "finished_at": now - 10765,
        },
        {
            "job_id": "demo_job_asm_04",
            "stage": "assembly",
            "status": "completed",
            "script_ids": ["EE01", "FG01", "IR01", "SF01"],
            "options": {"keep_subtitles": False},
            "progress": {"current": 4, "total": 4, "current_script": "SF01", "stage_label": "Completed (4/4)"},
            "logs": [
                "[13:50:00] Starting Video Assembly (Whisper word alignment + ASS non-overlap guard + FFmpeg 9:16 H.264)...",
                "[13:50:19]   [EE01] ✓ Assembled vertical MP4 (43.2s, 1080x1920).",
                "[13:50:35]   [FG01] ✓ Assembled vertical MP4 with chalkboard reveal (41.8s, 1080x1920).",
                "[13:50:54]   [IR01] ✓ Assembled vertical MP4 with multi-speaker roleplay pacing (64.5s, 1080x1920).",
                "[13:51:12]   [SF01] ✓ Assembled vertical MP4 (46.0s, 1080x1920).",
                "[13:51:13] Assembly complete: 4/4 videos ready for review and Google Drive upload.",
            ],
            "error": None,
            "created_at": now - 10200,
            "started_at": now - 10198,
            "finished_at": now - 10125,
        },
    ]


def _build_demo_sheets_sync() -> Dict[str, Any]:
    return {
        "status": "completed",
        "progress": 100,
        "current_step": "Demo snapshot: last editorial sync sample",
        "step_number": 5,
        "total_steps": 5,
        "logs": [
            "[Sheets Sync] Connected to Google Apps Script endpoint (sample log).",
            "[Sheets Sync] Fetched 16 reviewed spreadsheets across 4 languages x 4 formats.",
            "[Sheets Sync] Compared Column D (SCRIPT_CHANGED) vs local main/state/*.json files.",
            "[Sheets Sync] Updated 3 modified scripts and invalidated downstream audio/assembly cleanly.",
        ],
        "result": {
            "sync_mode": "scripts",
            "purged_csvs": ["english_expression_script_to_change.csv", "spanish_game_script_to_change.csv"],
            "fetched_files": [
                {"filename": "english_expression_script_to_change.csv", "count": 48},
                {"filename": "french_game_script_to_change.csv", "count": 48},
                {"filename": "italian_roleplay_script_to_change.csv", "count": 48},
                {"filename": "spanish_fun_facts_script_to_change.csv", "count": 24},
            ],
            "total_fetched": 168,
            "changed_count": 2,
            "identical_count": 166,
            "updated_count": 2,
            "failed_count": 0,
            "updated_records": [
                {
                    "id": "SG27",
                    "file": "spanish/game/script_SG27.json",
                    "words_current": 86,
                    "words_new": 89,
                    "delta_words": "+3",
                    "diff_preview": "Updated challenge phrasing and anti-spoiler answer punchline.",
                    "status": "updated",
                },
                {
                    "id": "EE01",
                    "file": "english/expression/script_EE01.json",
                    "words_current": 94,
                    "words_new": 96,
                    "delta_words": "+2",
                    "diff_preview": "Tightened backstage theater example line for natural TTS cadence.",
                    "status": "updated",
                },
            ],
            "missing_ids": [],
        },
        "error": None,
        "started_at": 1797520000.0,
        "finished_at": 1797520014.0,
        "existing_csv_count": 16,
    }


def _build_demo_elevenlabs_status() -> Dict[str, Any]:
    return {
        "configured": True,
        "default_provider": "auto",
        "default_model": "eleven_v3",
        "hybrid_types": ["roleplay", "expression", "fun_facts"],
        "models": [
            {"id": "eleven_v3", "label": "Eleven v3 (Most Expressive)", "credits_per_char": 1.0, "supports_audio_tags": True},
            {"id": "eleven_multilingual_v2", "label": "Multilingual v2 (Classic Stable)", "credits_per_char": 1.0, "supports_audio_tags": False},
            {"id": "eleven_flash_v2_5", "label": "Flash v2.5 (Budget 2x)", "credits_per_char": 0.5, "supports_audio_tags": False},
        ],
        "subscription": {
            "tier": "creator",
            "status": "active",
            "character_count": 357500,
            "character_limit": 500000,
            "remaining_credits": 142500,
            "next_reset_unix": None,
        },
        "subscription_error": None,
    }


def main() -> None:
    if DEMO_DIR.exists():
        shutil.rmtree(DEMO_DIR)
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = _resolve_ffmpeg()

    details_by_id: Dict[str, Dict[str, Any]] = {}
    summaries: List[Dict[str, Any]] = []
    visual_assets_by_id: Dict[str, Dict[str, Any]] = {}
    voice_char_counts: Dict[str, int] = {}

    for sid in CURATED_DEMO_IDS:
        detail = get_script(sid)
        # Estimate base character count for live ElevenLabs credit simulation
        base_chars = estimate_script_credits(detail, model_id="eleven_v3")
        voice_char_counts[sid] = int(base_chars)

        assets = detail.get("assets") or {}
        # Export latest thumbnail -> WebP
        thumb_rel: Optional[str] = None
        thumb_src_str = assets.get("thumbnail") or detail.get("poster")
        if thumb_src_str:
            thumb_src = Path(thumb_src_str)
            if thumb_src.is_file():
                thumb_rel = _export_webp(thumb_src, MEDIA_DIR / f"thumb_{sid}.webp", max_height=720, quality=84)

        # Export scene images -> WebP
        exported_imgs: List[str] = []
        img_map: Dict[str, str] = {}
        for idx, raw_img in enumerate(assets.get("images") or [], start=1):
            src_img = Path(str(raw_img))
            if src_img.is_file():
                rel = _export_webp(
                    src_img,
                    MEDIA_DIR / f"scene_{sid}_{idx}_{src_img.stem}.webp",
                    max_height=720,
                    quality=82,
                )
                img_map[str(src_img)] = rel
                exported_imgs.append(rel)

        # Map each scene's image_file
        visual_scenes: List[Dict[str, Any]] = []
        for sc in detail.get("scenes") or []:
            raw_sc_img = sc.get("image_file")
            mapped_img: Optional[str] = None
            if raw_sc_img:
                if raw_sc_img in img_map:
                    mapped_img = img_map[raw_sc_img]
                else:
                    sc_src = Path(str(raw_sc_img))
                    if sc_src.is_file():
                        mapped_img = _export_webp(
                            sc_src,
                            MEDIA_DIR / f"static_{sid}_{sc.get('scene_type', 'scene')}.webp",
                            max_height=720,
                            quality=82,
                        )
            sc["image_file"] = mapped_img
            visual_scenes.append({
                "scene_type": sc.get("scene_type") or "scene",
                "label": sc.get("label") or sc.get("scene_type") or "Scene",
                "image_file": mapped_img,
                "mtime": 1797530000,
            })

        # Export lightweight video & audio ONLY for showcase IDs
        video_rel: Optional[str] = None
        audio_rel: Optional[str] = None
        if sid in VIDEO_SHOWCASE_IDS:
            raw_vid = assets.get("video")
            if raw_vid and Path(str(raw_vid)).is_file():
                video_rel = _export_mp4(ffmpeg_bin, Path(str(raw_vid)), MEDIA_DIR / f"video_{sid}.mp4")
            raw_aud = assets.get("audio")
            if raw_aud and Path(str(raw_aud)).is_file():
                audio_rel = _export_mp3(ffmpeg_bin, Path(str(raw_aud)), MEDIA_DIR / f"audio_{sid}.mp3")

        detail["assets"] = {
            "audio": audio_rel,
            "images": exported_imgs,
            "thumbnail": thumb_rel,
            "thumbnail_variants": {},
            "video": video_rel,
            "poster": thumb_rel,
        }
        detail["has_voice"] = bool(audio_rel) or detail.get("stages", {}).get("voice") == "done"
        detail["has_images"] = len(exported_imgs) > 0
        detail["has_thumbnail"] = bool(thumb_rel)
        detail["has_video"] = bool(video_rel) or detail.get("stages", {}).get("assembly") == "done"

        sanitized_detail = _sanitize_private_strings(detail)
        details_by_id[sid] = sanitized_detail

        summary = {
            "id": sanitized_detail["id"],
            "script_id": sanitized_detail["script_id"],
            "topic": sanitized_detail["topic"],
            "title": sanitized_detail.get("title"),
            "language": sanitized_detail["language"],
            "type": sanitized_detail["type"],
            "video_type": sanitized_detail["video_type"],
            "lexical_field": sanitized_detail.get("lexical_field"),
            "scenario": sanitized_detail.get("story_scenario") or sanitized_detail.get("scenario"),
            "character": sanitized_detail["character"],
            "stages": sanitized_detail["stages"],
            "assets": sanitized_detail["assets"],
            "has_voice": sanitized_detail["has_voice"],
            "has_images": sanitized_detail["has_images"],
            "has_video": sanitized_detail["has_video"],
            "has_thumbnail": sanitized_detail["has_thumbnail"],
            "has_drive": sanitized_detail.get("has_drive", False),
            "is_ready_for_assembly": sanitized_detail.get("is_ready_for_assembly", False),
        }
        summaries.append(summary)

        visual_assets_by_id[sid] = {
            "id": sid,
            "exists": True,
            "language": sanitized_detail["language"],
            "type": sanitized_detail["type"],
            "thumbnail_path": thumb_rel,
            "thumbnail_mtime": 1797530000,
            "scenes": visual_scenes,
        }

    payload = {
        "generated_at": "2026-12-17",
        "demo_ids": CURATED_DEMO_IDS,
        "showcase_video_ids": sorted(VIDEO_SHOWCASE_IDS),
        "system": {
            "status": "online",
            "comfyui": {
                "status": "online",
                "pid": None,
                "port": 8188,
                "active_gpu": "NVIDIA RTX Demo Snapshot",
                "vram_usage_gb": 1.2,
                "vram_total_gb": 6.0,
                "vram_free_gb": 4.8,
                "queue_running": 0,
                "queue_pending": 0,
            },
            "llm": {
                "status": "offline",
                "pid": None,
                "port": 8080,
                "model": "Gemma 3 Local (on-demand)",
            },
            "platform": {
                "os": "GitHub Pages Static Demo (Local: Windows + CUDA)",
                "python": "3.14",
            },
        },
        "scripts": summaries,
        "details_by_id": details_by_id,
        "visual_assets_by_id": visual_assets_by_id,
        "voice_char_counts": voice_char_counts,
        "jobs": _build_demo_jobs(),
        "sheets_sync": _build_demo_sheets_sync(),
        "elevenlabs_status": _build_demo_elevenlabs_status(),
        "gemini_status": {"configured": True, "model": "gemini-2.5-flash"},
        "drive_status": {
            "configured": False,
            "credentials_found": False,
            "root_folder_id": "local-oauth2-required",
            "root_folder_url": "",
        },
    }

    OUTPUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    total_bytes = sum(f.stat().st_size for f in DEMO_DIR.rglob("*") if f.is_file())
    print(f"Exported {len(summaries)} scripts to {DEMO_DIR}")
    print(f"Total demo bundle size: {total_bytes / (1024 * 1024):.2f} MB")


if __name__ == "__main__":
    main()
