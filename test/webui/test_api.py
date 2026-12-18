"""
test/webui/test_api.py â€” Unit tests for the Local Web UI FastAPI endpoints.
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

MAIN_DIR = Path(__file__).resolve().parent.parent.parent / "main"
if str(MAIN_DIR) not in sys.path:
    sys.path.insert(0, str(MAIN_DIR))

# pyrefly: ignore[missing-import]
from fastapi.testclient import TestClient

# pyrefly: ignore[missing-import]
from webui.server import create_app


class TestWebUIApi(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.app = create_app(Path(workspace.name))
        self.client = TestClient(self.app)
        self.addCleanup(self.app.state.job_manager.close)

    def test_healthz_endpoint(self):
        """Verify /healthz probe returns 200 OK."""
        resp = self.client.get("/healthz")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"status": "ok"})

    @patch("webui.routers.system.get_comfy_manager")
    @patch("webui.routers.system.get_llama_manager")
    def test_system_status_endpoint(self, mock_get_lm, mock_get_cm):
        """Verify /api/system/status returns structured service info."""
        mock_cm = MagicMock()
        mock_cm.get_status.return_value = {"status": "ONLINE", "port": 8188}
        mock_get_cm.return_value = mock_cm

        mock_lm = MagicMock()
        mock_lm.get_status.return_value = {"status": "OFFLINE", "port": 8080}
        mock_get_lm.return_value = mock_lm

        resp = self.client.get("/api/system/status")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("comfy", data)
        self.assertIn("llm", data)
        self.assertEqual(data["comfy"]["status"].lower(), "online")
        self.assertEqual(data["llm"]["status"].lower(), "offline")

    def test_media_path_traversal_forbidden(self):
        """Verify /api/media rejects directory traversal attacks."""
        resp = self.client.get("/api/media?file=../windows/system32/cmd.exe")
        self.assertEqual(resp.status_code, 403)
        self.assertIn("forbidden", resp.json().get("detail", "").lower())

    def test_media_nonexistent_returns_404(self):
        """Verify /api/media returns 404 for missing assets."""
        resp = self.client.get("/api/media/nonexistent_test_asset_12345.png")
        self.assertEqual(resp.status_code, 404)

    def test_root_serves_spa_html(self):
        """Verify GET / serves the compiled React Single Page Application."""
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/html", resp.headers.get("content-type", ""))
        self.assertIn('<div id="root">', resp.text)

    @patch("webui.routers.scripts._get_state_manager")
    def test_list_scripts_endpoint(self, mock_get_sm):
        """Verify /api/scripts returns normalized summary array."""
        mock_sm = MagicMock()
        mock_sm.get_all_scripts.return_value = [
            {
                "id": "EE01",
                "content_metadata": {"language": "english", "video_type": "expression", "topic": "raining cats and dogs"},
                "status": {"script_generation": "done", "voice_generation": "pending"},
                "assets": {},
            }
        ]
        mock_get_sm.return_value = mock_sm

        resp = self.client.get("/api/scripts")
        self.assertEqual(resp.status_code, 200)
        scripts = resp.json()
        self.assertEqual(len(scripts), 1)
        self.assertEqual(scripts[0]["id"], "EE01")
        self.assertEqual(scripts[0]["language"], "english")
        self.assertEqual(scripts[0]["status"]["script_generation"], "done")

    @patch("webui.routers.scripts._get_state_manager")
    def test_list_scripts_pagination(self, mock_get_sm):
        """Verify /api/scripts with ?page= returns paginated catalog envelope."""
        mock_sm = MagicMock()
        mock_sm.get_all_scripts.return_value = [
            {"id": f"TEST{i:02d}", "content_metadata": {"language": "french"}, "status": {}}
            for i in range(1, 15)
        ]
        mock_get_sm.return_value = mock_sm

        resp = self.client.get("/api/scripts?page=1&page_size=5")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("items", data)
        self.assertEqual(data["total"], 14)
        self.assertEqual(data["page"], 1)
        self.assertEqual(data["page_size"], 5)
        self.assertEqual(data["total_pages"], 3)
        self.assertEqual(len(data["items"]), 5)
        self.assertIn("facets", data)

    @patch("webui.routers.scripts._get_state_manager")
    def test_get_facets_endpoint(self, mock_get_sm):
        """Verify /api/scripts/facets returns language, type, and status aggregates."""
        mock_sm = MagicMock()
        mock_sm.get_all_scripts.return_value = [
            {"id": "ES01", "content_metadata": {"language": "spanish", "video_type": "expression"}, "status": {}},
            {"id": "FR01", "content_metadata": {"language": "french", "video_type": "roleplay"}, "status": {}},
        ]
        mock_get_sm.return_value = mock_sm

        resp = self.client.get("/api/scripts/facets")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["total"], 2)
        self.assertIn("languages", data)
        self.assertIn("types", data)
        self.assertIn("stage_counts", data)

    @patch("webui.routers.scripts._get_state_manager")
    def test_get_and_update_script_detail(self, mock_get_sm):
        """Verify GET returns chalkboard/script info and PUT saves updates to state store."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True

        state_doc = {
            "id": "SG02",
            "content_metadata": {
                "language": "spanish",
                "video_type": "game",
                "topic": "Tomar el pelo",
                "chalkboard_exercise": "Original question?",
                "script": {"title": "Tomar el pelo", "hook": "Original Hook"},
            },
            "prompt_params": {"EXPRESSION": "Tomar el pelo"},
            "status": {},
            "assets": {},
        }
        mock_sm.get_script_state.return_value = state_doc
        mock_get_sm.return_value = mock_sm

        # 1. GET script
        resp = self.client.get("/api/scripts/SG02")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["id"], "SG02")
        self.assertEqual(data["chalkboard_exercise"], "Original question?")
        self.assertEqual(data["chalkboard_title"], "Tomar el pelo")
        self.assertIn("hook", data["script_dict"])

        # 2. PUT script with updated chalkboard and dialogue
        update_payload = {
            "chalkboard_title": "Tomar el pelo (Updated)",
            "chalkboard_exercise": "Â¿QuÃ© significa me estÃ¡s tomando el pelo?\nA) Broma\nB) Verdad",
            "script_dict": {
                "title": "Tomar el pelo (Updated)",
                "hook": "New updated hook",
                "challenge": "Â¿QuÃ© significa?",
            },
        }
        put_resp = self.client.put("/api/scripts/SG02", json=update_payload)
        self.assertEqual(put_resp.status_code, 200)
        self.assertTrue(mock_sm.save_script_state.called)
        saved_id, saved_data = mock_sm.save_script_state.call_args[0]
        self.assertEqual(saved_id, "SG02")
        self.assertEqual(
            saved_data["content_metadata"]["chalkboard_exercise"],
            "Â¿QuÃ© significa me estÃ¡s tomando el pelo?\nA) Broma\nB) Verdad",
        )
        self.assertEqual(saved_data["content_metadata"]["target_expression"], "Tomar el pelo (Updated)")
        self.assertEqual(saved_data["content_metadata"]["script"]["hook"], "New updated hook")

    @patch("webui.routers.scripts._get_state_manager")
    def test_update_general_prompt_sets_image_generation_pending(self, mock_get_sm):
        """Verify updating general_prompt sets image_generation to pending and resets image_prompts."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True

        state_doc = {
            "id": "SR04",
            "content_metadata": {
                "language": "spanish",
                "video_type": "roleplay",
                "topic": "Pan comido",
                "anchor_environment": "Old living room environment",
            },
            "prompt_params": {"ROLEPLAY_SCENARIO": "Living room scenario"},
            "status": {
                "script_generation": "done",
                "voice_generation": "done",
                "image_generation": "done",
            },
            "assets": {
                "general_prompt": "Old living room general prompt",
                "image_prompts": {
                    "hook": "Old hook prompt",
                    "dialogue_part_1": "Old dialogue prompt",
                },
            },
        }
        mock_sm.get_script_state.return_value = state_doc
        mock_get_sm.return_value = mock_sm

        # Update general prompt with a new version
        new_prompt = "A vibrant modern workshop with tools and bright overhead LED lighting"
        put_resp = self.client.put("/api/scripts/SR04", json={"general_prompt": new_prompt})
        self.assertEqual(put_resp.status_code, 200)

        self.assertTrue(mock_sm.save_script_state.called)
        saved_id, saved_data = mock_sm.save_script_state.call_args[0]
        self.assertEqual(saved_id, "SR04")

        # Check that image_generation changed to pending
        self.assertEqual(saved_data["status"]["image_generation"], "pending")
        # Check that general_prompt was updated
        self.assertEqual(saved_data["assets"]["general_prompt"], new_prompt)
        self.assertEqual(saved_data["content_metadata"]["anchor_environment"], new_prompt)
        # Check that old specific scene prompts were cleared so LLM regenerates them
        self.assertEqual(saved_data["assets"]["image_prompts"], {})

        # Check response stages
        resp_data = put_resp.json()
        self.assertEqual(resp_data["stages"]["images"], "pending")
        self.assertFalse(resp_data["has_images"])

    @patch("webui.routers.scripts._get_state_manager")
    def test_toggle_script_stage(self, mock_get_sm):
        """Verify POST /api/scripts/{id}/toggle-stage toggles pending and done states."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True

        state_doc = {
            "id": "SG02",
            "content_metadata": {"language": "spanish", "video_type": "game", "topic": "Tomar el pelo"},
            "status": {
                "script_generation": "done",
                "voice_generation": "done",
                "image_generation": "pending",
            },
            "assets": {},
        }
        mock_sm.get_script_state.return_value = state_doc
        mock_get_sm.return_value = mock_sm

        # 1. Toggle voice from 'done' -> should become 'pending'
        resp = self.client.post("/api/scripts/SG02/toggle-stage", json={"stage": "voice"})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["new_status"], "pending")
        self.assertEqual(data["status_key"], "voice_generation")
        self.assertTrue(mock_sm.save_script_state.called)

        # 2. Toggle image from 'pending' -> should become 'done'
        resp2 = self.client.post("/api/scripts/SG02/toggle-stage", json={"stage": "img"})
        self.assertEqual(resp2.status_code, 200)
        data2 = resp2.json()
        self.assertEqual(data2["new_status"], "done")
        self.assertEqual(data2["status_key"], "image_generation")

        # 3. Invalid stage name returns 400
        bad_resp = self.client.post("/api/scripts/SG02/toggle-stage", json={"stage": "invalid_stage_xyz"})
        self.assertEqual(bad_resp.status_code, 400)

    @patch("webui.routers.scripts._get_state_manager")
    @patch("core.gemini_auditor.audit_general_prompt")
    def test_gemini_audit_endpoint(self, mock_audit, mock_get_sm):
        """Verify POST /api/scripts/{id}/gemini-audit-prompt audits prompt, saves new version, and marks images pending."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True

        state_doc = {
            "id": "SR02",
            "content_metadata": {"language": "spanish", "video_type": "roleplay", "topic": "Tomar el pelo"},
            "status": {
                "script_generation": "done",
                "voice_generation": "done",
                "image_generation": "done",
            },
            "assets": {
                "general_prompt": "Old biased prompt",
                "image_prompts": {"hook": "Old hook"},
            },
        }
        mock_sm.get_script_state.return_value = state_doc
        mock_get_sm.return_value = mock_sm

        mock_audit.return_value = "Audited fresh skate plaza prompt"

        resp = self.client.post(
            "/api/scripts/SR02/gemini-audit-prompt",
            json={"current_prompt": "Old biased prompt", "api_key": "TEST_KEY"},
        )
        self.assertEqual(resp.status_code, 200)

        # Verify auditor was called
        mock_audit.assert_called_once()
        self.assertEqual(mock_audit.call_args[1]["api_key"], "TEST_KEY")

        # Verify state was NOT mutated or saved automatically (non-destructive draft)
        self.assertFalse(mock_sm.save_script_state.called)

        # Verify response returns audited draft for frontend review
        resp_data = resp.json()
        self.assertEqual(resp_data["status"], "success")
        self.assertEqual(resp_data["audited_prompt"], "Audited fresh skate plaza prompt")
        self.assertEqual(resp_data["script_id"], "SR02")

    @patch("webui.routers.scripts._get_state_manager")
    @patch("webui.routers.scripts.ensure_llama_stopped")
    @patch("webui.jobs.manager.JobManager.enqueue_job")
    def test_redo_scene_image_endpoint_success(self, mock_enqueue, mock_stop_llama, mock_get_sm):
        """Verify POST /api/scripts/{id}/scenes/{scene_type}/redo-image enqueues single scene redo job."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True

        state_doc = {
            "id": "IE07",
            "content_metadata": {"language": "italian", "video_type": "expression", "topic": "Doppie consonanti"},
            "status": {
                "script_generation": "done",
                "voice_generation": "done",
                "image_generation": "done",
            },
            "assets": {
                "image_dir": "D:/test/images",
                "images": ["D:/test/images/script_IE07_hook.png"],
                "image_prompts": {"hook": "Narrator at Rome cafe with espresso"},
            },
        }
        mock_sm.get_script_state.return_value = state_doc
        mock_get_sm.return_value = mock_sm

        fake_job = MagicMock()
        fake_job.job_id = "JOB12345"
        mock_enqueue.return_value = fake_job

        resp = self.client.post(
            "/api/scripts/IE07/scenes/hook/redo-image",
            json={"prompt": "Updated vibrant Rome cafe prompt with espresso cup"}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "queued")
        self.assertEqual(data["job_id"], "JOB12345")
        self.assertIn("hook", data["message"])
        self.assertIn("script_IE07_hook.png", data["image_file"])

        # Verify job enqueue was called
        mock_enqueue.assert_called_once()
    @patch("webui.routers.scripts._get_state_manager")
    def test_redo_scene_image_missing_prompt(self, mock_get_sm):
        """Verify 400 error when scene has no prompt in state and none passed in request."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True
        mock_sm.get_script_state.return_value = {
            "id": "IE07",
            "assets": {"image_prompts": {}},
        }
        mock_get_sm.return_value = mock_sm

        resp = self.client.post("/api/scripts/IE07/scenes/hook/redo-image", json={"prompt": ""})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("No prompt available", resp.json()["detail"])

    @patch("webui.routers.scripts._get_state_manager")
    @patch("webui.routers.scripts.ensure_llama_stopped")
    @patch("webui.jobs.manager.JobManager.enqueue_job")
    def test_redo_all_images_endpoint_success(self, mock_enqueue, mock_stop_llama, mock_get_sm):
        """Verify POST /api/scripts/{id}/redo-all-images saves new general prompt, resets stages, and queues job."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True

        state_doc = {
            "id": "FE06",
            "content_metadata": {"language": "french", "video_type": "expression", "topic": "C'est la vie"},
            "status": {
                "script_generation": "done",
                "voice_generation": "done",
                "image_generation": "done",
                "video_assembly": "done",
            },
            "assets": {
                "image_dir": "D:/test/images",
                "images": ["D:/test/images/script_FE06_hook.png", "D:/test/images/script_FE06_explanation.png"],
                "image_prompts": {
                    "hook": "Old hook prompt",
                    "explanation": "Old explanation prompt",
                },
                "general_prompt": "Old general prompt",
            },
        }
        mock_sm.get_script_state.return_value = state_doc
        mock_get_sm.return_value = mock_sm

        fake_job = MagicMock()
        fake_job.job_id = "JOB99999"
        mock_enqueue.return_value = fake_job

        resp = self.client.post(
            "/api/scripts/FE06/redo-all-images",
            json={"general_prompt": "Brand new French bistro with atmospheric warm lighting"}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "queued")
        self.assertEqual(data["job_id"], "JOB99999")
        self.assertEqual(data["script_id"], "FE06")

        # Verify state was saved with reset stages and cleared prompts
        mock_sm.save_script_state.assert_called_once()
        saved_id, saved_data = mock_sm.save_script_state.call_args[0]
        self.assertEqual(saved_id, "FE06")
        self.assertEqual(saved_data["assets"]["general_prompt"], "Brand new French bistro with atmospheric warm lighting")
        self.assertEqual(saved_data["assets"]["image_prompts"], {})
        self.assertEqual(saved_data["status"]["image_generation"], "pending")
        self.assertEqual(saved_data["status"]["video_assembly"], "pending")

        # Verify enqueue was called with force=True, regenerate_prompts=True, and preserve_general_prompt=True
        mock_enqueue.assert_called_once()
        job_req = mock_enqueue.call_args[0][0]
        self.assertEqual(job_req.stage.value, "images")
        self.assertEqual(job_req.script_ids, ["FE06"])
        self.assertEqual(job_req.options["force"], True)
        self.assertEqual(job_req.options["regenerate_prompts"], True)
        self.assertEqual(job_req.options["preserve_general_prompt"], True)

    @patch("webui.routers.scripts._get_state_manager")
    @patch("webui.routers.scripts.ensure_llama_stopped")
    @patch("webui.jobs.manager.JobManager.enqueue_job")
    def test_redo_all_images_empty_general_prompt_resets_anchors_and_thumbnail_brief(
        self, mock_enqueue, mock_stop_llama, mock_get_sm
    ):
        """Verify POST /api/scripts/{id}/redo-all-images with empty general_prompt clears cached anchors & briefs."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True
        state_doc = {
            "id": "FR02",
            "content_metadata": {
                "language": "french",
                "video_type": "roleplay",
                "anchor_environment": "Old environment",
                "character_anchors": {"char1_desc": "Old char 1"},
            },
            "status": {"image_generation": "done", "video_assembly": "done"},
            "assets": {
                "general_prompt": "Old general prompt",
                "character_anchors": {"char1_desc": "Old char 1"},
                "image_prompts": {"hook": "Old hook"},
                "thumbnail_roleplay_brief": {"headline": "Old stale brief"},
            },
        }
        mock_sm.get_script_state.return_value = state_doc
        mock_get_sm.return_value = mock_sm

        fake_job = MagicMock()
        fake_job.job_id = "JOB_RESET_01"
        mock_enqueue.return_value = fake_job

        resp = self.client.post("/api/scripts/FR02/redo-all-images", json={"general_prompt": ""})
        self.assertEqual(resp.status_code, 200)

        _, saved_data = mock_sm.save_script_state.call_args[0]
        self.assertEqual(saved_data["assets"]["general_prompt"], "")
        self.assertEqual(saved_data["content_metadata"]["anchor_environment"], "")
        self.assertNotIn("character_anchors", saved_data["assets"])
        self.assertNotIn("character_anchors", saved_data["content_metadata"])
        self.assertNotIn("thumbnail_roleplay_brief", saved_data["assets"])
        self.assertEqual(saved_data["assets"]["image_prompts"], {})

        job_req = mock_enqueue.call_args[0][0]
        self.assertFalse(job_req.options["preserve_general_prompt"])

    def test_drive_status_endpoint(self):
        """Verify GET /api/drive/status returns drive configuration."""
        with patch("webui.routers.drive.DEFAULT_ROOT_FOLDER_ID", "FAKE_DRIVE_ROOT_ID"):
            resp = self.client.get("/api/drive/status")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("configured", data)
        self.assertIn("root_folder_id", data)
        self.assertEqual(data["root_folder_id"], "FAKE_DRIVE_ROOT_ID")

    @patch("webui.routers.drive.upload_script_to_drive")
    @patch("webui.routers.drive.StateManager")
    def test_upload_single_script_endpoint(self, mock_sm_cls, mock_upload):
        """Verify POST /api/drive/scripts/{id}/upload invokes upload_script_to_drive."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True
        mock_sm_cls.return_value = mock_sm

        mock_upload.return_value = {
            "script_id": "EE01",
            "folder_url": "https://drive.google.com/drive/folders/ABCDEF",
            "video": {"name": "EE01.mp4", "id": "111"},
            "thumbnail": {"name": "EE01_thumbnail.png", "id": "222"},
        }

        resp = self.client.post("/api/drive/scripts/EE01/upload")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["data"]["folder_url"], "https://drive.google.com/drive/folders/ABCDEF")

    @patch("webui.routers.scripts._get_state_manager")
    def test_get_script_detail_exposes_thumbnail_variants(self, mock_get_sm):
        """Verify GET /api/scripts/{id} exposes thumbnail_variants for dual Spanish thumbnails."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True
        mock_sm.get_script_state.return_value = {
            "id": "SE01",
            "content_metadata": {"language": "spanish", "video_type": "expression", "topic": "Tomar el pelo"},
            "status": {"script_generation": "done", "thumbnail_generation": "done"},
            "assets": {
                "thumbnail_path": "/fake/output/SE01/thumbnail_latam.png",
                "thumbnail_variants": {
                    "latam": "/fake/output/SE01/thumbnail_latam.png",
                    "spain": "/fake/output/SE01/thumbnail_spain.png",
                },
            },
        }
        mock_get_sm.return_value = mock_sm

        resp = self.client.get("/api/scripts/SE01")
        self.assertEqual(resp.status_code, 200)
        assets = resp.json()["assets"]
        self.assertEqual(assets["thumbnail"], "/fake/output/SE01/thumbnail_latam.png")
        self.assertEqual(
            assets["thumbnail_variants"],
            {
                "latam": "/fake/output/SE01/thumbnail_latam.png",
                "spain": "/fake/output/SE01/thumbnail_spain.png",
            },
        )

    @patch("webui.routers.scripts._get_state_manager")
    @patch("video_creation._F_thumbnail_image_generation.service.generate_thumbnail_for_script")
    def test_render_thumbnail_endpoint_updates_text_and_renders(self, mock_gen_thumb, mock_get_sm):
        """Verify POST /api/scripts/{id}/render-thumbnail saves thumbnail_title and re-renders thumbnail(s)."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True
        state_doc = {
            "id": "SR08",
            "content_metadata": {
                "language": "spanish",
                "video_type": "roleplay",
                "script": {"title": "En Acción: embarazada"},
            },
            "status": {"script_generation": "done"},
            "assets": {},
        }
        mock_sm.get_script_state.return_value = state_doc
        mock_get_sm.return_value = mock_sm

        def _fake_render(data, state_mgr=None, base_dir=None):
            data.setdefault("assets", {})["thumbnail_path"] = "/fake/output/SR08/thumbnail_latam.png"
            data["assets"]["thumbnail_variants"] = {
                "latam": "/fake/output/SR08/thumbnail_latam.png",
                "spain": "/fake/output/SR08/thumbnail_spain.png",
            }
            data.setdefault("status", {})["thumbnail_generation"] = "done"
            return True

        mock_gen_thumb.side_effect = _fake_render

        resp = self.client.post(
            "/api/scripts/SR08/render-thumbnail",
            json={"thumbnail_title": "¡Cuidado!: Embarazada"},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["thumbnail_title"], "¡Cuidado!: Embarazada")
        self.assertEqual(state_doc["content_metadata"]["thumbnail_title"], "¡Cuidado!: Embarazada")
        self.assertEqual(data["script"]["thumbnail_title"], "¡Cuidado!: Embarazada")
        mock_gen_thumb.assert_called_once()

    @patch("webui.routers.drive.upload_script_to_drive")
    @patch("webui.routers.drive.StateManager")
    def test_upload_single_script_endpoint_supports_scoped_uploads_and_rejects_bad_scope(self, mock_sm_cls, mock_upload):
        """Verify POST /api/drive/scripts/{id}/upload forwards 'thumbnail' and 'video' scopes cleanly."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True
        mock_sm.get_script_state.return_value = MagicMock()
        mock_sm_cls.return_value = mock_sm

        mock_upload.return_value = {
            "script_id": "EE01",
            "assets_scope": "thumbnail",
            "folder_url": "https://drive.google.com/drive/folders/ABCDEF",
            "video": None,
            "thumbnail": {"name": "EE01_thumbnail.png", "id": "222"},
        }

        resp_thumb = self.client.post("/api/drive/scripts/EE01/upload", json={"scope": "thumbnail"})
        self.assertEqual(resp_thumb.status_code, 200)
        self.assertTrue(resp_thumb.json()["success"])
        self.assertEqual(mock_upload.call_args.kwargs["assets_scope"], "thumbnail")

        resp_vid = self.client.post("/api/drive/scripts/EE01/upload", json={"scope": "video"})
        self.assertEqual(resp_vid.status_code, 200)
        self.assertEqual(mock_upload.call_args.kwargs["assets_scope"], "video")

        resp_bad = self.client.post("/api/drive/scripts/EE01/upload", json={"scope": "audio"})
        self.assertEqual(resp_bad.status_code, 400)

    def test_elevenlabs_status_never_leaks_api_key(self):
        """Verify GET /api/system/elevenlabs-status reports config without leaking the secret key."""
        with patch.dict("os.environ", {"ELEVENLABS_API_KEY": "sk_super_secret_should_never_leak"}):
            resp = self.client.get("/api/system/elevenlabs-status?include_subscription=false")
        self.assertEqual(resp.status_code, 200)
        body_text = resp.text
        self.assertNotIn("sk_super_secret_should_never_leak", body_text)
        data = resp.json()
        self.assertTrue(data["configured"])
        self.assertEqual(data["default_model"], "eleven_v3")
        self.assertEqual(len(data["models"]), 3)

    @patch("webui.routers.scripts._get_state_manager")
    def test_estimate_voice_credits_hybrid_routing(self, mock_get_sm):
        """Verify POST /api/scripts/estimate-voice-credits routes Roleplay/Expression to ElevenLabs and Game to Local."""
        mock_sm = MagicMock()
        mock_sm.script_exists.side_effect = lambda sid: sid in ("SR08", "SG02")
        mock_sm.get_script_state.side_effect = lambda sid: (
            {
                "id": "SR08",
                "content_metadata": {
                    "language": "spanish",
                    "video_type": "roleplay",
                    "script": {"hook": "Una copa rota en la cena.", "dialogue_part_1": "PERSON_ONE (Anxious): Ay no!"},
                },
            }
            if sid == "SR08"
            else {
                "id": "SG02",
                "content_metadata": {
                    "language": "spanish",
                    "video_type": "game",
                    "script": {"hook": "¿Sabes qué significa esto?"},
                },
            }
        )
        mock_get_sm.return_value = mock_sm

        resp = self.client.post(
            "/api/scripts/estimate-voice-credits",
            json={"script_ids": ["SR08", "SG02"], "voice_provider": "auto", "elevenlabs_model": "eleven_v3"},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["elevenlabs_count"], 1)
        self.assertEqual(data["local_count"], 1)
        self.assertGreater(data["total_estimated_credits"], 0)

    @patch("webui.routers.scripts._get_state_manager")
    def test_batch_visual_assets_endpoint(self, mock_get_sm):
        """Verify POST /api/scripts/visual-assets returns thumbnail + ordered scene images and missing markers."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img_dir = root / "images"
            img_dir.mkdir(parents=True, exist_ok=True)
            hook_img = img_dir / "script_EE01_hook.png"
            setup_img = img_dir / "script_EE01_setup.png"
            thumb_img = root / "thumbnail.png"
            for f in (hook_img, setup_img, thumb_img):
                f.write_bytes(b"fake-png")

            mock_sm = MagicMock()
            mock_sm.script_exists.side_effect = lambda sid: sid == "EE01"
            mock_sm.get_script_state.return_value = {
                "id": "EE01",
                "content_metadata": {
                    "language": "english",
                    "video_type": "expression",
                    "script": {"hook": "Wait a second", "setup": "Listen closely"},
                },
                "assets": {
                    "thumbnail_path": str(thumb_img),
                    "image_dir": str(img_dir),
                },
            }
            mock_get_sm.return_value = mock_sm

            resp = self.client.post("/api/scripts/visual-assets", json={"script_ids": ["ee01", "MISSING1"]})
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertEqual(data["total"], 2)

            first = data["items"][0]
            self.assertEqual(first["id"], "EE01")
            self.assertTrue(first["exists"])
            self.assertEqual(first["thumbnail_path"], str(thumb_img))
            self.assertIsNotNone(first["thumbnail_mtime"])
            self.assertEqual([s["scene_type"] for s in first["scenes"]], ["hook", "setup"])
            self.assertEqual(first["scenes"][0]["image_file"], str(hook_img))

            missing = data["items"][1]
            self.assertEqual(missing["id"], "MISSING1")
            self.assertFalse(missing["exists"])
            self.assertIsNone(missing["thumbnail_path"])
            self.assertEqual(missing["scenes"], [])

    @patch("webui.routers.scripts._get_state_manager")
    @patch("webui.routers.scripts._update_cached_script")
    @patch("video_creation._F_thumbnail_image_generation.service.generate_thumbnail_for_script")
    def test_thumbnail_prompt_get_save_clear_and_render(self, mock_gen, mock_update_cache, mock_get_sm):
        """Verify GET returns saved/preview thumbnail_prompt, PUT saves/clears it, and POST render forwards it."""
        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True
        state_doc = {
            "id": "ER01",
            "content_metadata": {
                "language": "english",
                "video_type": "roleplay",
                "thumbnail_title": "30 seconds to curtain!",
                "script": {"title": "Theater Superstition", "hook": "30s left!"},
            },
            "status": {},
            "assets": {
                "thumbnail_roleplay_brief": {
                    "composition_family": "emotional_close_up",
                    "requires_illustration": True,
                    "illustration_prompt": "Saved generated ComfyUI poster prompt for ER01",
                }
            },
        }
        mock_sm.get_script_state.return_value = state_doc
        mock_get_sm.return_value = mock_sm

        # 1. GET returns the prompt used in the last render
        r_get = self.client.get("/api/scripts/ER01")
        self.assertEqual(r_get.status_code, 200)
        d_get = r_get.json()
        self.assertEqual(d_get["thumbnail_prompt"], "Saved generated ComfyUI poster prompt for ER01")
        self.assertEqual(d_get["thumbnail_prompt_source"], "generated")
        self.assertFalse(d_get["has_custom_thumbnail_prompt"])
        self.assertEqual(d_get["thumbnail_composition_family"], "emotional_close_up")

        # 2. PUT saves custom thumbnail_prompt
        r_put = self.client.put("/api/scripts/ER01", json={"thumbnail_prompt": "Custom sunlit stage curtains scene"})
        self.assertEqual(r_put.status_code, 200)
        self.assertEqual(state_doc["content_metadata"]["thumbnail_prompt"], "Custom sunlit stage curtains scene")
        d_put = r_put.json()
        self.assertEqual(d_put["thumbnail_prompt"], "Custom sunlit stage curtains scene")
        self.assertEqual(d_put["thumbnail_prompt_source"], "custom")
        self.assertTrue(d_put["has_custom_thumbnail_prompt"])

        # 3. POST render-thumbnail forwards custom thumbnail_prompt
        def _fake_gen(sd, **_kw):
            sd.setdefault("assets", {})["thumbnail_path"] = "D:/fake/ER01/thumbnail.png"
            return True

        mock_gen.side_effect = _fake_gen
        r_render = self.client.post(
            "/api/scripts/ER01/render-thumbnail",
            json={"thumbnail_title": "Curtain call!", "thumbnail_prompt": "Brand new custom theatrical backstage prompt"},
        )
        self.assertEqual(r_render.status_code, 200)
        d_render = r_render.json()
        self.assertEqual(state_doc["content_metadata"]["thumbnail_prompt"], "Brand new custom theatrical backstage prompt")
        self.assertEqual(d_render["thumbnail_prompt"], "Brand new custom theatrical backstage prompt")
        self.assertTrue(d_render["has_custom_thumbnail_prompt"])

        # 4. PUT empty clears custom prompt and falls back to saved brief prompt
        r_clear = self.client.put("/api/scripts/ER01", json={"thumbnail_prompt": "   "})
        self.assertEqual(r_clear.status_code, 200)
        self.assertNotIn("thumbnail_prompt", state_doc["content_metadata"])
        d_clear = r_clear.json()
        self.assertEqual(d_clear["thumbnail_prompt"], "Saved generated ComfyUI poster prompt for ER01")
        self.assertEqual(d_clear["thumbnail_prompt_source"], "generated")
        self.assertFalse(d_clear["has_custom_thumbnail_prompt"])

    @patch("webui.routers.scripts._get_state_manager")
    @patch("webui.routers.scripts._update_cached_script")
    @patch("webui.jobs.manager.JobManager.enqueue_job")
    def test_render_thumbnail_async_job_enqueues_in_queue(self, mock_enqueue, mock_update_cache, mock_get_sm):
        """Verify POST /api/scripts/{id}/render-thumbnail with async_job=True enqueues THUMBNAILS job."""
        from webui.jobs.models import JobStage

        mock_sm = MagicMock()
        mock_sm.script_exists.return_value = True
        state_doc = {
            "id": "ER01",
            "content_metadata": {
                "language": "english",
                "video_type": "roleplay",
                "script": {"title": "Theater Superstition", "hook": "30s left!"},
            },
            "status": {"thumbnail_generation": "done"},
            "assets": {},
        }
        mock_sm.get_script_state.return_value = state_doc
        mock_get_sm.return_value = mock_sm

        fake_job = MagicMock()
        fake_job.job_id = "THUMB777"
        mock_enqueue.return_value = fake_job

        resp = self.client.post(
            "/api/scripts/ER01/render-thumbnail",
            json={
                "thumbnail_title": "30 seconds!",
                "thumbnail_prompt": "Custom theater stage scene",
                "async_job": True,
            },
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "queued")
        self.assertEqual(data["job_id"], "THUMB777")
        self.assertEqual(state_doc["status"]["thumbnail_generation"], "pending")
        self.assertEqual(state_doc["content_metadata"]["thumbnail_title"], "30 seconds!")
        self.assertEqual(state_doc["content_metadata"]["thumbnail_prompt"], "Custom theater stage scene")
        mock_enqueue.assert_called_once()
        enq_req = mock_enqueue.call_args.args[0]
        self.assertEqual(enq_req.stage, JobStage.THUMBNAILS)
        self.assertEqual(enq_req.script_ids, ["ER01"])
        self.assertTrue(enq_req.options.get("force"))


