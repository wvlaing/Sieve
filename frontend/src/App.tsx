import { useEffect, useState } from 'react'
import { getJSON, type Settings } from './api'
import { FiltersTab } from './tabs/FiltersTab'
import { JobsTab } from './tabs/JobsTab'
import { OrgsTab } from './tabs/OrgsTab'
import { SettingsButton } from './components/SettingsButton'

const TABS = [
  ['jobs', 'Jobs'],
  ['orgs', 'Orgs'],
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
  const [settings, setSettings] = useState<Settings | null>(null)
  // spots in the header that the Home tab draws its search, status and refresh into
  const [searchSlot, setSearchSlot] = useState<HTMLElement | null>(null)
  const [statusSlot, setStatusSlot] = useState<HTMLElement | null>(null)
  const [refreshSlot, setRefreshSlot] = useState<HTMLElement | null>(null)

  useEffect(() => {
    getJSON<Settings>('/api/settings').then(setSettings).catch(console.error)
  }, [])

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
        <h1>Sieve</h1>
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
        <div className="header-settings">
          <SettingsButton
            settings={settings}
            onSaved={(s) => {
              setSettings(s)
              setJobsVersion((v) => v + 1) // days shown changes which jobs there are
            }}
          />
        </div>
      </header>

      <main>
        <section className="home" hidden={tab !== 'jobs'}>
          <JobsTab
            jobsVersion={jobsVersion}
            pageSize={settings?.page_size ?? 500}
            visible={tab === 'jobs'}
            slots={{ search: searchSlot, status: statusSlot, refresh: refreshSlot }}
          />
        </section>
        <section className="companies" hidden={tab !== 'orgs'}>
          <OrgsTab
            visible={tab === 'orgs'}
            onChanged={() => setJobsVersion((v) => v + 1)}
            slots={{ search: searchSlot, status: statusSlot, refresh: refreshSlot }}
          />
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
        <p>&copy; 2026 Sieve</p>
      </footer>
    </>
  )
}

export default App