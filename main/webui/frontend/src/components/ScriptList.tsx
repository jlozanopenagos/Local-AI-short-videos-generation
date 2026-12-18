import React, { useState, useEffect, useCallback, useRef } from 'react'
import {
  RefreshCw,
  CheckSquare,
  Square,
  Image as ImageIcon,
  Mic,
  Film,
  Sparkles,
  ChevronLeft,
  ChevronRight,
  X,
  FileText,
  CloudUpload
} from 'lucide-react'
import type { ScriptSummary, ScriptFacets, StageState, JobStage } from '../types'
import { fetchScriptCatalog, createJob, refreshScriptCache, toggleScriptStage } from '../api'
import { isDemoModeBlockedError } from '../demo/config'

interface ScriptListProps {
  active: boolean
  readyCatalogRequest: number
  onSelectScript: (scriptId: string) => void
  onJobStarted: (jobId: string) => void
}

const formatVideoTypeLabel = (raw: string): string => {
  const clean = (raw || '').replace(/_/g, ' ').trim().toLowerCase()
  if (!clean) return 'Expression'
  return clean.charAt(0).toUpperCase() + clean.slice(1)
}

export const ScriptList: React.FC<ScriptListProps> = ({
  active,
  readyCatalogRequest,
  onSelectScript,
  onJobStarted,
}) => {
  const [loading, setLoading] = useState(false)
  const [scripts, setScripts] = useState<ScriptSummary[]>([])
  const [facets, setFacets] = useState<ScriptFacets | null>(null)

  // Filters & Pagination State
  const [searchInput, setSearchInput] = useState('')
  const [searchTerm, setSearchTerm] = useState('')
  const [selectedLang, setSelectedLang] = useState('all')
  const [selectedType, setSelectedType] = useState('all')
  const [stageFilter, setStageFilter] = useState(readyCatalogRequest ? 'ready_for_assembly' : 'all')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(24)
  const [totalCount, setTotalCount] = useState(0)
  const [totalPages, setTotalPages] = useState(1)

  // Multi-selection state
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
  const [batchActionLoading, setBatchActionLoading] = useState<string | null>(null)

  const searchInputRef = useRef<HTMLInputElement | null>(null)
  const requestSeqRef = useRef<number>(0)

  // 150ms debounce for searchInput -> searchTerm
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearchTerm((prev) => {
        if (prev !== searchInput) {
          setPage(1)
        }
        return searchInput
      })
    }, 150)
    return () => clearTimeout(timer)
  }, [searchInput])

  useEffect(() => {
    if (!readyCatalogRequest) return
    setSearchInput('')
    setSearchTerm('')
    setSelectedLang('all')
    setSelectedType('all')
    setStageFilter('ready_for_assembly')
    setPage(1)
  }, [readyCatalogRequest])

  // Global '/' shortcut to focus ID search bar
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (!active || document.querySelector('dialog[open]')) return
      if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey) return
      const focused = document.activeElement
      const tag = focused?.tagName?.toLowerCase()
      if (tag === 'input' || tag === 'textarea' || tag === 'select' || (focused as HTMLElement)?.isContentEditable) {
        return
      }
      e.preventDefault()
      searchInputRef.current?.focus()
      searchInputRef.current?.select()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [active])

  const loadData = useCallback(async () => {
    const reqId = ++requestSeqRef.current
    setLoading(true)
    try {
      const resp = await fetchScriptCatalog({
        page,
        pageSize,
        search: searchTerm,
        language: selectedLang,
        videoType: selectedType,
        stageFilter: stageFilter,
      })
      if (reqId !== requestSeqRef.current) return
      const rawList = Array.isArray(resp) ? resp : (resp?.items || [])
      const total = Array.isArray(resp) ? resp.length : (resp?.total ?? rawList.length)
      const pages = Array.isArray(resp) ? Math.max(1, Math.ceil(total / pageSize)) : (resp?.total_pages ?? 1)
      setScripts(rawList)
      setTotalCount(total)
      setTotalPages(pages)
      if (!Array.isArray(resp) && resp?.facets) setFacets(resp.facets)
    } catch (err) {
      if (reqId === requestSeqRef.current) {
        console.error('Failed to load script catalog:', err)
      }
    } finally {
      if (reqId === requestSeqRef.current) {
        setLoading(false)
      }
    }
  }, [page, pageSize, searchTerm, selectedLang, selectedType, stageFilter])

  useEffect(() => {
    if (active) void loadData()
  }, [active, loadData])

  const handleSearchChange = (val: string) => {
    setSearchInput(val)
  }

  const handleSearchKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && searchInput.trim()) {
      const target = searchInput.trim().toUpperCase()
      const exactMatch = scripts.find((s) => s.script_id.toUpperCase() === target)
      if (exactMatch) {
        onSelectScript(exactMatch.script_id)
      } else if (scripts.length === 1) {
        onSelectScript(scripts[0].script_id)
      }
    } else if (e.key === 'Escape' && searchInput) {
      setSearchInput('')
      setSearchTerm('')
      setPage(1)
    }
  }

  const handleRefresh = async () => {
    setLoading(true)
    try {
      await refreshScriptCache()
      await loadData()
    } catch (err) {
      if (isDemoModeBlockedError(err)) return
      console.error('Cache refresh failed:', err)
    } finally {
      setLoading(false)
    }
  }

  // Selection handlers
  const toggleSelect = (id: string, e?: React.MouseEvent) => {
    if (e) e.stopPropagation()
    setSelectedIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const toggleSelectPage = () => {
    const pageIds = scripts.map((s) => s.script_id)
    const allSelected = pageIds.every((id) => selectedIds.has(id))
    setSelectedIds((prev) => {
      const next = new Set(prev)
      if (allSelected) {
        pageIds.forEach((id) => next.delete(id))
      } else {
        pageIds.forEach((id) => next.add(id))
      }
      return next
    })
  }

  const clearSelection = () => {
    setSelectedIds(new Set())
  }

  // Trigger batch job
  const handleBatchRun = async (stage: JobStage) => {
    if (selectedIds.size === 0) return
    const ids = Array.from(selectedIds)
    setBatchActionLoading(stage)
    try {
      const job = await createJob(stage, ids, { force: false, ...(stage === 'assembly' ? { skip_existing: true } : {}) })
      clearSelection()
      onJobStarted(job.job_id)
    } catch (err) {
      if (isDemoModeBlockedError(err)) return
      alert(`Batch job failed: ${err instanceof Error ? err.message : String(err)}`)
    } finally {
      setBatchActionLoading(null)
    }
  }

  const handleToggleStage = async (
    scriptId: string,
    stageKey: 'scripts' | 'images' | 'voice' | 'thumbnails' | 'assembly',
    currentState: StageState | undefined,
    e: React.MouseEvent
  ) => {
    e.stopPropagation()

    const targetState: StageState = currentState === 'done' ? 'pending' : 'done'

    // Optimistically update local scripts state immediately
    setScripts((prev) =>
      prev.map((s) => {
        if (s.script_id === scriptId) {
          const nextStages = { ...s.stages, [stageKey]: targetState }
          return {
            ...s,
            stages: nextStages,
            has_images: nextStages.images === 'done',
            has_voice: nextStages.voice === 'done',
            has_thumbnail: nextStages.thumbnails === 'done',
            has_video: nextStages.assembly === 'done',
            is_ready_for_assembly:
              nextStages.voice === 'done' && nextStages.images === 'done' && nextStages.assembly !== 'done',
          }
        }
        return s
      })
    )

    try {
      await toggleScriptStage(scriptId, stageKey, targetState)
    } catch (err) {
      if (isDemoModeBlockedError(err)) {
        loadData()
        return
      }
      alert(`Could not toggle stage ${stageKey} for ${scriptId}: ${err instanceof Error ? err.message : String(err)}`)
      loadData()
    }
  }

  const renderClickableBadge = (
    scriptId: string,
    stageKey: 'scripts' | 'images' | 'voice' | 'thumbnails' | 'assembly',
    label: string,
    state?: StageState
  ) => {
    let cls = 'stage-missing'
    if (state === 'done') cls = 'stage-done'
    else if (state === 'pending') cls = 'stage-pending'

    return (
      <span
        key={label}
        className={`stage-badge ${cls}`}
        onClick={(e) => handleToggleStage(scriptId, stageKey, state, e)}
        title={`${label}: ${state || 'missing'} — Click to set ${state === 'done' ? 'PENDING (redo)' : 'DONE'}`}
      >
        {label}
      </span>
    )
  }

  const isPageAllSelected = scripts.length > 0 && scripts.every((s) => selectedIds.has(s.script_id))

  return (
    <section className="card" style={{ position: 'relative' }} aria-label="script catalog">
      {/* Title & Actions */}
      <div className="card-title">
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <span>script catalog ({totalCount.toLocaleString()} total)</span>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <button className="btn btn-outline btn-sm" onClick={handleRefresh} disabled={loading} title="re-scan state files">
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            <span>refresh index</span>
          </button>
        </div>
      </div>

      {/* Dynamic Filter Toolbar */}
      <div className="toolbar">
        <div style={{ position: 'relative', flex: 1, minWidth: '220px', display: 'flex' }}>
          <input
            ref={searchInputRef}
            type="text"
            className="search-input"
            style={{ width: '100%', paddingRight: '52px' }}
            placeholder="search by ID (e.g. EE01), topic, title, or scenario..."
            value={searchInput}
            onChange={(e) => handleSearchChange(e.target.value)}
            onKeyDown={handleSearchKeyDown}
            aria-label="search scripts by ID, topic, or title"
          />
          {searchInput ? (
            <button
              type="button"
              onClick={() => {
                setSearchInput('')
                setSearchTerm('')
                setPage(1)
                searchInputRef.current?.focus()
              }}
              style={{
                position: 'absolute',
                right: '10px',
                top: '50%',
                transform: 'translateY(-50%)',
                background: 'transparent',
                border: 'none',
                color: 'var(--text-muted)',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
              }}
              title="clear search"
            >
              <X size={14} />
            </button>
          ) : (
            <span className="search-kbd-hint">/</span>
          )}
        </div>

        {/* Dynamic Languages */}
        <select
          className="select-filter"
          value={selectedLang}
          onChange={(e) => {
            setSelectedLang(e.target.value)
            setPage(1)
          }}
          aria-label="filter by language"
        >
          <option value="all">all languages ({facets?.total ?? totalCount})</option>
          {(facets?.languages || []).map((l) => (
            <option key={l.name} value={l.name}>
              {l.name} ({l.count})
            </option>
          ))}
        </select>

        {/* Dynamic Video Types */}
        <select
          className="select-filter"
          value={selectedType}
          onChange={(e) => {
            setSelectedType(e.target.value)
            setPage(1)
          }}
          aria-label="filter by video format"
        >
          <option value="all">all formats</option>
          {(facets?.types || []).map((t) => (
            <option key={t.name} value={t.name}>
              {formatVideoTypeLabel(t.name).toLowerCase()} ({t.count})
            </option>
          ))}
        </select>

        {/* Pipeline Stage Status Filter */}
        <select
          className="select-filter"
          value={stageFilter}
          onChange={(e) => {
            setStageFilter(e.target.value)
            setPage(1)
          }}
          aria-label="filter by pipeline stage status"
        >
          <option value="all">all statuses</option>
          <option value="missing_voice">
            missing voice ({facets?.stage_counts?.missing_voice ?? 0})
          </option>
          <option value="missing_images">
            missing images ({facets?.stage_counts?.missing_images ?? 0})
          </option>
          <option value="ready_for_assembly">
            ready for assembly ({facets?.stage_counts?.ready_for_assembly ?? 0})
          </option>
          <option value="complete">
            complete ({facets?.stage_counts?.complete ?? 0})
          </option>
        </select>

        {/* Select All on Page Button */}
        <button className="btn btn-outline btn-sm" onClick={toggleSelectPage}>
          {isPageAllSelected ? <CheckSquare size={14} /> : <Square size={14} />}
          <span>{isPageAllSelected ? 'deselect page' : 'select page'}</span>
        </button>
      </div>

      {/* Main Content: Dense Table */}
      {loading && scripts.length === 0 ? (
        <div style={{ textAlign: 'center', padding: '60px', color: 'var(--text-muted)' }}>
          <RefreshCw size={24} className="animate-spin" style={{ margin: '0 auto 12px auto' }} />
          <div>scanning script library...</div>
        </div>
      ) : scripts.length === 0 ? (
        <div style={{ textAlign: 'center', padding: '60px', color: 'var(--text-muted)' }}>
          no scripts matching current filters. try adjusting your search or filters.
        </div>
      ) : (
        /* Dense Table View */
        <div style={{ overflowX: 'auto' }}>
          <table className="scripts-table">
            <thead>
              <tr>
                <th style={{ width: '40px' }}>
                  <input
                    type="checkbox"
                    checked={isPageAllSelected}
                    onChange={toggleSelectPage}
                    style={{ cursor: 'pointer' }}
                    aria-label="select all scripts on this page"
                  />
                </th>
                <th>ID</th>
                <th>topic / title</th>
                <th>language / format</th>
                <th>character</th>
                <th>pipeline stages</th>
                <th>action</th>
              </tr>
            </thead>
            <tbody>
              {scripts.map((s) => {
                const isSelected = selectedIds.has(s.script_id)
                const stages = s.stages || ({} as any)
                return (
                  <tr
                    key={s.script_id}
                    onClick={() => onSelectScript(s.script_id)}
                    style={{ background: isSelected ? 'var(--accent-subtle)' : undefined }}
                  >
                    <td onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={() => toggleSelect(s.script_id)}
                        style={{ cursor: 'pointer' }}
                        aria-label={`Select script ${s.script_id}`}
                      />
                    </td>
                    <td>
                      <strong className="icon-sand" style={{ fontFamily: 'var(--font-mono)' }}>{s.script_id}</strong>
                    </td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{s.title || s.topic}</div>
                      {s.lexical_field && (
                        <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>{s.lexical_field}</div>
                      )}
                    </td>
                    <td>
                      <span style={{ textTransform: 'capitalize' }}>{s.language}</span> /{' '}
                      <span className="brand-badge badge-sand" style={{ fontSize: '10.5px' }}>
                        {formatVideoTypeLabel(s.type)}
                      </span>
                    </td>
                    <td>
                      <span style={{ textTransform: 'capitalize' }}>{s.character?.gender || 'Default'}</span>
                    </td>
                    <td>
                      <div className="stage-badges">
                        {renderClickableBadge(s.script_id, 'scripts', 'Script', stages.scripts)}
                        {renderClickableBadge(s.script_id, 'images', 'Images', stages.images)}
                        {renderClickableBadge(s.script_id, 'voice', 'Voice', stages.voice)}
                        {renderClickableBadge(s.script_id, 'thumbnails', 'Thumbnail', stages.thumbnails)}
                        {renderClickableBadge(s.script_id, 'assembly', 'Video', stages.assembly)}
                        {stages.drive === 'done' && (
                          <span
                            className="stage-badge stage-done"
                            title="uploaded to google drive"
                            style={{ borderColor: '#10b981', color: '#10b981' }}
                          >
                            drive ✓
                          </span>
                        )}
                      </div>
                    </td>
                    <td>
                      <button
                        className="btn btn-outline btn-sm"
                        onClick={(e) => {
                          e.stopPropagation()
                          onSelectScript(s.script_id)
                        }}
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination Footer Bar */}
      <div className="pagination-bar">
        <div style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
          Showing {Math.min((page - 1) * pageSize + 1, totalCount)}–{Math.min(page * pageSize, totalCount)} of{' '}
          {totalCount.toLocaleString()} scripts
        </div>

        <div className="pagination-controls">
          <select
            className="select-filter"
            style={{ padding: '4px 8px', fontSize: '12px' }}
            value={pageSize}
            onChange={(e) => {
              setPageSize(Number(e.target.value))
              setPage(1)
            }}
          >
            <option value={12}>12 per page</option>
            <option value={24}>24 per page</option>
            <option value={48}>48 per page</option>
            <option value={96}>96 per page</option>
          </select>

          <button
            className="page-btn"
            disabled={page <= 1}
            onClick={() => setPage(1)}
            title="First page"
          >
            «
          </button>
          <button
            className="page-btn"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            title="Previous page"
          >
            <ChevronLeft size={16} />
          </button>

          <span style={{ padding: '0 8px', fontSize: '13px', fontWeight: 600 }}>
            Page {page} of {totalPages}
          </span>

          <button
            className="page-btn"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            title="Next page"
          >
            <ChevronRight size={16} />
          </button>
          <button
            className="page-btn"
            disabled={page >= totalPages}
            onClick={() => setPage(totalPages)}
            title="Last page"
          >
            »
          </button>
        </div>
      </div>

      {/* Floating Bottom Batch Action Bar */}
      {selectedIds.size > 0 && (
        <div className="floating-batch-bar">
          <div className="batch-counter">
            {selectedIds.size} script{selectedIds.size > 1 ? 's' : ''} selected
          </div>

          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              className="btn btn-outline btn-sm"
              disabled={batchActionLoading !== null}
              onClick={() => handleBatchRun('scripts')}
              title="generate or redo scripts for selected items"
            >
              <FileText size={13} />
              <span>script</span>
            </button>

            <button
              className="btn btn-outline btn-sm"
              disabled={batchActionLoading !== null}
              onClick={() => handleBatchRun('voice')}
              title="generate voiceovers for selected scripts"
            >
              <Mic size={13} />
              <span>voice</span>
            </button>

            <button
              className="btn btn-outline btn-sm"
              disabled={batchActionLoading !== null}
              onClick={() => handleBatchRun('images')}
              title="generate scene images for selected scripts"
            >
              <ImageIcon size={13} />
              <span>images</span>
            </button>

            <button
              className="btn btn-outline btn-sm"
              disabled={batchActionLoading !== null}
              onClick={() => handleBatchRun('thumbnails')}
              title="generate thumbnails for selected scripts"
            >
              <Sparkles size={13} />
              <span>thumbnails</span>
            </button>

            <button
              className="btn btn-primary btn-sm"
              disabled={batchActionLoading !== null}
              onClick={() => handleBatchRun('assembly')}
              title="assemble final short videos for selected scripts"
            >
              <Film size={13} />
              <span>assemble video</span>
            </button>

            <button
              className="btn btn-sm"
              disabled={batchActionLoading !== null}
              onClick={() => handleBatchRun('drive_upload')}
              title="upload completed videos and thumbnails to google drive"
              style={{
                background: 'linear-gradient(135deg, #10b981 0%, #059669 100%)',
                color: '#ffffff',
                border: 'none',
                fontWeight: 600,
                display: 'inline-flex',
                alignItems: 'center',
                gap: '5px',
              }}
            >
              <CloudUpload size={13} />
              <span>upload to drive</span>
            </button>
          </div>

          <button
            className="btn btn-outline btn-sm"
            onClick={clearSelection}
            title="clear selection"
            style={{ padding: '4px 6px' }}
          >
            <X size={14} />
          </button>
        </div>
      )}
    </section>
  )
}
