import type {
  SystemStatus,
  ScriptSummary,
  ScriptDetail,
  ScriptUpdatePayload,
  Job,
  JobStage,
  ScriptCatalogResponse,
  ScriptFacets,
  SheetsSyncStatus,
  ValidateIdsResponse,
  VisualAssetsResponse,
  ElevenLabsStatus,
  VoiceCreditEstimateResponse,
  VoiceProvider,
  ElevenLabsModelId,
} from './types'
import { IS_DEMO_MODE, triggerDemoBlockedAction, type DemoActionKey } from './demo/config'
import {
  demoEstimateVoiceCredits,
  demoFetchBatchVisualAssets,
  demoFetchElevenLabsStatus,
  demoFetchFacets,
  demoFetchGeminiStatus,
  demoFetchJob,
  demoFetchJobs,
  demoFetchScriptCatalog,
  demoFetchScriptDetail,
  demoFetchScripts,
  demoFetchSheetsSyncStatus,
  demoFetchSystemStatus,
  demoGetDriveStatus,
  demoGetMediaUrl,
  demoValidateScriptIds,
} from './demo/demoApi'

export type { ScriptUpdatePayload }

export async function fetchSystemStatus(): Promise<SystemStatus> {
  if (IS_DEMO_MODE) return demoFetchSystemStatus()
  const res = await fetch('/api/system/status')
  if (!res.ok) throw new Error(`Status HTTP ${res.status}`)
  return res.json()
}

export async function controlService(
  service: 'comfyui' | 'llm',
  action: 'start' | 'stop' | 'restart'
): Promise<{ status: string; message: string }> {
  if (IS_DEMO_MODE) {
    triggerDemoBlockedAction(
      'service_control',
      `Requested action: ${action.toUpperCase()} ${service === 'comfyui' ? 'ComfyUI GPU server' : 'Local Gemma llama-server'}.`
    )
  }
  const res = await fetch(`/api/system/service/${service}/${action}`, {
    method: 'POST',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `Action ${action} failed`)
  }
  return res.json()
}

export interface CatalogQueryOptions {
  page?: number
  pageSize?: number
  search?: string
  language?: string
  videoType?: string
  stageFilter?: string
}

export async function fetchScriptCatalog(options: CatalogQueryOptions = {}): Promise<ScriptCatalogResponse> {
  if (IS_DEMO_MODE) return demoFetchScriptCatalog(options)
  const params = new URLSearchParams()
  params.set('page', String(options.page || 1))
  params.set('page_size', String(options.pageSize || 24))

  if (options.search) params.set('search', options.search)
  if (options.language && options.language !== 'all') params.set('language', options.language)
  if (options.videoType && options.videoType !== 'all') params.set('video_type', options.videoType)
  if (options.stageFilter && options.stageFilter !== 'all') params.set('stage_filter', options.stageFilter)

  const res = await fetch(`/api/scripts?${params.toString()}`)
  if (!res.ok) throw new Error(`Catalog HTTP ${res.status}`)
  return res.json()
}

export async function fetchFacets(): Promise<ScriptFacets> {
  if (IS_DEMO_MODE) return demoFetchFacets()
  const res = await fetch('/api/scripts/facets')
  if (!res.ok) throw new Error(`Facets HTTP ${res.status}`)
  return res.json()
}

export async function refreshScriptCache(): Promise<{ total_indexed: number }> {
  if (IS_DEMO_MODE) triggerDemoBlockedAction('refresh_cache')
  const res = await fetch('/api/scripts/refresh', { method: 'POST' })
  if (!res.ok) throw new Error(`Refresh HTTP ${res.status}`)
  return res.json()
}

export async function fetchScripts(): Promise<ScriptSummary[]> {
  if (IS_DEMO_MODE) return demoFetchScripts()
  const res = await fetch('/api/scripts')
  if (!res.ok) throw new Error(`Scripts HTTP ${res.status}`)
  return res.json()
}

export async function fetchScriptDetail(scriptId: string): Promise<ScriptDetail> {
  if (IS_DEMO_MODE) return demoFetchScriptDetail(scriptId)
  const res = await fetch(`/api/scripts/${scriptId}`)
  if (!res.ok) throw new Error(`Script HTTP ${res.status}`)
  return res.json()
}

