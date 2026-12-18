import React, { useEffect, useRef } from 'react'
import { Cpu, ExternalLink, Lock, CheckCircle2, X, Layers } from 'lucide-react'
import { GITHUB_README_URL, GITHUB_REPO_URL } from '../demo/config'

interface DemoWelcomeModalProps {
  open: boolean
  onClose: () => void
}

export const DemoWelcomeModal: React.FC<DemoWelcomeModalProps> = ({ open, onClose }) => {
  const dialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open && !dialog.open) {
      dialog.showModal()
    } else if (!open && dialog.open) {
      dialog.close()
    }
  }, [open])

  if (!open) return null

  return (
    <dialog
      ref={dialogRef}
      className="modal-content demo-modal-card"
      aria-labelledby="demo-welcome-title"
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      onClick={(e) => {
        if (e.target === dialogRef.current) onClose()
      }}
    >
      <div className="demo-modal-header">
        <div className="demo-modal-badge">
          <Cpu size={14} />
          <span>Interactive Portfolio Demo · Local AI Pipeline</span>
        </div>
        <button
          type="button"
          className="btn btn-outline btn-sm demo-close-btn"
          onClick={onClose}
          aria-label="Close welcome notice"
        >
          <X size={16} />
        </button>
      </div>

      <h2 id="demo-welcome-title" className="demo-modal-title">
        Welcome to LingoVerse Shorts Studio
      </h2>
      <p className="demo-modal-lead">
        This studio is a <strong>local-first automated video production system</strong> (FastAPI + React + Local Gemma LLM + ComfyUI Z-Image-Turbo + Qwen3-TTS / ElevenLabs + Whisper + FFmpeg).
      </p>

      <div className="demo-notice-callout">
        <strong>Important Notice for Reviewers &amp; Recruiters:</strong> This GitHub Pages site runs on a{' '}
        <strong>read-only static snapshot</strong> of 16 real multilingual Shorts (`EN / FR / IT / ES`). Actions that generate, re-render, sync, or save assets require running the backend locally on your machine with GPU following the step-by-step{' '}
        <a href={GITHUB_README_URL} target="_blank" rel="noreferrer">
          README setup guide
        </a>
        .
      </div>

      <div className="demo-columns">
        <div className="demo-col-box">
          <h3>
            <CheckCircle2 size={15} className="icon-success" />
            Explore Live Here
          </h3>
          <ul>
            <li>Browse the multilingual catalog, filters, and Asset Readiness matrix</li>
            <li>Inspect real scripts, General Prompts, per-scene camera prompts, &amp; thumbnails</li>
            <li>Play 4 real assembled vertical Shorts (`EE01`, `FG01`, `IR01`, `SF01`) + audio</li>
            <li>Test Mass Creation Visual Browser &amp; ElevenLabs Credit Estimator</li>
            <li>Read real GPU VRAM handoff logs inside the Production Queue</li>
          </ul>
        </div>

        <div className="demo-col-box">
          <h3>
            <Lock size={15} className="icon-warning" />
            Requires Local Workstation
          </h3>
          <ul>
            <li>Generating scripts, scene images, voices, or thumbnails via ComfyUI &amp; Gemma</li>
            <li>Saving script edits to `main/state/*.json` or starting local GPU services</li>
            <li>Running FFmpeg + Whisper video assembly on disk</li>
            <li>Syncing Google Sheets revisions or uploading bundles to Google Drive</li>
          </ul>
        </div>
      </div>

      <div className="demo-modal-actions">
        <a
          href={GITHUB_README_URL}
          target="_blank"
          rel="noreferrer"
          className="btn btn-outline"
        >
          <ExternalLink size={15} />
          <span>Follow Local Setup (README)</span>
        </a>
        <a
          href={GITHUB_REPO_URL}
          target="_blank"
          rel="noreferrer"
          className="btn btn-outline"
        >
          <Layers size={15} />
          <span>View Source Code</span>
        </a>
        <button type="button" className="btn btn-primary" onClick={onClose}>
          Explore Interactive Demo
        </button>
      </div>
    </dialog>
  )
}
