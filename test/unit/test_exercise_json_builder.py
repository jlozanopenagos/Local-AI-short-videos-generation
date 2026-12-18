"""
test/unit/test_exercise_json_builder.py — Unit tests for Exercise JSON schema, LLM enrichment,
and ExerciseJsonAdapter Local AI lifecycle (start -> export -> stop).
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
MAIN_DIR = REPO_ROOT / "main"
for _p in (str(REPO_ROOT), str(MAIN_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.exercise_json_builder import (  # noqa: E402
    build_base_exercise_payload,
    enrich_exercise_payload_with_llm,
    get_exercise_json_path,
)
from core.state_manager import StateManager  # noqa: E402
from webui.jobs.adapters.exercise_json import ExerciseJsonAdapter  # noqa: E402
from webui.jobs.models import JobStage  # noqa: E402
from webui.server import create_app  # noqa: E402


def _make_roleplay_state() -> dict:
    return {
        "id": "ER01",
        "status": {
            "script_generation": "done",
            "voice_generation": "done",
            "image_generation": "done",
        },
        "prompt_params": {
            "TARGET_LANGUAGE": "English",
            "VIDEO_TYPE": "ROLEPLAY",
            "EXPRESSION": "Break a leg",
            "SUBJECT": "Theater Superstition",
            "LEXICAL_FIELD": "Theatre & Acting",
            "SPECIAL_TREATMENT": "idiomatic",
            "EMOTIONAL_TRIGGER": "Anxiety to Relief",
            "ROLEPLAY_SCENARIO": "Backstage at a community theater 30 seconds before curtain call.",
        },
        "content_metadata": {
            "video_type": "ROLEPLAY",
            "language": "English",
            "category": "Language Learning",
            "subcategory": "Idioms & Slang",
            "topic": "Break a leg",
            "target_expression": "Break a leg",
            "difficulty": "Intermediate",
            "learning_objective": "Learn the authentic usage of 'Break a leg' backstage before a performance.",
            "related_content": [],
            "script": {
                "title": "Backstage Theater Good Luck",
                "hook": "Backstage chaos! A nervous actor is losing their mind.",
                "dialogue_part_1": "PERSON_ONE (Panicked): I forgot my line!",
                "dialogue_part_2": "PERSON_TWO (Smirking): Break a leg!",
                "dialogue_part_3": "PERSON_ONE (Relieved): So it means good luck?",
                "dialogue_part_4": "PERSON_ONE (Determined): Let's go!",
                "payoff": "Speak with confidence and own the moment.",
            },
        },
    }


def _make_game_state() -> dict:
    return {
        "id": "EG01",
        "status": {"script_generation": "done"},
        "prompt_params": {
            "GAME_ARCHETYPE": "FALSE_FRIEND_TRAP",
            "EXPRESSION": "Break a leg",
            "SUBJECT": "Theater Superstitions",
            "LEXICAL_FIELD": "Performance & Theatre",
            "CONTEXT": "Before stepping onto the stage, the director told the actor to ___ tonight.",
            "EMOTIONAL_TRIGGER": "Curiosity & Surprise",
        },
        "content_metadata": {
            "video_type": "GAME",
            "language": "English",
            "category": "Vocabulary",
            "subcategory": "Idioms",
            "difficulty": "Intermediate",
            "game_archetype": "FALSE_FRIEND_TRAP",
            "chalkboard_exercise": "Choose the natural phrase:\nA: Bad luck.\nB: Break a leg.",
            "script": {
                "title": "Theater Superstitions: Break a Leg",
                "hook": "Something doesn't feel right...",
                "challenge": "A: Bad luck.  B: Break a leg.",
                "pressure": "Decide now!",
                "answer": "It is B!",
                "explanation": "Break a leg means good luck.",
            },
        },
    }


def _make_fun_facts_state() -> dict:
    return {
        "id": "EF01",
        "prompt_params": {
            "PILLAR": "GRAMMAR_CURIOSITIES",
            "FORMAT": "ONE_BIG_CURIOSITY",
            "SUBJECT": "Grammar",
            "EMOTIONAL_TRIGGER": "Curiosity & Surprise",
        },
        "content_metadata": {
            "video_type": "FUN_FACTS",
            "language": "English",
            "category": "Grammar",
            "subcategory": "Sentence Structure",
            "target_expression": "Silent Letters",
            "learning_objective": "Understand why knight and knee keep a silent K.",
            "related_content": ["knight", "knee"],
            "script": {
                "title": "Origin: Silent Letters",
                "hook": "Why do English words keep silent letters?",
                "setup": "The K was once pronounced.",
                "discovery": "Printers locked spelling as speech evolved.",
                "explanation": "Silent letters are linguistic fossils.",
                "payoff": "Which silent letter bugs you most?",
            },
        },
    }


def _make_expression_state() -> dict:
    return {
        "id": "SE28",
        "prompt_params": {
            "EXPRESSION": "gustar vs caer bien",
            "SUBJECT": "Vocabulario y diferencias sutiles",
            "CONTEXT": "Me gusta mucho este libro. / Tu primo me cae fenomenal.",
            "LEXICAL_FIELD": "Vocabulario y contrastes",
            "EMOTIONAL_TRIGGER": "Claridad & Confianza",
            "TARGET_LANGUAGE": "Spanish",
            "VIDEO_TYPE": "EXPRESSION",
        },
        "script_text": json.dumps({
            "title": "gustar vs caer bien",
            "hook": "Escucha la diferencia entre gustar y caer bien.",
            "setup": "Me gusta es para cosas; me cae bien es para personas.",
            "discovery": "La clave es el objeto o la persona.",
            "example": "Me gusta este libro, pero tu primo me cae fenomenal.",
            "payoff": "Inténtalo en los comentarios.",
        }),
        "content_metadata": {
            "video_type": "EXPRESSION",
            "language": "Spanish",
            "category": "Vocabulary",
            "subcategory": "Contrast and Nuance",
            "target_expression": "gustar vs caer bien",
            "learning_objective": "Distinguish liking things (gustar) vs liking people (caer bien).",
            "related_content": ["Me gusta vs Me encanta"],
        },
    }


class _FakeLLMClient:
    def __init__(self, content: str):
        self._content = content
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self._content))]
        )


class TestExerciseJsonBuilder(unittest.TestCase):
    def test_base_payload_schema_all_four_types_excludes_level_and_learner_language(self):
        for builder_fn in (_make_roleplay_state, _make_game_state, _make_fun_facts_state, _make_expression_state):
            state = builder_fn()
            payload = build_base_exercise_payload(state["id"], state)

            self.assertEqual(
                set(payload.keys()),
                {"id", "language", "video_type", "pedagogy", "context", "script", "exercise_config"},
            )
            serialized = json.dumps(payload)
            self.assertNotIn('"difficulty"', serialized)
            self.assertNotIn('"level"', serialized)
            self.assertNotIn('"learner_ui_language"', serialized)
            self.assertNotIn("title", payload["script"]["sections"])
            self.assertTrue(payload["script"]["sections"])
            self.assertTrue(payload["exercise_config"]["avoid_repeating_in_video_quiz"])
            self.assertGreaterEqual(len(payload["exercise_config"]["recommended_formats"]), 3)

        game_payload = build_base_exercise_payload("EG01", _make_game_state())
        self.assertEqual(game_payload["pedagogy"]["game_archetype"], "FALSE_FRIEND_TRAP")
        self.assertIn("Break a leg", game_payload["script"]["in_video_quiz"])

        ff_payload = build_base_exercise_payload("EF01", _make_fun_facts_state())
        self.assertEqual(ff_payload["pedagogy"]["fun_fact_pillar"], "GRAMMAR_CURIOSITIES")
        self.assertEqual(ff_payload["pedagogy"]["fun_fact_format"], "ONE_BIG_CURIOSITY")

    def test_llm_enrichment_merges_safely_and_protects_deterministic_fields(self):
        base = build_base_exercise_payload("SE28", _make_expression_state())
        fake_response = """```json
        {
          "id": "HACKED",
          "language": "Klingon",
          "video_type": "UNKNOWN",
          "difficulty": "B2",
          "learner_ui_language": "fr",
          "triplet_id": "X99",
          "subcategory": "Invented Sub",
          "theme": "invented_theme",
          "script": {"title": "Overwritten"},
          "expression_type": "Grammar Contrast",
          "learning_objective": "Master when to use gustar for things versus caer bien for people.",
          "related_content": ["gustar", "caer bien", "encantar", "caer mal"],
          "scenario": "Talking about books and a friend's cousin in everyday conversation.",
          "example_sentence": "Me gusta este libro, pero tu primo me cae fenomenal.",
          "recommended_formats": ["nuance comparison", "context fill in", "error spotting"]
        }
        ```"""
        client = _FakeLLMClient(fake_response)
        enriched = enrich_exercise_payload_with_llm(base, client=client)

        self.assertEqual(enriched["id"], "SE28")
        self.assertEqual(enriched["language"], "Spanish")
        self.assertEqual(enriched["video_type"], "EXPRESSION")
        self.assertEqual(enriched["pedagogy"]["triplet_id"], base["pedagogy"]["triplet_id"])
        self.assertEqual(enriched["pedagogy"]["subcategory"], base["pedagogy"]["subcategory"])
        self.assertEqual(enriched["pedagogy"]["theme"], base["pedagogy"]["theme"])
        self.assertEqual(enriched["script"]["title"], "gustar vs caer bien")
        self.assertEqual(enriched["pedagogy"]["expression_type"], "grammar_contrast")
        self.assertEqual(
            enriched["pedagogy"]["learning_objective"],
            "Master when to use gustar for things versus caer bien for people.",
        )
        self.assertEqual(enriched["pedagogy"]["related_content"], ["gustar", "caer bien", "encantar", "caer mal"])
        self.assertEqual(
            enriched["exercise_config"]["recommended_formats"],
            ["nuance_comparison", "context_fill_in", "error_spotting"],
        )
        self.assertEqual(
            enriched["context"]["scenario"],
            "Talking about books and a friend's cousin in everyday conversation.",
        )
        # Verify thinking bypass and 2048 token budget were requested
        self.assertGreaterEqual(client.calls[0]["max_tokens"], 2048)
        self.assertEqual(client.calls[0]["response_format"], {"type": "json_object"})
        self.assertEqual(
            client.calls[0]["extra_body"],
            {"chat_template_kwargs": {"enable_thinking": False}},
        )
        # Forbidden fields scrubbed even if LLM hallucinated them
        self.assertNotIn("difficulty", enriched)
        self.assertNotIn("level", enriched)
        self.assertNotIn("learner_ui_language", enriched)
        self.assertNotIn("difficulty", enriched["exercise_config"])

    def test_adapter_lifecycle_turns_llm_on_exports_jsons_and_turns_llm_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            out_dir = workspace / "output"
            sm = StateManager(workspace)
            er01 = _make_roleplay_state()
            sm.save_script_state("ER01", er01)
            status_before = dict(sm.get_script_state("ER01")["status"])

            events: list[str] = []
            logs: list[str] = []
            progress: list[tuple[int, int, str]] = []

            def fake_start(timeout=180):
                events.append("start")
                return True

            def fake_stop(timeout=15):
                events.append("stop")
                return True

            def fake_enrich(payload, **kwargs):
                events.append("enrich")
                out = json.loads(json.dumps(payload))
                out["pedagogy"]["related_content"] = ["good luck", "fingers crossed", "break a leg"]
                return out

            adapter = ExerciseJsonAdapter(base_dir=workspace)
            with (
                patch("webui.jobs.adapters.exercise_json.ensure_llama_running", side_effect=fake_start),
                patch("webui.jobs.adapters.exercise_json.ensure_llama_stopped", side_effect=fake_stop),
                patch("webui.jobs.adapters.exercise_json.enrich_exercise_payload_with_llm", side_effect=fake_enrich),
            ):
                res = adapter.run(
                    script_ids=["ER01"],
                    options={"force": False, "combine_batch": True, "output_dir": str(out_dir), "job_id": "JOB123"},
                    emit_log=logs.append,
                    emit_progress=lambda cur, tot, sid: progress.append((cur, tot, sid)),
                    check_cancelled=lambda: False,
                )

            self.assertEqual(events, ["start", "enrich", "stop"])
            self.assertEqual(res["success_count"], 1)
            self.assertEqual(res["failed_ids"], [])
            expected_path = get_exercise_json_path("ER01", "English", "ROLEPLAY", output_dir=out_dir)
            self.assertTrue(expected_path.is_file())
            batch_path = out_dir / "exercise_exports" / "batches" / "batch_JOB123.json"
            self.assertTrue(batch_path.is_file())

            batch_data = json.loads(batch_path.read_text(encoding="utf-8"))
            self.assertEqual(len(batch_data), 1)
            self.assertEqual(batch_data[0]["pedagogy"]["related_content"], ["good luck", "fingers crossed", "break a leg"])

            reloaded_state = sm.get_script_state("ER01")
            self.assertEqual(reloaded_state["assets"]["exercise_json_path"], str(expected_path))
            self.assertEqual(reloaded_state["status"], status_before)

            # Running again with force=False skips LLM call while still stopping cleanly
            events.clear()
            with (
                patch("webui.jobs.adapters.exercise_json.ensure_llama_running", side_effect=fake_start),
                patch("webui.jobs.adapters.exercise_json.ensure_llama_stopped", side_effect=fake_stop),
                patch("webui.jobs.adapters.exercise_json.enrich_exercise_payload_with_llm", side_effect=fake_enrich),
            ):
                res2 = adapter.run(
                    script_ids=["ER01"],
                    options={"force": False, "combine_batch": False, "output_dir": str(out_dir)},
                    emit_log=logs.append,
                    emit_progress=lambda cur, tot, sid: None,
                    check_cancelled=lambda: False,
                )
            self.assertEqual(events, ["start", "stop"])
            self.assertEqual(res2["success_count"], 1)
            self.assertIsNone(res2["batch_file"])

    def test_adapter_raises_when_llm_offline_and_always_stops_on_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            adapter = ExerciseJsonAdapter(base_dir=workspace)
            with patch("webui.jobs.adapters.exercise_json.ensure_llama_running", return_value=False):
                with self.assertRaises(RuntimeError) as ctx:
                    adapter.run(
                        script_ids=["ER01"],
                        options={},
                        emit_log=lambda _: None,
                        emit_progress=lambda *_: None,
                        check_cancelled=lambda: False,
                    )
            self.assertIn("could not be started", str(ctx.exception))

            # Missing script fails gracefully inside try block while STILL calling ensure_llama_stopped
            with (
                patch("webui.jobs.adapters.exercise_json.ensure_llama_running", return_value=True),
                patch("webui.jobs.adapters.exercise_json.ensure_llama_stopped", return_value=True) as mock_stop,
            ):
                res = adapter.run(
                    script_ids=["MISSING99"],
                    options={"output_dir": str(workspace / "out")},
                    emit_log=lambda _: None,
                    emit_progress=lambda *_: None,
                    check_cancelled=lambda: False,
                )
            self.assertEqual(res["failed_ids"], ["MISSING99"])
            self.assertEqual(res["success_count"], 0)
            self.assertTrue(mock_stop.called)

    def test_rest_api_accepts_exercise_json_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp))
            with TestClient(app) as client:
                with patch("webui.jobs.adapters.exercise_json.ensure_llama_running", return_value=False):
                    resp = client.post(
                        "/api/jobs",
                        json={"stage": "exercise_json", "script_ids": ["ER01"], "options": {"combine_batch": True}},
                    )
                self.assertEqual(resp.status_code, 202, resp.text)
                self.assertEqual(resp.json()["stage"], JobStage.EXERCISE_JSON.value)

    def test_polish_rules_alias_placeholder_replacement_and_stress_tailoring(self):
        # 1. Alias normalization + placeholder ___ cleanup in GAME script
        game_state = _make_game_state()
        game_base = build_base_exercise_payload("EG01", game_state)
        self.assertEqual(game_base["pedagogy"]["expression_type"], "false_friend")

        fake_game_llm = json.dumps({
            "expression_type": "false_friend_trap",
            "learning_objective": "Distinguish literal phrases from idiomatic encouragement.",
            "related_content": ["break a leg", "good luck", "fingers crossed"],
            "scenario": "Preparing to step on stage.",
            "example_sentence": "Before stepping onto the stage, the director told the actor to break a leg tonight.",
            "recommended_formats": ["context_fill_in", "error_spotting", "distractor_contrast"],
        })
        enriched_game = enrich_exercise_payload_with_llm(game_base, client=_FakeLLMClient(fake_game_llm))
        self.assertEqual(enriched_game["pedagogy"]["expression_type"], "false_friend")
        self.assertNotIn("___", enriched_game["context"]["example_sentence"])
        self.assertIn("break a leg tonight", enriched_game["context"]["example_sentence"])

        # 2. Syllable stress detection upgrades expression_type and prioritized stress formats
        stress_state = {
            "id": "EG03",
            "prompt_params": {
                "EXPRESSION": "reCORD",
                "SUBJECT": "Word Stress Challenge",
                "CONTEXT": "She broke the world ___ in swimming. (noun: REcord vs verb: reCORD)",
            },
            "content_metadata": {
                "video_type": "GAME",
                "language": "English",
                "category": "Vocabulary",
                "subcategory": "Pronunciation Traps",
                "target_expression": "reCORD",
                "chalkboard_exercise": "A: a record\nB: to record",
                "script": {
                    "title": "Quiz: reCORD",
                    "hook": "Listen closely.",
                    "challenge": "She broke a world record. A: a record B: to record",
                    "pressure": "Pick now!",
                    "answer": "It is A!",
                    "explanation": "Noun REcord vs verb reCORD.",
                },
            },
        }
        stress_base = build_base_exercise_payload("EG03", stress_state)
        self.assertEqual(stress_base["pedagogy"]["expression_type"], "syllable_stress")
        self.assertEqual(
            stress_base["exercise_config"]["recommended_formats"][:2],
            ["stress_identification", "minimal_pair_choice"],
        )

        fake_stress_llm = json.dumps({
            "expression_type": "pronunciation",
            "learning_objective": "Differentiate noun REcord and verb reCORD by syllable stress.",
            "related_content": ["REcord", "reCORD", "PREsent", "preSENT"],
            "scenario": "Listening to a sports broadcast.",
            "example_sentence": "She broke the world record in swimming.",
            "recommended_formats": ["context_fill_in", "error_spotting", "distractor_contrast"],
        })
        enriched_stress = enrich_exercise_payload_with_llm(stress_base, client=_FakeLLMClient(fake_stress_llm))
        self.assertEqual(enriched_stress["pedagogy"]["expression_type"], "syllable_stress")
        self.assertEqual(
            enriched_stress["exercise_config"]["recommended_formats"][:2],
            ["stress_identification", "minimal_pair_choice"],
        )
        self.assertEqual(enriched_stress["context"]["example_sentence"], "She broke the world record in swimming.")

    def test_canonical_csv_triplets_themes_prefix_markdown_and_topic_mismatch(self):
        sm = StateManager(MAIN_DIR)

        # 1. English 95 triad shares canonical EXPRESSION SUBJECT & pronunciation_minimal_pairs theme
        for sid in ("EE95", "EG95", "ER95"):
            payload = build_base_exercise_payload(sid, sm.get_script_state(sid), base_dir=MAIN_DIR)
            self.assertEqual(payload["pedagogy"]["triplet_id"], "E95")
            self.assertEqual(payload["pedagogy"]["subcategory"], "Easily Confused Words & Minimal Pairs")
            self.assertEqual(payload["pedagogy"]["theme"], "pronunciation_minimal_pairs")

        # 2. FUN_FACTS resolve triplet_id=None and unified historical/etymology themes
        ff01 = build_base_exercise_payload("FF01", sm.get_script_state("FF01"), base_dir=MAIN_DIR)
        self.assertIsNone(ff01["pedagogy"]["triplet_id"])
        self.assertEqual(ff01["pedagogy"]["theme"], "language_history")
        self.assertEqual(ff01["script"]["title"], "Pourquoi les nombres français font des maths")

        for fsid in ("EF02", "IF02", "SF02"):
            fp = build_base_exercise_payload(fsid, sm.get_script_state(fsid), base_dir=MAIN_DIR)
            self.assertIsNone(fp["pedagogy"]["triplet_id"])
            self.assertEqual(fp["pedagogy"]["theme"], "etymology_word_origin")

        # 3. Title prefix & Markdown stripping + EF02 mismatch guard
        eg114 = build_base_exercise_payload("EG114", sm.get_script_state("EG114"), base_dir=MAIN_DIR)
        self.assertEqual(eg114["script"]["title"], "The ball is in your court")

        stale_state = {
            "id": "EF02",
            "prompt_params": {
                "TOPIC": "The Sentence That Uses Every Single Letter in the Alphabet",
                "PILLAR": "ETYMOLOGY",
            },
            "content_metadata": {
                "video_type": "FUN_FACTS",
                "language": "English",
                "category": "Language Discoveries",
                "target_expression": "The Sentence That Uses Every Single Letter in the Alphabet",
                "script": {
                    "title": "Origin: The Secret Number Hidden Inside Quarantine",
                    "hook": "You probably don't know the **secret number hiding inside it.**",
                    "setup": "It's **quarantine**.",
                    "discovery": "It comes from Italian *quarantina*, meaning forty days.",
                },
            },
        }
        repaired = build_base_exercise_payload("EF02", stale_state, base_dir=MAIN_DIR)
        self.assertEqual(repaired["script"]["title"], "The Secret Number Hidden Inside Quarantine")
        self.assertEqual(repaired["pedagogy"]["target_expression"], "The Secret Number Hidden Inside Quarantine")
        self.assertNotIn("**", repaired["script"]["sections"]["hook"])
        self.assertNotIn("*", repaired["script"]["sections"]["discovery"])


if __name__ == "__main__":
    unittest.main()