export async function updateScript(scriptId: string, payload: ScriptUpdatePayload): Promise<ScriptDetail> {
  if (IS_DEMO_MODE) {
    triggerDemoBlockedAction('update_script', `Target script: ${scriptId} (edits remain unsaved in read-only demo).`)
  }
  const res = await fetch(`/api/scripts/${scriptId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `Failed to update script ${scriptId}`)
  }
  return res.json()
}

export async function geminiAuditPrompt(
  scriptId: string,
  currentPrompt?: string,
  apiKey?: string
): Promise<{ status: string; audited_prompt: string; character_anchors?: Record<string, any>; script_id: string }> {
  if (IS_DEMO_MODE) {
    triggerDemoBlockedAction('gemini_audit', `Target script: ${scriptId}.`)
  }
  const res = await fetch(`/api/scripts/${scriptId}/gemini-audit-prompt`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      current_prompt: currentPrompt,
      api_key: apiKey,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `Gemini audit failed for script ${scriptId}`)
  }
  return res.json()
}

export async function generateScript(
  scriptId: string,
  options: { force?: boolean } = { force: true }
): Promise<{ status: string; job_id: string; script_id: string }> {
  if (IS_DEMO_MODE) {
    triggerDemoBlockedAction('generate_script', `Target script: ${scriptId}.`)
  }
  const res = await fetch(`/api/scripts/${scriptId}/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ force: options.force ?? true }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `Failed to trigger script generation for ${scriptId}`)
  }
  return res.json()
}

export async function renderChalkboard(
  scriptId: string,
  chalkboardExercise?: string
): Promise<{ status: string; message: string; image_file: string; script: ScriptDetail }> {
  if (IS_DEMO_MODE) {
    triggerDemoBlockedAction('render_chalkboard', `Target script: ${scriptId}.`)
  }
  const res = await fetch(`/api/scripts/${scriptId}/render-chalkboard`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      chalkboard_exercise: chalkboardExercise,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `Failed to render chalkboard for script ${scriptId}`)
  }
  return res.json()
}

export async function renderThumbnail(
  scriptId: string,
  thumbnailTitle?: string,
  thumbnailPrompt?: string,
  asyncJob = true
): Promise<{
  status: string
  job_id?: string
  message: string
  thumbnail_title: string
  thumbnail_prompt?: string
  has_custom_thumbnail_prompt?: boolean
  thumbnail_prompt_source?: string
  thumbnail_path?: string | null
  thumbnail_variants?: Record<string, string>
  script: ScriptDetail
}> {
  if (IS_DEMO_MODE) {
    triggerDemoBlockedAction('render_thumbnail', `Target script: ${scriptId}.`)
  }
  const body: Record<string, unknown> = { async_job: asyncJob }
  if (thumbnailTitle !== undefined) body.thumbnail_title = thumbnailTitle
  if (thumbnailPrompt !== undefined) body.thumbnail_prompt = thumbnailPrompt

  const res = await fetch(`/api/scripts/${encodeURIComponent(scriptId)}/render-thumbnail`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `Failed to render thumbnail for script ${scriptId}`)
  }
  return res.json()
}

export async function toggleScriptStage(
  scriptId: string,
  stage: string,
  newStatus?: string
): Promise<{ script_id: string; stage: string; status_key: string; new_status: string; summary: ScriptSummary }> {
  if (IS_DEMO_MODE) {
    triggerDemoBlockedAction('toggle_stage', `Target script: ${scriptId} (${stage}).`)
  }
  const res = await fetch(`/api/scripts/${scriptId}/toggle-stage`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ stage, new_status: newStatus }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `Failed to toggle stage ${stage} for script ${scriptId}`)
  }
  return res.json()
}

export async function fetchJobs(): Promise<Job[]> {
  if (IS_DEMO_MODE) return demoFetchJobs()
  const res = await fetch('/api/jobs')
  if (!res.ok) throw new Error(`Jobs HTTP ${res.status}`)
  return res.json()
}

