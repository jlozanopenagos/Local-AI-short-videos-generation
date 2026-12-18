import type {
  ElevenLabsModelId,
  ElevenLabsStatus,
  Job,
  ScriptCatalogResponse,
  ScriptDetail,
  ScriptFacets,
  ScriptSummary,
  SheetsSyncStatus,
  SystemStatus,
  ValidateIdsResponse,
  VisualAssetsResponse,
  VoiceCreditEstimateResponse,
  VoiceProvider,
} from '../types'
import type { CatalogQueryOptions } from '../api'

interface DemoSnapshotPayload {
  generated_at: string
  demo_ids: string[]
  showcase_video_ids: string[]
  system: SystemStatus
  scripts: ScriptSummary[]
  details_by_id: Record<string, ScriptDetail>
  visual_assets_by_id: Record<string, any>
  voice_char_counts: Record<string, number>
  jobs: Job[]
  sheets_sync: SheetsSyncStatus
  elevenlabs_status: ElevenLabsStatus
  gemini_status: { configured: boolean; model: string }
  drive_status: {
    configured: boolean
    credentials_found: boolean
    credentials_file?: string
    root_folder_id: string
    root_folder_url: string
  }
}

let snapshotPromise: Promise<DemoSnapshotPayload> | null = null

async function loadDemoSnapshot(): Promise<DemoSnapshotPayload> {
  if (!snapshotPromise) {
    const baseUrl = import.meta.env.BASE_URL || '/'
    const dataUrl = `${baseUrl.replace(/\/+$/, '')}/demo/demo_data.json`
    snapshotPromise = fetch(dataUrl).then((res) => {
      if (!res.ok) {
        throw new Error(`Failed to load portfolio demo snapshot (${res.status})`)
      }
      return res.json() as Promise<DemoSnapshotPayload>
    })
  }
  return snapshotPromise
}

function buildFacets(scripts: ScriptSummary[]): ScriptFacets {
  const langCounts: Record<string, number> = {}
  const typeCounts: Record<string, number> = {}
  let missingVoice = 0
  let missingImages = 0
  let readyForAssembly = 0
  let complete = 0

  for (const s of scripts) {
    const l = (s.language || 'unknown').toLowerCase()
    const t = (s.video_type || s.type || 'expression').toLowerCase()
    langCounts[l] = (langCounts[l] || 0) + 1
    typeCounts[t] = (typeCounts[t] || 0) + 1
    if (!s.has_voice) missingVoice += 1
    if (!s.has_images) missingImages += 1
    if (s.is_ready_for_assembly) readyForAssembly += 1
    if (s.has_voice && s.has_images && s.has_video) complete += 1
  }

  return {
    total: scripts.length,
    languages: Object.entries(langCounts)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([name, count]) => ({ name, count })),
    types: Object.entries(typeCounts)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([name, count]) => ({ name, count })),
    stage_counts: {
      all: scripts.length,
      missing_voice: missingVoice,
      missing_images: missingImages,
      ready_for_assembly: readyForAssembly,
      complete,
    },
  }
}

export async function demoFetchSystemStatus(): Promise<SystemStatus> {
  const snap = await loadDemoSnapshot()
  return snap.system
}

export async function demoFetchScripts(): Promise<ScriptSummary[]> {
  const snap = await loadDemoSnapshot()
  return snap.scripts
}

export async function demoFetchFacets(): Promise<ScriptFacets> {
  const snap = await loadDemoSnapshot()
  return buildFacets(snap.scripts)
}

export async function demoFetchScriptCatalog(
  options: CatalogQueryOptions = {}
): Promise<ScriptCatalogResponse> {
  const snap = await loadDemoSnapshot()
  const facets = buildFacets(snap.scripts)
  const search = (options.search || '').trim().toLowerCase()
  const lang = (options.language || 'all').toLowerCase()
  const vtype = (options.videoType || 'all').toLowerCase()
  const stage = (options.stageFilter || 'all').toLowerCase()

  const filtered = snap.scripts.filter((s) => {
    if (lang !== 'all' && s.language.toLowerCase() !== lang) return false
    if (vtype !== 'all' && (s.video_type || s.type).toLowerCase() !== vtype) return false
    if (stage === 'missing_voice' && s.has_voice) return false
    if (stage === 'missing_images' && s.has_images) return false
    if (stage === 'ready_for_assembly' && !s.is_ready_for_assembly) return false
    if (stage === 'complete' && !(s.has_voice && s.has_images && s.has_video)) return false
    if (search) {
      const hay = `${s.id} ${s.topic} ${s.title || ''} ${s.language} ${s.type}`.toLowerCase()
      if (!hay.includes(search)) return false
    }
    return true
  })

  const pageSize = Math.max(1, options.pageSize || 24)
  const page = Math.max(1, options.page || 1)
  const total = filtered.length
  const totalPages = Math.max(1, Math.ceil(total / pageSize))
  const start = (page - 1) * pageSize
  const items = filtered.slice(start, start + pageSize)

  return {
    items,
    total,
    page,
    page_size: pageSize,
    total_pages: totalPages,
    facets,
  }
}

export async function demoFetchScriptDetail(scriptId: string): Promise<ScriptDetail> {
  const snap = await loadDemoSnapshot()
  const cid = scriptId.trim().toUpperCase()
  const detail = snap.details_by_id[cid]
  if (!detail) {
    throw new Error(`Script '${scriptId}' is not included in this 16-script portfolio demo snapshot.`)
  }
  return detail
}

