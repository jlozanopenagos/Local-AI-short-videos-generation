import { useState, useEffect, useCallback, useRef } from 'react'
import { Navbar } from './components/Navbar'
import { HomeView } from './components/HomeView'
import { ScriptList } from './components/ScriptList'
import { ScriptDetailModal } from './components/ScriptDetailModal'
import { JobQueueView } from './components/JobQueueView'
import { GoogleSheetsSyncView } from './components/GoogleSheetsSyncView'
import { MassAssetsCreationView } from './components/MassAssetsCreationView'
import { BingoMatrixView } from './components/BingoMatrixView'
import { DemoWelcomeModal } from './components/DemoWelcomeModal'
import { LocalOnlyActionModal } from './components/LocalOnlyActionModal'
import type { SystemStatus, Job, ActiveTab } from './types'
import { fetchSystemStatus, fetchJobs } from './api'
import { IS_DEMO_MODE, subscribeDemoBlockedAction, type DemoBlockedEvent } from './demo/config'

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('home')
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    const saved = localStorage.getItem('shorts_studio_theme')
    return (saved === 'light' || saved === 'dark') ? saved : 'dark'
  })
  const [system, setSystem] = useState<SystemStatus | null>(null)
  const [catalogOpened, setCatalogOpened] = useState(false)
  const [readyCatalogRequest, setReadyCatalogRequest] = useState(0)
  const [jobsUpdatedAt, setJobsUpdatedAt] = useState<Date | null>(null)
  const [jobsError, setJobsError] = useState(false)
  const jobsRequest = useRef(0)
  const [jobs, setJobs] = useState<Job[]>([])
  const [selectedScriptId, setSelectedScriptId] = useState<string | null>(null)
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null)
  const [showDemoWelcome, setShowDemoWelcome] = useState<boolean>(() => {
    if (!IS_DEMO_MODE) return false
    try {
      return !sessionStorage.getItem('shorts_studio_demo_welcome_seen')
    } catch {
      return true
    }
  })
  const [blockedDemoAction, setBlockedDemoAction] = useState<DemoBlockedEvent | null>(null)

  useEffect(() => {
    if (!IS_DEMO_MODE) return
    return subscribeDemoBlockedAction((evt) => setBlockedDemoAction(evt))
  }, [])

  const handleCloseDemoWelcome = () => {
    setShowDemoWelcome(false)
    try {
      sessionStorage.setItem('shorts_studio_demo_welcome_seen', '1')
    } catch {
      // ignore storage failure
    }
  }

  // Sync theme attribute to documentElement
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('shorts_studio_theme', theme)
  }, [theme])

  const toggleTheme = () => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))
  }

  const loadSystem = useCallback(async () => {
    try {
      const data = await fetchSystemStatus()
      setSystem(data)
    } catch {
      // Backend temporarily offline / starting
    }
  }, [])

  const loadJobs = useCallback(async () => {
    const request = ++jobsRequest.current
    try {
      const data = await fetchJobs()
      if (request !== jobsRequest.current) return
      setJobs(data)
      setJobsUpdatedAt(new Date())
      setJobsError(false)
    } catch {
      if (request === jobsRequest.current) setJobsError(true)
    }
  }, [])

  const hasActiveJob = jobs.some((j) => j.status === 'running' || j.status === 'queued')

  // Initial load
  useEffect(() => {
    loadSystem()
    loadJobs()
  }, [loadSystem, loadJobs])

  // Adaptive status polling:
  // - Disabled in GitHub Pages static demo mode (data is an immutable snapshot)
  // - Active job running/queued: poll system & jobs every 4s
  // - Idle (no active jobs): poll system status every 30s (skipping when tab is hidden)
  useEffect(() => {
    if (IS_DEMO_MODE) return
    const intervalMs = hasActiveJob ? 4000 : 30000
    const timer = setInterval(() => {
      if (document.hidden && !hasActiveJob) return
      loadSystem()
      if (hasActiveJob || activeTab === 'jobs') {
        loadJobs()
      }
    }, intervalMs)
    return () => clearInterval(timer)
  }, [loadSystem, loadJobs, hasActiveJob, activeTab])

  // Refresh once when tab regains focus
  useEffect(() => {
    if (IS_DEMO_MODE) return
    const onVisibilityChange = () => {
      if (!document.hidden) {
        loadSystem()
        loadJobs()
      }
    }
    document.addEventListener('visibilitychange', onVisibilityChange)
    return () => document.removeEventListener('visibilitychange', onVisibilityChange)
  }, [loadSystem, loadJobs])

  // Update document title for local SEO and clarity
  useEffect(() => {
    if (selectedScriptId) {
      document.title = `Shorts studio — ${selectedScriptId}`
      return
    }
    const tabTitles: Record<ActiveTab, string> = {
      home: 'Shorts studio — Home',
      dashboard: 'Shorts studio — Script catalog',
      bingo: 'Shorts studio — Asset Bingo matrix',
      jobs: 'Shorts studio — Queue & console',
      sheets: 'Shorts studio — Google Sheets sync',
      'mass-creation': 'Shorts studio — Mass asset creation',
    }
    document.title = tabTitles[activeTab] || 'Shorts studio — AI video pipeline'
  }, [activeTab, selectedScriptId])

  const navigate = (tab: ActiveTab) => {
    if (tab === 'dashboard') setCatalogOpened(true)
    if (tab === 'jobs' || tab === 'home') void loadJobs()
    setActiveTab(tab)
  }

  const openReadyCatalog = () => {
    setReadyCatalogRequest((request) => request + 1)
    navigate('dashboard')
  }

  const handleJobStarted = (jobId: string) => {
    setSelectedJobId(jobId)
    setActiveTab('jobs')
    loadJobs()
  }

  const handleCancelJob = (jobId: string) => {
    setJobs((prev) =>
      prev.map((j) => (j.job_id === jobId ? { ...j, status: 'cancelled' } : j))
    )
  }

  return (
    <div className="app-container" data-workspace={activeTab}>
      <Navbar
        system={system}
        activeTab={activeTab}
        setActiveTab={navigate}
        onRefreshSystem={loadSystem}
        theme={theme}
        onToggleTheme={toggleTheme}
        onOpenDemoInfo={() => setShowDemoWelcome(true)}
      />

      <main className="main-content" aria-label="Main workspace">
        {activeTab === 'home' && (
          <div>
            <HomeView
              jobs={jobs}
              jobsUpdatedAt={jobsUpdatedAt}
              jobsError={jobsError}
              onRefreshJobs={loadJobs}
              onNavigate={navigate}
              onOpenReadyCatalog={openReadyCatalog}
              onOpenJob={handleJobStarted}
              onSelectScript={(id) => setSelectedScriptId(id)}
            />
          </div>
        )}

        {catalogOpened && (
          <div hidden={activeTab !== 'dashboard'}>
            <ScriptList
              active={activeTab === 'dashboard'}
              readyCatalogRequest={readyCatalogRequest}
              onSelectScript={(id) => setSelectedScriptId(id)}
              onJobStarted={handleJobStarted}
            />
          </div>
        )}

        {activeTab === 'bingo' && (
          <div>
            <BingoMatrixView onSelectScript={(id) => setSelectedScriptId(id)} />
          </div>
        )}

        {activeTab === 'jobs' && (
          <div>
            <JobQueueView
              jobs={jobs}
              updatedAt={jobsUpdatedAt}
              loadFailed={jobsError}
              selectedJobId={selectedJobId}
              onSelectJob={(id) => setSelectedJobId(id)}
              onRefresh={loadJobs}
              onCancelJob={handleCancelJob}
            />
          </div>
        )}

        {activeTab === 'sheets' && (
          <div>
            <GoogleSheetsSyncView
              onSelectScript={(id) => setSelectedScriptId(id)}
            />
          </div>
        )}

        {activeTab === 'mass-creation' && (
          <div>
            <MassAssetsCreationView
              system={system}
              onJobStarted={handleJobStarted}
              onSelectScript={(id) => setSelectedScriptId(id)}
            />
          </div>
        )}

        {/* Script Details Modal */}
        {selectedScriptId && (
          <ScriptDetailModal
            scriptId={selectedScriptId}
            onClose={() => {
              setSelectedScriptId(null)
            }}
            onJobStarted={handleJobStarted}
          />
        )}

        {/* GitHub Pages Portfolio Demo Modals */}
        {IS_DEMO_MODE && (
          <>
            <DemoWelcomeModal open={showDemoWelcome} onClose={handleCloseDemoWelcome} />
            <LocalOnlyActionModal
              event={blockedDemoAction}
              onClose={() => setBlockedDemoAction(null)}
            />
          </>
        )}
      </main>
    </div>
  )
}

export default App
