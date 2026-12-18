export interface ServiceStatus {
  status: 'online' | 'offline'
  pid: number | null
  port: number
}

export interface ComfyUIStatus extends ServiceStatus {
  active_gpu?: string
  vram_usage_gb?: number
  vram_total_gb?: number
  vram_free_gb?: number
  queue_running?: number
  queue_pending?: number
}

export interface LLMStatus extends ServiceStatus {
  model?: string
}

export interface SystemStatus {
  status: 'online' | 'offline'
  comfyui: ComfyUIStatus
  llm: LLMStatus
  platform: {
    os: string
    python: string
  }
}

export type ActiveTab = 'home' | 'dashboard' | 'bingo' | 'jobs' | 'sheets' | 'mass-creation'

export type StageState = 'done' | 'pending' | 'missing'

export interface ScriptStages {
  scripts: StageState
  voice: StageState
  images: StageState
  thumbnails: StageState
  assembly: StageState
  drive?: StageState
}

export interface ScriptAssets {
  audio: string | null
  images: string[]
  thumbnail: string | null
  thumbnail_variants?: Record<string, string>
  video: string | null
  poster?: string | null
  drive_folder_url?: string
  drive_video_url?: string
  drive_thumbnail_url?: string
  drive_thumbnails?: Record<string, { id?: string; name?: string; url?: string }>
}

export interface ScriptSummary {
  id: string
  script_id: string
  topic: string
  title?: string
  language: string
  type: string
  video_type: string
  lexical_field?: string
  scenario?: string
  character: {
    gender: string
    description: string
  }
  stages: ScriptStages
  assets: ScriptAssets
  has_voice: boolean
  has_images: boolean
  has_video: boolean
  has_thumbnail: boolean
  has_drive?: boolean
  drive_folder_url?: string
  is_ready_for_assembly: boolean
}

export interface FacetItem {
  name: string
  count: number
}

export interface ScriptFacets {
  total: number
  languages: FacetItem[]
  types: FacetItem[]
  stage_counts: {
    all: number
    missing_voice: number
    missing_images: number
    ready_for_assembly: number
    complete: number
  }
}

export interface ScriptCatalogResponse {
  items: ScriptSummary[]
  total: number
  page: number
  page_size: number
  total_pages: number
  facets: ScriptFacets
}

export interface SceneDetail {
  scene_type: string
  label?: string
  voice_line: string
  image_file: string | null
  prompt?: string
  is_static?: boolean
  is_virtual_cut?: boolean
}

export interface YouTubeMetadata {
  title: string
  description: string
  short_description?: string
  tags: string
  hashtags: string
  filename: string
  label?: string
}

export interface ScriptDetail extends ScriptSummary {
  assembly_prerequisites?: { voice: boolean; images: boolean }
  story_scenario?: string
  base_setting?: string
  lexical_field?: string
  general_prompt?: string
  character_anchors?: Record<string, any>
  game_archetype?: string
  learning_objective?: string
  speakers_voice?: Record<string, string>
  speakers_elevenlabs_voice?: Record<string, string>
  speakers_gender?: Record<string, string>
  voice_profile_meta?: {
    engine?: string
    provider?: string
    elevenlabs_model?: string
    dialect?: string
    video_type?: string
    credits_used?: number
  }
  scenes?: SceneDetail[]
  youtube_metadata?: YouTubeMetadata
  script_text?: string
  script_dict?: Record<string, any>
  chalkboard_exercise?: string
  chalkboard_title?: string
  thumbnail_title?: string
  thumbnail_prompt?: string
  has_custom_thumbnail_prompt?: boolean
  thumbnail_prompt_source?: 'custom' | 'generated' | 'preview' | 'none'
  thumbnail_requires_illustration?: boolean
  thumbnail_composition_family?: string
  thumbnail_negative_prompt?: string
  target_expression?: string
}

