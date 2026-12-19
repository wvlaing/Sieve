import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { createPortal } from 'react-dom'
import { getJSON, postJSON, type FilterRow, type FiltersResponse } from '../api'
import { ResizableTable, type Col } from '../components/ResizableTable'
import { byText, fmt } from '../lib'
import type { HeaderSlots } from './JobsTab'

const ALL = 'All Companies'
// [type, label shown in the first column of a filter row]
const SECTIONS = [
  ['title', 'Title'],
  ['exact', 'Exact title'],
  ['location', 'Location'],
] as const
// an open company always shows at least this many rows under its sub-heading
const MIN_ROWS = 3

type SortKey = 'applies_to' | 'keyword'
type FilterCol = Col & { key: SortKey }
const COLUMNS: FilterCol[] = [
  { key: 'applies_to', label: 'Company', width: 260 },
  { key: 'keyword', label: 'Filters', width: 700 },
]

// A filter as the table handles it. While editing, rows also carry an id (so the text box
// keeps focus as you type) and `match`, the phrase as it was when editing began (so a
// search keeps showing a row while you retype it).
type Row = FilterRow & { id?: number; match?: string }
type Pending = { applies_to: string; type: string; keyword: string } // text typed in an add line

type Section = { type: string; label: string; items: Row[] }
type Group = { id: string; name: string; sections: Section[]; count: number }

type Item = { type: string; label: string; keyword: string; id?: number }
// One company in the table: its line, plus its filters when it is open.
type TreeGroup = { id: string; name: string; count: number; open: boolean; items: Item[] }

const companyId = (name: string) =>
  /^(global|all companies)$/i.test(name) ? 'all' : name.toLowerCase()

const keyOf = (r: FilterRow) => `${r.applies_to}\u0000${r.type}\u0000${r.keyword}`

/** What has to happen on the server to turn `server` into `wanted`. A rename is a
 *  delete plus an add. Comparing whole lists keeps this safe to repeat after a failure. */
function diffRows(server: FilterRow[], wanted: FilterRow[]) {
  const have = new Map(server.map((r) => [keyOf(r), r]))
  const want = new Map(wanted.map((r) => [keyOf(r), r]))
  return {
    del: [...have].filter(([k]) => !want.has(k)).map(([, r]) => r),
    add: [...want].filter(([k]) => !have.has(k)).map(([, r]) => r),
  }
}

/** Server rows -> companies, each with its filters grouped by type. While editing the
 *  order is kept as is, so rows don't jump around under the cursor as you type. */
function groupFilters(rows: Row[], companies: string[], keepOrder: boolean): Group[] {
  const entries = new Map<string, { name: string; types: Map<string, Row[]> }>()
  const everyone = { name: ALL, types: new Map<string, Row[]>() }
  entries.set('all', everyone)
  // every company gets a line, with or without filters
  for (const name of companies) {
    entries.set(companyId(name), { name, types: new Map<string, Row[]>() })
  }
  for (const r of rows) {
    const id = companyId(r.applies_to)
    const entry = entries.get(id) ?? { name: r.applies_to, types: new Map<string, Row[]>() }
    entries.set(id, entry)
    entry.types.set(r.type, [...(entry.types.get(r.type) ?? []), r])
  }
  for (const [type] of SECTIONS) if (!everyone.types.has(type)) everyone.types.set(type, [])

  return [...entries].map(([id, entry]) => {
    const sections = SECTIONS.filter(([type]) => entry.types.has(type)).map(([type, label]) => {
      const items = [...(entry.types.get(type) ?? [])]
      if (!keepOrder) items.sort((x, y) => byText(x.keyword.trim(), y.keyword.trim()))
      return { type, label, items }
    })
    return { id, name: entry.name, sections, count: sections.reduce((n, s) => n + s.items.length, 0) }
  })
}

