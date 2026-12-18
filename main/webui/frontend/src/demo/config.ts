export const IS_DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true'

export const GITHUB_REPO_URL =
  'https://github.com/jlozanopenagos/Local-AI-short-videos-generation'

export const GITHUB_README_URL =
  'https://github.com/jlozanopenagos/Local-AI-short-videos-generation#start-the-studio'

export type DemoActionKey =
  | 'service_control'
  | 'refresh_cache'
  | 'update_script'
  | 'generate_script'
  | 'gemini_audit'
  | 'save_gemini_key'
  | 'render_chalkboard'
  | 'render_thumbnail'
  | 'redo_scene_image'
  | 'redo_all_images'
  | 'toggle_stage'
  | 'upload_drive'
  | 'cancel_job'
  | 'save_elevenlabs_key'
  | 'sheets_sync'
  | 'sheets_sync_thumbnails'
  | 'sheets_reset'
  | 'job_scripts'
  | 'job_voice'
  | 'job_images'
  | 'job_music'
  | 'job_thumbnails'
  | 'job_chalkboard'
  | 'job_assembly'
  | 'job_drive_upload'
  | 'job_exercise_json'
  | 'job_generic'

export interface DemoActionMeta {
  title: string
  engine: string
  description: string
  requirements: string[]
}

