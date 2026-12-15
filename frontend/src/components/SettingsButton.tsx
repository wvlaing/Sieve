import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { postJSON, type Settings } from '../api'

type Props = {
  settings: Settings | null // null = not loaded yet
  onSaved: (settings: Settings) => void
}

/** The gear in the header, and the pop-out window it opens. */
export function SettingsButton({ settings, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [days, setDays] = useState('')
  const [pageSize, setPageSize] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  function open() {
    if (!settings) return
    setDays(String(settings.days_shown))
    setPageSize(String(settings.page_size))
    setError('')
    dialog.current?.showModal()
  }

  async function save(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    try {
      const res = await postJSON<Settings>('/api/settings', {
        days_shown: Number(days),
        page_size: Number(pageSize),
      })
      onSaved(res)
      dialog.current?.close()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <button
        type="button"
        className="btn gear"
        aria-label="Settings"
        title="Settings"
        disabled={!settings}
        onClick={open}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="3" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
        </svg>
      </button>

      {/* clicking the dimmed area outside the window closes it */}
      <dialog
        ref={dialog}
        className="settings-dialog"
        aria-labelledby="settings-title"
        onClick={(e) => e.target === dialog.current && dialog.current?.close()}
      >
        <form onSubmit={save}>
          <h2 id="settings-title">Settings</h2>

          <div className="settings-field">
            <label>
              Show me jobs{' '}
              <input
                type="number"
                required
                min={1}
                max={settings?.max_days}
                step={1}
                value={days}
                onChange={(e) => setDays(e.target.value)}
              />{' '}
              days old and newer
            </label>
            <span className="settings-hint">
              Up to {settings?.max_days} days. Older jobs are not kept.
            </span>
          </div>

          <div className="settings-field">
            <label>
              Jobs per page{' '}
              <input
                type="number"
                required
                min={1}
                max={settings?.max_page_size}
                step={1}
                value={pageSize}
                onChange={(e) => setPageSize(e.target.value)}
              />
            </label>
          </div>

          {error && <p className="settings-error">{error}</p>}

          <div className="settings-actions">
            <button type="button" className="btn" onClick={() => dialog.current?.close()}>
              Cancel
            </button>
            <button type="submit" className="btn primary" disabled={saving}>
              Save
            </button>
          </div>
        </form>
      </dialog>
    </>
  )
}
