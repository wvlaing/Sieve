import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { createPortal } from 'react-dom'
import { getJSON, postJSON, type CompaniesResponse } from '../api'
import { ResizableTable, type Col } from '../components/ResizableTable'
import { byText, fmt } from '../lib'
import type { HeaderSlots } from './JobsTab'

type SortKey = 'name' | 'ats' | 'found' | 'too_old' | 'non_us' | 'filtered' | 'eligible' | 'seconds'
type CompanyCol = Col & { key: SortKey }

// Jobs Found minus the three middle columns is Eligible jobs. The "+N days" label
// follows MAX_AGE_SHOWN_DAYS on the server, so it is built from what the server sends.
const columns = (maxAge: number): CompanyCol[] => [
  { key: 'name', label: 'Company', width: 320 },
  { key: 'ats', label: 'ATS', width: 180 },
  { key: 'found', label: 'Jobs Found', width: 130 },
  { key: 'too_old', label: `+${maxAge} days`, width: 120 },
  { key: 'non_us', label: 'Non U.S.', width: 110 },
  { key: 'filtered', label: 'Filtered Out', width: 130 },
  { key: 'eligible', label: 'Eligible jobs', width: 140 },
  { key: 'seconds', label: 'Refresh time', width: 150 },
]

function duration(seconds: number | null) {
  if (seconds === null) return '—'
  if (seconds < 60) return `${seconds.toFixed(1)}s`
  const whole = Math.round(seconds)
  return `${Math.floor(whole / 60)}m ${whole % 60}s`
}

type Props = {
  visible: boolean
  onChanged: () => void // the jobs on Home changed
  slots: HeaderSlots // spots in the page header that this tab draws into
}

