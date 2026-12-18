"""
test/unit/test_fun_facts_discovery_thumbnail.py — Unit tests for FUN_FACTS Illustrated Discovery Design.
"""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

# pyrefly: ignore [missing-import]
from PIL import Image

# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.core.editorial_brief import wcag_contrast_ratio
# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.core.fun_facts_discovery_brief import (
    DISCOVERY_FAMILIES,
    FUN_FACTS_NEGATIVE_PROMPT,
    FUN_FACTS_PALETTE,
    GRAPHIC_DISCOVERY_FAMILIES,
    ILLUSTRATED_DISCOVERY_FAMILIES,
    build_fallback_fun_facts_brief,
    extract_fun_facts_thumbnail_headline,
    generate_fun_facts_discovery_brief,
    resolve_fun_facts_category_pill_label,
)
# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.core.fun_facts_discovery_renderer import (
    render_fun_facts_discovery_thumbnail,
)
# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.service import (
    generate_thumbnail_for_script,
    is_fun_facts_discovery_category,
)
# pyrefly: ignore[missing-import]
from webui.jobs.adapters.thumbnails import ThumbnailsAdapter


class TestFunFactsDiscoveryBrief(unittest.TestCase):
    def test_localized_fun_facts_category_pills(self):
        self.assertEqual(resolve_fun_facts_category_pill_label("english"), "FUN FACT")
        self.assertEqual(resolve_fun_facts_category_pill_label("french"), "CURIOSITÉ")
        self.assertEqual(resolve_fun_facts_category_pill_label("italian"), "CURIOSITÀ")
        self.assertEqual(resolve_fun_facts_category_pill_label("spanish"), "CURIOSIDAD")

    def test_is_fun_facts_discovery_category(self):
        self.assertTrue(is_fun_facts_discovery_category("FUN_FACTS"))
        self.assertTrue(is_fun_facts_discovery_category("fun_fact"))
        self.assertFalse(is_fun_facts_discovery_category("EXPRESSION"))
        self.assertFalse(is_fun_facts_discovery_category("GAME"))
        self.assertFalse(is_fun_facts_discovery_category("ROLEPLAY"))

    def test_fun_facts_negative_prompt_forbids_text_3d_and_roleplay_cliches(self):
        neg = FUN_FACTS_NEGATIVE_PROMPT.lower()
        self.assertIn("unintended text", neg)
        self.assertIn("3d render", neg)
        self.assertIn("photorealism", neg)
        self.assertIn("chalkboard", neg)
        self.assertIn("speech bubble", neg)

    def test_fallback_detects_number_and_silent_letter_graphic_families(self):
        fr_80 = {
            "id": "FF01",
            "prompt_params": {
                "TARGET_LANGUAGE": "French",
                "VIDEO_TYPE": "FUN_FACTS",
                "PILLAR": "LANGUAGE_HISTORY",
                "TOPIC": "Pourquoi les nombres français font des maths (80)",
                "FACT_DETAILS": "80 (quatre-vingts = 4 x 20)",
            },
            "content_metadata": {
                "language": "French",
                "video_type": "FUN_FACTS",
                "script": {"title": "Les nombres français"},
            },
        }
        brief = build_fallback_fun_facts_brief(fr_80)
        self.assertEqual(brief["category_label"], "CURIOSITÉ")
        self.assertEqual(brief["layout_mode"], "atlas_split_header")
        self.assertEqual(brief["composition_family"], "big_fact")
        self.assertEqual(brief["hero_symbol"], "80")
        self.assertEqual(brief["specimen_chip"], "80")
        self.assertTrue(brief["requires_illustration"])
        self.assertIn("2D cartoon", brief["illustration_prompt"])
        self.assertGreaterEqual(wcag_contrast_ratio(brief["bg_hex"], brief["text_hex"]), 4.5)

        silent_k = {
            "id": "EF03",
            "content_metadata": {
                "language": "english",
                "video_type": "FUN_FACTS",
                "topic": "Silent K in Knight",
                "script": {"title": "Silent K in Knight"},
            },
        }
        sk_brief = build_fallback_fun_facts_brief(silent_k)
        self.assertEqual(sk_brief["layout_mode"], "atlas_split_header")
        self.assertEqual(sk_brief["composition_family"], "hidden_detail")
        self.assertEqual(sk_brief["hero_symbol"], "K")
        self.assertEqual(sk_brief["specimen_chip"], "KNIGHT")
        self.assertTrue(sk_brief["requires_illustration"])
        self.assertIn("2D cartoon", sk_brief["illustration_prompt"])

    def test_llm_brief_respects_custom_override_and_conditional_comfy(self):
        state = {
            "id": "SF02",
            "content_metadata": {
                "language": "spanish",
                "video_type": "FUN_FACTS",
                "thumbnail_title": "El origen de: LA Ñ",
                "script": {"title": "Palabras árabes"},
            },
        }
        self.assertEqual(extract_fun_facts_thumbnail_headline(state), "El origen de: LA Ñ")

        # Mocked LLM choosing an illustrated family ("artifact_focus")
        llm_payload = {
            "composition_family": "artifact_focus",
            "text_family": "linguistic_mystery",
            "headline_top": "Ignored",
            "headline_bottom": "Ignored",
            "hero_symbol": "",
            "secondary_symbol": "",
            "bg_hex": FUN_FACTS_PALETTE["deep_ocean"],
            "text_hex": FUN_FACTS_PALETTE["cream"],
            "accent_hex": FUN_FACTS_PALETTE["discovery_teal"],
            "secondary_accent_hex": FUN_FACTS_PALETTE["sunburst"],
            "visual_concept": "wooden medieval Spanish scribe stylus beside an ornate dictionary volume",
        }
        fake_client = MagicMock()
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(llm_payload)))]
        )
        brief = generate_fun_facts_discovery_brief(state, use_llm=True, client=fake_client)
        self.assertEqual(brief["category_label"], "CURIOSIDAD")
        self.assertEqual(brief["headline_top"], "El origen de")
        self.assertEqual(brief["headline_bottom"], "LA Ñ")
        self.assertTrue(brief["requires_illustration"])
        self.assertIn("Clean modern 2D cartoon knowledge illustration", brief["illustration_prompt"])

    def test_silent_letter_guard_replaces_invented_fragment_and_rotates_bg(self):
        state = {
            "id": "EF01",
            "prompt_params": {
                "TARGET_LANGUAGE": "English",
                "VIDEO_TYPE": "FUN_FACTS",
                "TOPIC": "Silent Letters",
                "FACT_DETAILS": "Centuries ago English speakers pronounced K in knight and knee.",
            },
            "content_metadata": {
                "language": "english",
                "video_type": "FUN_FACTS",
                "thumbnail_title": "Why is the K silent?",
                "topic": "Silent Letters",
            },
        }
        llm_payload = {
            "composition_family": "big_fact",
            "text_family": "specific_question",
            "headline_top": "Why is the K silent?",
            "headline_bottom": "",
            "hero_symbol": "K",
            "secondary_symbol": "KH",
            "bg_hex": "#071C40",
            "text_hex": "#FFF4E5",
            "accent_hex": "#FF7900",
            "secondary_accent_hex": "#F8C94E",
            "visual_concept": "",
        }
        fake_client = MagicMock()
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(llm_payload)))]
        )
        brief = generate_fun_facts_discovery_brief(
            state,
            use_llm=True,
            client=fake_client,
            diversity_context={
                "avoid_bg_colors": ["#071C40"],
                "preferred_color_set": {
                    "bg_hex": "#EED9A5",
                    "text_hex": "#071C40",
                    "accent_hex": "#D4A52E",
                    "secondary_accent_hex": "#168B8A",
                    "pill_bg_hex": "#071C40",
                    "pill_text_hex": "#FFF4E5",
                },
            },
        )
        self.assertEqual(brief["layout_mode"], "atlas_split_header")
        self.assertEqual(brief["composition_family"], "hidden_detail")
        self.assertEqual(brief["secondary_symbol"], "KNIGHT")
        self.assertEqual(brief["specimen_chip"], "KNIGHT")
        self.assertTrue(brief["requires_illustration"])
        self.assertIn("2D cartoon", brief["illustration_prompt"])
        self.assertEqual(brief["bg_hex"], "#EED9A5")
        self.assertGreaterEqual(wcag_contrast_ratio(brief["bg_hex"], brief["text_hex"]), 4.5)

    def test_negative_prompt_forbids_white_box_and_atlas_safe_zone_is_clean(self):
        neg = FUN_FACTS_NEGATIVE_PROMPT.lower()
        self.assertIn("white border", neg)
        self.assertIn("clipart", neg)
        self.assertIn("floating alphabet letters", neg)
        from video_creation._F_thumbnail_image_generation.core.fun_facts_discovery_brief import (
            _resolve_specimen_chip,
        )
        # Generic 1-char digits/ASCII letters ("K", "I", "4") must not appear as uninformative chips
        self.assertEqual(
            _resolve_specimen_chip(
                {"setup": "In words like knight, the K was pronounced.", "topic": "Silent Letters"},
                "Why is the K silent?",
                "",
                "K",
                "K",
            ),
            "KNIGHT",
        )
        self.assertEqual(
            _resolve_specimen_chip({"topic": "21 lettere"}, "Solo 21 lettere?!", "", "I", "I"),
            "",
        )
        with tempfile.TemporaryDirectory() as tmp:
            illus = Path(tmp) / "art.png"
            Image.new("RGB", (576, 1024), "#224466").save(illus)
            out_path = Path(tmp) / "ef01_atlas.png"
            render_fun_facts_discovery_thumbnail(
                dest_path=out_path,
                brief={
                    "language": "english",
                    "category_label": "FUN FACT",
                    "composition_family": "hidden_detail",
                    "layout_mode": "atlas_split_header",
                    "bg_hex": "#143D52",
                    "text_hex": "#FFF4E5",
                    "accent_hex": "#168B8A",
                    "secondary_accent_hex": "#F8C94E",
                    "headline_top": "WHY IS THE K SILENT?",
                    "specimen_chip": "KNIGHT",
                    "hero_symbol": "K",
                    "secondary_symbol": "KNIGHT",
                },
                illustration_path=illus,
            )
            self.assertTrue(out_path.is_file())
            with Image.open(out_path) as img:
                self.assertEqual(img.size, (1080, 1920))
                # Bottom 18% YouTube Shorts UI danger zone must remain free of cream (#FFF4E5) specimen chip pixels
                bottom_band = img.crop((0, int(1920 * 0.82), 1080, 1920)).convert("RGB")
                pixels = list(bottom_band.get_flattened_data() if hasattr(bottom_band, "get_flattened_data") else bottom_band.getdata())
                cream_hits = sum(1 for r, g, b in pixels if r > 235 and g > 225 and b > 205)
                self.assertEqual(cream_hits, 0)


