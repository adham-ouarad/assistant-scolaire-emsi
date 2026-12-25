import { useEffect, useState } from 'react'
import { NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import {
  BookOpenCheck, ClipboardCheck, Compass, GraduationCap, LayoutDashboard, LogOut, Menu,
  MessageSquare, Moon, Search, Sun, X,
} from 'lucide-react'
import { api } from './api'
import { newChatId } from './chats'
import Login from './pages/Login'
import History from './components/History'
import { Spinner } from './components/ui'
import Chat from './pages/Chat'
import Admin from './pages/Admin'
import TrackTicket from './pages/TrackTicket'
import LevelTest from './pages/LevelTest'
import Orientation from './pages/Orientation'
import Quiz from './pages/Quiz'

const NAV = [
  { group: 'Apprendre', items: [
    { to: '/', end: true, icon: MessageSquare, label: 'Assistant' },
    { to: '/quiz', icon: BookOpenCheck, label: 'Quiz du cours' },
    { to: '/test', icon: ClipboardCheck, label: 'Test de niveau' },
    { to: '/orientation', icon: Compass, label: 'Orientation' },
  ] },
  { group: 'Aide', items: [
    { to: '/suivi', icon: Search, label: 'Suivre un ticket' },
  ] },
]

function useDark() {
  const [dark, setDark] = useState(document.documentElement.classList.contains('dark'))
  const toggle = () => {
    const next = !dark
    document.documentElement.classList.toggle('dark', next)
    localStorage.theme = next ? 'dark' : 'light'
    setDark(next)
  }
  return [dark, toggle]
}

const navLink = ({ isActive }) =>
  `group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
    isActive
      ? 'bg-white text-slate-900 shadow-sm ring-1 ring-slate-200 dark:bg-slate-800 dark:text-white dark:ring-slate-700'
      : 'text-slate-600 hover:bg-slate-200/60 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/60 dark:hover:text-slate-100'
  }`

function initials(email) {
  const name = (email || '?').split('@')[0].split(/[._-]/).filter(Boolean)
  return ((name[0]?.[0] || '?') + (name[1]?.[0] || '')).toUpperCase()
}

function Sidebar({ student, onSignOut, onNavigate, chat }) {
  const [dark, toggleDark] = useDark()
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 px-4 pb-6 pt-5">
        <div className="grid h-9 w-9 place-items-center rounded-lg bg-brand-600 text-white shadow-sm">
          <GraduationCap size={19} />
        </div>
        <div className="leading-tight">
          <p className="text-[15px] font-semibold tracking-tight text-slate-900 dark:text-white">Assistant scolaire</p>
          <p className="text-xs text-slate-500 dark:text-slate-400">EMSI</p>
        </div>
      </div>

      <nav className="flex-1 space-y-6 overflow-y-auto px-3">
        {NAV.map(({ group, items }) => (
          <div key={group}>
            <p className="mb-1.5 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">{group}</p>
            <div className="space-y-0.5">
              {items.map(({ to, end, icon: Icon, label }) => (
                <NavLink key={to} to={to} end={end} className={navLink} onClick={onNavigate}>
                  <Icon size={17} className="shrink-0 opacity-80" />{label}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
        <History student={student} current={chat.id} onOpen={chat.open} onNew={() => chat.open(newChatId())} />
      </nav>

      <div className="space-y-1 border-t border-slate-200 p-3 dark:border-slate-800">
        <NavLink to="/admin" className={navLink} onClick={onNavigate}>
          <LayoutDashboard size={17} className="shrink-0 opacity-80" />Administration
        </NavLink>
        <button onClick={toggleDark}
          className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-200/60 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/60 dark:hover:text-slate-100">
          {dark ? <Sun size={17} className="opacity-80" /> : <Moon size={17} className="opacity-80" />}
          {dark ? 'Thème clair' : 'Thème sombre'}
        </button>
        {student && (
          <div className="mt-2 flex items-center gap-3 rounded-lg px-3 py-2">
            <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-slate-200 text-xs font-semibold text-slate-700 dark:bg-slate-700 dark:text-slate-200">
              {initials(student)}
            </div>
            <p className="min-w-0 flex-1 truncate text-xs text-slate-600 dark:text-slate-300" title={student}>{student}</p>
            <button onClick={onSignOut} title="Se déconnecter" aria-label="Se déconnecter"
              className="rounded-md p-1.5 text-slate-400 transition hover:bg-slate-200 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200">
              <LogOut size={16} />
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

export default function App() {
  const [auth, setAuth] = useState(null)        // {require_login, domains} from the server
  const [student, setStudent] = useState(api.student())
  const [menu, setMenu] = useState(false)
  const { pathname } = useLocation()
  const navigate = useNavigate()
  // the open conversation: kept while this tab lives, so changing page or reloading comes back to it
  const [chatId, setChatId] = useState(() => sessionStorage.getItem('chatId') || newChatId())
  useEffect(() => sessionStorage.setItem('chatId', chatId), [chatId])

  useEffect(() => {
    api.authConfig().then(setAuth).catch(() => setAuth({ require_login: false, domains: [] }))
    if (api.student()) api.me().catch(() => {})  // an expired token sends us back to the cover page
    const expired = () => setStudent(null)
    window.addEventListener('auth:expired', expired)
    return () => window.removeEventListener('auth:expired', expired)
  }, [])

  if (!auth) return <div className="grid min-h-screen place-items-center"><Spinner size={24} /></div>
  // the admin page has its own token; everything else needs a signed-in student
  if (auth.require_login && !student && pathname !== '/admin') {
    return <Login domains={auth.domains} inviteRequired={auth.invite_required} onSignedIn={setStudent} />
  }
  const signOut = () => { api.signOut(); setChatId(newChatId()); setStudent(null) }
  const isChat = pathname === '/'
  const chat = { id: isChat ? chatId : null, open: id => { setChatId(id); setMenu(false); navigate('/') } }

  return (
    <div className="flex h-screen overflow-hidden bg-white dark:bg-slate-950">
      {/* sidebar: fixed on desktop, a drawer on phones */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-slate-50 md:block dark:border-slate-800 dark:bg-slate-900/60">
        <Sidebar student={student} onSignOut={signOut} chat={chat} />
      </aside>
      {menu && (
        <div className="fixed inset-0 z-40 md:hidden">
          <div className="absolute inset-0 bg-slate-900/40 backdrop-blur-sm" onClick={() => setMenu(false)} />
          <aside className="animate-pop absolute inset-y-0 left-0 w-72 border-r border-slate-200 bg-slate-50 shadow-xl dark:border-slate-800 dark:bg-slate-900">
            <button onClick={() => setMenu(false)} aria-label="Fermer le menu" className="absolute right-3 top-5 rounded-md p-1.5 text-slate-500 hover:bg-slate-200 dark:hover:bg-slate-800"><X size={18} /></button>
            <Sidebar student={student} onSignOut={signOut} onNavigate={() => setMenu(false)} chat={chat} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-slate-200 px-4 py-3 md:hidden dark:border-slate-800">
          <button onClick={() => setMenu(true)} aria-label="Ouvrir le menu" className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"><Menu size={20} /></button>
          <div className="grid h-7 w-7 place-items-center rounded-md bg-brand-600 text-white"><GraduationCap size={15} /></div>
          <p className="text-sm font-semibold">Assistant scolaire</p>
        </header>
        <main className={`min-h-0 flex-1 ${isChat ? '' : 'overflow-y-auto px-4 py-8 sm:px-8'}`}>
          <Routes>
            <Route path="/" element={<Chat key={chatId} id={chatId} student={student} onNew={() => setChatId(newChatId())} />} />
            <Route path="/test" element={<LevelTest />} />
            <Route path="/quiz" element={<Quiz />} />
            <Route path="/orientation" element={<Orientation />} />
            <Route path="/suivi" element={<TrackTicket />} />
            <Route path="/admin" element={<Admin />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}