export function OrgsTab({ visible, onChanged, slots }: Props) {
  const [data, setData] = useState<CompaniesResponse | null>(null) // null = not loaded yet
  const loaded = useRef(false)
  const [loadFailed, setLoadFailed] = useState(false)
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: 'name', dir: 1 })
  const [name, setName] = useState('')
  const [url, setUrl] = useState('')
  const [adding, setAdding] = useState(false)
  const [result, setResult] = useState({ text: '', failed: false }) // shown in the header
  // Editing: renames and deletions are held here (by the company's current name) and
  // only reach the server on Save.
  const [editing, setEditing] = useState(false)
  const [renames, setRenames] = useState<Record<string, string>>({})
  const [removed, setRemoved] = useState<ReadonlySet<string>>(new Set())
  const [saving, setSaving] = useState(false)

  // read once at start so the first visit isn't empty, then again each time the tab
  // is shown, so counts follow pulls and filter edits
  useEffect(() => {
    if (!visible && loaded.current) return
    let stale = false
    getJSON<CompaniesResponse>('/api/companies')
      .then((res) => {
        if (stale) return
        loaded.current = true
        setData(res)
        setLoadFailed(false)
      })
      .catch((err) => {
        console.error(err)
        if (!stale) setLoadFailed(true)
      })
    return () => {
      stale = true
    }
  }, [visible])

  const fail = (err: unknown) =>
    setResult({ text: err instanceof Error ? err.message : String(err), failed: true })

  async function add(e: FormEvent) {
    e.preventDefault()
    setAdding(true)
    setResult({ text: 'Finding the ATS and pulling jobs. This can take a few minutes.', failed: false })
    try {
      const res = await postJSON<CompaniesResponse & { message: string }>('/api/companies/add', {
        name,
        url,
      })
      setData({ max_age_days: res.max_age_days, companies: res.companies })
      setResult({ text: res.message, failed: false })
      setName('')
      setUrl('')
      onChanged()
    } catch (err) {
      fail(err)
    } finally {
      setAdding(false)
    }
  }

  async function setEnabled(company: string, enabled: boolean) {
    // flip the switch right away; the server takes a moment to answer
    const flip = (on: boolean) =>
      setData(
        (d) =>
          d && {
            ...d,
            companies: d.companies.map((c) => (c.name === company ? { ...c, enabled: on } : c)),
          },
      )
    flip(enabled)
    try {
      await postJSON<CompaniesResponse>('/api/companies', { name: company, enabled })
      setResult({ text: `${company} is ${enabled ? 'on' : 'off'}.`, failed: false })
      onChanged()
    } catch (err) {
      flip(!enabled)
      fail(err)
    }
  }

  function startEditing() {
    setRenames({})
    setRemoved(new Set())
    setResult({ text: '', failed: false })
    setEditing(true)
  }

  function discard() {
    setEditing(false)
    setResult({ text: '', failed: false })
    setRenames({})
    setRemoved(new Set())
  }

  const changedNames = Object.entries(renames).filter(
    ([old, now]) => !removed.has(old) && now.trim() !== old,
  )
  const dirty = removed.size > 0 || changedNames.length > 0

  async function save() {
    if (saving) return
    if (changedNames.some(([, now]) => !now.trim())) {
      fail(new Error("A company can't have a blank name. Fill it in, or remove it with the ✕."))
      return
    }
    const gone = [...removed]
    if (
      gone.length &&
      !window.confirm(
        `Delete ${gone.length === 1 ? gone[0] : `${gone.length} companies`}, ` +
          `${gone.length === 1 ? 'its' : 'their'} filters and saved jobs?`,
      )
    ) {
      return
    }
    setSaving(true)
    let last: CompaniesResponse | null = null
    let done = 0
    try {
      for (const name of gone) {
        last = await postJSON<CompaniesResponse>('/api/companies/delete', { name })
        done++
      }
      for (const [name, new_name] of changedNames) {
        last = await postJSON<CompaniesResponse>('/api/companies/rename', { name, new_name })
        done++
      }
      if (last) setData(last)
      discard()
    } catch (err) {
      fail(err)
      // show what the server has now and keep the rest of the edits; Save then only
      // does what is still left
      try {
        const res = await getJSON<CompaniesResponse>('/api/companies')
        const have = new Set(res.companies.map((c) => c.name))
        setData(res)
        setRemoved((s) => new Set([...s].filter((n) => have.has(n))))
        setRenames((r) => Object.fromEntries(Object.entries(r).filter(([n]) => have.has(n))))
      } catch {
        /* keep what we had */
      }
    } finally {
      setSaving(false)
      if (done) onChanged()
    }
  }

  function sortBy(key: SortKey) {
    // text: A to Z first; counts: most first. Click again to reverse.
    const first = key === 'name' || key === 'ats' ? 1 : -1
    setSort((s) => ({ key, dir: s.key === key ? (s.dir === 1 ? -1 : 1) : first }))
  }

  const { key, dir } = sort
  const cols = columns(data?.max_age_days ?? 30)
  const rows = [...(data?.companies ?? [])]
    .filter((c) => !removed.has(c.name))
    .sort((a, b) => {
      const order =
        key === 'name' || key === 'ats'
          ? byText(a[key], b[key])
          : (a[key] ?? -1) - (b[key] ?? -1)
      return order * dir || byText(a.name, b.name)
    })

  // like "488 new" on Jobs: the count, unless there is something to say
  const statusText = result.text || `${fmt.format(rows.length)} orgs`

  return (
    <>
      {visible &&
        slots.status &&
        createPortal(
          <span className={'status' + (result.failed ? ' error' : '')} aria-live="polite">
            {statusText}
          </span>,
          slots.status,
        )}
      {visible &&
        slots.refresh &&
        createPortal(
          <>
            {editing && dirty && (
              <button type="button" className="btn" disabled={saving} onClick={discard}>
                Discard
              </button>
            )}
            <button
              type="button"
              className={'btn' + (editing && dirty ? ' primary' : '')}
              disabled={saving || (!editing && !data)}
              onClick={editing ? (dirty ? () => void save() : discard) : startEditing}
            >
              {saving ? 'Saving…' : editing ? (dirty ? 'Save' : 'Done') : 'Edit'}
            </button>
            <button
              type={editing ? 'submit' : 'button'}
              form="add-form"
              className="btn icon"
              aria-label="Add company"
              title="Add company"
              disabled={adding || saving}
              onClick={editing ? undefined : startEditing} // opens the add row
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M12 5v14M5 12h14" />
              </svg>
            </button>
          </>,
          slots.refresh,
        )}

      {editing && (
        <form id="add-form" className="add-form" onSubmit={add}>
          <div className="fields">
            <input
              aria-label="Company to add"
              placeholder="Company to add"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
            <input
              className="grow"
              type="url"
              aria-label="Link to a job posting"
              placeholder="Link to a job posting"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              required
            />
          </div>
        </form>
      )}

      <ResizableTable
        name="companies"
        columns={cols}
        headProps={(c) => ({
          'aria-sort': sort.key === c.key ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none',
        })}
        renderHead={(c) => (
          <button type="button" className="head-main" onClick={() => sortBy(c.key)}>
            <span className="head-label">{c.label}</span>
            <span className="head-sort">
              {sort.key === c.key ? (sort.dir === 1 ? '▲' : '▼') : ''}
            </span>
          </button>
        )}
      >
        {rows.length ? (
          rows.map((c) => {
            const shown = renames[c.name] ?? c.name
            return (
              <tr key={c.name}>
                <td title={c.name}>
                  {editing ? (
                    <div className="kw-edit">
                      <input
                        aria-label={`Name of ${c.name}`}
                        autoComplete="off"
                        value={shown}
                        onChange={(e) => setRenames((r) => ({ ...r, [c.name]: e.target.value }))}
                      />
                      <button
                        type="button"
                        className="del"
                        title="Delete this company"
                        aria-label={`Delete ${c.name}`}
                        onClick={() => setRemoved((s) => new Set(s).add(c.name))}
                      >
                        {'✕'}
                      </button>
                    </div>
                  ) : (
                    <div className="cell-flex">
                      <span className="ell">{c.name}</span>
                      <input
                        type="checkbox"
                        role="switch"
                        className="switch"
                        aria-label={`Show ${c.name} jobs`}
                        checked={c.enabled}
                        onChange={(e) => setEnabled(c.name, e.target.checked)}
                      />
                    </div>
                  )}
                </td>
                <td>{c.ats}</td>
                <td className="center">{fmt.format(c.found)}</td>
                <td className="center">{fmt.format(c.too_old)}</td>
                <td className="center">{fmt.format(c.non_us)}</td>
                <td className="center">{fmt.format(c.filtered)}</td>
                <td className="center">{fmt.format(c.eligible)}</td>
                <td className="center">{duration(c.seconds)}</td>
              </tr>
            )
          })
        ) : (
          <tr>
            <td className="empty" colSpan={cols.length}>
              {loadFailed
                ? 'Could not load companies'
                : data === null
                  ? 'Loading companies...'
                  : 'No companies'}
            </td>
          </tr>
        )}
      </ResizableTable>
    </>
  )
}
