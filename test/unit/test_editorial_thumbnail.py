"""
test/unit/test_editorial_thumbnail.py — Unit tests for EXPRESSION Playful Editorial Design thumbnails.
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
from config import INPUT_DIR, INPUT_IMAGES_DIR, THUMBNAIL_MODELS_DIR
# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.core.editorial_brief import (
    COMPOSITION_FAMILIES,
    EDITORIAL_NEGATIVE_PROMPT,
    LINGOVERSE_PALETTE,
    build_fallback_editorial_brief,
    ensure_high_contrast,
    extract_expression_thumbnail_headline,
    generate_editorial_thumbnail_brief,
    resolve_category_pill_label,
    split_highlight_headline,
    wcag_contrast_ratio,
)
# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.core.editorial_renderer import (
    _protect_french_punctuation,
    format_editorial_display_text,
    render_editorial_thumbnail,
)
# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.service import (
    generate_thumbnail_for_script,
    is_editorial_expression_category,
    resolve_thumbnail_prompt_info,
)
# pyrefly: ignore[missing-import]
from webui.jobs.adapters.thumbnails import ThumbnailsAdapter


class TestEditorialBriefAndContrast(unittest.TestCase):
    def test_headline_prioritizes_custom_title_then_expression_over_youtube_title(self):
        # 1. Explicit WebUI thumbnail_title wins verbatim
        state_custom = {
            "id": "EE01",
            "content_metadata": {
                "target_expression": "Break a leg",
                "thumbnail_title": "Actually ≠ Currently",
                "script": {"title": "YouTube Clickbait Title That Should Not Be Used"},
            },
        }
        self.assertEqual(extract_expression_thumbnail_headline(state_custom), "Actually ≠ Currently")

        # 2. Target expression wins over clickbait script.title
        state_expr = {
            "id": "EE01",
            "content_metadata": {
                "target_expression": "Break a leg",
                "script": {"title": "The Secret Theater Phrase: Never Say Good Luck!"},
            },
        }
        self.assertEqual(extract_expression_thumbnail_headline(state_expr), "Break a leg")

        # 3. prompt_params.EXPRESSION fallback if content_metadata.target_expression is missing
        state_param = {
            "id": "FE02",
            "prompt_params": {"EXPRESSION": "Poser un lapin"},
            "content_metadata": {"script": {"title": "Stop Saying This in French!"}},
        }
        self.assertEqual(extract_expression_thumbnail_headline(state_param), "Poser un lapin")

    def test_localized_category_pill_labels(self):
        self.assertEqual(resolve_category_pill_label("english"), "EXPRESSION")
        self.assertEqual(resolve_category_pill_label("french"), "EXPRESSION")
        self.assertEqual(resolve_category_pill_label("italian"), "ESPRESSIONE")
        self.assertEqual(resolve_category_pill_label("spanish"), "EXPRESIÓN")

    def test_is_editorial_expression_category(self):
        self.assertTrue(is_editorial_expression_category("EXPRESSION"))
        self.assertTrue(is_editorial_expression_category("expression"))
        self.assertFalse(is_editorial_expression_category("GAME"))
        self.assertFalse(is_editorial_expression_category("ROLEPLAY"))
        self.assertFalse(is_editorial_expression_category("FUN_FACTS"))

    def test_ensure_high_contrast_across_all_palette_colors(self):
        for name, bg in LINGOVERSE_PALETTE.items():
            with self.subTest(palette_color=name, bg=bg):
                # Intentionally request bad same-color text to verify auto-correction
                res = ensure_high_contrast(bg, bg, bg, pill_bg_hex=bg, pill_text_hex=bg)
                self.assertGreaterEqual(wcag_contrast_ratio(res["bg_hex"], res["text_hex"]), 4.5)
                self.assertGreaterEqual(wcag_contrast_ratio(res["pill_bg_hex"], res["pill_text_hex"]), 4.5)

    def test_llm_brief_parsing_and_fallback(self):
        state = {
            "id": "EE03",
            "content_metadata": {
                "language": "english",
                "video_type": "expression",
                "target_expression": "Actually ≠ Currently",
                "script": {"hook": "Wait, these two words mean opposite things!"},
            },
        }
        fb = build_fallback_editorial_brief(state)
        self.assertEqual(fb["composition_family"], "magazine_cover")
        self.assertEqual(fb["contrast_items"], ["Actually", "Currently"])
        self.assertEqual(fb["lead_text"], "Actually ≠")
        self.assertEqual(fb["highlight_text"], "Currently")
        self.assertTrue(fb["requires_illustration"])
        self.assertTrue(fb["illustration_prompt"])

        # Ternary contrast ("por qué vs porque vs porqué") -> magazine_cover + clean highlight split
        se33 = build_fallback_editorial_brief(
            {
                "id": "SE33",
                "content_metadata": {
                    "language": "spanish",
                    "video_type": "expression",
                    "target_expression": "Por qué vs Porque vs Porqué",
                },
            }
        )
        self.assertEqual(se33["composition_family"], "magazine_cover")
        self.assertEqual(se33["contrast_items"], ["Por qué", "Porque", "Porqué"])
        self.assertEqual(se33["lead_text"], "Por qué vs Porque vs")
        self.assertEqual(se33["highlight_text"], "Porqué")
        self.assertTrue(se33["requires_illustration"])

        # Mocked OpenAI-compatible response for illustrated archetype
        mock_payload = {
            "composition_family": "magazine_cover",
            "bg_hex": "#F8CF55",
            "text_hex": "#071C40",
            "accent_hex": "#FF7900",
            "visual_concept": "white rabbit waiting patiently at a Parisian cafe table",
            "illustration_description": "warm 2D gouache scene of a white rabbit in a scarf waiting at a Parisian bistro",
        }
        fake_client = MagicMock()
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=f"```json\n{json.dumps(mock_payload)}\n```"))]
        )
        brief = generate_editorial_thumbnail_brief(
            {
                "id": "EE11",
                "content_metadata": {"language": "english", "video_type": "expression", "target_expression": "Time flies"},
            },
            use_llm=True,
            client=fake_client,
        )
        self.assertEqual(brief["composition_family"], "magazine_cover")
        self.assertEqual(brief["headline"], "Time flies")
        self.assertEqual(brief["lead_text"], "Time")
        self.assertEqual(brief["highlight_text"], "flies")
        self.assertTrue(brief["requires_illustration"])
        self.assertIn("2D editorial gouache", brief["illustration_prompt"])
        self.assertNotIn("minimal geometric shapes", brief["illustration_prompt"])

    def test_editorial_negative_prompt_allows_flat_solid_bg(self):
        self.assertNotIn("solid color background", EDITORIAL_NEGATIVE_PROMPT.lower())
        self.assertNotIn("flat corporate vector", EDITORIAL_NEGATIVE_PROMPT.lower())
        self.assertIn("chalkboard", EDITORIAL_NEGATIVE_PROMPT.lower())
        self.assertIn("watermark", EDITORIAL_NEGATIVE_PROMPT.lower())
        self.assertIn("new yorker", EDITORIAL_NEGATIVE_PROMPT.lower())
        self.assertIn("magazine masthead", EDITORIAL_NEGATIVE_PROMPT.lower())

        fb = build_fallback_editorial_brief(
            {
                "id": "SE01",
                "content_metadata": {
                    "language": "spanish",
                    "video_type": "expression",
                    "target_expression": "Costar un ojo de la cara",
                },
            }
        )
        self.assertEqual(fb["composition_family"], "magazine_cover")
        self.assertNotIn("new yorker", fb["illustration_prompt"].lower())

    def test_diversity_context_prevents_navy_and_family_collapse(self):
        mock_payload = {
            "composition_family": "editorial_card",
            "bg_hex": "#071C40",
            "text_hex": "#FFF4E5",
            "accent_hex": "#FF7900",
            "visual_concept": "golden stage spotlight and drama masks",
            "illustration_description": "warm gouache vintage theater spotlight illuminating drama masks",
        }
        fake_client = MagicMock()
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(mock_payload)))]
        )
        brief = generate_editorial_thumbnail_brief(
            {"id": "EE01", "content_metadata": {"language": "english", "video_type": "expression", "target_expression": "Break a leg"}},
            use_llm=True,
            client=fake_client,
            diversity_context={
                "avoid_bg_colors": ["#071C40"],
                "preferred_color_set": {
                    "bg_hex": "#176B52",
                    "text_hex": "#FFF4E5",
                    "accent_hex": "#F8CF55",
                    "pill_bg_hex": "#FFF4E5",
                    "pill_text_hex": "#071C40",
                },
                "avoid_families": ["editorial_card"],
                "suggested_family": "magazine_cover",
            },
        )
        self.assertEqual(brief["bg_hex"], "#176B52")
        self.assertEqual(brief["composition_family"], "magazine_cover")
        self.assertGreaterEqual(wcag_contrast_ratio(brief["bg_hex"], brief["text_hex"]), 4.5)

    def test_single_word_headline_blocks_metadata_leak_and_bento_pair_routes_cleanly(self):
        fake_client = MagicMock()
        # 1. Single-word expression cannot leak LLM-invented metadata into lead_text / highlight_text
        leaked_payload = {
            "composition_family": "editorial_card",
            "headline_bottom": "LINGUISTIC TYPE: EXPRESSION",
            "bg_hex": "#F8CF55",
            "text_hex": "#071C40",
            "accent_hex": "#176B52",
            "visual_concept": "two friends talking in a sunlit bookstore",
            "illustration_description": "warm editorial gouache bookstore surprise conversation",
        }
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(leaked_payload)))]
        )
        single_brief = generate_editorial_thumbnail_brief(
            {"id": "EE56", "content_metadata": {"language": "english", "video_type": "expression", "target_expression": "Actually"}},
            use_llm=True,
            client=fake_client,
        )
        self.assertEqual(single_brief["headline"], "Actually")
        self.assertEqual(single_brief["lead_text"], "")
        self.assertEqual(single_brief["highlight_text"], "Actually")

        # 2. Contrast expressions ALWAYS keep EXPRESSION's magazine_cover identity (never GAME-like bento VS cards)
        pair_payload = {
            "composition_family": "bento_contrast",
            "bg_hex": "#FFDFCB",
            "text_hex": "#071C40",
            "accent_hex": "#176B52",
            "visual_concept": "fruit basket with one pair of shoes and a pear",
            "illustration_description": "warm 2D gouache fruit market table with twin gloves and a ripe golden pear",
        }
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(pair_payload)))]
        )
        pair_brief = generate_editorial_thumbnail_brief(
            {"id": "EE95", "content_metadata": {"language": "english", "video_type": "expression", "target_expression": "Pair vs Pear"}},
            use_llm=True,
            client=fake_client,
        )
        self.assertEqual(pair_brief["composition_family"], "magazine_cover")
        self.assertEqual(pair_brief["contrast_items"], ["Pair", "Pear"])
        self.assertEqual(pair_brief["lead_text"], "Pair vs")
        self.assertEqual(pair_brief["highlight_text"], "Pear")
        self.assertTrue(pair_brief["requires_illustration"])
        self.assertTrue(pair_brief["illustration_prompt"])

        ee03_fallback = build_fallback_editorial_brief(
            {"id": "EE03", "content_metadata": {"language": "english", "video_type": "expression", "target_expression": "REcord vs reCORD"}}
        )
        self.assertEqual(ee03_fallback["composition_family"], "magazine_cover")
        self.assertTrue(ee03_fallback["requires_illustration"])
        self.assertEqual(ee03_fallback["lead_text"], "REcord vs")
        self.assertEqual(ee03_fallback["highlight_text"], "reCORD")
        self.assertTrue(ee03_fallback["illustration_prompt"])

        self.assertEqual(split_highlight_headline("Por qué vs Porque vs Porqué"), ("Por qué vs Porque vs", "Porqué"))
        self.assertEqual(split_highlight_headline("Actually ≠ Currently"), ("Actually ≠", "Currently"))
        self.assertEqual(split_highlight_headline("Blessé ?"), ("", "Blessé ?"))
        self.assertEqual(_protect_french_punctuation("Blessé... pas béni !"), "Blessé... pas béni\u00A0!")

        # 3. Stale saved bento_contrast briefs upgrade cleanly to magazine_cover prompt previews
        stale_info = resolve_thumbnail_prompt_info(
            {
                "id": "EE03",
                "content_metadata": {"language": "english", "video_type": "expression", "target_expression": "REcord vs reCORD"},
                "assets": {
                    "thumbnail_editorial_brief": {
                        "composition_family": "bento_contrast",
                        "requires_illustration": False,
                        "illustration_prompt": "",
                    }
                },
            }
        )
        self.assertEqual(stale_info["thumbnail_composition_family"], "magazine_cover")
        self.assertTrue(stale_info["thumbnail_requires_illustration"])
        self.assertTrue(stale_info["thumbnail_prompt"])


class TestEditorialRendererAndPipeline(unittest.TestCase):
    def test_bundled_fonts_and_tito_isotipo_exist(self):
        self.assertTrue((INPUT_DIR / "fonts" / "BricolageGrotesque-ExtraBold.ttf").is_file())
        self.assertTrue((INPUT_DIR / "fonts" / "BricolageGrotesque-Bold.ttf").is_file())
        self.assertTrue((INPUT_DIR / "fonts" / "Outfit-Bold.ttf").is_file())
        self.assertTrue((INPUT_IMAGES_DIR / "branding" / "tito_isotipo.png").is_file())
        self.assertTrue((INPUT_IMAGES_DIR / "branding" / "tito_character.png").is_file())

    def test_stress_casing_preserved_and_normal_uppercased(self):
        self.assertEqual(format_editorial_display_text("PREsent vs preSENT"), "PREsent vs preSENT")
        self.assertEqual(format_editorial_display_text("Break a leg"), "BREAK A LEG")

    def test_render_editorial_thumbnail_all_four_archetypes_1080x1920(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            illus = tmp_dir / "illus.png"
            Image.new("RGB", (576, 1024), "#DDEAFF").save(illus)

            cases = [
                (
                    "editorial_card",
                    {
                        "composition_family": "editorial_card",
                        "headline": "Break a leg",
                        "lead_text": "Break a",
                        "highlight_text": "leg",
                        "bg_hex": "#FFF4E5",
                        "text_hex": "#071C40",
                        "accent_hex": "#FF7900",
                    },
                    illus,
                ),
                (
                    "magazine_cover",
                    {
                        "composition_family": "magazine_cover",
                        "headline": "Poser un lapin",
                        "lead_text": "Poser un",
                        "highlight_text": "lapin",
                        "bg_hex": "#F8CF55",
                        "text_hex": "#071C40",
                        "accent_hex": "#FF7900",
                    },
                    illus,
                ),
                (
                    "sticker_pop",
                    {
                        "composition_family": "sticker_pop",
                        "headline": "Costar un ojo de la cara",
                        "lead_text": "Costar un ojo",
                        "highlight_text": "de la cara",
                        "bg_hex": "#BCE7D2",
                        "text_hex": "#071C40",
                        "accent_hex": "#FF7900",
                    },
                    illus,
                ),
                (
                    "bento_contrast_2",
                    {
                        "composition_family": "bento_contrast",
                        "headline": "REcord vs reCORD",
                        "contrast_items": ["REcord", "reCORD"],
                        "center_symbol": "VS",
                        "bg_hex": "#DDEAFF",
                        "text_hex": "#071C40",
                        "accent_hex": "#FF7900",
                    },
                    None,
                ),
                (
                    "bento_contrast_3",
                    {
                        "composition_family": "bento_contrast",
                        "headline": "Por qué vs Porque vs Porqué",
                        "contrast_items": ["Por qué", "Porque", "Porqué"],
                        "center_symbol": "VS",
                        "bg_hex": "#E5DBF7",
                        "text_hex": "#071C40",
                        "accent_hex": "#FF7900",
                    },
                    None,
                ),
            ]
            for name, extra, img_path in cases:
                with self.subTest(archetype=name):
                    dest = tmp_dir / f"thumb_{name}.png"
                    brief = {
                        "language": "spanish" if "bento_contrast_3" in name or "sticker" in name else "english",
                        "category_label": "EXPRESIÓN" if "bento_contrast_3" in name or "sticker" in name else "EXPRESSION",
                        **extra,
                    }
                    render_editorial_thumbnail(
                        dest_path=dest,
                        brief=brief,
                        illustration_path=img_path,
                    )
                    self.assertTrue(dest.is_file())
                    with Image.open(dest) as img:
                        self.assertEqual(img.size, (1080, 1920))

    def test_service_and_adapter_vram_handoff(self):
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True

        expr_state = {
            "id": "EE10",
            "content_metadata": {
                "language": "english",
                "video_type": "expression",
                "target_expression": "Spill the beans",
                "script": {"hook": "Why are beans everywhere?"},
            },
            "status": {},
            "assets": {},
        }
        pure_game_state = {
            "id": "EG05",
            "content_metadata": {
                "language": "english",
                "video_type": "GAME",
                "target_expression": "Make a mistake",
                "script": {"challenge": "Pick one: A: Make  B: Do"},
            },
            "status": {},
            "assets": {},
        }

        with tempfile.TemporaryDirectory() as tmp:
            out_base = Path(tmp)
            state_dir = out_base / "state"
            state_dir.mkdir(parents=True, exist_ok=True)
            (state_dir / "script_EE10.json").write_text(json.dumps(expr_state), encoding="utf-8")
            (state_dir / "script_EG05.json").write_text(json.dumps(pure_game_state), encoding="utf-8")
            # pyrefly: ignore[missing-import]
            from core.state_manager import StateManager
            real_sm = StateManager(base_dir=out_base)

            call_events = []
            fake_comfy = MagicMock()

            def _fake_generate_image(*, negative_prompt=None, dest_path=None, width=None, height=None, **_kwargs):
                call_events.append(("comfy", width, height, negative_prompt))
                Image.new("RGB", (width, height), "#071C40").save(dest_path)
                return Path(dest_path)

            fake_comfy.generate_image.side_effect = _fake_generate_image

            # 1. Mixed batch with EXPRESSION + pure-Pillow GAME: Llama runs -> stops -> ComfyUI runs once for EE10 only
            with (
                patch(
                    "webui.jobs.adapters.thumbnails.ensure_llama_running",
                    side_effect=lambda timeout=180: call_events.append(("llama_start", timeout)) or False,
                ),
                patch(
                    "webui.jobs.adapters.thumbnails.ensure_llama_stopped",
                    side_effect=lambda: call_events.append(("llama_stop",)) or True,
                ),
                patch(
                    "video_creation._C_image_generation.core.comfy_client.ImageComfyClient",
                    return_value=fake_comfy,
                ),
            ):
                (out_base / "input" / "images").mkdir(parents=True, exist_ok=True)
                adapter = ThumbnailsAdapter(base_dir=out_base)
                res = adapter.run(
                    script_ids=["EE10", "EG05"],
                    options={"force": True},
                    emit_log=lambda _m: None,
                    emit_progress=lambda _c, _t, _s: None,
                    check_cancelled=lambda: False,
                )

            self.assertEqual(res["success_count"], 2)
            self.assertEqual(res["failed_ids"], [])
            # Only 1 ComfyUI image generated (for EE10, NOT CPU GAME EG05), at 576x1024 with EDITORIAL_NEGATIVE_PROMPT
            comfy_calls = [e for e in call_events if e[0] == "comfy"]
            self.assertEqual(len(comfy_calls), 1)
            self.assertEqual(comfy_calls[0][1:3], (576, 1024))
            self.assertEqual(comfy_calls[0][3], EDITORIAL_NEGATIVE_PROMPT)

            saved_ee10 = real_sm.get_script_state("EE10")
            with Image.open(saved_ee10["assets"]["thumbnail_path"]) as im_ee:
                self.assertEqual(im_ee.size, (1080, 1920))

            saved_eg05 = real_sm.get_script_state("EG05")
            with Image.open(saved_eg05["assets"]["thumbnail_path"]) as im_eg:
                self.assertEqual(im_eg.size, (1080, 1920))

            # 2. Pure CPU batch must NEVER instantiate ComfyUI
            call_events.clear()
            with (
                patch("webui.jobs.adapters.thumbnails.ensure_llama_running", return_value=False),
                patch(
                    "video_creation._C_image_generation.core.comfy_client.ImageComfyClient",
                    side_effect=AssertionError("ComfyUI should not be initialized for pure-CPU batch"),
                ),
            ):
                res_graphic = adapter.run(
                    script_ids=["EG05"],
                    options={"force": True},
                    emit_log=lambda _m: None,
                    emit_progress=lambda _c, _t, _s: None,
                    check_cancelled=lambda: False,
                )
            self.assertEqual(res_graphic["success_count"], 1)

    def test_disable_process_power_throttling_and_comfy_timeouts(self):
        # pyrefly: ignore[missing-import]
        from config.health import disable_process_power_throttling
        # pyrefly: ignore[missing-import]
        from core.comfy_manager import ComfyManager

        # Safe on current process on Windows (True) and graceful on invalid PIDs
        res_self = disable_process_power_throttling(None)
        self.assertIsInstance(res_self, bool)
        self.assertFalse(disable_process_power_throttling(-1))

        with patch("config.health.sys.platform", "linux"):
            self.assertFalse(disable_process_power_throttling(None))

        cm = ComfyManager()
        with patch.object(cm, "_http_get", return_value=SimpleNamespace(status_code=200)) as mock_get:
            self.assertTrue(cm.is_reachable())
            mock_get.assert_called_once()
            self.assertGreaterEqual(mock_get.call_args.kwargs.get("timeout", 0), 4.0)

    def test_enlarged_tito_isotipo_renders_above_editorial_card_without_overlap(self):
        # pyrefly: ignore[missing-import]
        from video_creation._F_thumbnail_image_generation.core.editorial_renderer import (
            _draw_top_branding,
        )

        # Track the exact resized isotipo size via a sentinel image
        with tempfile.TemporaryDirectory() as tmp:
            sentinel = Path(tmp) / "tito_iso.png"
            # Bright green solid badge so we can verify rendered bounding box on canvas
            Image.new("RGBA", (256, 256), (0, 255, 0, 255)).save(sentinel)
            canvas = Image.new("RGBA", (1080, 1920), (7, 28, 64, 255))
            out = _draw_top_branding(
                canvas,
                category_label="EXPRESSION",
                pill_bg_hex="#FFF4E5",
                pill_text_hex="#071C40",
                isotipo_path=sentinel,
                fonts_dir=INPUT_DIR / "fonts",
            )
            px = out.convert("RGB").load()
            green_ys = [
                y
                for y in range(0, 260)
                for x in range(800, 1080)
                if px[x, y][1] > 230 and px[x, y][0] < 30
            ]
            self.assertTrue(green_ys)
            # ~14.5% of 1080px (~157px) tall and cleanly clears top card at y=215
            height_px = max(green_ys) - min(green_ys) + 1
            self.assertGreaterEqual(height_px, 150)
            self.assertLess(max(green_ys), 205)

    def test_custom_thumbnail_prompt_inspect_and_override_all_4_categories(self):
        # pyrefly: ignore[missing-import]
        from video_creation._F_thumbnail_image_generation.service import (
            apply_custom_thumbnail_prompt_override,
            generate_thumbnail_for_script,
            resolve_thumbnail_prompt_info,
        )

        # 1. EXPRESSION bento_contrast upgrades cleanly to magazine_cover when custom prompt is saved
        expr_state = {
            "id": "EE95",
            "content_metadata": {
                "language": "english",
                "video_type": "expression",
                "target_expression": "Pair vs Pear",
                "thumbnail_prompt": "Editorial minimal illustration of glossy green pear next to twin shoes",
            },
            "assets": {
                "thumbnail_editorial_brief": {
                    "composition_family": "bento_contrast",
                    "headline": "Pair vs Pear",
                    "requires_illustration": False,
                    "illustration_prompt": "",
                }
            },
        }
        info_expr = resolve_thumbnail_prompt_info(expr_state)
        self.assertTrue(info_expr["has_custom_thumbnail_prompt"])
        self.assertEqual(info_expr["thumbnail_composition_family"], "magazine_cover")
        self.assertTrue(info_expr["thumbnail_requires_illustration"])

        # 2. GAME pure-graphic choice switches to guess_it when custom prompt is applied
        game_state = {
            "id": "EG01",
            "content_metadata": {
                "language": "english",
                "video_type": "game",
                "thumbnail_title": "Guess the idiom!",
                "thumbnail_prompt": "Minimal graphic spotlight illuminating theater stage boots",
            },
            "assets": {
                "thumbnail_game_brief": {
                    "composition_family": "choice",
                    "prompt_headline": "Old headline",
                    "requires_illustration": False,
                    "illustration_prompt": "",
                }
            },
        }
        info_game = resolve_thumbnail_prompt_info(game_state)
        self.assertEqual(info_game["thumbnail_composition_family"], "guess_it")
        overridden_game = apply_custom_thumbnail_prompt_override(
            game_state["assets"]["thumbnail_game_brief"], game_state
        )
        self.assertEqual(overridden_game["composition_family"], "guess_it")
        self.assertEqual(overridden_game["prompt_headline"], "Guess the idiom!")
        self.assertTrue(overridden_game["requires_illustration"])

        # 3. FUN_FACTS preview prompt works before generation + custom prompt skips Gemma during render
        ff_state = {
            "id": "EF01",
            "content_metadata": {
                "language": "english",
                "video_type": "fun_facts",
                "thumbnail_title": "Why is the K silent?",
                "script": {"title": "Silent K in Knight", "hook": "Why is K silent in knight?"},
            },
        }
        preview_ff = resolve_thumbnail_prompt_info(ff_state)
        self.assertEqual(preview_ff["thumbnail_prompt_source"], "preview")
        self.assertFalse(preview_ff["has_custom_thumbnail_prompt"])
        self.assertTrue(len(preview_ff["thumbnail_prompt"]) > 20)

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            mock_sm = MagicMock()
            fake_comfy = MagicMock()

            def _fake_comfy_img(**kwargs):
                dest = Path(kwargs["dest_path"])
                dest.parent.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (576, 1024), "#4488AA").save(dest)
                return dest

            fake_comfy.generate_image.side_effect = _fake_comfy_img

            role_state = {
                "id": "ER99",
                "content_metadata": {
                    "language": "english",
                    "video_type": "roleplay",
                    "thumbnail_title": "Wait a second!",
                    "thumbnail_prompt": "Custom sunlit library closeup with teenage friends, zero text",
                },
            }
            with patch(
                "core.llama_manager.ensure_llama_running",
                side_effect=AssertionError("Gemma must NOT start when custom thumbnail_prompt is provided"),
            ):
                ok = generate_thumbnail_for_script(
                    role_state,
                    state_mgr=mock_sm,
                    base_dir=out_dir,
                    comfy_client=fake_comfy,
                    manage_llama=True,
                )
            self.assertTrue(ok)
            fake_comfy.generate_image.assert_called_once()
            self.assertEqual(
                fake_comfy.generate_image.call_args.kwargs["prompt_text"],
                "Custom sunlit library closeup with teenage friends, zero text",
            )

    def test_comfy_prompts_contain_zero_percentage_digits_across_categories(self):
        from video_creation._F_thumbnail_image_generation.core.editorial_brief import (
            _compose_comfy_editorial_prompt,
            _compose_comfy_gouache_prompt,
        )
        from video_creation._F_thumbnail_image_generation.core.fun_facts_discovery_brief import (
            build_fallback_fun_facts_brief,
        )
        from video_creation._F_thumbnail_image_generation.core.roleplay_cinematic_brief import (
            build_fallback_roleplay_brief,
        )

        # Even if LLM sneaks '36%' into visual_concept, sanitizer removes it and framing uses words
        expr_p1 = _compose_comfy_gouache_prompt("Theater dressing room 36% sign", "#FFF4E5", "magazine_cover")
        expr_p2 = _compose_comfy_editorial_prompt("Spot clue", "#F8CF55", "#071C40", "split_top_bottom")
        role_b = build_fallback_roleplay_brief(
            {"id": "ER01", "content_metadata": {"language": "english", "video_type": "roleplay", "thumbnail_title": "30s!"}}
        )
        ff_b = build_fallback_fun_facts_brief(
            {"id": "IF01", "content_metadata": {"language": "italian", "video_type": "fun_facts", "thumbnail_title": "Solo 21 lettere?!"}}
        )

        for prompt_str in (expr_p1, expr_p2, role_b["illustration_prompt"], ff_b["illustration_prompt"]):
            self.assertNotIn("%", prompt_str)
            self.assertNotRegex(prompt_str, r"\b\d+\s*%")
        self.assertIn("purely wordless decorative horizontal line strokes", ff_b["illustration_prompt"])


if __name__ == "__main__":
    unittest.main()