export async function demoFetchJobs(): Promise<Job[]> {
  const snap = await loadDemoSnapshot()
  return snap.jobs
}

export async function demoFetchJob(jobId: string): Promise<Job> {
  const snap = await loadDemoSnapshot()
  const found = snap.jobs.find((j) => j.job_id === jobId)
  if (!found) throw new Error(`Demo job '${jobId}' not found`)
  return found
}

export async function demoFetchGeminiStatus(): Promise<{ configured: boolean; model: string }> {
  const snap = await loadDemoSnapshot()
  return snap.gemini_status
}

export async function demoFetchElevenLabsStatus(): Promise<ElevenLabsStatus> {
  const snap = await loadDemoSnapshot()
  return snap.elevenlabs_status
}

export async function demoEstimateVoiceCredits(
  scriptIds: string[],
  voiceProvider: VoiceProvider = 'auto',
  elevenlabsModel: ElevenLabsModelId = 'eleven_v3'
): Promise<VoiceCreditEstimateResponse> {
  const snap = await loadDemoSnapshot()
  const mult = elevenlabsModel === 'eleven_flash_v2_5' ? 0.5 : 1.0
  const items: VoiceCreditEstimateResponse['items'] = []
  let total = 0
  let elevenlabsCount = 0
  let localCount = 0

  for (const raw of scriptIds) {
    const cid = raw.trim().toUpperCase().replace(/^SCRIPT_/, '').replace(/\.JSON$/, '')
    const detail = snap.details_by_id[cid]
    if (!detail) continue
    const vtype = (detail.video_type || detail.type || 'expression').toLowerCase()
    const useElevenLabs =
      voiceProvider === 'elevenlabs' ||
      (voiceProvider === 'auto' && vtype !== 'game')
    const baseChars = snap.voice_char_counts[cid] ?? 800
    const credits = useElevenLabs ? Math.round(baseChars * mult) : 0
    if (useElevenLabs) {
      elevenlabsCount += 1
      total += credits
    } else {
      localCount += 1
    }
    items.push({
      id: cid,
      video_type: vtype,
      provider: useElevenLabs ? 'elevenlabs' : 'local',
      estimated_credits: credits,
    })
  }

  return {
    model_id: elevenlabsModel,
    voice_provider: voiceProvider,
    total_estimated_credits: total,
    elevenlabs_count: elevenlabsCount,
    local_count: localCount,
    items,
  }
}

export async function demoFetchSheetsSyncStatus(): Promise<SheetsSyncStatus> {
  const snap = await loadDemoSnapshot()
  return snap.sheets_sync
}

export async function demoValidateScriptIds(scriptIds: string[]): Promise<ValidateIdsResponse> {
  const snap = await loadDemoSnapshot()
  const seen = new Set<string>()
  const items: ValidateIdsResponse['items'] = []
  let validCount = 0
  let invalidCount = 0

  for (const raw of scriptIds) {
    const cid = raw.trim().toUpperCase().replace(/^SCRIPT_/, '').replace(/\.JSON$/, '')
    if (!cid || seen.has(cid)) continue
    seen.add(cid)
    const detail = snap.details_by_id[cid]
    if (detail) {
      validCount += 1
      items.push({
        id: cid,
        exists: true,
        language: detail.language,
        type: detail.type,
        stages: detail.stages,
        has_video: detail.has_video,
        has_thumbnail: detail.has_thumbnail,
        can_upload_drive: detail.has_video && detail.has_thumbnail,
        assembly_prerequisites: detail.assembly_prerequisites,
        drive_uploaded: detail.stages?.drive === 'done',
      })
    } else {
      invalidCount += 1
      items.push({
        id: cid,
        exists: false,
        language: null,
        type: null,
        stages: {},
        has_video: false,
        has_thumbnail: false,
        can_upload_drive: false,
        drive_uploaded: false,
      })
    }
  }

  return {
    items,
    valid_count: validCount,
    invalid_count: invalidCount,
    total: items.length,
  }
}

export async function demoFetchBatchVisualAssets(scriptIds: string[]): Promise<VisualAssetsResponse> {
  const snap = await loadDemoSnapshot()
  const seen = new Set<string>()
  const items: VisualAssetsResponse['items'] = []

  for (const raw of scriptIds) {
    const cid = raw.trim().toUpperCase().replace(/^SCRIPT_/, '').replace(/\.JSON$/, '')
    if (!cid || seen.has(cid)) continue
    seen.add(cid)
    const entry = snap.visual_assets_by_id[cid]
    if (entry) {
      items.push(entry)
    } else {
      items.push({
        id: cid,
        exists: false,
        language: null,
        type: null,
        thumbnail_path: null,
        thumbnail_mtime: null,
        scenes: [],
      })
    }
  }

  return { items, total: items.length }
}

export async function demoGetDriveStatus() {
  const snap = await loadDemoSnapshot()
  return snap.drive_status
}

export function demoGetMediaUrl(
  pathOrFilename?: string | null,
  cacheBuster?: number | string | null
): string {
  if (!pathOrFilename) return ''
  let url = pathOrFilename
  if (!url.startsWith('http://') && !url.startsWith('https://')) {
    const baseUrl = (import.meta.env.BASE_URL || '/').replace(/\/+$/, '')
    const cleanRel = url.replace(/^\/+/, '')
    url = `${baseUrl}/${cleanRel}`
  }
  if (cacheBuster !== undefined && cacheBuster !== null && cacheBuster !== '') {
    url += `${url.includes('?') ? '&' : '?'}v=${encodeURIComponent(String(cacheBuster))}`
  }
  return url
}