export async function fetchJob(jobId: string): Promise<Job> {
  if (IS_DEMO_MODE) return demoFetchJob(jobId)
  const res = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`)
  if (!res.ok) throw new Error(`Job HTTP ${res.status}`)
  return res.json()
}

export async function createJob(stage: JobStage, scriptIds: string[], options: Record<string, unknown> = {}): Promise<Job> {
  if (IS_DEMO_MODE) {
    const keyMap: Record<JobStage, DemoActionKey> = {
      scripts: 'job_scripts',
      voice: 'job_voice',
      images: 'job_images',
      music: 'job_music',
      thumbnails: 'job_thumbnails',
      chalkboard: 'job_chalkboard',
      assembly: 'job_assembly',
      drive_upload: 'job_drive_upload',
      exercise_json: 'job_exercise_json',
    }
    triggerDemoBlockedAction(
      keyMap[stage] || 'job_generic',
      `Requested stage "${stage}" for ${scriptIds.length} script ID(s): ${scriptIds.slice(0, 8).join(', ')}${scriptIds.length > 8 ? '…' : ''}`
    )
  }
  const res = await fetch('/api/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      stage,
      script_ids: scriptIds,
      options,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `Failed to create job`)
  }
  return res.json()
}

export async function cancelJob(jobId: string): Promise<void> {
  if (IS_DEMO_MODE) triggerDemoBlockedAction('cancel_job', `Job ID: #${jobId}`)
  const res = await fetch(`/api/jobs/${jobId}/cancel`, { method: 'POST' })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `Failed to cancel job`)
  }
}

export async function fetchGeminiStatus(): Promise<{ configured: boolean; model: string }> {
  if (IS_DEMO_MODE) return demoFetchGeminiStatus()
  const res = await fetch('/api/system/gemini-status')
  if (!res.ok) throw new Error(`Gemini status HTTP ${res.status}`)
  return res.json()
}

export async function saveGeminiKey(apiKey: string): Promise<{ status: string; message: string }> {
  if (IS_DEMO_MODE) triggerDemoBlockedAction('save_gemini_key')
  const res = await fetch('/api/system/gemini-key', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ api_key: apiKey }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'Failed to save Gemini API key')
  }
  return res.json()
}

export async function fetchElevenLabsStatus(includeSubscription = true): Promise<ElevenLabsStatus> {
  if (IS_DEMO_MODE) return demoFetchElevenLabsStatus()
  const res = await fetch(`/api/system/elevenlabs-status?include_subscription=${includeSubscription ? 'true' : 'false'}`)
  if (!res.ok) throw new Error(`ElevenLabs status HTTP ${res.status}`)
  return res.json()
}

export async function saveElevenLabsKey(apiKey: string): Promise<{ status: string; message: string }> {
  if (IS_DEMO_MODE) triggerDemoBlockedAction('save_elevenlabs_key')
  const res = await fetch('/api/system/elevenlabs-key', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ api_key: apiKey }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'Failed to save ElevenLabs API key')
  }
  return res.json()
}

export async function estimateVoiceCredits(
  scriptIds: string[],
  voiceProvider: VoiceProvider = 'auto',
  elevenlabsModel: ElevenLabsModelId = 'eleven_v3'
): Promise<VoiceCreditEstimateResponse> {
  if (IS_DEMO_MODE) return demoEstimateVoiceCredits(scriptIds, voiceProvider, elevenlabsModel)
  const res = await fetch('/api/scripts/estimate-voice-credits', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      script_ids: scriptIds,
      voice_provider: voiceProvider,
      elevenlabs_model: elevenlabsModel,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'Failed to estimate voice credits')
  }
  return res.json()
}

export function getMediaUrl(pathOrFilename?: string | null, cacheBuster?: number | string | null): string {
  if (IS_DEMO_MODE) return demoGetMediaUrl(pathOrFilename, cacheBuster)
  if (!pathOrFilename) return ''
  let url = pathOrFilename
  if (!url.startsWith('http://') && !url.startsWith('https://')) {
    url = `/api/media?file=${encodeURIComponent(pathOrFilename)}`
  }
  if (cacheBuster !== undefined && cacheBuster !== null && cacheBuster !== '') {
    url += `${url.includes('?') ? '&' : '?'}v=${encodeURIComponent(String(cacheBuster))}`
  }
  return url
}

export async function fetchSheetsSyncStatus(): Promise<SheetsSyncStatus> {
  if (IS_DEMO_MODE) return demoFetchSheetsSyncStatus()
  const res = await fetch('/api/sheets/status')
  if (!res.ok) throw new Error(`Sheets status HTTP ${res.status}`)
  return res.json()
}

