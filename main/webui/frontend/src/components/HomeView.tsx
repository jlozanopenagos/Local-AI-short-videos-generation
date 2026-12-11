import { useEffect, useState } from 'react'
import { ArrowRight, FileSpreadsheet, Film, Layers, LayoutGrid } from 'lucide-react'
import type { ActiveTab, Job, ScriptFacets, ScriptSummary } from '../types'
import { fetchFacets, fetchScriptCatalog } from '../api'

interface HomeViewProps {
  jobs: Job[]
  jobsUpdatedAt: Date | null
  jobsError: boolean
  onRefreshJobs: () => void
  onNavigate: (tab: ActiveTab) => void
  onOpenReadyCatalog: () => void
  onOpenJob: (jobId: string) => void
  onSelectScript: (scriptId: string) => void
}

export function HomeView({
  jobs, jobsUpdatedAt, jobsError, onRefreshJobs, onNavigate, onOpenReadyCatalog, onOpenJob, onSelectScript,
}: HomeViewProps) {
  const [ready, setReady] = useState<{ items: ScriptSummary[]; total: number; updatedAt: Date } | null>(null)
  const [facets, setFacets] = useState<ScriptFacets | null>(null)
  const [request, setRequest] = useState(0)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let current = true
    setLoading(true)
    fetchFacets().then((data) => { if (current) setFacets(data) }).catch(() => { if (current) setFacets(null) })
    fetchScriptCatalog({ pageSize: 3, stageFilter: 'ready_for_assembly' })
      .then(({ items, total }) => {
        if (!current) return
        setReady({ items, total, updatedAt: new Date() })
        setFailed(false)
      })
      .catch(() => { if (current) setFailed(true) })
      .finally(() => { if (current) setLoading(false) })
    return () => { current = false }
  }, [request])

  const activeJobs = jobs.filter(({ status }) => status === 'queued' || status === 'running')
  const runningJobs = activeJobs.filter(({ status }) => status === 'running')
  const recentFailure = jobs.filter(({ status }) => status === 'failed')
    .reduce<Job | undefined>((latest, job) =>
      !latest || (job.finished_at ?? job.created_at) > (latest.finished_at ?? latest.created_at) ? job : latest, undefined)
  const attentionJobs = [...runningJobs, ...activeJobs.filter(({ status }) => status === 'queued')].slice(0, 2)
  if (recentFailure) attentionJobs.push(recentFailure)

  return (
    <section className="home-container" aria-labelledby="studio-heading">
      <header className="studio-overview">
        <div>
          <h1 id="studio-heading">Shorts Studio</h1>
          <p>Produce and assemble multilingual language-learning shorts.</p>
          <button className="btn btn-primary" onClick={() => onNavigate('dashboard')}>
            Open Script Catalog <ArrowRight size={16} aria-hidden="true" />
          </button>
        </div>
        <dl className="studio-counts">
          <div><dt>Scripts indexed</dt><dd>{facets?.total.toLocaleString() ?? '—'}</dd></div>
          <div><dt>Completed shorts</dt><dd>{facets?.stage_counts.complete.toLocaleString() ?? '—'}</dd></div>
          <div><dt>Ready to assemble</dt><dd>{!failed && ready ? ready.total.toLocaleString() : '—'}</dd></div>
        </dl>
      </header>

      <div className="studio-work">
        <section className="studio-assembly" aria-labelledby="assembly-heading">
          <div className="studio-section-heading">
            <h2 id="assembly-heading"><Film size={20} aria-hidden="true" /> Ready for assembly{ready ? ` (${ready.total})` : ''}</h2>
            <button className="btn btn-outline btn-sm" onClick={onOpenReadyCatalog}>
              View all ready scripts <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>
          {loading && <p role="status">Checking assembly readiness…</p>}
          {!loading && failed && (
            <div className="studio-section-heading">
              <p role="status">{ready ? `Could not refresh readiness. Last checked at ${ready.updatedAt.toLocaleTimeString()}.` : 'Could not load scripts ready for assembly.'}</p>
              <button className="btn btn-outline btn-sm" onClick={() => setRequest((value) => value + 1)}>Retry</button>
            </div>
          )}
          {ready?.items.length === 0 && !failed && !loading && (
            <div className="studio-idle">
              <p>No scripts are waiting for assembly.</p>
              <button className="btn btn-outline btn-sm" onClick={() => onNavigate('bingo')}>Find missing assets</button>
            </div>
          )}
          {ready && ready.items.length > 0 && (
            <ul className="studio-ready-list">
              {ready.items.map((script) => (
                <li key={script.script_id}>
                  <button type="button" className="studio-script" onClick={() => onSelectScript(script.script_id)}>
                    <span>
                      <strong>{script.title || script.topic || script.script_id}</strong>
                      <small>{script.language} · {script.type.replace(/_/g, ' ')} · {script.script_id}</small>
                    </span>
                    <ArrowRight size={18} aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="studio-queue" aria-labelledby="studio-queue-heading">
          <div className="studio-section-heading">
            <h2 id="studio-queue-heading">Production queue</h2>
            <button className="btn btn-outline btn-sm" onClick={() => onNavigate('jobs')}>Open queue</button>
          </div>
          {jobsError && (
            <div className="studio-idle">
              <p role="status">{jobsUpdatedAt ? `Could not refresh jobs. Last updated at ${jobsUpdatedAt.toLocaleTimeString()}.` : 'Could not load jobs.'}</p>
              <button className="btn btn-outline btn-sm" onClick={onRefreshJobs}>Retry</button>
            </div>
          )}
          {!jobsUpdatedAt && !jobsError && <p role="status">Loading jobs…</p>}
          {jobsUpdatedAt && !jobsError && (
            <p>{activeJobs.length ? `${runningJobs.length} running · ${activeJobs.length - runningJobs.length} queued` : 'No jobs running or queued.'}</p>
          )}
          {attentionJobs.length > 0 && (
            <ul className="studio-job-list">
              {attentionJobs.map((job) => (
                <li key={job.job_id}>
                  <div>
                    <strong>{job.stage.replace(/_/g, ' ')} · <span className={job.status === 'failed' ? 'studio-job-failed' : undefined}>{job.status}</span></strong>
                    <small>{job.script_ids.length === 1 ? job.script_ids[0] : `${job.script_ids.length} scripts`} · Job #{job.job_id}</small>
                  </div>
                  <button className="btn btn-outline btn-sm" aria-label={`View logs for job ${job.job_id}`}
                    onClick={() => onOpenJob(job.job_id)}>View logs</button>
                  {job.status === 'running' && job.progress?.total > 0 && (
                    <div className="studio-job-progress">
                      <progress aria-label={`Progress for job ${job.job_id}`} value={job.progress.current} max={job.progress.total} />
                      <small>{job.progress.current} / {job.progress.total}</small>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <section className="studio-shortcuts" aria-labelledby="studio-tools-heading">
        <h2 id="studio-tools-heading">Production tools</h2>
        <div>
          <button type="button" onClick={() => onNavigate('bingo')}>
            <LayoutGrid size={19} aria-hidden="true" /><span><strong>Asset Readiness</strong><small>Find gaps in audio, images, and thumbnails.</small></span>
          </button>
          <button type="button" onClick={() => onNavigate('mass-creation')}>
            <Layers size={19} aria-hidden="true" /><span><strong>Mass Creation</strong><small>Queue a production stage for multiple scripts.</small></span>
          </button>
          <button type="button" onClick={() => onNavigate('sheets')}>
            <FileSpreadsheet size={19} aria-hidden="true" /><span><strong>Sheets Sync</strong><small>Import script and thumbnail title revisions.</small></span>
          </button>
        </div>
      </section>
    </section>
  )
}
