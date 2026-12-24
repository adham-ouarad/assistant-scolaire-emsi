import { useCallback, useEffect, useState } from 'react'
import {
  AlertCircle, CheckCircle2, Clock, FileText, Inbox, KeyRound, LogOut, Search, Trash2, UploadCloud,
} from 'lucide-react'
import { api } from '../api'
import {
  Badge, Button, Card, Input, Label, PRIORITY, STATUS, Select, Spinner, Textarea,
} from '../components/ui'
import TestResult from '../components/TestResult'
import Insights from '../components/Insights'
import FolderImport from '../components/FolderImport'
import AccessPanel from '../components/AccessPanel'
import ReviewPanel from '../components/ReviewPanel'
import BackupPanel from '../components/BackupPanel'

// ---------- login ----------

function Login({ onLogin }) {
  const [token, setToken] = useState('')
  const [error, setError] = useState('')
  async function submit(e) {
    e.preventDefault()
    api.setToken(token)
    try { await api.stats(); onLogin() }
    catch { api.logout(); setError('Token invalide') }
  }
  return (
    <div className="grid min-h-[60vh] place-items-center">
      <Card className="w-full max-w-sm">
        <div className="mb-4 grid h-12 w-12 place-items-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-700/30 dark:text-brand-100">
          <KeyRound />
        </div>
        <h1 className="text-xl font-semibold">Espace administration</h1>
        <p className="mb-4 text-sm text-slate-500">Saisissez le token admin pour continuer.</p>
        <form onSubmit={submit} className="space-y-3">
          <Input type="password" autoFocus required value={token} onChange={e => setToken(e.target.value)} placeholder="Token admin" />
          {error && <p className="text-sm text-red-600">{error}</p>}
          <Button className="w-full">Connexion</Button>
        </form>
      </Card>
    </div>
  )
}

// ---------- stats ----------

function Stat({ icon: Icon, label, value, tone }) {
  return (
    <Card className="flex items-center gap-4">
      <div className={`grid h-11 w-11 place-items-center rounded-xl ${tone}`}><Icon size={20} /></div>
      <div>
        <p className="text-2xl font-bold">{value ?? '–'}</p>
        <p className="text-xs text-slate-500 dark:text-slate-400">{label}</p>
      </div>
    </Card>
  )
}

// ---------- tickets ----------

