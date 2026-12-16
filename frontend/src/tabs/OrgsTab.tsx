import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { getJSON, postJSON, type CompaniesResponse } from '../api'
import { ResizableTable, type Col } from '../components/ResizableTable'
import { byText, fmt } from '../lib'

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
}

export function OrgsTab({ visible, onChanged }: Props) {
  const [data, setData] = useState<CompaniesResponse | null>(null) // null = not loaded yet
  const loaded = useRef(false)
  const [loadFailed, setLoadFailed] = useState(false)
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: 'name', dir: 1 })
  const [name, setName] = useState('')
  const [url, setUrl] = useState('')
  const [adding, setAdding] = useState(false)
  const [result, setResult] = useState({ text: '', failed: false })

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

  function sortBy(key: SortKey) {
    // text: A to Z first; counts: most first. Click again to reverse.
    const first = key === 'name' || key === 'ats' ? 1 : -1
    setSort((s) => ({ key, dir: s.key === key ? (s.dir === 1 ? -1 : 1) : first }))
  }

  const { key, dir } = sort
  const cols = columns(data?.max_age_days ?? 30)
  const rows = [...(data?.companies ?? [])]
    .sort((a, b) => {
      const order =
        key === 'name' || key === 'ats'
          ? byText(a[key], b[key])
          : (a[key] ?? -1) - (b[key] ?? -1)
      return order * dir || byText(a.name, b.name)
    })

  return (
    <>
      <form className="add-form" onSubmit={add}>
        <h2>Add new</h2>
        <div className="fields">
          <label>
            Company name
            <input value={name} onChange={(e) => setName(e.target.value)} required />
          </label>
          <label className="grow">
            Link to a job posting
            <input type="url" value={url} onChange={(e) => setUrl(e.target.value)} required />
          </label>
        </div>
        <button type="submit" className="btn primary" disabled={adding}>
          {adding ? 'Adding…' : 'Add'}
        </button>
      </form>
      <p className={'add-result' + (result.failed ? ' error' : '')} aria-live="polite">
        {result.text}
      </p>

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
          rows.map((c) => (
            <tr key={c.name}>
              <td title={c.name}>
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
              </td>
              <td>{c.ats}</td>
              <td className="center">{fmt.format(c.found)}</td>
              <td className="center">{fmt.format(c.too_old)}</td>
              <td className="center">{fmt.format(c.non_us)}</td>
              <td className="center">{fmt.format(c.filtered)}</td>
              <td className="center">{fmt.format(c.eligible)}</td>
              <td className="center">{duration(c.seconds)}</td>
            </tr>
          ))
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
      <div className="footer-row">
        <span className="status">{fmt.format(rows.length)} companies</span>
      </div>
    </>
  )
}