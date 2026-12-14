import { useEffect, useRef, useState } from 'react'
import type { PointerEvent, ReactNode } from 'react'

const MIN_WIDTH = 50 // narrowest a column can be dragged

// bare: an invisible column (no header text, no lines, no resize handle), e.g. for buttons
export type Col = { key: string; label: string; width: number; bare?: boolean }

type HeadProps = {
  className?: string
  'aria-sort'?: 'ascending' | 'descending' | 'none'
}

type Props<C extends Col> = {
  name: string // widths are remembered per table under this name
  columns: C[]
  renderHead: (col: C) => ReactNode
  headProps?: (col: C) => HeadProps
  children?: ReactNode // the <tr>s of one table body
  // Alternative to children: each group is its own little table under the one header, so a
  // sticky row in a group stays pinned only while that group is on screen (freeze panes).
  groups?: { key: string; rows: ReactNode }[]
}

function loadWidths(name: string, columns: Col[]): Record<string, number> {
  let saved: Record<string, unknown> = {}
  try {
    saved = JSON.parse(localStorage.getItem('ats_mesh:widths:' + name) ?? '{}') ?? {}
  } catch {
    /* storage unavailable or corrupt: use defaults */
  }
  return Object.fromEntries(
    columns.map((c) => {
      const w = saved[c.key]
      return [c.key, typeof w === 'number' && Number.isFinite(w) ? Math.max(MIN_WIDTH, w) : c.width]
    }),
  )
}

function saveWidths(name: string, widths: Record<string, number>) {
  try {
    localStorage.setItem('ats_mesh:widths:' + name, JSON.stringify(widths))
  } catch {
    /* not worth failing over */
  }
}

/** An Excel-like frame: drag the edge of a header to resize its column. Column
 *  widths are what you dragged them to, except the last column, which stretches so
 *  the table always fills its frame (the browser does that, so there is no measuring
 *  and no jump when a hidden tab is shown). Widening a column beyond that scrolls
 *  sideways instead of squeezing the rest. */
export function ResizableTable<C extends Col>({
  name,
  columns,
  renderHead,
  headProps,
  children,
  groups,
}: Props<C>) {
  const [widths, setWidths] = useState(() => loadWidths(name, columns))
  const [dragging, setDragging] = useState<string | null>(null)
  const wrapRef = useRef<HTMLDivElement>(null)
  const drag = useRef<{ key: string; startX: number; startWidth: number } | null>(null)
  const scroll = useRef({ top: 0, left: 0 })
  const headRef = useRef<HTMLTableSectionElement>(null)

  // Publish the header's height as --head-h, so a row can stick right under the header.
  useEffect(() => {
    const wrap = wrapRef.current
    const head = headRef.current
    if (!wrap || !head) return
    const publish = () => {
      if (head.offsetHeight) wrap.style.setProperty('--head-h', head.offsetHeight + 'px')
    }
    const watch = new ResizeObserver(publish)
    watch.observe(head)
    publish()
    return () => watch.disconnect()
  }, [])

  // A hidden tab (display: none) forgets how far it was scrolled. Remember it while
  // the frame is showing, and put it back when it shows again.
  useEffect(() => {
    const wrap = wrapRef.current
    if (!wrap) return
    const remember = () => {
      if (wrap.clientWidth) scroll.current = { top: wrap.scrollTop, left: wrap.scrollLeft }
    }
    const restore = new ResizeObserver(() => {
      if (!wrap.clientWidth) return // hidden
      wrap.scrollTop = scroll.current.top
      wrap.scrollLeft = scroll.current.left
    })
    wrap.addEventListener('scroll', remember)
    restore.observe(wrap)
    return () => {
      wrap.removeEventListener('scroll', remember)
      restore.disconnect()
    }
  }, [])

  const last = columns[columns.length - 1].key
  const others = columns.slice(0, -1).reduce((sum, c) => sum + widths[c.key], 0)

  function startDrag(e: PointerEvent<HTMLSpanElement>, key: string) {
    e.preventDefault()
    e.currentTarget.setPointerCapture(e.pointerId)
    const th = e.currentTarget.parentElement as HTMLElement
    // measured as shown, not as stored
    drag.current = { key, startX: e.clientX, startWidth: th.getBoundingClientRect().width }
    setDragging(key)
  }

  function moveDrag(e: PointerEvent<HTMLSpanElement>) {
    const d = drag.current
    if (!d) return
    const width = Math.max(MIN_WIDTH, d.startWidth + e.clientX - d.startX)
    setWidths((w) => ({ ...w, [d.key]: width }))
  }

  function endDrag() {
    if (!drag.current) return
    drag.current = null
    setDragging(null)
    saveWidths(name, widths)
  }

  // the last column has no width, so it takes whatever the frame has left
  const tableStyle = { width: '100%', minWidth: others + widths[last] }
  const colgroup = (
    <colgroup>
      {columns.map((c) => (
        <col key={c.key} style={{ width: c.key === last ? undefined : widths[c.key] }} />
      ))}
    </colgroup>
  )

  return (
    <div className="grid-wrap" ref={wrapRef}>
      <table className={groups ? 'grid-head' : undefined} style={tableStyle}>
        {colgroup}
        <thead ref={headRef}>
          <tr>
            {columns.map((c) => {
              const hp = headProps?.(c) ?? {}
              const className = [hp.className, c.bare ? 'bare' : ''].filter(Boolean).join(' ')
              return (
                <th
                  key={c.key}
                  scope="col"
                  {...hp}
                  className={className || undefined}
                  aria-label={c.bare ? c.label : undefined}
                >
                  <div className="head">{c.bare ? null : renderHead(c)}</div>
                  {!c.bare && (
                    <span
                      className={'resizer' + (dragging === c.key ? ' active' : '')}
                      title="Drag to resize"
                      onPointerDown={(e) => startDrag(e, c.key)}
                      onPointerMove={moveDrag}
                      onPointerUp={endDrag}
                      onPointerCancel={endDrag}
                    />
                  )}
                </th>
              )
            })}
          </tr>
        </thead>
        {!groups && <tbody>{children}</tbody>}
      </table>
      {groups?.map((g) => (
        <table key={g.key} className="grid-group" style={tableStyle}>
          {colgroup}
          <tbody>{g.rows}</tbody>
        </table>
      ))}
    </div>
  )
}