export interface ScriptUpdatePayload {
  script_text?: string
  script_dict?: Record<string, any>
  chalkboard_exercise?: string
  chalkboard_title?: string
  thumbnail_title?: string
  thumbnail_prompt?: string
  target_expression?: string
  general_prompt?: string
  character_anchors?: Record<string, any>
  image_prompts?: Record<string, string>
  game_archetype?: string
}

export type JobStage = 'scripts' | 'voice' | 'images' | 'music' | 'thumbnails' | 'assembly' | 'chalkboard' | 'drive_upload' | 'exercise_json'
export type JobStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'

export interface JobProgress {
  current: number
  total: number
  current_script: string | null
  stage_label: string
}

export interface Job {
  job_id: string
  stage: JobStage
  status: JobStatus
  script_ids: string[]
  options?: Record<string, any>
  progress: JobProgress
  logs: string[]
  error?: string | null
  created_at: number
  started_at?: number | null
  finished_at?: number | null
}

export interface SheetsSyncRecord {
  id: string
  file: string
  words_current: number
  words_new: number
  delta_words: string
  diff_preview: string
  status: 'updated' | 'failed' | 'pending'
  old_title?: string
  new_title?: string
}

export interface SheetsSyncResult {
  sync_mode?: 'scripts' | 'thumbnails'
  purged_csvs: string[]
  fetched_files: { filename: string; count: number }[]
  total_fetched: number
  changed_count: number
  identical_count: number
  updated_count: number
  failed_count: number
  updated_records: SheetsSyncRecord[]
  missing_ids?: string[]
}

export interface SheetsSyncStatus {
  status: 'idle' | 'running' | 'completed' | 'failed'
  progress: number
  current_step: string
  step_number: number
  total_steps: number
  logs: string[]
  result: SheetsSyncResult | null
  error: string | null
  started_at: number | null
  finished_at: number | null
  existing_csv_count?: number
}

export interface ValidatedScriptId {
  assembly_prerequisites?: { voice: boolean; images: boolean }
  id: string
  exists: boolean
  language?: string | null
  type?: string | null
  stages?: {
    scripts?: string
    voice?: string
    images?: string
    thumbnails?: string
    assembly?: string
    drive?: string
  }
  has_video?: boolean
  has_thumbnail?: boolean
  can_upload_drive?: boolean
  drive_uploaded?: boolean
}

export type VoiceProvider = 'auto' | 'elevenlabs' | 'local'
export type ElevenLabsModelId = 'eleven_v3' | 'eleven_multilingual_v2' | 'eleven_flash_v2_5'

export interface ElevenLabsModelInfo {
  id: ElevenLabsModelId
  label: string
  credits_per_char: number
  supports_audio_tags: boolean
}

export interface ElevenLabsSubscriptionInfo {
  tier: string
  status: string
  character_count: number
  character_limit: number
  remaining_credits: number
  next_reset_unix?: number | null
}

export interface ElevenLabsStatus {
  configured: boolean
  default_provider: VoiceProvider
  default_model: ElevenLabsModelId
  hybrid_types: string[]
  models: ElevenLabsModelInfo[]
  subscription?: ElevenLabsSubscriptionInfo | null
  subscription_error?: string | null
}

export interface VoiceCreditEstimateResponse {
  model_id: ElevenLabsModelId
  voice_provider: VoiceProvider
  total_estimated_credits: number
  elevenlabs_count: number
  local_count: number
  items: {
    id: string
    video_type: string
    provider: 'elevenlabs' | 'local'
    estimated_credits: number
  }[]
}

export interface ValidateIdsResponse {
  items: ValidatedScriptId[]
  valid_count: number
  invalid_count: number
  total: number
}

export interface VisualAssetScene {
  scene_type: string
  label: string
  image_file: string | null
  mtime?: number | null
}

export interface ScriptVisualAssetsItem {
  id: string
  exists: boolean
  language?: string | null
  type?: string | null
  thumbnail_path: string | null
  thumbnail_mtime?: number | null
  scenes: VisualAssetScene[]
}

export interface VisualAssetsResponse {
  items: ScriptVisualAssetsItem[]
  total: number
}