class TestFunFactsDiscoveryRendererAndPipeline(unittest.TestCase):
    def test_render_all_8_discovery_families_1080x1920(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            illus = tmp_dir / "discovery_art.png"
            Image.new("RGB", (576, 1024), FUN_FACTS_PALETTE["discovery_teal"]).save(illus)

            cases = {
                "big_fact": {
                    "language": "french",
                    "category_label": "CURIOSITÉ",
                    "bg_hex": FUN_FACTS_PALETTE["sunburst"],
                    "text_hex": FUN_FACTS_PALETTE["navy"],
                    "accent_hex": FUN_FACTS_PALETTE["paprika"],
                    "headline_top": "FRENCH",
                    "headline_bottom": "WHY?",
                    "hero_symbol": "80",
                    "secondary_symbol": "4 × 20",
                },
                "then_and_now": {
                    "bg_hex": FUN_FACTS_PALETTE["clay_pink"],
                    "text_hex": FUN_FACTS_PALETTE["navy"],
                    "accent_hex": FUN_FACTS_PALETTE["navy"],
                    "headline_top": "FROM THIS...",
                    "hero_symbol": "Þ",
                    "secondary_symbol": "TH",
                },
                "hidden_detail": {
                    "bg_hex": FUN_FACTS_PALETTE["parchment"],
                    "text_hex": FUN_FACTS_PALETTE["navy"],
                    "accent_hex": FUN_FACTS_PALETTE["discovery_teal"],
                    "headline_top": "SILENT K?",
                    "headline_bottom": "KNIGHT",
                    "hero_symbol": "K",
                },
                "unexpected_link": {
                    "bg_hex": FUN_FACTS_PALETTE["deep_ocean"],
                    "text_hex": FUN_FACTS_PALETTE["cream"],
                    "accent_hex": FUN_FACTS_PALETTE["discovery_teal"],
                    "secondary_accent_hex": FUN_FACTS_PALETTE["sunburst"],
                    "headline_top": "LOST LETTERS",
                    "headline_bottom": "OF ENGLISH",
                    "hero_symbol": "Þ",
                    "secondary_symbol": "Æ",
                },
                "discovery": {
                    "language": "spanish",
                    "category_label": "CURIOSIDAD",
                    "bg_hex": FUN_FACTS_PALETTE["botanical_green"],
                    "text_hex": FUN_FACTS_PALETTE["navy"],
                    "headline_top": "EL ORIGEN DE LA Ñ",
                },
                "knowledge_collage": {
                    "bg_hex": FUN_FACTS_PALETTE["aqua_mist"],
                    "text_hex": FUN_FACTS_PALETTE["navy"],
                    "headline_top": "THE STORY BEHIND OK",
                },
                "artifact_focus": {
                    "bg_hex": FUN_FACTS_PALETTE["archive_cream"],
                    "text_hex": FUN_FACTS_PALETTE["navy"],
                    "headline_top": "DICTIONARY ORIGINS",
                },
                "cultural_atlas": {
                    "language": "italian",
                    "category_label": "CURIOSITÀ",
                    "bg_hex": FUN_FACTS_PALETTE["discovery_teal"],
                    "text_hex": FUN_FACTS_PALETTE["cream"],
                    "headline_top": "STESSA LINGUA",
                    "headline_bottom": "TANTE PAROLE",
                },
            }

            self.assertEqual(tuple(cases.keys()), DISCOVERY_FAMILIES)
            for fam, extra in cases.items():
                with self.subTest(composition_family=fam):
                    dest = tmp_dir / f"ff_{fam}.png"
                    is_illus = fam in ILLUSTRATED_DISCOVERY_FAMILIES
                    render_fun_facts_discovery_thumbnail(
                        dest_path=dest,
                        brief={
                            "language": extra.get("language", "english"),
                            "composition_family": fam,
                            "pill_bg_hex": FUN_FACTS_PALETTE["cream"] if fam in ("unexpected_link", "cultural_atlas") else FUN_FACTS_PALETTE["navy"],
                            "pill_text_hex": FUN_FACTS_PALETTE["navy"] if fam in ("unexpected_link", "cultural_atlas") else FUN_FACTS_PALETTE["cream"],
                            **extra,
                        },
                        illustration_path=illus if is_illus else None,
                    )
                    self.assertTrue(dest.is_file())
                    with Image.open(dest) as img:
                        self.assertEqual(img.size, (1080, 1920))

    def test_all_fun_facts_invoke_comfy_with_negative_prompt(self):
        # Every FUN_FACTS script (including numerical facts) generates a bespoke 2D cartoon illustration
        ff_num_state = {
            "id": "FF01",
            "prompt_params": {"TARGET_LANGUAGE": "French", "VIDEO_TYPE": "FUN_FACTS", "FACT_DETAILS": "80 = 4 x 20"},
            "content_metadata": {"language": "French", "video_type": "FUN_FACTS", "topic": "80"},
            "status": {},
            "assets": {},
        }
        with tempfile.TemporaryDirectory() as tmp:
            out_base = Path(tmp)
            state_dir = out_base / "state"
            state_dir.mkdir(parents=True, exist_ok=True)
            (state_dir / "script_FF01.json").write_text(json.dumps(ff_num_state), encoding="utf-8")

            comfy_calls = []
            fake_comfy = MagicMock()

            def _fake_comfy(*, prompt_text=None, negative_prompt=None, dest_path=None, width=None, height=None, **_kw):
                comfy_calls.append((prompt_text, negative_prompt, width, height))
                Image.new("RGB", (width, height), FUN_FACTS_PALETTE["aqua_mist"]).save(dest_path)
                return Path(dest_path)

            fake_comfy.generate_image.side_effect = _fake_comfy

            with (
                patch("webui.jobs.adapters.thumbnails.ensure_llama_running", return_value=False),
                patch("video_creation._C_image_generation.core.comfy_client.ImageComfyClient", return_value=fake_comfy),
            ):
                adapter = ThumbnailsAdapter(base_dir=out_base)
                res = adapter.run(
                    script_ids=["FF01"],
                    options={"force": True},
                    emit_log=lambda _m: None,
                    emit_progress=lambda _c, _t, _s: None,
                    check_cancelled=lambda: False,
                )
            self.assertEqual(res["success_count"], 1)
            self.assertEqual(len(comfy_calls), 1)
            self.assertEqual(comfy_calls[0][1], FUN_FACTS_NEGATIVE_PROMPT)
            self.assertEqual(comfy_calls[0][2:], (576, 1024))

            # pyrefly: ignore[missing-import]
            from core.state_manager import StateManager
            sm = StateManager(base_dir=out_base)
            saved = sm.get_script_state("FF01")
            with Image.open(saved["assets"]["thumbnail_path"]) as img:
                self.assertEqual(img.size, (1080, 1920))

            ok = generate_thumbnail_for_script(
                ff_num_state,
                state_mgr=sm,
                base_dir=out_base,
                editorial_brief={
                    "language": "french",
                    "category_label": "CURIOSITÉ",
                    "composition_family": "knowledge_collage",
                    "headline_top": "QUATRE-VINGTS",
                    "requires_illustration": True,
                    "illustration_prompt": "clean 2D cartoon brass abacus and medieval ledger collage",
                    "bg_hex": FUN_FACTS_PALETTE["aqua_mist"],
                    "text_hex": FUN_FACTS_PALETTE["navy"],
                    "accent_hex": FUN_FACTS_PALETTE["discovery_gold"],
                    "secondary_accent_hex": FUN_FACTS_PALETTE["navy"],
                    "pill_bg_hex": FUN_FACTS_PALETTE["navy"],
                    "pill_text_hex": FUN_FACTS_PALETTE["cream"],
                },
                comfy_client=fake_comfy,
                manage_llama=False,
            )
            self.assertTrue(ok)
            self.assertEqual(fake_comfy.generate_image.call_count, 2)


if __name__ == "__main__":
    unittest.main()