function TicketDetail({ ticket, onSaved }) {
  const [status, setStatus] = useState(ticket.status)
  const [response, setResponse] = useState(ticket.staff_response || '')
  const [busy, setBusy] = useState(false)
  useEffect(() => { setStatus(ticket.status); setResponse(ticket.staff_response || '') }, [ticket])

  async function save(nextStatus = status) {
    setBusy(true)
    try { onSaved(await api.updateTicket(ticket.id, { status: nextStatus, staff_response: response || null })) }
    finally { setBusy(false) }
  }

  return (
    <Card className="animate-pop sticky top-20 space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-slate-400">#{ticket.id}</span>
        <Badge map={STATUS} value={ticket.status} />
        <Badge map={PRIORITY} value={ticket.priority} />
      </div>
      <h2 className="text-lg font-semibold">{ticket.subject}</h2>
      <div className="text-sm text-slate-500 dark:text-slate-400">
        {ticket.student_name}{ticket.student_email && <> · {ticket.student_email}</>} · {ticket.category}
        <br />{new Date(ticket.created_at).toLocaleString('fr-FR')}
      </div>
      <p className="rounded-xl bg-slate-50 p-3 text-sm dark:bg-slate-800">{ticket.question}</p>
      {ticket.ai_answer && (
        <details className="text-sm">
          <summary className="cursor-pointer text-slate-500">Réponse donnée par l'IA</summary>
          <p className="mt-2 rounded-xl border border-dashed border-slate-300 p-3 text-slate-600 dark:border-slate-700 dark:text-slate-300">{ticket.ai_answer}</p>
        </details>
      )}
      <div>
        <Label>Réponse à l'élève {ticket.student_email && '(envoyée par email)'}</Label>
        <Textarea rows={5} value={response} onChange={e => setResponse(e.target.value)} placeholder="Rédigez votre réponse…" />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Select className="!w-auto" value={status} onChange={e => setStatus(e.target.value)}>
          {Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </Select>
        <Button variant="outline" disabled={busy} onClick={() => save()}>Enregistrer</Button>
        <Button disabled={busy || !response.trim()} onClick={() => save('resolved')} className="ml-auto">
          {busy ? <Spinner /> : <CheckCircle2 size={16} />} Répondre et résoudre
        </Button>
      </div>
    </Card>
  )
}

function Tickets({ reloadStats }) {
  const [list, setList] = useState([])
  const [filter, setFilter] = useState('')
  const [q, setQ] = useState('')
  const [selected, setSelected] = useState(null)
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    setLoading(true)
    try { setList(await api.tickets(filter)) } finally { setLoading(false) }
  }, [filter])
  useEffect(() => { load() }, [load])

  const shown = list.filter(t =>
    !q || `${t.subject} ${t.student_name} ${t.question}`.toLowerCase().includes(q.toLowerCase()))

  const tabs = [['', 'Tous'], ...Object.entries(STATUS).map(([k, v]) => [k, v.label])]

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_420px]">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-xl bg-slate-100 p-1 dark:bg-slate-800">
            {tabs.map(([k, label]) => (
              <button key={k} onClick={() => setFilter(k)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  filter === k ? 'bg-white shadow-sm dark:bg-slate-950' : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'}`}>
                {label}
              </button>
            ))}
          </div>
          <div className="relative ml-auto">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <Input className="!w-56 pl-8" placeholder="Rechercher…" value={q} onChange={e => setQ(e.target.value)} />
          </div>
        </div>

        {loading ? (
          <div className="grid place-items-center py-16 text-slate-400"><Spinner size={24} /></div>
        ) : shown.length === 0 ? (
          <Card className="grid place-items-center py-16 text-center text-slate-500">
            <Inbox className="mb-2" /> Aucun ticket
          </Card>
        ) : shown.map(t => (
          <button key={t.id} onClick={() => setSelected(t)}
            className={`block w-full rounded-2xl border bg-white p-4 text-left transition hover:shadow-md dark:bg-slate-900 ${
              selected?.id === t.id ? 'border-brand-500 ring-4 ring-brand-500/10' : 'border-slate-200/70 dark:border-slate-800'}`}>
            <div className="flex items-center gap-2">
              {t.priority === 'high' && <span className="h-2 w-2 rounded-full bg-red-500" />}
              <span className="truncate font-medium">{t.subject}</span>
              <span className="ml-auto"><Badge map={STATUS} value={t.status} /></span>
            </div>
            <p className="mt-1 line-clamp-1 text-sm text-slate-500 dark:text-slate-400">{t.question}</p>
            <p className="mt-2 text-xs text-slate-400">#{t.id} · {t.student_name} · {new Date(t.created_at).toLocaleDateString('fr-FR')}</p>
          </button>
        ))}
      </div>

      <div>
        {selected ? (
          <TicketDetail ticket={selected} onSaved={t => {
            setSelected(t)
            setList(l => l.map(x => (x.id === t.id ? t : x)))
            reloadStats()
          }} />
        ) : (
          <Card className="grid place-items-center py-20 text-sm text-slate-400">Sélectionnez un ticket</Card>
        )}
      </div>
    </div>
  )
}

// ---------- documents ----------

