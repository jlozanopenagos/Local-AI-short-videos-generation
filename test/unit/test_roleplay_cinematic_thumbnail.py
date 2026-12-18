"""
test/unit/test_roleplay_cinematic_thumbnail.py — Unit tests for ROLEPLAY Cinematic Editorial Storytelling thumbnails.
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
from video_creation._F_thumbnail_image_generation.core.roleplay_cinematic_brief import (
    CINEMATIC_FAMILIES,
    LAYOUT_MODES,
    ROLEPLAY_NEGATIVE_PROMPT,
    ROLEPLAY_PALETTE,
    _clean_prompt_segment,
    _sanitize_roleplay_moment,
    build_fallback_roleplay_brief,
    extract_roleplay_thumbnail_headline,
    extract_roleplay_visual_continuity,
    generate_roleplay_cinematic_brief,
    normalize_roleplay_layout_mode,
    resolve_roleplay_category_pill_label,
)
# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.core.roleplay_cinematic_renderer import (
    render_roleplay_cinematic_thumbnail,
)
# pyrefly: ignore[missing-import]
from video_creation._F_thumbnail_image_generation.service import (
    generate_thumbnail_for_script,
    is_roleplay_cinematic_category,
)
# pyrefly: ignore[missing-import]
from webui.jobs.adapters.thumbnails import ThumbnailsAdapter


class TestRoleplayCinematicBrief(unittest.TestCase):
    def test_localized_roleplay_category_pills(self):
        self.assertEqual(resolve_roleplay_category_pill_label("english"), "DIALOGUE")
        self.assertEqual(resolve_roleplay_category_pill_label("french"), "DIALOGUE")
        self.assertEqual(resolve_roleplay_category_pill_label("italian"), "DIALOGO")
        self.assertEqual(resolve_roleplay_category_pill_label("spanish"), "DIÁLOGO")

    def test_is_roleplay_cinematic_category(self):
        self.assertTrue(is_roleplay_cinematic_category("ROLEPLAY"))
        self.assertTrue(is_roleplay_cinematic_category("roleplay"))
        self.assertTrue(is_roleplay_cinematic_category("dialogue"))
        self.assertFalse(is_roleplay_cinematic_category("EXPRESSION"))
        self.assertFalse(is_roleplay_cinematic_category("GAME"))
        self.assertFalse(is_roleplay_cinematic_category("FUN_FACTS"))

    def test_continuity_extraction_and_fresh_prompt_never_reuses_scene_images(self):
        state = {
            "id": "ER01",
            "assets": {
                "images": ["D:/fake/existing_scene.png"],
                "anchor_world_title": "Historic Grand Theater Backstage",
                "general_prompt": (
                    "Warm bustling backstage wings of a grand theater with crimson velvet curtains and vanity mirror bulbs. "
                    "(NO dot eyes, NO 3D render)"
                ),
                "character_anchors": {
                    "char1_desc": "17-year-old girl with fair peach skin, wavy ponytail, burgundy velvet waistcoat",
                    "char2_desc": "17-year-old boy with warm olive skin, short chestnut hair, navy tweed blazer",
                },
            },
            "prompt_params": {
                "ROLEPLAY_SCENARIO": "30 seconds before curtain call backstage",
                "EXPRESSION": "Break a leg",
            },
            "content_metadata": {
                "language": "english",
                "video_type": "ROLEPLAY",
                "script": {
                    "title": "The Wrong Order",
                    "hook": "Backstage chaos 30 seconds before opening night!",
                    "dialogue_part_1": "PERSON_ONE (Panicked): Are you sure this is right?",
                },
            },
        }
        cont = extract_roleplay_visual_continuity(state)
        self.assertIn("Historic Grand Theater Backstage", cont["background_continuity"])
        self.assertIn("fair peach skin", cont["character_continuity"])
        self.assertIn("warm olive skin", cont["character_continuity"])

        brief = build_fallback_roleplay_brief(state)
        self.assertTrue(brief["requires_illustration"])
        self.assertIn("fair peach skin", brief["illustration_prompt"])
        self.assertIn("warm olive skin", brief["illustration_prompt"])
        self.assertIn("crimson velvet curtains", brief["illustration_prompt"])
        self.assertIn("Clean modern 2D cartoon narrative illustration", brief["illustration_prompt"])

    def test_roleplay_negative_prompt_forbids_blank_bg_and_3d_and_dot_eyes(self):
        neg = ROLEPLAY_NEGATIVE_PROMPT.lower()
        self.assertIn("blank background", neg)
        self.assertIn("3d render", neg)
        self.assertIn("photorealism", neg)
        self.assertIn("dot eyes", neg)
        self.assertIn("childish proportions", neg)

    def test_llm_brief_respects_custom_headline_and_mood_palette(self):
        state = {
            "id": "SR08",
            "assets": {
                "general_prompt": "Warm sunlit corner cafe in Madrid with terracotta tiles.",
                "character_anchors": {"char1_desc": "16-year-old boy with tan skin and linen overshirt"},
            },
            "content_metadata": {
                "language": "spanish",
                "video_type": "ROLEPLAY",
                "thumbnail_title": "¿Estás seguro?",
                "script": {"title": "Error en el café"},
            },
        }
        self.assertEqual(extract_roleplay_thumbnail_headline(state), "¿Estás seguro?")

        llm_payload = {
            "cinematic_family": "emotional_close_up",
            "text_family": "speech_bubble",
            "layout_mode": "speech_bubble",
            "headline": "Another ignored headline",
            "use_uppercase": True,
            "bar_bg_hex": ROLEPLAY_PALETTE["sage"],
            "bar_text_hex": ROLEPLAY_PALETTE["navy"],
            "moment_description": "surprised teenager leaning over wooden cafe counter pointing at wrong cup",
            "framing_direction": "dramatic chest-up close-up with warm cafe window depth behind",
        }
        fake_client = MagicMock()
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(llm_payload)))]
        )
        brief = generate_roleplay_cinematic_brief(state, use_llm=True, client=fake_client)
        self.assertEqual(brief["category_label"], "DIÁLOGO")
        self.assertIn(brief["cinematic_family"], CINEMATIC_FAMILIES)
        # LLM layout drift ('speech_bubble') is locked to ROLEPLAY's unique 'cinematic_scrim' identity
        self.assertEqual(brief["layout_mode"], "cinematic_scrim")
        # User custom UI headline must win verbatim with its natural casing
        self.assertEqual(brief["headline"], "¿Estás seguro?")
        self.assertFalse(brief["use_uppercase"])
        self.assertIn("accent_hex", brief)
        self.assertIn("highlight_word", brief)
        self.assertIn("terracotta tiles", brief["illustration_prompt"])
        self.assertIn("tan skin", brief["illustration_prompt"])

    def test_diversity_context_rotates_cinematic_family_and_updates_camera_hint(self):
        state = {
            "id": "ER01",
            "content_metadata": {"language": "english", "video_type": "ROLEPLAY", "thumbnail_title": "30 seconds to curtain!"},
            "assets": {"character_anchors": {"char1_desc": "Boy (16), brown skin"}},
        }
        llm_payload = {
            "cinematic_family": "interaction_shot",
            "text_family": "narrative_headline",
            "layout_mode": "cinematic_scrim",
            "headline": "30 seconds to curtain!",
            "use_uppercase": False,
            "bar_bg_hex": "#071C40",
            "bar_text_hex": "#FFF4E5",
            "moment_description": "nervous teenage actor backstage holding script pages",
            "framing_direction": "generic medium shot",
        }
        fake_client = MagicMock()
        fake_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(llm_payload)))]
        )
        brief = generate_roleplay_cinematic_brief(
            state,
            use_llm=True,
            client=fake_client,
            diversity_context={
                "avoid_families": ["interaction_shot"],
                "suggested_family": "over_the_shoulder",
                "avoid_layout_modes": ["cinematic_scrim"],
                "suggested_layout_mode": "tactile_floating_card",
                "avoid_bg_colors": ["#071C40"],
                "preferred_color_set": {
                    "bar_bg_hex": "#457D7B",
                    "bar_text_hex": "#FFF4E5",
                    "pill_bg_hex": "#071C40",
                    "pill_text_hex": "#FFF4E5",
                },
            },
        )
        self.assertEqual(brief["cinematic_family"], "over_the_shoulder")
        self.assertEqual(brief["layout_mode"], "tactile_floating_card")
        self.assertEqual(brief["bar_bg_hex"], "#457D7B")
        self.assertIn("over-the-shoulder perspective", brief["illustration_prompt"])

    def test_cinematic_scrim_safe_zone_and_legacy_normalization(self):
        self.assertEqual(normalize_roleplay_layout_mode("bottom_bar"), "cinematic_scrim")
        self.assertEqual(normalize_roleplay_layout_mode("top_bar"), "cinematic_scrim")
        self.assertEqual(normalize_roleplay_layout_mode("speech_bubble"), "floating_bubble")

        brief = build_fallback_roleplay_brief(
            {
                "id": "ER01",
                "content_metadata": {"language": "english", "video_type": "ROLEPLAY", "thumbnail_title": "30 seconds to curtain!"},
                "assets": {"character_anchors": {"char1_desc": "Girl (16), fair skin"}},
            }
        )
        self.assertEqual(brief["layout_mode"], "cinematic_scrim")
        self.assertIn("upper-middle frame", brief["illustration_prompt"])
        self.assertTrue(brief["accent_hex"].startswith("#"))

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            illus = tmp_dir / "scene.png"
            dest = tmp_dir / "out_scrim.png"
            Image.new("RGB", (576, 1024), "#224466").save(illus)
            render_roleplay_cinematic_thumbnail(
                dest_path=dest,
                brief={**brief, "accent_hex": "#FF7900"},
                illustration_path=illus,
            )
            with Image.open(dest) as img:
                self.assertEqual(img.size, (1080, 1920))
                # Bottom 18% YouTube Shorts UI danger zone must remain free of bright #FF7900 highlight pill
                bottom_band = img.crop((0, int(1920 * 0.82), 1080, 1920)).convert("RGB")
                pixels = list(bottom_band.get_flattened_data() if hasattr(bottom_band, "get_flattened_data") else bottom_band.getdata())
                orange_hits = sum(1 for r, g, b in pixels if r > 220 and 95 <= g <= 145 and b < 45)
                self.assertEqual(orange_hits, 0)

    def test_prompts_forbid_split_screen_subtitles_and_poster_title(self):
        neg = ROLEPLAY_NEGATIVE_PROMPT.lower()
        self.assertIn("split screen", neg)
        self.assertIn("subtitle bar", neg)
        self.assertIn("comic speech bubble", neg)
        self.assertNotIn("split_narrative", CINEMATIC_FAMILIES)
        self.assertNotIn("first_person", CINEMATIC_FAMILIES)
        self.assertEqual(
            _sanitize_roleplay_moment("Character 1 is slumped over on the dark rubber floor, her eyes closed"),
            "Character 1 is swaying unsteadily while pressing one hand to their forehead, her eyes closed",
        )
        brief = build_fallback_roleplay_brief(
            {
                "id": "IR07",
                "content_metadata": {"language": "italian", "video_type": "ROLEPLAY", "thumbnail_title": "Buon... COSA?!"},
                "assets": {"character_anchors": {"char1_desc": "Girl (16), olive skin"}},
                "prompt_params": {
                    "ROLEPLAY_SCENARIO": 'Girl looking shocked asking "Are you serious?" at café table',
                },
            }
        )
        self.assertNotIn("poster title", brief["illustration_prompt"].lower())
        self.assertNotIn("are you serious", brief["illustration_prompt"].lower())

    def test_single_quoted_roleplay_scenario_never_leaks_into_comfy_prompt(self):
        # Verify _sanitize_roleplay_moment strips single-quoted lines (even with contractions),
        # trailing truncated quotes, Mandatory notes, and PERSON_ONE/TWO tags while keeping valid contractions.
        self.assertEqual(
            _sanitize_roleplay_moment(
                "À la fin d'une séance : 'Respire par le nez, ne t'inquiète pas !' en riant : 'Allons-y'"
            ),
            "À la fin d'une séance",
        )
        self.assertEqual(
            _sanitize_roleplay_moment(
                "Inside a vinyl store. PERSON_ONE holds an LP. 'But we have to reCORD!' Mandatory: keep uppercase stress 'REcord"
            ),
            "Inside a vinyl store. holds an LP",
        )
        self.assertIn("don't", _sanitize_roleplay_moment("Friends don't panic during rehearsal"))

        cases = [
            (
                "FR02",
                "french",
                "La tête qui tourne !",
                "À la fin d'une séance intense de cardio en riant : 'Respire par le nez, me tombe pas dans les pommes maintenant !'",
                "Respire par le nez",
            ),
            (
                "SR33",
                "spanish",
                "¿Por qué falla?",
                "Redactando un correo formal al casero reclamando la calefacción estropeada: '¿Por qué no funciona la caldera? Se congelaron las tuberías.'",
                "funciona la caldera",
            ),
            (
                "ER03",
                "english",
                "They released a WHAT?!",
                "Inside a dusty vintage vinyl record store: two musicians digging through crates. 'But tomorrow we have to reCORD!' Mandatory: keep uppercase stress 'REcord'",
                "tomorrow we have to record",
            ),
        ]
        for script_id, lang, title, scenario_text, forbidden in cases:
            state = {
                "id": script_id,
                "content_metadata": {"language": lang, "video_type": "ROLEPLAY", "thumbnail_title": title},
                "assets": {"character_anchors": {"char1_desc": "Girl (16), warm olive skin"}},
                "prompt_params": {"ROLEPLAY_SCENARIO": scenario_text},
            }
            cont = extract_roleplay_visual_continuity(state)
            self.assertEqual(cont["background_continuity"], "")
            self.assertEqual(cont["scenario"], scenario_text)

            brief = generate_roleplay_cinematic_brief(state, use_llm=False)
            prompt_lower = brief["illustration_prompt"].lower()
            self.assertNotIn("setting & background continuity:", prompt_lower)
            self.assertNotIn(forbidden.lower(), prompt_lower)
            self.assertNotIn("mandatory", prompt_lower)

    def test_missing_character_anchors_uses_speakers_gender_and_preserves_full_wardrobe(self):
        from video_creation._F_thumbnail_image_generation.core.roleplay_cinematic_brief import (
            _CORE_ROLEPLAY_ART_STYLE,
        )

        # Positive art style must depict older teens/young adults without the literal word "child"
        self.assertNotIn("child", _CORE_ROLEPLAY_ART_STYLE.lower())
        neg_lower = ROLEPLAY_NEGATIVE_PROMPT.lower()
        self.assertIn("little boy", neg_lower)
        self.assertIn("oversized head", neg_lower)

        # Case 1: ER03/FR02/SR33 pattern -> no character_anchors, only speakers_gender
        state_no_anchors = {
            "id": "FR02",
            "content_metadata": {
                "language": "french",
                "video_type": "ROLEPLAY",
                "thumbnail_title": "La tête qui tourne !",
                "speakers_gender": {"PERSON_ONE": "female", "PERSON_TWO": "male", "Narrator": "male"},
            },
            "prompt_params": {
                "ROLEPLAY_SCENARIO": "À la fin d'une séance intense de cardio au gymnase.",
            },
        }
        cont = extract_roleplay_visual_continuity(state_no_anchors)
        self.assertIn("PERSON_ONE=female", cont["speakers_gender_summary"])
        self.assertIn("PERSON_TWO=male", cont["speakers_gender_summary"])
        self.assertIn("19-20-year-old young adult woman (female)", cont["character_continuity"])
        self.assertIn("19-20-year-old young adult man (male)", cont["character_continuity"])

        brief = generate_roleplay_cinematic_brief(state_no_anchors, use_llm=False)
        self.assertIn("19-20-year-old young adult woman (female)", brief["illustration_prompt"])
        self.assertIn("19-20-year-old young adult man (male)", brief["illustration_prompt"])

        # Case 2: character_anchors placed in content_metadata with long appearance + wardrobe (>280 chars)
        long_c1 = (
            "18-year-old teenage young woman with fair peach skin, large expressive dark brown cartoon eyes "
            "with visible white sclera, and wavy ponytail; she wears a burgundy velvet waistcoat over an ivory "
            "ruffled blouse and dark tailored trousers, holding a leather rehearsal binder at her side."
        )
        long_c2 = (
            "18-year-old teenage young man with warm olive skin, expressive hazel cartoon eyes, and short "
            "chestnut hair; he wears a tailored navy tweed blazer, patterned silk ascot, and pressed charcoal slacks."
        )
        state_meta_anchors = {
            "id": "ER01",
            "content_metadata": {
                "language": "english",
                "video_type": "ROLEPLAY",
                "character_anchors": {"char1_desc": long_c1, "char2_desc": long_c2},
            },
        }
        cont_full = extract_roleplay_visual_continuity(state_meta_anchors)
        self.assertIn("burgundy velvet waistcoat", cont_full["character_continuity"])
        self.assertIn("leather rehearsal binder", cont_full["character_continuity"])
        self.assertIn("navy tweed blazer", cont_full["character_continuity"])

    def test_embedded_characters_in_general_prompt_preserved_and_not_a_child_stripped(self):
        # IR48 / FR21 / SR08 pattern: anchors is None, but general_prompt has real character wardrobe
        # plus an embedded "(NOT a child)" clause inside the body.
        gp = (
            "Medium wide eye-level shot. Inside a chic Milanese design firm espresso lounge, "
            "a 16-year-old high-school intern girl with mature teenage features (NOT a child), "
            "auburn hair styled in sleek low twin ponytails stands on the left in a tailored "
            "navy-blue sleeveless pinafore dress over a cream collared blouse; across from her, "
            "a 16-year-old teenage boy in an emerald blazer smiles warmly."
        )
        state = {
            "id": "IR48",
            "assets": {"general_prompt": gp},
            "content_metadata": {
                "language": "italian",
                "video_type": "ROLEPLAY",
                "speakers_gender": {"PERSON_ONE": "female", "PERSON_TWO": "male"},
            },
        }
        cont = extract_roleplay_visual_continuity(state)
        self.assertNotIn("child", cont["background_continuity"].lower())
        self.assertIn("navy-blue sleeveless pinafore dress", cont["background_continuity"])
        self.assertIn("emerald blazer", cont["background_continuity"])
        # Should preserve scene-embedded descriptions rather than inventing generic clothing
        self.assertIn("Preserve exact character appearances and outfits", cont["character_continuity"])

        brief = generate_roleplay_cinematic_brief(state, use_llm=False)
        self.assertNotIn("child", brief["illustration_prompt"].lower())

    def test_fr06_without_anchors_keeps_both_characters_and_blocks_french_scenario_third_person(self):
        fr06_gp = (
            "Medium-wide establishing eye-level shot inside a compact, authentic historic French rugby club locker room "
            "with warm weathered oak locker doors lining the back wall, rustic timber ceiling beams, and one high frosted "
            "casement window streaming warm golden late-afternoon sunlight. On the LEFT, an expressive 19-year-old "
            "Mediterranean young man with warm golden-olive tan skin, expressive 2D animated eyes with clean white sclera, "
            "dark pupils, defined eyelids, and bright catchlights, and short jet-black textured hair with clean tapered sides "
            "wears a slightly mud-streaked navy-and-burgundy collared striped rugby jersey over tailored dark charcoal rugby "
            "shorts with a white elastic compression wrap around his right knee. On the RIGHT, a 19-year-old French young man "
            "with fair ivory-peach skin, expressive 2D animated eyes with clean white sclera, dark pupils, defined eyelids, "
            "and bright catchlights, and short wavy chestnut-copper hair with a neat side-part wears an open forest-green "
            "quilted athletic sideline vest layered over a crisp cream long-sleeve training top and dark navy training trousers."
        )
        state = {
            "id": "FR06",
            "assets": {"general_prompt": fr06_gp},
            "content_metadata": {
                "language": "french",
                "video_type": "ROLEPLAY",
                "thumbnail_title": "Blessé... pas béni !",
                "speakers_gender": {"PERSON_ONE": "male", "PERSON_TWO": "male", "Narrator": "female"},
            },
            "prompt_params": {
                "ROLEPLAY_SCENARIO": (
                    "Après un tacle au foot du dimanche : un joueur boite en grimaçant de douleur en tenant son genou. "
                    "Son coéquipier américain crie avec enthousiasme, laissant le blessé furieux."
                ),
            },
        }
        cont = extract_roleplay_visual_continuity(state)
        self.assertIn("navy-and-burgundy collared striped rugby jersey", cont["character_continuity"])
        self.assertIn("forest-green quilted athletic sideline vest", cont["character_continuity"])
        self.assertIn("dark navy training trousers", cont["character_continuity"])
        self.assertNotIn("On the LEFT", cont["background_continuity"])
        self.assertIn("historic French rugby club locker room", cont["background_continuity"])

        brief = generate_roleplay_cinematic_brief(state, use_llm=False)
        prompt = brief["illustration_prompt"]
        self.assertIn("navy-and-burgundy collared striped rugby jersey", prompt)
        self.assertIn("forest-green quilted athletic sideline vest", prompt)
        self.assertNotIn("un joueur", prompt.lower())
        self.assertNotIn("coéquipier", prompt.lower())
        self.assertNotIn("au foot", prompt.lower())


class TestRoleplayCinematicRendererAndPipeline(unittest.TestCase):
    def test_render_all_layout_modes_1080x1920(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            illus = tmp_dir / "roleplay_scene.png"
            Image.new("RGB", (576, 1024), ROLEPLAY_PALETTE["terracotta"]).save(illus)

            cases = [
                (
                    "cinematic_scrim",
                    {
                        "language": "english",
                        "category_label": "DIALOGUE",
                        "headline": "30 seconds to curtain!",
                        "use_uppercase": False,
                        "bar_bg_hex": ROLEPLAY_PALETTE["navy"],
                        "accent_hex": ROLEPLAY_PALETTE["orange"],
                    },
                ),
                (
                    "floating_bubble",
                    {
                        "language": "italian",
                        "category_label": "DIALOGO",
                        "headline": "Buon... COSA?!",
                        "use_uppercase": False,
                        "bar_bg_hex": ROLEPLAY_PALETTE["navy"],
                        "accent_hex": ROLEPLAY_PALETTE["orange"],
                    },
                ),
                (
                    "tactile_floating_card",
                    {
                        "language": "spanish",
                        "category_label": "DIÁLOGO",
                        "headline": "¡Nos perdimos!",
                        "use_uppercase": False,
                        "bar_bg_hex": ROLEPLAY_PALETTE["evening_blue"],
                        "accent_hex": ROLEPLAY_PALETTE["golden_sun"],
                    },
                ),
                (
                    "framed_episode_panel",
                    {
                        "language": "french",
                        "category_label": "DIALOGUE",
                        "headline": "Une heure d'attente...",
                        "use_uppercase": False,
                        "bar_bg_hex": ROLEPLAY_PALETTE["evening_blue"],
                        "accent_hex": ROLEPLAY_PALETTE["golden_sun"],
                    },
                ),
            ]
            self.assertEqual(tuple(c[0] for c in cases), LAYOUT_MODES)
            for mode, extra in cases + [
                ("bottom_bar", {"language": "english", "headline": "THE WRONG ORDER", "use_uppercase": True}),
                ("top_bar", {"language": "french", "headline": "Visiter ses grands-parents ?", "use_uppercase": False}),
            ]:
                with self.subTest(layout_mode=mode):
                    dest = tmp_dir / f"rp_{mode}.png"
                    render_roleplay_cinematic_thumbnail(
                        dest_path=dest,
                        brief={"layout_mode": mode, **extra},
                        illustration_path=illus,
                    )
                    self.assertTrue(dest.is_file())
                    with Image.open(dest) as img:
                        self.assertEqual(img.size, (1080, 1920))

    def test_service_and_adapter_generate_fresh_comfy_for_roleplay_and_fun_facts(self):
        rp_state = {
            "id": "SR12",
            "assets": {
                "images": ["D:/must_not_reuse/scene.png"],
                "general_prompt": "Vibrant busy Madrid train platform at sunset with arched glass canopy.",
                "character_anchors": {"char1_desc": "16-year-old girl with olive skin and green parka"},
            },
            "content_metadata": {
                "language": "spanish",
                "video_type": "ROLEPLAY",
                "script": {"title": "¡Qué casualidad!"},
            },
            "status": {},
        }
        ff_state = {
            "id": "EF12",
            "prompt_params": {"FACT_DETAILS": "Silent letter K in knight"},
            "content_metadata": {
                "language": "english",
                "video_type": "FUN_FACTS",
                "topic": "Silent K in Knight",
                "script": {"title": "Silent K in Knight"},
            },
            "status": {},
            "assets": {},
        }

        with tempfile.TemporaryDirectory() as tmp:
            out_base = Path(tmp)
            state_dir = out_base / "state"
            state_dir.mkdir(parents=True, exist_ok=True)
            (state_dir / "script_SR12.json").write_text(json.dumps(rp_state), encoding="utf-8")
            (state_dir / "script_EF12.json").write_text(json.dumps(ff_state), encoding="utf-8")
            (out_base / "input" / "images").mkdir(parents=True, exist_ok=True)

            comfy_calls = []
            fake_comfy = MagicMock()

            def _fake_generate(*, prompt_text=None, negative_prompt=None, dest_path=None, width=None, height=None, **_kw):
                comfy_calls.append((prompt_text, negative_prompt, width, height))
                Image.new("RGB", (width, height), ROLEPLAY_PALETTE["evening_blue"]).save(dest_path)
                return Path(dest_path)

            fake_comfy.generate_image.side_effect = _fake_generate

            with (
                patch("webui.jobs.adapters.thumbnails.ensure_llama_running", return_value=False),
                patch("video_creation._C_image_generation.core.comfy_client.ImageComfyClient", return_value=fake_comfy),
            ):
                adapter = ThumbnailsAdapter(base_dir=out_base)
                res = adapter.run(
                    script_ids=["SR12", "EF12"],
                    options={"force": True},
                    emit_log=lambda _m: None,
                    emit_progress=lambda _c, _t, _s: None,
                    check_cancelled=lambda: False,
                )

            self.assertEqual(res["success_count"], 2)
            self.assertEqual(res["failed_ids"], [])
            # Fresh ComfyUI illustration called once for SR12 and once for EF12
            from video_creation._F_thumbnail_image_generation.core.fun_facts_discovery_brief import (
                FUN_FACTS_NEGATIVE_PROMPT,
            )

            self.assertEqual(len(comfy_calls), 2)
            self.assertIn("Madrid train platform", comfy_calls[0][0])
            self.assertIn("olive skin", comfy_calls[0][0])
            self.assertEqual(comfy_calls[0][1], ROLEPLAY_NEGATIVE_PROMPT)
            self.assertEqual(comfy_calls[0][2:], (576, 1024))
            self.assertEqual(comfy_calls[1][1], FUN_FACTS_NEGATIVE_PROMPT)
            self.assertEqual(comfy_calls[1][2:], (576, 1024))

            # pyrefly: ignore[missing-import]
            from core.state_manager import StateManager
            sm = StateManager(base_dir=out_base)
            saved_sr = sm.get_script_state("SR12")
            self.assertNotIn("thumbnail_variants", saved_sr["assets"])
            self.assertIn("thumbnail_roleplay_brief", saved_sr["assets"])
            with Image.open(saved_sr["assets"]["thumbnail_path"]) as im_sr:
                self.assertEqual(im_sr.size, (1080, 1920))

            saved_ef = sm.get_script_state("EF12")
            with Image.open(saved_ef["assets"]["thumbnail_path"]) as im_ef:
                self.assertEqual(im_ef.size, (1080, 1920))

    def test_character_anchors_strip_standing_pose_avoid_midword_truncation_and_positive_negative_tokens(self):
        fr06_like = {
            "id": "FR06",
            "content_metadata": {
                "language": "french",
                "video_type": "ROLEPLAY",
                "thumbnail_title": "Blessé... pas béni !",
                "speakers_gender": {"PERSON_ONE": "male", "PERSON_TWO": "male"},
            },
            "assets": {
                "character_anchors": {
                    "char1_desc": (
                        "On the LEFT, standing visibly taller at 6'1\" (185 cm) with mature young-adult proportions, "
                        "a 19-year-old Mediterranean young man (Julien) with consistent golden-olive tan skin, "
                        "dark espresso-brown eyes, and short jet-black textured hair wears a navy-and-burgundy rugby jersey "
                        "over dark charcoal athletic shorts, with a white elastic compression knee sleeve wrapped around his knee, "
                        "seated awkwardly on the bench while wincing and rubbing his sore knee"
                    ),
                    "char2_desc": (
                        "On the RIGHT, standing noticeably shorter at 5'8\" (173 cm)—his eye level reaching just below the chin "
                        "of the young man on the left—a 19-year-old French young man (Thomas) with mature young-adult proportions, "
                        "consistent fair ivory-peach skin, warm hazel-green eyes, and wavy chestnut-copper hair wears a matching "
                        "navy-and-burgundy rugby jersey under an open forest-green padded track vest and dark navy training trousers, "
                        "leaning relaxed against a wooden locker room bench while offering an encouraging grin"
                    ),
                },
            },
        }
        cont = extract_roleplay_visual_continuity(fr06_like)
        cc = cont["character_continuity"]
        self.assertNotIn("On the LEFT", cc)
        self.assertNotIn("On the RIGHT", cc)
        self.assertNotIn("standing visibly taller", cc)
        self.assertNotIn("seated awkwardly", cc)
        self.assertNotIn("leaning relaxed", cc)
        self.assertIn("navy-and-burgundy rugby jersey", cc)
        self.assertIn("golden-olive tan skin", cc)
        self.assertIn("forest-green padded track vest", cc)

        brief = generate_roleplay_cinematic_brief(fr06_like, use_llm=False)
        pos_lower = brief["illustration_prompt"].lower()
        for forbidden_neg in ("never three people", "no third person", "no younger kid", "no narrator", "zero speech bubbles", "teenage", "15-year-old", "high-school"):
            self.assertNotIn(forbidden_neg, pos_lower)
        neg_lower = ROLEPLAY_NEGATIVE_PROMPT.lower()
        self.assertIn("duplicate person", neg_lower)
        self.assertIn("three people", neg_lower)
        self.assertIn("missing hand", neg_lower)
        self.assertEqual(
            _clean_prompt_segment("Cozy Christmas kitchen. Polished modern 2D cartoon narrative illustration, bold outlines"),
            "Cozy Christmas kitchen",
        )

    def test_script_emotions_flow_into_fallback_moment_and_neutral_gaze(self):
        from video_creation._F_thumbnail_image_generation.core.roleplay_cinematic_brief import (
            _CORE_ROLEPLAY_ART_STYLE,
        )

        self.assertIn("expressive gaze matching the scene emotion", _CORE_ROLEPLAY_ART_STYLE)
        self.assertNotIn("warm lively gaze", _CORE_ROLEPLAY_ART_STYLE)

        ir87_like = {
            "id": "IR87",
            "content_metadata": {
                "language": "italian",
                "video_type": "ROLEPLAY",
                "thumbnail_title": "100g di burro?!",
                "speakers_gender": {"PERSON_ONE": "female", "PERSON_TWO": "male"},
                "script": {
                    "dialogue_part_1": "PERSON_ONE (Shocked): Cosa?!\nPERSON_TWO (Deadpan): Sì, proprio così.",
                },
            },
        }
        brief = generate_roleplay_cinematic_brief(ir87_like, use_llm=False)
        self.assertIn("shocked", brief["moment_description"].lower())
        self.assertIn("deadpan", brief["moment_description"].lower())
        self.assertIn("deadpan", brief["illustration_prompt"].lower())


if __name__ == "__main__":
    unittest.main()
