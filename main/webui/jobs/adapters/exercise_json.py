"""
webui/jobs/adapters/exercise_json.py — Local-AI enriched Exercise JSON export adapter.
Turns Local AI (llama-server / Gemma) ON before generating exports and OFF afterward.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List

MAIN_DIR = Path(__file__).resolve().parents[3]
if str(MAIN_DIR) not in sys.path:
    sys.path.insert(0, str(MAIN_DIR))

from config import BASE_DIR, OUTPUT_DIR
from core.exercise_json_builder import (
    build_base_exercise_payload,
    enrich_exercise_payload_with_llm,
    get_exercise_json_path,
    write_batch_exercise_json,
    write_exercise_json,
)
from core.llama_manager import ensure_llama_running, ensure_llama_stopped
from core.state_manager import StateManager
from webui.jobs.adapters.base import BaseStageAdapter

logger = logging.getLogger("webui.adapters.exercise_json")


class ExerciseJsonAdapter(BaseStageAdapter):
    """Generates clean learning-exercise JSON files from script state files using Local AI."""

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
        combine_batch = bool(options.get("combine_batch", True))
        raw_out = options.get("output_dir")
        output_dir = Path(raw_out) if raw_out else OUTPUT_DIR

        total = len(script_ids)
        success_count = 0
        failed_ids: List[str] = []
        output_files: List[str] = []
        exported_payloads: List[Dict[str, Any]] = []

        emit_log(f"Preparing Local AI (Gemma) for {total} exercise JSON export(s)...")
        if not ensure_llama_running(timeout=180):
            raise RuntimeError("Local AI (llama-server) is offline and could not be started.")
        emit_log("Local AI (llama-server) is online and ready.")

        try:
            for idx, script_id in enumerate(script_ids, start=1):
                if check_cancelled():
                    emit_log(f"Job cancelled by user at script {script_id}.")
                    break

                emit_progress(idx, total, script_id)
                emit_log(f"[{idx}/{total}] Exporting exercise JSON for '{script_id}'...")

                try:
                    if not sm.script_exists(script_id):
                        raise FileNotFoundError(f"State file for '{script_id}' not found on disk.")

                    state = sm.get_script_state(script_id)
                    base_payload = build_base_exercise_payload(script_id, state, base_dir=self.base_dir)
                    if not base_payload["script"]["sections"]:
                        raise ValueError(f"Script '{script_id}' has no script sections generated yet.")

                    out_path = get_exercise_json_path(
                        script_id=base_payload["id"],
                        language=base_payload["language"],
                        video_type=base_payload["video_type"],
                        output_dir=output_dir,
                    )

                    if out_path.exists() and not force:
                        emit_log(
                            f"[{script_id}] Exercise JSON already exists at {out_path}. "
                            "Skipping (enable Replace existing to overwrite)."
                        )
                        try:
                            existing = json.loads(out_path.read_text(encoding="utf-8"))
                            if isinstance(existing, dict):
                                exported_payloads.append(existing)
                        except Exception:
                            exported_payloads.append(base_payload)
                        output_files.append(str(out_path))
                        success_count += 1
                        continue

                    enriched = enrich_exercise_payload_with_llm(base_payload)
                    written_path = write_exercise_json(enriched, output_dir=output_dir)

                    state.setdefault("assets", {})["exercise_json_path"] = str(written_path)
                    sm.save_script_state(script_id, state)

                    exported_payloads.append(enriched)
                    output_files.append(str(written_path))
                    success_count += 1
                    emit_log(
                        f"[{script_id}] Saved exercise JSON -> {written_path} "
                        f"(expression_type={enriched['pedagogy']['expression_type'] or 'n/a'})"
                    )
                except Exception as exc:
                    failed_ids.append(script_id)
                    emit_log(f"[{script_id}] ERROR generating exercise JSON: {exc}")

            batch_file: str | None = None
            if combine_batch and exported_payloads and not check_cancelled():
                batch_id = str(options.get("job_id") or time.strftime("%Y%m%d_%H%M%S"))
                batch_path = write_batch_exercise_json(
                    exported_payloads,
                    batch_id=batch_id,
                    output_dir=output_dir,
                )
                batch_file = str(batch_path)
                emit_log(
                    f"Saved combined batch file ({len(exported_payloads)} script(s)) -> {batch_path}"
                )
        finally:
            emit_log("Stopping Local AI (llama-server) to release GPU VRAM...")
            try:
                stopped = ensure_llama_stopped(timeout=15)
                if stopped:
                    emit_log("Local AI (llama-server) stopped cleanly.")
                else:
                    emit_log("Warning: Local AI stop timed out; check navbar status.")
            except Exception as exc:
                emit_log(f"Warning stopping Local AI: {exc}")

        return {
            "stage": "exercise_json",
            "total": total,
            "success_count": success_count,
            "failed_ids": failed_ids,
            "output_files": output_files,
            "batch_file": batch_file,
        }