function Documents({ reloadStats }) {
  const [docs, setDocs] = useState([])
  const [category, setCategory] = useState('general')
  const [drag, setDrag] = useState(false)
  const [uploading, setUploading] = useState([])
  const [error, setError] = useState('')

  const load = useCallback(async () => setDocs(await api.documents()), [])
  useEffect(() => { load() }, [load])

  async function upload(files) {
    setError('')
    for (const file of files) {
      setUploading(u => [...u, file.name])
      const form = new FormData()
      form.append('file', file)
      form.append('category', category)
      try { await api.uploadDocument(form) }
      catch (e) { setError(`${file.name} : ${e.message}`) }
      finally { setUploading(u => u.filter(n => n !== file.name)) }
    }
    load(); reloadStats()
  }

  async function remove(d) {
    if (!confirm(`Supprimer « ${d.filename} » de la base de connaissances ?`)) return
    await api.deleteDocument(d.id)
    load(); reloadStats()
  }

  return (
    <div className="space-y-6">
      <Card>
        <div className="mb-3 flex items-end gap-3">
          <div className="w-56">
            <Label>Catégorie des nouveaux documents</Label>
            <Input value={category} onChange={e => setCategory(e.target.value)} />
          </div>
        </div>
        <label
          onDragOver={e => { e.preventDefault(); setDrag(true) }}
          onDragLeave={() => setDrag(false)}
          onDrop={e => { e.preventDefault(); setDrag(false); upload([...e.dataTransfer.files]) }}
          className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-10 text-center transition ${
            drag ? 'border-brand-500 bg-brand-50 dark:bg-brand-700/20' : 'border-slate-300 hover:border-brand-500 dark:border-slate-700'}`}>
          <UploadCloud size={36} className="mb-2 text-brand-500" />
          <p className="font-medium">Glissez vos fichiers ici ou cliquez pour parcourir</p>
          <p className="text-sm text-slate-500">PDF, TXT, MD, CSV — règlement, emplois du temps, annonces…</p>
          <input type="file" multiple accept=".pdf,.txt,.md,.csv" className="hidden"
            onChange={e => { upload([...e.target.files]); e.target.value = '' }} />
        </label>
        {uploading.map(n => (
          <p key={n} className="mt-3 flex items-center gap-2 text-sm text-slate-500"><Spinner /> Indexation de {n}…</p>
        ))}
        {error && <p className="mt-3 flex items-center gap-2 text-sm text-red-600"><AlertCircle size={16} />{error}</p>}
      </Card>

      <Card className="overflow-hidden !p-0">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500 dark:bg-slate-800/60">
            <tr><th className="px-5 py-3">Document</th><th className="px-5 py-3">Catégorie</th><th className="px-5 py-3">Type</th><th className="px-5 py-3">Passages</th><th className="px-5 py-3">Ajouté le</th><th /></tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {docs.length === 0 && <tr><td colSpan={6} className="px-5 py-10 text-center text-slate-400">Aucun document indexé</td></tr>}
            {docs.map(d => (
              <tr key={d.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                <td className="px-5 py-3"><span className="flex items-center gap-2 font-medium"><FileText size={16} className="text-brand-500" /><button onClick={() => api.openDocument(d.id).catch(e => alert(e.message))} title={d.has_file ? 'Ouvrir le fichier' : 'Fichier original supprimé : afficher le texte'} className="text-left hover:text-brand-600 hover:underline">{d.filename}</button>{!d.has_file && <span className="text-[10px] font-normal text-slate-400">texte</span>}{/^https?:\/\//.test(d.source_url || '') && <a href={d.source_url} target="_blank" rel="noopener noreferrer" className="text-xs font-normal text-brand-600 hover:underline">source</a>}</span></td>
                <td className="px-5 py-3"><span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs dark:bg-slate-800">{d.category}</span></td>
                <td className="px-5 py-3 text-xs text-slate-500">{d.doc_type || '—'}</td>
                <td className="px-5 py-3">{d.chunks}</td>
                <td className="px-5 py-3 text-slate-500">{new Date(d.created_at).toLocaleDateString('fr-FR')}</td>
                <td className="px-5 py-3 text-right">
                  <Button variant="danger" className="!p-2" onClick={() => remove(d)} title="Supprimer"><Trash2 size={16} /></Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}

// ---------- level test results ----------

const LEVEL_BADGE = {
  'Avancé': 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300',
  'Intermédiaire': 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/40 dark:text-indigo-300',
  'Débutant': 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300',
}

function TestResults() {
  const [rows, setRows] = useState(null)
  const [open, setOpen] = useState(null)
  useEffect(() => { api.testResults().then(setRows) }, [])

  if (!rows) return <div className="grid place-items-center py-16 text-slate-400"><Spinner size={24} /></div>
  if (open) return (
    <div className="space-y-4">
      <Button variant="ghost" onClick={() => setOpen(null)}>← Retour à la liste</Button>
      <TestResult result={open} />
    </div>
  )
  return (
    <Card className="overflow-hidden !p-0">
      <table className="w-full text-sm">
        <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500 dark:bg-slate-800/60">
          <tr><th className="px-5 py-3">Élève</th><th className="px-5 py-3">Matière</th><th className="px-5 py-3">Score</th><th className="px-5 py-3">Niveau</th><th className="px-5 py-3">Chapitre le plus faible</th><th className="px-5 py-3">Date</th></tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
          {rows.length === 0 && <tr><td colSpan={6} className="px-5 py-10 text-center text-slate-400">Aucun test passé pour le moment</td></tr>}
          {rows.map(r => {
            const weakest = Object.values(r.topic_scores || {}).sort((a, b) => a.percent - b.percent)[0]
            return (
              <tr key={r.id} onClick={() => setOpen(r)} className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/40">
                <td className="px-5 py-3 font-medium">{r.student_name}</td>
                <td className="px-5 py-3">{r.subject_name}</td>
                <td className="px-5 py-3 font-semibold">{r.score}/100</td>
                <td className="px-5 py-3"><span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${LEVEL_BADGE[r.level] || ''}`}>{r.level}</span></td>
                <td className="px-5 py-3 text-slate-500">{weakest ? `${weakest.name} (${weakest.percent} %)` : '–'}</td>
                <td className="px-5 py-3 text-slate-500">{new Date(r.finished_at).toLocaleDateString('fr-FR')}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </Card>
  )
}