export const DEMO_ACTION_META: Record<DemoActionKey, DemoActionMeta> = {
  service_control: {
    title: 'Local Service Supervisor (ComfyUI / Gemma)',
    engine: 'FastAPI Process Supervisor · Local CUDA GPU',
    description:
      'Starting, stopping, or restarting ComfyUI and the local llama.cpp Gemma server manages real GPU processes and VRAM allocation on your workstation.',
    requirements: [
      'Run the FastAPI backend locally (`py main/tools/webui.py`)',
      'Local NVIDIA CUDA GPU with ComfyUI + llama.cpp GGUF weights configured',
      'Follow the step-by-step installation guide in the GitHub README',
    ],
  },
  refresh_cache: {
    title: 'Rescan Local Script State Directory',
    engine: 'Local Filesystem Indexer (`main/state/`)',
    description:
      'Re-indexing scans 1,200+ local JSON state files and output asset directories on disk. This GitHub Pages demo serves a curated 16-script read-only snapshot.',
    requirements: [
      'Clone the repository and initialize `main/state/` locally',
      'Start the local WebUI server (`py main/tools/webui.py`)',
    ],
  },
  update_script: {
    title: 'Save Script & Prompt Edits',
    engine: 'Local State Persistence (`main/state/*.json`)',
    description:
      'Editing scripts, thumbnail headlines, thumbnail prompts, general prompts, or per-scene image prompts writes directly to local JSON state files on disk.',
    requirements: [
      'Local FastAPI backend with write access to `main/state/`',
      'Follow the README local setup to edit and regenerate your own scripts',
    ],
  },
  generate_script: {
    title: 'Generate Short Script with Local AI',
    engine: 'Stage A · Local Gemma LLM (`llama.cpp` / SQLite Prompts)',
    description:
      'Generates multilingual scripts (`EXPRESSION`, `GAME`, `ROLEPLAY`, `FUN_FACTS`) from `expressions.db` using the local Gemma model and validates structure & word counts.',
    requirements: [
      'Local `llama-server` (Gemma) running on port 8080',
      'Local SQLite prompt catalog synced via `main/tools/database/sync_prompts.py`',
    ],
  },
  gemini_audit: {
    title: 'AI Visual Prompt Auditor (Gemini)',
    engine: 'Gemini API (`GEMINI_API_KEY`) + Visual Continuity Rules',
    description:
      'Sends the script + current visual prompt to Gemini to audit character gender/skin continuity, framing, and anti-text rules before saving back to state.',
    requirements: [
      'Local FastAPI backend with `GEMINI_API_KEY` configured in `main/.env`',
      'Follow the README configuration steps to supply your own API key',
    ],
  },
  save_gemini_key: {
    title: 'Save Gemini API Key',
    engine: 'Local Environment Config (`main/.env`)',
    description:
      'API credentials are stored exclusively inside your private local `main/.env` file and are disabled in the public static GitHub Pages demo.',
    requirements: [
      'Copy `main/.env.example` to `main/.env` in your local clone',
      'Configure `GEMINI_API_KEY` locally as documented in the README',
    ],
  },
  render_chalkboard: {
    title: 'Render Game Chalkboard Overlay',
    engine: 'Stage E · Local Pillow + FreeType Renderer',
    description:
      'Composes the crisp chalkboard question/exercise visual asset (`chalkboard.png`) in your local `OUTPUT_DIR` for GAME Shorts assembly.',
    requirements: [
      'Local FastAPI backend with Pillow & bundled fonts',
      'Local `OUTPUT_DIR` configured in `main/.env`',
    ],
  },
  render_thumbnail: {
    title: 'Render Category Thumbnail (Gemma + ComfyUI + Pillow)',
    engine: 'Stage F · Gemma Art Director + ComfyUI + Pillow 1080×1920',
    description:
      'Runs Phase 1 (Gemma Art Director brief), automatically frees VRAM, generates custom 2D artwork in ComfyUI when needed, and composites the final 1080×1920 thumbnail.',
    requirements: [
      'Local CUDA GPU with ComfyUI (`127.0.0.1:8188`) and Gemma `llama-server`',
      'Follow the VRAM & ComfyUI setup guide in the README',
    ],
  },
  redo_scene_image: {
    title: 'Regenerate Single Scene Illustration',
    engine: 'Stage C · ComfyUI Z-Image-Turbo (GPU)',
    description:
      'Enqueues a single-scene ComfyUI GPU render with a fresh seed while shutting down Gemma first to avoid VRAM contention.',
    requirements: [
      'Local ComfyUI portable runtime with Z-Image-Turbo workflow',
      'Follow the README GPU setup guide',
    ],
  },
  redo_all_images: {
    title: 'Regenerate All Scene Illustrations',
    engine: 'Stage C · Gemma Storyboard + ComfyUI Batch Queue',
    description:
      'Uses Gemma to craft camera-first scene prompts anchored to your General Prompt, releases VRAM, and renders all scenes sequentially in ComfyUI.',
    requirements: [
      'Local `llama-server` (Gemma) + ComfyUI GPU runtime',
      'Local `OUTPUT_DIR` storage as configured in the README',
    ],
  },
  toggle_stage: {
    title: 'Toggle Pipeline Stage Status',
    engine: 'Local State Manager (`main/state/*.json`)',
    description:
      'Marks individual stages (`voice`, `images`, `thumbnails`, `assembly`) as `pending` or `done` in your local JSON files. The public demo stays read-only.',
    requirements: [
      'Local FastAPI studio running against your workspace `main/state/` directory',
    ],
  },
  upload_drive: {
    title: 'Upload Finished Assets to Google Drive',
    engine: 'Google Drive OAuth2 Sync (`credentials/client_secret.json`)',
    description:
      'Authenticates via local OAuth2 (`token.json`) to create category folders and upload assembled MP4 videos and localized thumbnails to Google Drive.',
    requirements: [
      'Local Google Cloud OAuth credentials (`client_secret.json`)',
      'Follow the Google Drive setup instructions in `main/connectivity/README.md`',
    ],
  },
  cancel_job: {
    title: 'Cancel Pipeline Job',
    engine: 'Local Queue Manager (`JobManager`)',
    description:
      'Jobs shown in the Queue tab are real captured execution logs from a local run. Live job cancellation only applies to active local runs.',
    requirements: ['Start a local job via `py main/tools/webui.py`'],
  },
  save_elevenlabs_key: {
    title: 'Save ElevenLabs API Key',
    engine: 'Local Environment Config (`main/.env`)',
    description:
      'Your ElevenLabs API key is persisted only in your private local `main/.env` file. Credit estimation in this demo works live without any real key.',
    requirements: [
      'Copy `main/.env.example` to `main/.env` locally',
      'Set `ELEVENLABS_API_KEY` or run 100% locally with Qwen3-TTS',
    ],
  },
  sheets_sync: {
    title: 'Sync Editorial Scripts from Google Sheets',
    engine: 'Google Apps Script Bridge + Counter Diff Engine',
    description:
      'Pulls human-reviewed script revisions from Google Sheets, computes word-level diffs, updates local `main/state/*.json`, and resets affected audio/assembly stages.',
    requirements: [
      'Local Google Apps Script Web App URL configured in `main/.env`',
      'See `main/connectivity/README.md` for Apps Script setup',
    ],
  },
  sheets_sync_thumbnails: {
    title: 'Sync Thumbnail Headlines from Google Sheets',
    engine: 'Google Apps Script Bridge (Column J)',
    description:
      'Imports localized custom `thumbnail_title` hooks from Google Sheets into local JSON files and marks thumbnails ready for re-rendering.',
    requirements: [
      'Local Google Apps Script deployment + `main/.env` configuration',
    ],
  },
  sheets_reset: {
    title: 'Reset Sync Status State',
    engine: 'Local Sync Lock State',
    description: 'Resets local Google Sheets sync state locks in the running FastAPI backend.',
    requirements: ['Local FastAPI backend (`py main/tools/webui.py`)'],
  },
  job_scripts: {
    title: 'Batch Script Generation (Stage A)',
    engine: 'Local Gemma LLM + SQLite Database',
    description:
      'Batch-generates structured JSON scripts (`EXPRESSION`, `GAME`, `ROLEPLAY`, `FUN_FACTS`) locally on your workstation.',
    requirements: [
      'Local `llama-server` (Gemma) + synced prompt database',
      'Follow the README setup guide to run Stage A locally',
    ],
  },
  job_voice: {
    title: 'Batch Voice Generation (Stage B — Hybrid TTS)',
    engine: 'ElevenLabs API (`eleven_v3`) + Local Qwen3-TTS via ComfyUI',
    description:
      'Routes `ROLEPLAY`, `EXPRESSION`, and `FUN_FACTS` to ElevenLabs (with LRU speaker casting) and `GAME` (or local-only runs) to Qwen3-TTS on your local GPU.',
    requirements: [
      'Local ComfyUI with Qwen3-TTS models & voice bank (`VOICE_PROVIDER=local` works offline)',
      'Optional `ELEVENLABS_API_KEY` in `main/.env` for hybrid ElevenLabs voices',
    ],
  },
  job_images: {
    title: 'Batch Scene Image Generation (Stage C)',
    engine: 'Gemma Storyboard Director → VRAM Handoff → ComfyUI Z-Image-Turbo',
    description:
      'Crafts 4–6 camera-anchored prompts per script using Gemma, cleanly frees VRAM, and renders consistent 9:16 2D cartoon illustrations in ComfyUI.',
    requirements: [
      'NVIDIA CUDA GPU (6 GB+ VRAM) with ComfyUI & Z-Image-Turbo workflow',
      'Local Gemma `llama-server` configured per the README',
    ],
  },
  job_music: {
    title: 'Batch Music / Audio Prep',
    engine: 'Local Audio Pipeline',
    description: 'Prepares background music stems in your local `OUTPUT_DIR` for video assembly.',
    requirements: ['Local setup following the README asset configuration'],
  },
  job_thumbnails: {
    title: 'Batch Thumbnail Generation (Stage F)',
    engine: 'Gemma Art Director + ComfyUI + Pillow Tactile Compositor',
    description:
      'Generates category-specific 1080×1920 thumbnails: Playful Editorial (`EXPRESSION`), Tactile 3D (`GAME`), Cinematic Poster (`ROLEPLAY`), and Illustrated Atlas (`FUN_FACTS`).',
    requirements: [
      'Local ComfyUI + Gemma `llama-server` + bundled fonts (`main/input/fonts`)',
      'Pillow + FreeType installed in your local Python environment',
    ],
  },
  job_chalkboard: {
    title: 'Batch Chalkboard Rendering (Stage E)',
    engine: 'Local Pillow + FreeType Renderer',
    description: 'Renders localized GAME chalkboard overlays to your local `OUTPUT_DIR`.',
    requirements: ['Local FastAPI backend + `main/input/images/game_images` assets'],
  },
  job_assembly: {
    title: 'Batch Video Assembly (Stage G — FFmpeg + Whisper)',
    engine: 'Local Whisper Alignment + ASS Subtitles + FFmpeg 9:16 Encoder',
    description:
      'Aligns spoken audio word-by-word with non-overlapping `.ass` captions, applies animated zoom/pan pacing, mixes background music, and outputs 1080×1920 H.264 MP4s.',
    requirements: [
      'FFmpeg & FFprobe binaries configured in `PATH` or `main/video_creation/_G_video_assembly/`',
      'Whisper alignment dependencies + completed voice and scene images locally',
    ],
  },
  job_drive_upload: {
    title: 'Batch Google Drive Upload',
    engine: 'Google Drive OAuth2 Uploader',
    description:
      'Uploads finished MP4 videos and localized thumbnails to their language/category folders in Google Drive.',
    requirements: ['Local OAuth2 `client_secret.json` & `token.json`'],
  },
  job_exercise_json: {
    title: 'Batch Export App Exercise JSON',
    engine: 'Local Exercise Exporter',
    description:
      'Exports structured interactive companion app exercises from your local `main/state/` scripts into JSON files on disk.',
    requirements: ['Local FastAPI backend (`py main/tools/webui.py`)'],
  },
  job_generic: {
    title: 'Queue Local Pipeline Job',
    engine: 'Local AI Pipeline Orchestrator',
    description:
      'Launching pipeline jobs executes local Python stages, GPU inference, and filesystem writes that are disabled on GitHub Pages.',
    requirements: ['Clone the repo and follow the README to run locally'],
  },
}

export interface DemoBlockedEvent {
  key: DemoActionKey
  contextNote?: string
}

export class DemoModeBlockedError extends Error {
  readonly actionKey: DemoActionKey

  constructor(actionKey: DemoActionKey, contextNote?: string) {
    super(contextNote || DEMO_ACTION_META[actionKey]?.title || 'Local execution required')
    this.name = 'DemoModeBlockedError'
    this.actionKey = actionKey
  }
}

export function isDemoModeBlockedError(err: unknown): boolean {
  return err instanceof DemoModeBlockedError
}

type Listener = (event: DemoBlockedEvent) => void
const listeners = new Set<Listener>()

export function subscribeDemoBlockedAction(listener: Listener): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export function triggerDemoBlockedAction(key: DemoActionKey, contextNote?: string): never {
  const evt: DemoBlockedEvent = { key, contextNote }
  listeners.forEach((fn) => fn(evt))
  throw new DemoModeBlockedError(key, contextNote)
}
