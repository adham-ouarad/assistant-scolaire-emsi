import { useState } from 'react'
import { NavLink, Route, Routes } from 'react-router-dom'
import { BookOpenCheck, ClipboardCheck, Compass, GraduationCap, LayoutDashboard, MessageCircle, Moon, Search, Sun } from 'lucide-react'
import Chat from './pages/Chat'
import Admin from './pages/Admin'
import TrackTicket from './pages/TrackTicket'
import LevelTest from './pages/LevelTest'
import Orientation from './pages/Orientation'
import Quiz from './pages/Quiz'

function ThemeToggle() {
  const [dark, setDark] = useState(document.documentElement.classList.contains('dark'))
  const toggle = () => {
    const next = !dark
    document.documentElement.classList.toggle('dark', next)
    localStorage.theme = next ? 'dark' : 'light'
    setDark(next)
  }
  return (
    <button onClick={toggle} aria-label="Changer le thème"
      className="rounded-xl p-2 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800">
      {dark ? <Sun size={18} /> : <Moon size={18} />}
    </button>
  )
}

const link = ({ isActive }) =>
  `flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-medium transition ${
    isActive
      ? 'bg-brand-600 text-white shadow-sm'
      : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
  }`

export default function App() {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-20 border-b border-slate-200/70 bg-white/80 backdrop-blur dark:border-slate-800 dark:bg-slate-900/80">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-brand-500 to-indigo-600 text-white shadow">
              <GraduationCap size={20} />
            </div>
            <div className="leading-tight">
              <p className="font-semibold">Assistant scolaire</p>
              <p className="text-xs text-slate-500 dark:text-slate-400">Toujours là pour répondre</p>
            </div>
          </div>
          <nav className="flex items-center gap-1">
            <NavLink to="/" end className={link}><MessageCircle size={16} /><span className="hidden sm:inline">Chat</span></NavLink>
            <NavLink to="/test" className={link}><ClipboardCheck size={16} /><span className="hidden sm:inline">Test de niveau</span></NavLink>
            <NavLink to="/quiz" className={link}><BookOpenCheck size={16} /><span className="hidden sm:inline">Quiz</span></NavLink>
            <NavLink to="/orientation" className={link}><Compass size={16} /><span className="hidden sm:inline">Orientation</span></NavLink>
            <NavLink to="/suivi" className={link}><Search size={16} /><span className="hidden sm:inline">Suivre un ticket</span></NavLink>
            <NavLink to="/admin" className={link}><LayoutDashboard size={16} /><span className="hidden sm:inline">Admin</span></NavLink>
            <ThemeToggle />
          </nav>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
        <Routes>
          <Route path="/" element={<Chat />} />
          <Route path="/test" element={<LevelTest />} />
          <Route path="/quiz" element={<Quiz />} />
          <Route path="/orientation" element={<Orientation />} />
          <Route path="/suivi" element={<TrackTicket />} />
          <Route path="/admin" element={<Admin />} />
        </Routes>
      </main>
    </div>
  )
}