export async function startSheetsSync(options: { clean_cache?: boolean; apply_changes?: boolean } = {}): Promise<{ status: string; message: string }> {
  if (IS_DEMO_MODE) triggerDemoBlockedAction('sheets_sync')
  const res = await fetch('/api/sheets/sync', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      clean_cache: options.clean_cache ?? true,
      apply_changes: options.apply_changes ?? true,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'Failed to start Google Sheets sync')
  }
  return res.json()
}

export async function startThumbnailTitlesSync(options: { apply_changes?: boolean } = {}): Promise<{ status: string; message: string }> {
  if (IS_DEMO_MODE) triggerDemoBlockedAction('sheets_sync_thumbnails')
  const res = await fetch('/api/sheets/sync-thumbnails', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      apply_changes: options.apply_changes ?? true,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'Failed to start thumbnail titles sync')
  }
  return res.json()
}

export async function resetSheetsSyncStatus(): Promise<{ status: string; message: string }> {
  if (IS_DEMO_MODE) triggerDemoBlockedAction('sheets_reset')
  const res = await fetch('/api/sheets/reset', { method: 'POST' })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'Failed to reset Sheets sync status')
  }
  return res.json()
}

export async function validateScriptIds(scriptIds: string[]): Promise<ValidateIdsResponse> {
  if (IS_DEMO_MODE) return demoValidateScriptIds(scriptIds)
  const res = await fetch('/api/scripts/validate-ids', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ script_ids: scriptIds }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'Failed to validate script IDs')
  }
  return res.json()
}

export async function fetchBatchVisualAssets(scriptIds: string[]): Promise<VisualAssetsResponse> {
  if (IS_DEMO_MODE) return demoFetchBatchVisualAssets(scriptIds)
  const res = await fetch('/api/scripts/visual-assets', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ script_ids: scriptIds }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'Failed to load visual assets')
  }
  return res.json()
}

export async function redoSceneImage(
  scriptId: string,
  sceneType: string,
  options: { prompt?: string; seed?: number } = {}
): Promise<{ status: string; message: string; image_file: string; job_id?: string; script: ScriptDetail }> {
  if (IS_DEMO_MODE) {
    triggerDemoBlockedAction('redo_scene_image', `Script: ${scriptId} · Scene: ${sceneType}`)
  }
  const res = await fetch(`/api/scripts/${scriptId}/scenes/${encodeURIComponent(sceneType)}/redo-image`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(options),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `Failed to redo image for scene '${sceneType}' in script ${scriptId}`)
  }
  return res.json()
}

export async function redoAllScriptImages(
  scriptId: string,
  options: { general_prompt?: string; seed?: number } = {}
): Promise<{ status: string; script_id: string; job_id: string; message: string; general_prompt: string }> {
  if (IS_DEMO_MODE) {
    triggerDemoBlockedAction('redo_all_images', `Script: ${scriptId}`)
  }
  const res = await fetch(`/api/scripts/${encodeURIComponent(scriptId)}/redo-all-images`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(options),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `Failed to queue redo all images for script ${scriptId}`)
  }
  return res.json()
}

export type DriveUploadScope = 'all' | 'video' | 'thumbnail'

export async function uploadScriptToDrive(
  scriptId: string,
  scope: DriveUploadScope = 'all'
): Promise<{ success: boolean; message: string; data: any }> {
  if (IS_DEMO_MODE) {
    triggerDemoBlockedAction('upload_drive', `Script: ${scriptId} (scope: ${scope})`)
  }
  const res = await fetch(`/api/drive/scripts/${encodeURIComponent(scriptId)}/upload`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scope }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `Failed to upload script ${scriptId} to Google Drive`)
  }
  return res.json()
}

export async function getDriveStatus(): Promise<{
  configured: boolean
  credentials_found: boolean
  credentials_file?: string
  root_folder_id: string
  root_folder_url: string
}> {
  if (IS_DEMO_MODE) return demoGetDriveStatus()
  const res = await fetch('/api/drive/status')
  if (!res.ok) {
    throw new Error('Failed to fetch Google Drive status')
  }
  return res.json()
}