// ---------- page ----------

export default function Admin() {
  const [logged, setLogged] = useState(api.hasToken())
  const [tab, setTab] = useState('tickets')
  const [stats, setStats] = useState(null)

  const loadStats = useCallback(() => {
    api.stats().then(setStats).catch(e => { if (e.status === 401) { api.logout(); setLogged(false) } })
  }, [])
  useEffect(() => { if (logged) loadStats() }, [logged, loadStats])

  if (!logged) return <Login onLogin={() => setLogged(true)} />

  const t = stats?.tickets || {}
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Tableau de bord</h1>
          <p className="text-slate-500 dark:text-slate-400">Gérez les tickets des élèves et la base de connaissances.</p>
        </div>
        <Button variant="ghost" onClick={() => { api.logout(); setLogged(false) }}><LogOut size={16} /> Déconnexion</Button>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat icon={AlertCircle} label="Tickets ouverts" value={t.open} tone="bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300" />
        <Stat icon={Clock} label="En cours" value={t.in_progress} tone="bg-sky-100 text-sky-700 dark:bg-sky-900/40 dark:text-sky-300" />
        <Stat icon={CheckCircle2} label="Résolus" value={t.resolved} tone="bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300" />
        <Stat icon={FileText} label={`Documents · ${stats?.chunks ?? 0} passages`} value={stats?.documents} tone="bg-brand-50 text-brand-600 dark:bg-brand-700/30 dark:text-brand-100" />
      </div>

      <div className="flex flex-wrap gap-x-6 gap-y-1 border-b border-slate-200 dark:border-slate-800">
        {[['tickets', 'Tickets'], ['review', 'À améliorer'], ['stats', 'Statistiques'], ['documents', 'Documents'], ['import', 'Import'], ['access', 'Accès'], ['backups', 'Sauvegardes'], ['tests', `Tests de niveau${stats?.assessments ? ` (${stats.assessments})` : ''}`]].map(([k, label]) => (
          <button key={k} onClick={() => setTab(k)}
            className={`-mb-px whitespace-nowrap border-b-2 pb-3 pt-2 text-sm font-medium transition ${
              tab === k ? 'border-brand-600 text-brand-600 dark:text-brand-100' : 'border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'}`}>
            {label}
          </button>
        ))}
      </div>

      {tab === 'tickets' && <Tickets reloadStats={loadStats} />}
      {tab === 'documents' && <Documents reloadStats={loadStats} />}
      {tab === 'tests' && <TestResults />}
      {tab === 'stats' && <Insights />}
      {tab === 'import' && <FolderImport reloadStats={loadStats} />}
      {tab === 'access' && <AccessPanel />}
      {tab === 'review' && <ReviewPanel />}
      {tab === 'backups' && <BackupPanel />}
    </div>
  )
}
