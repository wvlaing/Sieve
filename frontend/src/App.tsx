import { useEffect, useState } from 'react'
import { CompaniesTab } from './components/CompaniesTab'
import { FiltersTab } from './components/FiltersTab'
import { JobsTab } from './components/JobsTab'

const TABS = [
  ['jobs', 'Jobs'],
  ['companies', 'Companies'],
  ['filters', 'Filters'],
] as const
type Tab = (typeof TABS)[number][0]

function tabFromHash(): Tab {
  const hash = location.hash.slice(1)
  return TABS.find(([id]) => id === hash)?.[0] ?? 'jobs'
}

function App() {
  const [tab, setTab] = useState(tabFromHash)
  const [jobsVersion, setJobsVersion] = useState(0) // bumped when filters or companies change
  // spots in the header that the Home tab draws its search, status and refresh into
  const [searchSlot, setSearchSlot] = useState<HTMLElement | null>(null)
  const [statusSlot, setStatusSlot] = useState<HTMLElement | null>(null)
  const [refreshSlot, setRefreshSlot] = useState<HTMLElement | null>(null)

  useEffect(() => {
    const sync = () => setTab(tabFromHash())
    window.addEventListener('hashchange', sync)
    window.addEventListener('popstate', sync)
    return () => {
      window.removeEventListener('hashchange', sync)
      window.removeEventListener('popstate', sync)
    }
  }, [])

  // every tab stays mounted (just hidden), so each keeps its sorting and filters
  return (
    <>
      <header>
        <h1>ATS Mesh</h1>
        <nav aria-label="Main">
          <ul>
            {TABS.map(([id, label]) => (
              <li key={id}>
                <a
                  href={'#' + id}
                  aria-current={tab === id ? 'page' : undefined}
                  onClick={(e) => {
                    // plain clicks switch tabs in place (no page navigation); modified
                    // clicks (new tab, etc.) keep the browser's normal behaviour
                    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
                    e.preventDefault()
                    history.pushState(null, '', '#' + id)
                    setTab(id)
                  }}
                >
                  {label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <div className="header-search" ref={setSearchSlot} />
        <div className="header-status" ref={setStatusSlot} />
        <div className="header-refresh" ref={setRefreshSlot} />
      </header>

      <main>
        <section className="home" hidden={tab !== 'jobs'}>
          <JobsTab
            jobsVersion={jobsVersion}
            visible={tab === 'jobs'}
            slots={{ search: searchSlot, status: statusSlot, refresh: refreshSlot }}
          />
        </section>
        <section className="companies" hidden={tab !== 'companies'}>
          <CompaniesTab visible={tab === 'companies'} onChanged={() => setJobsVersion((v) => v + 1)} />
        </section>
        <section className="filters" hidden={tab !== 'filters'}>
          <FiltersTab
            visible={tab === 'filters'}
            onChanged={() => setJobsVersion((v) => v + 1)}
            slots={{ search: searchSlot, status: statusSlot, refresh: refreshSlot }}
          />
        </section>
      </main>

      <footer>
        <p>&copy; 2026 ATS Mesh</p>
      </footer>
    </>
  )
}

export default App