/** The companies the table shows right now: respects folding, the search box and the sort. */
function treeGroups(
  rows: Row[],
  names: string[],
  terms: string[],
  sort: { key: SortKey; dir: 1 | -1 },
  expanded: ReadonlySet<string>,
  keepOrder: boolean,
) {
  const groups = groupFilters(rows, names, keepOrder)
  const everyone = groups.filter((g) => g.id === 'all')
  const companies = groups
    .filter((g) => g.id !== 'all')
    .sort((a, b) =>
      sort.key === 'keyword'
        ? (a.count - b.count) * sort.dir || byText(a.name, b.name)
        : byText(a.name, b.name) * sort.dir,
    )
  const searching = terms.length > 0 // a search opens everything it finds
  const out: TreeGroup[] = []
  let matches = 0
  for (const g of [...everyone, ...companies]) {
    const sections = g.sections
      .map((sec) => ({
        sec,
        items: searching
          ? sec.items.filter((w) =>
              terms.every((t) =>
                `${g.name} ${sec.label} ${w.match ?? w.keyword}`.toLowerCase().includes(t),
              ),
            )
          : sec.items,
      }))
      .filter(({ items }) => !searching || items.length)
    const nameMatches = terms.every((t) => g.name.toLowerCase().includes(t))
    if (searching && !sections.length && !nameMatches) continue
    const count = sections.reduce((n, s) => n + s.items.length, 0)
    matches += count
    const open = searching || expanded.has('co:' + g.id)
    const items: Item[] = open
      ? sections.flatMap(({ sec, items }) =>
          items.map((w) => ({ type: sec.type, label: sec.label, keyword: w.keyword, id: w.id })),
        )
      : []
    out.push({ id: g.id, name: g.name, count, open, items })
  }
  return { groups: out, matches }
}

/** The "add a phrase" line shown under an open company while editing. */
function AddRow({
  value,
  onChange,
  onAdd,
}: {
  value: Pending
  onChange: (next: Pending) => void
  onAdd: () => void
}) {
  const input = useRef<HTMLInputElement>(null)

  function add() {
    if (value.keyword) onAdd()
    input.current?.focus()
  }

  function onKeyDown(e: KeyboardEvent<HTMLTableRowElement>) {
    if (e.key === 'Enter') {
      e.preventDefault()
      add()
    } else if (e.key === 'Escape') {
      onChange({ ...value, keyword: '' })
    }
  }

  return (
    <tr className="add-row" onKeyDown={onKeyDown}>
      <td className="type">
        <select
          aria-label="Filter type"
          value={value.type}
          onChange={(e) => onChange({ ...value, type: e.target.value })}
        >
          {SECTIONS.map(([type, label]) => (
            <option key={type} value={type}>
              {label}
            </option>
          ))}
        </select>
      </td>
      <td>
        <div className="cell-flex">
          <input
            ref={input}
            className="ell"
            aria-label="Phrase to exclude"
            placeholder="Add a phrase to exclude"
            title="Enter adds it to the list. Spaces at the start or end are kept."
            autoComplete="off"
            value={value.keyword}
            onChange={(e) => onChange({ ...value, keyword: e.target.value })}
          />
          <button type="button" className="btn" disabled={!value.keyword} onClick={add}>
            Add
          </button>
        </div>
      </td>
    </tr>
  )
}

type Props = {
  visible: boolean
  onChanged: () => void // an edit changed which jobs pass the filters
  slots: HeaderSlots // spots in the page header that this tab draws into
}

