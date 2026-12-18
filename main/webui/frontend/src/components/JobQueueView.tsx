import React from 'react'
import { Terminal, RefreshCw, XCircle, CheckCircle, Clock, AlertTriangle, Ban } from 'lucide-react'
import type { Job, JobStatus } from '../types'
import { cancelJob } from '../api'
import { IS_DEMO_MODE, isDemoModeBlockedError } from '../demo/config'

interface JobQueueViewProps {
  jobs: Job[]
  updatedAt: Date | null
  loadFailed: boolean
  selectedJobId: string | null
  onSelectJob: (jobId: string) => void
  onRefresh: () => void
  onCancelJob?: (jobId: string) => void
}

export const JobQueueView: React.FC<JobQueueViewProps> = ({
  jobs,
  updatedAt,
  loadFailed,
  selectedJobId,
  onSelectJob,
  onRefresh,
  onCancelJob,
}) => {
  const [cancelError, setCancelError] = React.useState<string | null>(null)
  const [cancelling, setCancelling] = React.useState<string | null>(null)
  const [liveLogs, setLiveLogs] = React.useState<string[]>([])
  const terminalRef = React.useRef<HTMLDivElement>(null)

  const activeJob =
    jobs.find((j) => j.job_id === selectedJobId) ||
    jobs.find((j) => j.status === 'running') ||
    jobs[0] ||
    null

  // Connect WebSocket to active job
  React.useEffect(() => {
    if (!activeJob) {
      setLiveLogs([])
      return
    }

    let cancelled = false
    setLiveLogs(activeJob.logs || [])

    if (IS_DEMO_MODE) {
      return () => {
        cancelled = true
      }
    }

    const wsProto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${wsProto}//${window.location.host}/ws/jobs/${activeJob.job_id}`
    let ws: WebSocket | null = null

    try {
      ws = new WebSocket(wsUrl)
      ws.onmessage = (event) => {
        if (cancelled) return
        try {
          const data = JSON.parse(event.data)
          if (data.type === 'job_log' && data.log) {
            setLiveLogs((prev) => [...prev, data.log])
          } else if (data.type === 'job_snapshot' && data.job) {
            setLiveLogs(data.job.logs || [])
          } else if (
            data.type === 'job_cancelled' ||
            data.type === 'job_completed' ||
            data.type === 'job_failed'
          ) {
            onRefresh()
          }
        } catch {
          // ignore keep-alive
        }
      }
    } catch {
      // fallback
    }

    return () => {
      cancelled = true
      if (ws) ws.close()
    }
  }, [activeJob?.job_id])

  // Keep liveLogs synced if polling brings newer logs for the currently selected job
  React.useEffect(() => {
    if (!activeJob?.logs) return
    setLiveLogs((prev) => (activeJob.logs.length > prev.length ? activeJob.logs : prev))
  }, [activeJob?.job_id, activeJob?.logs])

  // Auto-scroll terminal
  React.useEffect(() => {
    if (terminalRef.current) {
      terminalRef.current.scrollTop = terminalRef.current.scrollHeight
    }
  }, [liveLogs])

  const handleCancel = async (jobId: string) => {
    setCancelError(null)
    setCancelling(jobId)
    const timeStr = new Date().toLocaleTimeString()
    setLiveLogs((prev) => [
      ...prev,
      `[${timeStr}] Cancellation requested by user. Terminating active tasks...`,
    ])
    try {
      await cancelJob(jobId)
      onCancelJob?.(jobId)
      onRefresh()
    } catch (err) {
      if (isDemoModeBlockedError(err)) {
        setLiveLogs(jobs.find((j) => j.job_id === jobId)?.logs || [])
        return
      }
      setCancelError(`Could not cancel job #${jobId}: ${err instanceof Error ? err.message : String(err)}. Try again.`)
    } finally {
      setCancelling(null)
    }
  }

  const renderStatusBadge = (status: JobStatus) => {
    switch (status) {
      case 'completed':
        return (
          <span className="stage-badge stage-done" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
            <CheckCircle size={12} /> completed
          </span>
        )
      case 'running':
        return (
          <span className="stage-badge stage-pending" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
            <RefreshCw size={12} className="animate-spin" /> running
          </span>
        )
      case 'queued':
        return (
          <span className="stage-badge stage-missing" style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
            <Clock size={12} /> queued
          </span>
        )
      case 'cancelled':
        return (
          <span className="stage-badge stage-missing" style={{ color: 'var(--danger)', borderColor: 'var(--danger)', display: 'flex', alignItems: 'center', gap: '4px' }}>
            <Ban size={12} /> cancelled
          </span>
        )
      case 'failed':
      default:
        return (
          <span className="stage-badge" style={{ background: 'var(--danger-bg)', color: 'var(--danger)', borderColor: 'var(--danger)', display: 'flex', alignItems: 'center', gap: '4px' }}>
            <AlertTriangle size={12} /> failed
          </span>
        )
    }
  }

  return (
    <section className="job-workspace" aria-label="job queue and worker console">
      {/* Jobs List */}
      <div className="card">
        <div className="card-title">
          <span>job queue ({jobs.length})</span>
          <button className="btn btn-outline btn-sm" onClick={onRefresh}>
            <RefreshCw size={13} />
            <span>{loadFailed ? 'Retry' : 'Refresh'}</span>
          </button>
        </div>

        {loadFailed && <p role="status">{updatedAt ? `Could not refresh jobs. Last updated at ${updatedAt.toLocaleTimeString()}.` : 'Could not load jobs. Select Retry to reconnect.'}</p>}
        {cancelError && <p role="alert">{cancelError}</p>}
        {!loadFailed && jobs.length === 0 && (
          <p role="status">{updatedAt ? 'No jobs yet. Open the Script Catalog to start a job.' : 'Loading jobs…'}</p>
        )}
        {jobs.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            {jobs.map((job) => {
              const isSelected = activeJob?.job_id === job.job_id
              const canCancel = job.status === 'queued' || job.status === 'running'

              return (
                <div
                  key={job.job_id}
                  data-job-id={job.job_id}
                  onClick={() => onSelectJob(job.job_id)}
                  style={{
                    background: isSelected ? 'var(--accent-subtle)' : 'var(--bg-input)',
                    border: `1px solid ${isSelected ? 'var(--border-focus)' : 'var(--border)'}`,
                    borderRadius: '8px',
                    padding: '12px',
                    cursor: 'pointer',
                  }}
                >
                  <div className="studio-section-heading" style={{ marginBottom: '8px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                      <strong style={{ fontSize: '14px', color: 'var(--text-main)' }}>
                        #{job.job_id} — {job.stage.toLowerCase()}
                      </strong>
                      {job.options?.scene ? (
                        <span className="brand-badge" style={{ fontSize: '10.5px' }}>
                          scene: {String(job.options.scene).replace(/_/g, ' ')}
                        </span>
                      ) : null}
                    </div>
                    {renderStatusBadge(job.status)}
                    <button
                      className="btn btn-outline btn-sm"
                      type="button"
                      aria-label={`View logs for job ${job.job_id}`}
                      aria-pressed={isSelected}
                      onClick={(e) => {
                        e.stopPropagation()
                        onSelectJob(job.job_id)
                      }}
                    >
                      View logs
                    </button>
                  </div>

                  <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginBottom: '8px' }}>
                    scripts: {job.script_ids.join(', ')}
                  </div>

                  {/* Progress Bar */}
                  {job.status === 'failed' && (
                    <p>{job.error || 'Job failed. View logs for details before queueing another run.'}</p>
                  )}
                  {job.progress && job.progress.total > 0 && (
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', color: 'var(--text-muted)', marginBottom: '2px' }}>
                        <span>progress:</span>
                        <span>{job.progress.current} / {job.progress.total}</span>
                      </div>
                      <div className="vram-bar">
                        <div
                          className="vram-fill"
                          style={{
                            width: `${Math.round((job.progress.current / job.progress.total) * 100)}%`,
                            backgroundColor: job.status === 'failed' ? 'var(--danger)' : 'var(--accent)',
                          }}
                        />
                      </div>
                    </div>
                  )}

                  {canCancel && (
                    <div style={{ marginTop: '10px', textAlign: 'right' }}>
                      <button
                        className="btn btn-danger btn-sm"
                        disabled={cancelling === job.job_id}
                        onClick={(e) => {
                          e.stopPropagation()
                          handleCancel(job.job_id)
                        }}
                      >
                        <XCircle size={12} />
                        <span>cancel</span>
                      </button>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* Live Terminal Console */}
      <div className="card">
        <div className="card-title">
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Terminal size={18} className="icon-accent" />
            <span>
              live worker console {activeJob ? `(#${activeJob.job_id} · ${activeJob.stage.toLowerCase()}${activeJob.options?.scene ? ` · scene: ${String(activeJob.options.scene).replace(/_/g, ' ')}` : ''})` : ''}
            </span>
          </div>
        </div>

        <div className="terminal-window" ref={terminalRef}>
          {liveLogs.length === 0 ? (
            <div style={{ color: 'var(--terminal-muted)', fontStyle: 'italic' }}>
              Worker standby. Live task logs will stream here automatically.
            </div>
          ) : (
            liveLogs.map((line, idx) => {
              const isErr = line.includes('ERROR') || line.includes('FAILED') || line.includes('EXCEPTION')
              return (
                <div key={idx} className={`terminal-line ${isErr ? 'error' : ''}`}>
                  {line}
                </div>
              )
            })
          )}
        </div>
      </div>
    </section>
  )
}

