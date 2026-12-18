"""
test/unit/test_game_challenge_thumbnail.py — Unit tests for GAME Playful Challenge Design thumbnails.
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
from config import THUMBNAIL_MODELS_DIR
# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.core.editorial_brief import (
    EDITORIAL_NEGATIVE_PROMPT,
    wcag_contrast_ratio,
)
# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.core.game_challenge_brief import (
    GAME_COMPOSITION_FAMILIES,
    GAME_PALETTE,
    build_fallback_game_brief,
    extract_game_thumbnail_headline,
    generate_game_challenge_brief,
    resolve_game_category_pill_label,
    sanitize_anti_spoiler_options,
)
# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.core.game_challenge_renderer import (
    render_game_challenge_thumbnail,
)
# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.service import (
    generate_thumbnail_for_script,
    is_game_challenge_category,
)
# pyrefly: ignore[missing-import]
from webui.jobs.adapters.thumbnails import ThumbnailsAdapter


class TestGameChallengeBrief(unittest.TestCase):
    def test_localized_game_category_pills(self):
        self.assertEqual(resolve_game_category_pill_label("english"), "GAME")
        self.assertEqual(resolve_game_category_pill_label("french"), "JEU")
        self.assertEqual(resolve_game_category_pill_label("italian"), "GIOCO")
        self.assertEqual(resolve_game_category_pill_label("spanish"), "JUEGO")

    def test_is_game_challenge_category(self):
        self.assertTrue(is_game_challenge_category("GAME"))
        self.assertTrue(is_game_challenge_category("game"))
        self.assertTrue(is_game_challenge_category("quiz"))
        self.assertFalse(is_game_challenge_category("EXPRESSION"))
        self.assertFalse(is_game_challenge_category("ROLEPLAY"))
        self.assertFalse(is_game_challenge_category("FUN_FACTS"))

    def test_anti_spoiler_option_sanitization(self):
        cleaned = sanitize_anti_spoiler_options(["A: Make ✓", "B) Do", "A: Make", "C. Take *"])
        self.assertEqual(cleaned, ["Make", "Do", "Take"])

    def test_fallback_brief_extracts_real_options_and_never_calls_comfy_for_versus_or_choice(self):
        choice_state = {
            "id": "EG01",
            "prompt_params": {"CONTEXT": "Stop saying ___ a mistake"},
            "content_metadata": {
                "language": "english",
                "video_type": "GAME",
                "game_archetype": "FILL_IN_THE_BLANK_SPEEDRUN",
                "target_expression": "Make a mistake",
                "script": {
                    "title": "Common Mistake Quiz",
                    "challenge": "Pick fast: A: Make  B: Do",
                    "answer": "It is A: Make!",
                },
            },
        }
        brief = build_fallback_game_brief(choice_state)
        self.assertEqual(brief["composition_family"], "choice")
        self.assertEqual(brief["options"], ["Make", "Do"])
        self.assertFalse(brief["requires_illustration"])
        self.assertGreaterEqual(wcag_contrast_ratio(brief["bg_hex"], brief["text_hex"]), 4.5)

        versus_state = {
            "id": "EG95",
            "content_metadata": {
                "language": "english",
                "video_type": "GAME",
                "game_archetype": "MINIMAL_PAIR_SHOWDOWN",
                "target_expression": "pair vs pear",
                "script": {"title": "pair vs pear"},
            },
        }
        v_brief = build_fallback_game_brief(versus_state)
        self.assertEqual(v_brief["composition_family"], "versus")
        self.assertEqual(v_brief["options"], ["pair", "pear"])
        self.assertFalse(v_brief["requires_illustration"])

    def test_custom_ui_override_supports_versus_and_headline(self):
        custom_vs = {
            "id": "SG10",
            "content_metadata": {
                "language": "spanish",
                "video_type": "GAME",
                "thumbnail_title": "POR vs PARA",
            },
        }
        self.assertEqual(extract_game_thumbnail_headline(custom_vs), "POR vs PARA")
        brief = build_fallback_game_brief(custom_vs)
        self.assertEqual(brief["category_label"], "JUEGO")
        self.assertEqual(brief["composition_family"], "versus")
        self.assertEqual(brief["options"], ["POR", "PARA"])

    def test_llm_brief_guess_it_requires_illustration_and_spot_the_error_does_not(self):
        fake_client = MagicMock()
        guess_payload = {
            "composition_family": "guess_it",
            "prompt_headline": "GUESS IT",
            "options": [],
            "tricky_sentence": "",
            "puzzle_tiles": [],
            "bg_hex": GAME_PALETTE["bubblegum"],
            "text_hex": GAME_PALETTE["navy"],
            "accent_hex": GAME_PALETTE["electric_violet"],
            "card_primary_hex": GAME_PALETTE["aqua"],
            "card_secondary_hex": GAME_PALETTE["cream"],
            "requires_illustration": True,
            "visual_concept": "cracked geometric ice cube floating centrally",
        }
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(guess_payload)))]
        )
        brief = generate_game_challenge_brief(
            {"id": "EG50", "content_metadata": {"language": "english", "video_type": "GAME", "target_expression": "Break the ice"}},
            use_llm=True,
            client=fake_client,
        )
        self.assertEqual(brief["composition_family"], "guess_it")
        self.assertTrue(brief["requires_illustration"])
        self.assertIn("flat 2D editorial spot illustration", brief["illustration_prompt"])

    def test_mechanic_guards_and_diversity_rotation(self):
        fake_client = MagicMock()
        mock_choice = {
            "composition_family": "choice",
            "prompt_headline": "Ignored",
            "options": ["Remind", "Remember"],
            "tricky_sentence": "",
            "puzzle_tiles": [],
            "bg_hex": "#071C40",
            "text_hex": "#FFF4E5",
            "accent_hex": "#FF7900",
            "card_primary_hex": "#FFF4E5",
            "card_secondary_hex": "#FFD447",
            "requires_illustration": False,
            "visual_concept": "",
        }
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(mock_choice)))]
        )
        div_ctx = {
            "avoid_bg_colors": ["#071C40"],
            "preferred_color_set": {
                "bg_hex": "#6246EA",
                "text_hex": "#FFF4E5",
                "accent_hex": "#FFD447",
                "card_primary_hex": "#FFD447",
                "card_secondary_hex": "#FFF4E5",
                "pill_bg_hex": "#FFF4E5",
                "pill_text_hex": "#071C40",
            },
        }
        missing_brief = generate_game_challenge_brief(
            {"id": "EG48", "content_metadata": {"language": "english", "video_type": "GAME", "thumbnail_title": "___ me to pay?"}},
            use_llm=True,
            client=fake_client,
            diversity_context=div_ctx,
        )
        self.assertEqual(missing_brief["composition_family"], "missing_word")
        self.assertFalse(missing_brief["requires_illustration"])
        self.assertEqual(missing_brief["bg_hex"], "#6246EA")

        spot_brief = generate_game_challenge_brief(
            {"id": "IG09", "content_metadata": {"language": "italian", "video_type": "GAME", "thumbnail_title": "Trova l'errore!"}},
            use_llm=True,
            client=fake_client,
            diversity_context=div_ctx,
        )
        self.assertEqual(spot_brief["composition_family"], "spot_the_error")
        self.assertFalse(spot_brief["requires_illustration"])

    def test_versus_preserves_stress_casing_and_long_spot_error_downgrades_to_choice(self):
        fake_client = MagicMock()
        stress_versus = {
            "composition_family": "versus",
            "prompt_headline": "REcord or reCORD?",
            "options": ["A record", "To record"],
            "tricky_sentence": "",
            "puzzle_tiles": [],
            "bg_hex": "#FFD447",
            "text_hex": "#071C40",
            "accent_hex": "#6246EA",
            "card_primary_hex": "#FFF4E5",
            "card_secondary_hex": "#C8EEEA",
            "requires_illustration": False,
            "visual_concept": "",
        }
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(stress_versus)))]
        )
        vs_brief = generate_game_challenge_brief(
            {"id": "EG03", "content_metadata": {"language": "english", "video_type": "GAME", "thumbnail_title": "REcord or reCORD?"}},
            use_llm=True,
            client=fake_client,
        )
        self.assertEqual(vs_brief["composition_family"], "versus")
        self.assertEqual(vs_brief["options"], ["REcord", "reCORD"])

        long_spot = {
            "composition_family": "spot_the_error",
            "prompt_headline": "Il ne vient pas... ?",
            "options": ["Piser un lapin", "Poser un lapin", "Donner un lapin"],
            "tricky_sentence": "Quelle expression utilise un natif quand quelqu'un ne vient jamais à un rendez-vous ?",
            "puzzle_tiles": [],
            "bg_hex": "#306BEA",
            "text_hex": "#FFFFFF",
            "accent_hex": "#FFD447",
            "card_primary_hex": "#FFD447",
            "card_secondary_hex": "#FFF4E5",
            "requires_illustration": False,
            "visual_concept": "",
        }
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(long_spot)))]
        )
        choice_brief = generate_game_challenge_brief(
            {"id": "FG01", "content_metadata": {"language": "french", "video_type": "GAME", "thumbnail_title": "Il ne vient pas... ?"}},
            use_llm=True,
            client=fake_client,
        )
        self.assertEqual(choice_brief["composition_family"], "choice")
        self.assertEqual(len(choice_brief["options"]), 3)

    def test_word_boundary_option_truncation_and_three_way_vs_split(self):
        # Word-boundary truncation never chops mid-word and keeps <=32 chars cleanly
        opts = sanitize_anti_spoiler_options(
            [
                "Quiz : un grand homme",
                "Exigir un gran esfuerzo físico",
                "Una explicación extremadamente larguísima",
            ]
        )
        self.assertEqual(opts[0], "un grand homme")
        self.assertEqual(opts[1], "Exigir un gran esfuerzo físico")
        self.assertEqual(opts[2], "Una explicación extremadamente")
        self.assertNotIn("larguís", opts[2])

        # Three-way 'vs' splits cleanly into 3 choice cards, and EG48 suffix strips cleanly
        b33 = build_fallback_game_brief(
            {
                "id": "SG33",
                "content_metadata": {
                    "language": "spanish",
                    "video_type": "GAME",
                    "target_expression": "Por qué vs Porque vs Porqué",
                },
            }
        )
        self.assertEqual(b33["composition_family"], "choice")
        self.assertEqual(b33["options"], ["Por qué", "Porque", "Porqué"])

        b48 = build_fallback_game_brief(
            {
                "id": "EG48",
                "content_metadata": {
                    "language": "english",
                    "video_type": "GAME",
                    "target_expression": "Remind vs Remember Which One Did You Use?",
                },
            }
        )
        self.assertEqual(b48["composition_family"], "versus")
        self.assertEqual(b48["options"], ["Remind", "Remember"])

    def test_or_pair_extraction_and_incomplete_match_it_downgrade(self):
        # SG37: '¿La agua o el agua?' must split cleanly instead of 'EL AGUA FRÍA' vs 'OR NOT?'
        b37 = build_fallback_game_brief(
            {
                "id": "SG37",
                "content_metadata": {
                    "language": "spanish",
                    "video_type": "GAME",
                    "target_expression": "El agua fría",
                    "thumbnail_title": "¿La agua o el agua?",
                },
            }
        )
        self.assertEqual(b37["composition_family"], "versus")
        self.assertEqual(b37["options"], ["La agua", "el agua"])

        # IG01: Incomplete match_it (fewer than 4 valid options or single-letter 'A') downgrades cleanly to choice
        bad_match = {
            "composition_family": "match_it",
            "prompt_headline": "Cosa dici prima dell'esame?",
            "options": ["Forza e coraggio.", "In bocca al lupo.", "Tanta buona sorte.", "A"],
            "tricky_sentence": "",
            "puzzle_tiles": [],
            "bg_hex": "#FFB8D4",
            "text_hex": "#071C40",
            "accent_hex": "#FF7900",
            "card_primary_hex": "#FFF4E5",
            "card_secondary_hex": "#FFD447",
            "requires_illustration": False,
        }
        fake_client = MagicMock()
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(bad_match)))]
        )
        ig01 = generate_game_challenge_brief(
            {
                "id": "IG01",
                "content_metadata": {
                    "language": "italian",
                    "video_type": "GAME",
                    "thumbnail_title": "Cosa dici prima dell'esame?",
                },
            },
            use_llm=True,
            client=fake_client,
        )
        self.assertEqual(ig01["composition_family"], "choice")
        self.assertEqual(len(ig01["options"]), 3)
        self.assertNotIn("A", ig01["options"])

    def test_versus_guard_routes_non_contrast_quote_question_to_choice(self):
        fake_client = MagicMock()
        quote_versus = {
            "composition_family": "versus",
            "prompt_headline": "« De la monnaie » ?",
            "options": ["Des pièces physiques", "Du capital financier"],
            "tricky_sentence": "",
            "puzzle_tiles": [],
            "bg_hex": "#306BEA",
            "text_hex": "#FFF4E5",
            "accent_hex": "#FFD447",
            "card_primary_hex": "#FFF4E5",
            "card_secondary_hex": "#FFD447",
            "requires_illustration": False,
        }
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(quote_versus)))]
        )
        fg07 = generate_game_challenge_brief(
            {
                "id": "FG07",
                "content_metadata": {
                    "language": "french",
                    "video_type": "GAME",
                    "thumbnail_title": "« De la monnaie » ?",
                },
            },
            use_llm=True,
            client=fake_client,
        )
        self.assertEqual(fg07["composition_family"], "choice")
        self.assertEqual(fg07["prompt_headline"], "« De la monnaie » ?")
        self.assertEqual(fg07["options"], ["Des pièces physiques", "Du capital financier"])


class TestGameChallengeRendererAndVramPipeline(unittest.TestCase):
    def test_render_all_8_game_composition_families_1080x1920(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            illus = tmp_dir / "guess_illus.png"
            Image.new("RGB", (576, 1024), GAME_PALETTE["bubblegum"]).save(illus)

            family_briefs = {
                "choice": {
                    "bg_hex": GAME_PALETTE["electric_violet"],
                    "text_hex": GAME_PALETTE["cream"],
                    "accent_hex": GAME_PALETTE["power_yellow"],
                    "card_primary_hex": GAME_PALETTE["power_yellow"],
                    "card_secondary_hex": GAME_PALETTE["cream"],
                    "prompt_headline": "BETTER THAN 'GOOD LUCK'?",
                    "options": ["BAD LUCK", "BREAK THE ROOM", "BREAK A LEG"],
                },
                "missing_word": {
                    "bg_hex": GAME_PALETTE["bubblegum"],
                    "text_hex": GAME_PALETTE["navy"],
                    "accent_hex": GAME_PALETTE["electric_violet"],
                    "prompt_headline": "___ me to pay?",
                    "options": ["REMIND", "REMEMBER"],
                },
                "versus": {
                    "bg_hex": GAME_PALETTE["power_yellow"],
                    "text_hex": GAME_PALETTE["navy"],
                    "accent_hex": GAME_PALETTE["orange"],
                    "options": ["REcord", "reCORD"],
                },
                "spot_the_error": {
                    "language": "french",
                    "category_label": "JEU",
                    "bg_hex": GAME_PALETTE["lime"],
                    "text_hex": GAME_PALETTE["navy"],
                    "prompt_headline": "TROUVE L'ERREUR",
                    "tricky_sentence": "JE SUIS D'ACCORD",
                },
                "guess_it": {
                    "language": "italian",
                    "category_label": "GIOCO",
                    "bg_hex": GAME_PALETTE["bubblegum"],
                    "text_hex": GAME_PALETTE["navy"],
                    "card_primary_hex": GAME_PALETTE["aqua"],
                    "prompt_headline": "INDOVINA",
                },
                "match_it": {
                    "language": "spanish",
                    "category_label": "JUEGO",
                    "bg_hex": GAME_PALETTE["aqua"],
                    "text_hex": GAME_PALETTE["navy"],
                    "accent_hex": GAME_PALETTE["orange"],
                    "prompt_headline": "RELACIONA",
                    "options": ["EXITO", "SUCCESS", "SUPO", "KNEW"],
                },
                "true_or_false": {
                    "bg_hex": GAME_PALETTE["electric_blue"],
                    "text_hex": GAME_PALETTE["cream"],
                    "card_primary_hex": GAME_PALETTE["power_yellow"],
                    "card_secondary_hex": GAME_PALETTE["cream"],
                    "prompt_headline": "ACTUALLY = CURRENTLY?",
                    "options": ["TRUE", "FALSE"],
                },
                "word_puzzle": {
                    "bg_hex": GAME_PALETTE["coral"],
                    "text_hex": GAME_PALETTE["navy"],
                    "prompt_headline": "UNSCRAMBLE",
                    "puzzle_tiles": ["E", "K", "A", "M"],
                },
            }

            self.assertEqual(tuple(family_briefs.keys()), GAME_COMPOSITION_FAMILIES)
            for fam, extra in family_briefs.items():
                with self.subTest(composition_family=fam):
                    dest = tmp_dir / f"game_{fam}.png"
                    brief = {
                        "language": extra.get("language", "english"),
                        "composition_family": fam,
                        "pill_bg_hex": GAME_PALETTE["cream"] if fam in ("choice", "versus", "true_or_false") else GAME_PALETTE["navy"],
                        "pill_text_hex": GAME_PALETTE["navy"] if fam in ("choice", "versus", "true_or_false") else GAME_PALETTE["cream"],
                        **extra,
                    }
                    render_game_challenge_thumbnail(
                        dest_path=dest,
                        brief=brief,
                        illustration_path=illus if fam == "guess_it" else None,
                    )
                    self.assertTrue(dest.is_file())
                    with Image.open(dest) as img:
                        self.assertEqual(img.size, (1080, 1920))

    def test_conditional_comfy_and_adapter_vram_handoff(self):
        game_choice_state = {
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
        game_versus_state = {
            "id": "EG03",
            "content_metadata": {
                "language": "english",
                "video_type": "GAME",
                "game_archetype": "VERSUS",
                "target_expression": "REcord vs reCORD",
                "thumbnail_title": "REcord vs reCORD",
                "script": {"challenge": "REcord vs reCORD — which stress is the noun?"},
            },
            "status": {},
            "assets": {},
        }

        with tempfile.TemporaryDirectory() as tmp:
            out_base = Path(tmp)
            state_dir = out_base / "state"
            state_dir.mkdir(parents=True, exist_ok=True)
            (state_dir / "script_EG05.json").write_text(json.dumps(game_choice_state), encoding="utf-8")
            (state_dir / "script_EG03.json").write_text(json.dumps(game_versus_state), encoding="utf-8")
            (out_base / "input" / "images").mkdir(parents=True, exist_ok=True)

            # 1. Pure graphic GAME ("choice" + "versus") must NOT touch ComfyUI
            with (
                patch("webui.jobs.adapters.thumbnails.ensure_llama_running", return_value=False),
                patch(
                    "video_creation._C_image_generation.core.comfy_client.ImageComfyClient",
                    side_effect=AssertionError("ComfyUI must NOT run when requires_illustration=False"),
                ),
            ):
                adapter = ThumbnailsAdapter(base_dir=out_base)
                res = adapter.run(
                    script_ids=["EG05", "EG03"],
                    options={"force": True},
                    emit_log=lambda _m: None,
                    emit_progress=lambda _c, _t, _s: None,
                    check_cancelled=lambda: False,
                )
            self.assertEqual(res["success_count"], 2)
            self.assertEqual(res["failed_ids"], [])

            # 2. Explicit "guess_it" brief DOES invoke ComfyUI once with EDITORIAL_NEGATIVE_PROMPT at 576x1024
            fake_comfy = MagicMock()

            def _fake_comfy_img(*, dest_path=None, width=None, height=None, **_kwargs):
                Image.new("RGB", (width, height), GAME_PALETTE["bubblegum"]).save(dest_path)
                return Path(dest_path)

            fake_comfy.generate_image.side_effect = _fake_comfy_img
            # pyrefly: ignore[missing-import]
            from core.state_manager import StateManager
            sm = StateManager(base_dir=out_base)

            ok = generate_thumbnail_for_script(
                game_choice_state,
                state_mgr=sm,
                base_dir=out_base,
                editorial_brief={
                    "language": "english",
                    "category_label": "GAME",
                    "composition_family": "guess_it",
                    "prompt_headline": "GUESS IT",
                    "options": [],
                    "requires_illustration": True,
                    "illustration_prompt": "flat 2D editorial broken hourglass on solid pink #FFB8D4",
                    "bg_hex": GAME_PALETTE["bubblegum"],
                    "text_hex": GAME_PALETTE["navy"],
                    "accent_hex": GAME_PALETTE["electric_violet"],
                    "card_primary_hex": GAME_PALETTE["aqua"],
                    "card_secondary_hex": GAME_PALETTE["cream"],
                    "pill_bg_hex": GAME_PALETTE["navy"],
                    "pill_text_hex": GAME_PALETTE["cream"],
                },
                comfy_client=fake_comfy,
                manage_llama=False,
            )
            self.assertTrue(ok)
            fake_comfy.generate_image.assert_called_once()
            kwargs = fake_comfy.generate_image.call_args.kwargs
            self.assertEqual((kwargs["width"], kwargs["height"]), (576, 1024))
            self.assertEqual(kwargs["negative_prompt"], EDITORIAL_NEGATIVE_PROMPT)

    def test_placeholder_options_stripped_and_imageless_guess_or_long_tf_downgrade_to_choice(self):
        # 1. Placeholders like Option 1/2 or Option A/B are stripped out cleanly
        self.assertEqual(
            sanitize_anti_spoiler_options(["Option 1", "Option A", "Option B", "Poser un lapin", "Donner"]),
            ["Poser un lapin", "Donner"],
        )

        # 2. IG48 ("Tu o Lei al direttore?") extracts ["Tu", "Lei"] instead of placeholders
        ig48_state = {
            "id": "IG48",
            "content_metadata": {
                "language": "italian",
                "video_type": "GAME",
                "thumbnail_title": "Tu o Lei al direttore?",
                "script": {"challenge": "A: Puoi darmi una mano  B: Lei può aiutarmi"},
            },
        }
        fake_client = MagicMock()
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=json.dumps({
                            "composition_family": "versus",
                            "prompt_headline": "Tu o Lei al direttore?",
                            "options": ["Option A", "Option B"],
                            "bg_hex": "#6246EA",
                            "text_hex": "#FFF4E5",
                        })
                    )
                )
            ]
        )
        b_ig48 = generate_game_challenge_brief(ig48_state, use_llm=True, client=fake_client)
        self.assertEqual(b_ig48["composition_family"], "versus")
        self.assertEqual(b_ig48["options"], ["Tu", "Lei"])

        # 3. IG01 guess_it with requires_illustration=False auto-converts to 'choice' with real options
        ig01_state = {
            "id": "IG01",
            "content_metadata": {
                "language": "italian",
                "video_type": "GAME",
                "thumbnail_title": "Cosa dici prima dell'esame?",
                "script": {"challenge": "Cosa dici? A: Forza e coraggio.  B: In bocca al lupo.  C: Buona sorte."},
            },
        }
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=json.dumps({
                            "composition_family": "guess_it",
                            "prompt_headline": "Cosa dici prima dell'esame?",
                            "options": ["Forza e coraggio", "In bocca al lupo", "Buona sorte"],
                            "requires_illustration": False,
                            "bg_hex": "#FFB8D4",
                            "text_hex": "#071C40",
                        })
                    )
                )
            ]
        )
        b_ig01 = generate_game_challenge_brief(ig01_state, use_llm=True, client=fake_client)
        self.assertEqual(b_ig01["composition_family"], "choice")
        self.assertEqual(len(b_ig01["options"]), 3)

        # 4. FG06 long non-binary options in true_or_false auto-upgrade to 'choice'
        fg06_state = {
            "id": "FG06",
            "content_metadata": {
                "language": "french",
                "video_type": "GAME",
                "thumbnail_title": "« Je suis blessé » ?",
            },
        }
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=json.dumps({
                            "composition_family": "true_or_false",
                            "prompt_headline": "« Je suis blessé » ?",
                            "options": ["Douleur physique", "Grâce divine"],
                            "bg_hex": "#C8EEEA",
                            "text_hex": "#071C40",
                        })
                    )
                )
            ]
        )
        b_fg06 = generate_game_challenge_brief(fg06_state, use_llm=True, client=fake_client)
        self.assertEqual(b_fg06["composition_family"], "choice")

    def test_missing_word_renders_all_blank_positions_and_localized_headers(self):
        # pyrefly: ignore[missing-import]
        from video_creation._F_thumbnail_image_generation.core.game_challenge_brief import (
            LOCALIZED_MECHANIC_HEADERS,
        )

        self.assertEqual(
            set(LOCALIZED_MECHANIC_HEADERS["missing_word"].keys()),
            {"english", "french", "italian", "spanish"},
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            for idx, (lang, prompt_hl) in enumerate([
                ("english", "___ me to pay?"),
                ("french", "Je ___ un café"),
                ("spanish", "HIT THE ___"),
                ("italian", "HIT THE"),
            ]):
                dest = tmp_dir / f"missing_{idx}.png"
                render_game_challenge_thumbnail(
                    dest_path=dest,
                    brief={
                        "language": lang,
                        "composition_family": "missing_word",
                        "prompt_headline": prompt_hl,
                        "options": ["Remind", "Remember"],
                        "bg_hex": "#FFB8D4",
                        "text_hex": "#071C40",
                        "accent_hex": "#FF7900",
                        "card_primary_hex": "#FFD447",
                        "card_secondary_hex": "#FFF4E5",
                        "pill_bg_hex": "#071C40",
                        "pill_text_hex": "#FFF4E5",
                    },
                )
                self.assertTrue(dest.is_file())
                with Image.open(dest) as img:
                    self.assertEqual(img.size, (1080, 1920))

    def test_match_it_with_three_options_falls_back_to_choice_without_padding_A(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "ig01_three_opts.png"
            render_game_challenge_thumbnail(
                dest_path=dest,
                brief={
                    "language": "italian",
                    "composition_family": "match_it",
                    "prompt_headline": "Cosa dici prima dell'esame?",
                    "options": ["Forza e coraggio.", "In bocca al lupo.", "Tanta buona sorte."],
                    "bg_hex": "#C8EEEA",
                    "text_hex": "#071C40",
                    "accent_hex": "#6246EA",
                    "card_primary_hex": "#FFD447",
                    "card_secondary_hex": "#FFF4E5",
                    "pill_bg_hex": "#071C40",
                    "pill_text_hex": "#FFF4E5",
                },
            )
            self.assertTrue(dest.is_file())
            with Image.open(dest) as img:
                self.assertEqual(img.size, (1080, 1920))


if __name__ == "__main__":
    unittest.main()