export function FiltersTab({ visible, onChanged, slots }: Props) {
  const [data, setData] = useState<FiltersResponse | null>(null)
  const [message, setMessage] = useState('') // what the last save did, shown in the header
  const [loadFailed, setLoadFailed] = useState(false)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: 'applies_to', dir: 1 })
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(new Set())
  // Editing works on a draft copy of the filters; nothing reaches the server until Save.
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState<Row[]>([])
  const [pending, setPending] = useState<Record<string, Pending>>({}) // by company
  const [saving, setSaving] = useState(false)
  const nextId = useRef(1)
  const loaded = useRef(false)

  // read once at start so the first visit isn't empty, then again each time the tab
  // is shown, so edits to filters.json show
  useEffect(() => {
    if (!visible && loaded.current) return
    let stale = false
    getJSON<FiltersResponse>('/api/filters')
      .then((d) => {
        if (stale) return
        loaded.current = true
        setData(d)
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

  const deferredSearch = useDeferredValue(search)
  const terms = useMemo(
    () => deferredSearch.toLowerCase().split(/\s+/).filter(Boolean),
    [deferredSearch],
  )
  const shownRows: Row[] = editing ? draft : (data?.rows ?? [])
  const tree = useMemo(
    () => treeGroups(shownRows, data?.companies ?? [], terms, sort, expanded, editing),
    [shownRows, data, terms, sort, expanded, editing],
  )
  const searching = terms.length > 0

  // everything the lists should hold if saved now: the draft plus any text typed in an add line
  const wanted = useMemo<Row[]>(
    () => [...draft, ...Object.values(pending).filter((p) => p.keyword !== '')],
    [draft, pending],
  )
  const changes = useMemo(
    () => (editing && data ? diffRows(data.rows, wanted) : { del: [], add: [] }),
    [editing, data, wanted],
  )
  const dirty = changes.del.length + changes.add.length > 0

  function toggle(id: string) {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (!next.delete(id)) next.add(id)
      return next
    })
  }

  function sortBy(key: SortKey) {
    // names: A to Z first; filter counts: most to least first. Click again to reverse.
    setSort((s) => (s.key === key ? { key, dir: s.dir === 1 ? -1 : 1 } : { key, dir: key === 'keyword' ? -1 : 1 }))
    setMessage('')
  }

  function startEditing() {
    if (!data) return
    const rows = [...data.rows].sort((x, y) => byText(x.keyword.trim(), y.keyword.trim()))
    setDraft(rows.map((r) => ({ ...r, id: nextId.current++, match: r.keyword })))
    setPending({})
    setMessage('')
    setError('')
    setEditing(true)
  }

  function discard() {
    setEditing(false)
    setDraft([])
    setPending({})
    setError('')
  }

  function changeKeyword(id: number, keyword: string) {
    setDraft((rows) => rows.map((r) => (r.id === id ? { ...r, keyword } : r)))
  }

  function removeRow(id: number) {
    setDraft((rows) => rows.filter((r) => r.id !== id))
  }

  function addPending(g: TreeGroup) {
    const p = pending[g.id]
    if (!p?.keyword) return
    // newest first, so it shows right under the add line
    setDraft((rows) => [{ applies_to: g.name, type: p.type, keyword: p.keyword, id: nextId.current++ }, ...rows])
    setPending((all) => ({ ...all, [g.id]: { ...p, keyword: '' } }))
  }

  async function save() {
    if (!data || saving) return
    if (wanted.some((r) => !r.keyword.trim())) {
      setError("A filter can't be blank. Fill it in, or remove it with the ✕.")
      return
    }
    const { del, add } = changes
    setSaving(true)
    setError('')
    let last: FiltersResponse | null = null
    let done = 0
    try {
      for (const [action, r] of [
        ...del.map((r) => ['delete', r] as const),
        ...add.map((r) => ['add', r] as const),
      ]) {
        const body = { action, applies_to: r.applies_to, type: r.type, keyword: r.keyword }
        last = await postJSON<FiltersResponse>('/api/filters', body)
        done++
      }
      if (last) setData(last)
      setEditing(false)
      setDraft([])
      setPending({})
      setMessage(
        `Saved ${done} change${done === 1 ? '' : 's'}. ` +
          `${fmt.format(last?.kept ?? 0)} roles now pass the filters.`,
      )
      onChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
      // keep everything typed (add lines included), and show what the server has now;
      // Save then only does what is still left
      setDraft(wanted.map((r) => ({ ...r, id: r.id ?? nextId.current++ })))
      setPending({})
      try {
        setData(await getJSON<FiltersResponse>('/api/filters'))
      } catch {
        /* keep what we had */
      }
      if (done) onChanged()
    } finally {
      setSaving(false)
    }
  }

  const total = shownRows.length
  const countText = searching
    ? `${fmt.format(tree.matches)} of ${fmt.format(total)} filters`
    : `${fmt.format(total)} filters`
  const statusText = loadFailed
    ? 'Could not load filters'
    : message ||
      (editing ? 'Editing: click a phrase to change it, ✕ removes it, add new ones under a company' : '')

  const fold = (open: boolean, text: string) => (
    <button type="button" className="fold" aria-expanded={open}>
      <span className="arrow">{open ? '▾' : '▸'}</span>
      <span className="ell">{text}</span>
    </button>
  )

  // one little table per company, so an open company's line can stay pinned at the top
  const groups = tree.groups.length
    ? tree.groups.map((g) => {
        // while editing, the add line is the first row under the sub-heading and counts as
        // one of the rows; blanks pad up to the minimum
        const showAdd = g.open && editing && !searching
        const blanks = g.open && !searching ? Math.max(0, MIN_ROWS - g.items.length - (showAdd ? 1 : 0)) : 0
        return {
          key: g.id,
          rows: (
            <>
              <tr className={'group-row' + (g.open ? ' open' : '')} onClick={() => toggle('co:' + g.id)}>
                <td title={g.name}>{fold(g.open, g.name)}</td>
                <td className="muted">{g.count === 1 ? '1 filter' : `${g.count} filters`}</td>
              </tr>
              {g.open && (
                <tr className="sub">
                  <td>Filter type</td>
                  <td>Excluded phrases</td>
                </tr>
              )}
              {showAdd && (
                <AddRow
                  value={pending[g.id] ?? { applies_to: g.name, type: 'title', keyword: '' }}
                  onChange={(next) => setPending((all) => ({ ...all, [g.id]: next }))}
                  onAdd={() => addPending(g)}
                />
              )}
              {g.items.map((item) => {
                // quote words with leading or trailing spaces so the space is visible
                const text = item.keyword === item.keyword.trim() ? item.keyword : `"${item.keyword}"`
                const id = item.id
                return (
                  <tr key={id ?? `${item.type}|${item.keyword}`}>
                    <td className="type" title={item.label}>
                      {item.label}
                    </td>
                    <td className="kw" title={text}>
                      {editing && id !== undefined ? (
                        <div className="kw-edit">
                          <input
                            aria-label={`${item.label} phrase`}
                            autoComplete="off"
                            value={item.keyword}
                            onChange={(e) => changeKeyword(id, e.target.value)}
                          />
                          <button
                            type="button"
                            className="del"
                            title="Remove this filter"
                            aria-label={`Remove filter ${text}`}
                            onClick={() => removeRow(id)}
                          >
                            {'✕'}
                          </button>
                        </div>
                      ) : (
                        <span className="ell">{text}</span>
                      )}
                    </td>
                  </tr>
                )
              })}
              {Array.from({ length: blanks }, (_, i) => (
                <tr key={'blank' + i} className="blank">
                  <td>{'\u00a0'}</td>
                  <td>{'\u00a0'}</td>
                </tr>
              ))}
            </>
          ),
        }
      })
    : [
        {
          key: 'empty',
          rows: (
            <tr>
              <td className="empty" colSpan={COLUMNS.length}>
                {total ? 'No rows match' : data === null ? 'Loading filters...' : 'No filters yet'}
              </td>
            </tr>
          ),
        },
      ]

  return (
    <>
      {visible &&
        slots.search &&
        createPortal(
          <input
            type="search"
            placeholder="Search filters"
            aria-label="Search filters"
            autoComplete="off"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setMessage('')
            }}
          />,
          slots.search,
        )}
      {visible &&
        slots.status &&
        createPortal(
          <span className="status" aria-live="polite">
            {statusText}
          </span>,
          slots.status,
        )}
      {visible &&
        slots.refresh &&
        createPortal(<span className="status head-count">{countText}</span>, slots.refresh)}

      <ResizableTable
        name="filters2"
        columns={COLUMNS}
        headProps={(c) => ({
          'aria-sort': sort.key === c.key ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none',
        })}
        renderHead={(c) => (
          <>
            <button type="button" className="head-main" onClick={() => sortBy(c.key)}>
              <span className="head-label">{c.label}</span>
              <span className="head-sort">
                {sort.key === c.key ? (sort.dir === 1 ? '▲' : '▼') : ''}
              </span>
            </button>
            {c.key === 'keyword' && (
              <div className="head-actions">
                {editing && dirty && (
                  <button type="button" className="btn" disabled={saving} onClick={discard}>
                    Discard
                  </button>
                )}
                {/* Edit -> Cancel (nothing changed yet) -> Save (once something has) */}
                <button
                  type="button"
                  className={'btn' + (editing ? (dirty ? ' primary' : ' on') : '')}
                  disabled={saving || (!editing && !data)}
                  onClick={editing ? (dirty ? () => void save() : discard) : startEditing}
                >
                  {saving ? 'Saving…' : editing ? (dirty ? 'Save' : 'Cancel') : 'Edit'}
                </button>
              </div>
            )}
          </>
        )}
        groups={groups}
      />

      <p className="error" role="alert" hidden={!error}>
        {error}
      </p>
    </>
  )
}