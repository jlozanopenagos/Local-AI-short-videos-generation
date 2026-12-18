import React, { useEffect, useRef } from 'react'
import { Lock, Cpu, ExternalLink, X } from 'lucide-react'
import { DEMO_ACTION_META, GITHUB_README_URL, type DemoBlockedEvent } from '../demo/config'

interface LocalOnlyActionModalProps {
  event: DemoBlockedEvent | null
  onClose: () => void
}

export const LocalOnlyActionModal: React.FC<LocalOnlyActionModalProps> = ({ event, onClose }) => {
  const dialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (event && !dialog.open) {
      dialog.showModal()
    } else if (!event && dialog.open) {
      dialog.close()
    }
  }, [event])

  if (!event) return null
  const meta = DEMO_ACTION_META[event.key] || DEMO_ACTION_META.job_generic

  return (
    <dialog
      ref={dialogRef}
      className="modal-content demo-modal-card demo-modal-compact"
      aria-labelledby="local-only-title"
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      onClick={(e) => {
        if (e.target === dialogRef.current) onClose()
      }}
    >
      <div className="demo-modal-header">
        <div className="demo-modal-badge warning">
          <Lock size={14} />
          <span>Local Workstation Required</span>
        </div>
        <button
          type="button"
          className="btn btn-outline btn-sm demo-close-btn"
          onClick={onClose}
          aria-label="Close warning dialog"
        >
          <X size={16} />
        </button>
      </div>

      <h2 id="local-only-title" className="demo-modal-title">
        {meta.title}
      </h2>

      <div className="demo-engine-pill">
        <Cpu size={14} />
        <span>{meta.engine}</span>
      </div>

      <p className="demo-modal-lead">{meta.description}</p>

      {event.contextNote && (
        <div className="demo-context-note">{event.contextNote}</div>
      )}

      <div className="demo-col-box">
        <h3>To run this action locally:</h3>
        <ul>
          {meta.requirements.map((req, idx) => (
            <li key={idx}>{req}</li>
          ))}
        </ul>
      </div>

      <div className="demo-modal-actions">
        <a
          href={GITHUB_README_URL}
          target="_blank"
          rel="noreferrer"
          className="btn btn-outline"
        >
          <ExternalLink size={15} />
          <span>Open README Step-by-Step</span>
        </a>
        <button type="button" className="btn btn-primary" onClick={onClose}>
          Got it
        </button>
      </div>
    </dialog>
  )
}
