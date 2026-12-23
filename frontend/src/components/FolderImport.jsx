import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, Copy, Download, FileSpreadsheet, FileText, FolderInput, Play, Square, XCircle } from 'lucide-react'
import { api } from '../api'
import { Button, Card, Input, Label, Spinner } from './ui'

const TONE = {
  'importé': 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300',
  'serait importé': 'bg-sky-100 text-sky-800 dark:bg-sky-900/40 dark:text-sky-300',
  'doublon': 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
  'conflit': 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300',
  'erreur': 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300',
}
const fmtSec = s => s == null ? '' : s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`

function Reports({ refreshKey }) {
  const [list, setList] = useState([])
  const [error, setError] = useState('')
  useEffect(() => { api.importReports().then(setList).catch(e => setError(e.message)) }, [refreshKey])
  const open = (id, name) => api.openReport(id, name).catch(e => setError(e.message))
  return (
    <Card>
      <h3 className="mb-3 font-semibold">Rapports d'import</h3>
      {error && <p className="text-sm text-red-600">{error}</p>}
      {list.length === 0 ? <p className="text-sm text-slate-400">Aucun import pour l'instant.</p> : (
        <table className="w-full text-left text-sm">
          <thead><tr className="text-xs text-slate-500"><th className="py-1 font-medium">Date</th><th className="font-medium">Dossier</th><th className="font-medium">Résultat</th><th /></tr></thead>
          <tbody>
            {list.map(r => (
              <tr key={r.id} className="border-t border-slate-100 dark:border-slate-800">
                <td className="whitespace-nowrap py-2 pr-3">{r.id.slice(6, 8)}/{r.id.slice(4, 6)} {r.id.slice(9, 11)}:{r.id.slice(11, 13)}{r.dry_run && <span className="ml-1 text-xs text-sky-600">simulation</span>}</td>
                <td className="max-w-[260px] truncate pr-3 text-xs text-slate-500" title={r.folder}>{r.folder}</td>
                <td className="pr-3 text-xs">{Object.entries(r.counts || {}).map(([k, v]) => `${v} ${k}`).join(' · ') || '—'}</td>
                <td className="whitespace-nowrap text-right">
                  <Button variant="ghost" className="!px-2 !py-1 text-xs" onClick={() => open(r.id, 'rapport.html')}><FileText size={14} /> HTML</Button>
                  <Button variant="ghost" className="!px-2 !py-1 text-xs" onClick={() => open(r.id, 'rapport.csv')}><FileSpreadsheet size={14} /> CSV</Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  )
}

function DownloadWatch({ reloadStats }) {
  const [w, setW] = useState(null)
  const [form, setForm] = useState(null)
  const [error, setError] = useState('')
  const last = useRef(0)
  const load = useCallback(() => api.watchStatus().then(s => {
    setW(s)
    setForm(f => f || { folder: s.folder, default_filiere: s.default_filiere || '' })
    const n = s.counts?.['importé'] || 0
    if (n !== last.current) { last.current = n; reloadStats?.() }
  }).catch(e => setError(e.message)), [reloadStats])
  useEffect(() => { load(); const t = setInterval(load, 3000); return () => clearInterval(t) }, [load])
  async function save(enabled) {
    setError('')
    try { setW(await api.watchSet({ enabled, folder: form.folder, default_filiere: form.default_filiere })) } catch (e) { setError(e.message) }
  }
  if (!w || !form) return null
  return (
    <Card className="space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-emerald-50 text-emerald-600 dark:bg-emerald-900/30"><Download size={20} /></div>
          <div>
            <h3 className="font-semibold">Import automatique des téléchargements</h3>
            <p className="text-sm text-slate-500 dark:text-slate-400">Chaque PDF enregistré dans ce dossier est ajouté au chatbot en quelques secondes. Les autres fichiers de l'ordinateur ne sont jamais lus.</p>
          </div>
        </div>
        <span className={`shrink-0 rounded-full px-3 py-1 text-xs font-semibold ${w.enabled ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300' : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'}`}>
          {w.enabled ? (w.current ? 'Import en cours…' : 'Actif') : 'Arrêté'}
        </span>
      </div>
      <div className="grid gap-4 sm:grid-cols-[1fr_180px]">
        <div><Label>Dossier surveillé</Label><Input value={form.folder} onChange={e => setForm({ ...form, folder: e.target.value })} /></div>
        <div><Label>Filière par défaut</Label><Input value={form.default_filiere} onChange={e => setForm({ ...form, default_filiere: e.target.value })} placeholder="AP = 1ère/2ème année" /></div>
      </div>
      {(error || w.error) && <p className="text-sm text-red-600">{error || w.error}</p>}
      <div className="flex flex-wrap items-center gap-2">
        {w.enabled
          ? <><Button variant="outline" onClick={() => save(false)}><Square size={14} /> Arrêter</Button><Button variant="ghost" onClick={() => save(true)}>Enregistrer les réglages</Button></>
          : <Button onClick={() => save(true)}><Play size={16} /> Activer</Button>}
        {w.enabled && <span className="text-xs text-slate-500">{w.waiting > 0 ? `${w.waiting} fichier(s) en cours de téléchargement` : `Vérifié à ${w.last_scan || '—'}`}</span>}
      </div>
      {w.current && <p className="truncate text-xs text-slate-500">En cours : {w.current}</p>}
      {w.history.length > 0 && (
        <div className="max-h-72 overflow-auto rounded-xl border border-slate-200 dark:border-slate-800">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-slate-50 dark:bg-slate-800"><tr><th className="px-3 py-2">Heure</th><th className="px-3 py-2">Statut</th><th className="px-3 py-2">Fichier</th><th className="px-3 py-2">Catégorie · détail</th></tr></thead>
            <tbody>
              {w.history.map(h => (
                <tr key={h.at + h.path} className="border-t border-slate-100 align-top dark:border-slate-800">
                  <td className="whitespace-nowrap px-3 py-2 text-slate-400">{h.at}</td>
                  <td className="px-3 py-2"><span className={`whitespace-nowrap rounded-full px-2 py-0.5 font-semibold ${TONE[h.status] || ''}`}>{h.status}</span></td>
                  <td className="px-3 py-2 font-medium">{h.file}</td>
                  <td className="px-3 py-2">{h.status === 'importé' ? `${h.category}${h.doc_type ? ` · ${h.doc_type}` : ''} · ${h.chunks} passages` : h.message}
                    {h.warnings?.length > 0 && <p className="text-amber-700 dark:text-amber-400">{h.warnings.join(' · ')}</p>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

export default function FolderImport({ reloadStats }) {
  const [form, setForm] = useState({ folder: localStorage.importFolder || '', csv_path: '', default_filiere: '', dry_run: true, update: false })
  const [status, setStatus] = useState(null)
  const [error, setError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const wasRunning = useRef(false)

  const poll = useCallback(async () => {
    try {
      const s = await api.importStatus()
      setStatus(s)
      if (wasRunning.current && s.state !== 'en cours') { setRefreshKey(k => k + 1); reloadStats?.() }
      wasRunning.current = s.state === 'en cours'
    } catch (e) { setError(e.message) }
  }, [reloadStats])
  useEffect(() => { poll() }, [poll])
  useEffect(() => {
    if (status?.state !== 'en cours') return
    const t = setInterval(poll, 1000)
    return () => clearInterval(t)
  }, [status?.state, poll])

  async function start(e) {
    e.preventDefault()
    setError('')
    localStorage.importFolder = form.folder
    try { await api.importStart({ ...form, csv_path: form.csv_path || null, default_filiere: form.default_filiere || null }); wasRunning.current = true; poll() }
    catch (err) { setError(err.message) }
  }

  const running = status?.state === 'en cours'
  const pct = status?.total ? Math.round((status.done / status.total) * 100) : 0
  const set = k => e => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  return (
    <div className="space-y-5">
      <DownloadWatch reloadStats={reloadStats} />
      <Card>
        <form onSubmit={start} className="space-y-4">
          <div className="flex items-start gap-3">
            <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-700/30"><FolderInput size={20} /></div>
            <div>
              <h3 className="font-semibold">Importer un dossier de PDF</h3>
              <p className="text-sm text-slate-500 dark:text-slate-400">
                Rangez les fichiers comme <code className="rounded bg-slate-100 px-1 dark:bg-slate-800">IIR/S6/Programmation Java/cours.pdf</code> ou ajoutez un
                <code className="mx-1 rounded bg-slate-100 px-1 dark:bg-slate-800">metadata.csv</code>. Les doublons sont ignorés et chaque document est vérifié en base.
              </p>
            </div>
          </div>
          <div><Label>Dossier sur ce serveur</Label><Input required value={form.folder} onChange={set('folder')} placeholder="C:\Users\...\Documents\EMSI" disabled={running} /></div>
          <div className="grid gap-4 sm:grid-cols-[1fr_180px]">
            <div><Label>Fichier CSV de métadonnées (facultatif)</Label><Input value={form.csv_path} onChange={set('csv_path')} placeholder="par défaut : metadata.csv dans le dossier" disabled={running} /></div>
            <div><Label>Filière par défaut</Label><Input value={form.default_filiere} onChange={set('default_filiere')} placeholder="ex. IIR" disabled={running} /></div>
          </div>
          <div className="flex flex-wrap gap-5 text-sm">
            <label className="flex items-center gap-2"><input type="checkbox" checked={form.dry_run} onChange={set('dry_run')} disabled={running} /> Simulation (n'écrit rien, montre ce qui serait importé)</label>
            <label className="flex items-center gap-2"><input type="checkbox" checked={form.update} onChange={set('update')} disabled={running} /> Remplacer un document de même nom au contenu différent</label>
          </div>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <div className="flex gap-2">
            <Button disabled={running || !form.folder}><Play size={16} /> {form.dry_run ? 'Lancer la simulation' : "Lancer l'import"}</Button>
            {running && <Button type="button" variant="outline" onClick={() => api.importCancel().then(poll)}><Square size={14} /> Arrêter</Button>}
          </div>
        </form>
      </Card>

      {status && status.state !== 'aucun' && (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 font-semibold">
              {running ? <Spinner /> : status.state === 'terminé' ? <CheckCircle2 size={18} className="text-emerald-600" /> : <AlertTriangle size={18} className="text-amber-600" />}
              {status.dry_run ? 'Simulation' : 'Import'} {status.state}
            </h3>
            <p className="text-sm tabular-nums text-slate-500">{status.done} / {status.total} PDF · {fmtSec(status.elapsed)}{status.eta ? ` · reste ~${fmtSec(status.eta)}` : ''}</p>
          </div>
          <div className="h-2 rounded-full bg-slate-100 dark:bg-slate-800" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
            <div className="h-2 rounded-full bg-brand-500 transition-all" style={{ width: `${pct}%` }} />
          </div>
          {running && status.current && <p className="truncate text-xs text-slate-500">En cours : {status.current}</p>}
          {status.error && <p className="flex items-center gap-1 text-sm text-red-600"><XCircle size={14} /> {status.error}</p>}
          <div className="flex flex-wrap gap-2">
            {Object.entries(status.counts).map(([k, v]) => <span key={k} className={`rounded-full px-3 py-1 text-xs font-semibold ${TONE[k] || TONE.doublon}`}>{v} {k}</span>)}
          </div>
          {status.items.length > 0 && (
            <div className="max-h-96 overflow-auto rounded-xl border border-slate-200 dark:border-slate-800">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-slate-50 dark:bg-slate-800"><tr><th className="px-3 py-2">Statut</th><th className="px-3 py-2">Fichier</th><th className="px-3 py-2">Catégorie · type</th><th className="px-3 py-2">Détail</th></tr></thead>
                <tbody>
                  {[...status.items].reverse().map(i => (
                    <tr key={i.path} className="border-t border-slate-100 align-top dark:border-slate-800">
                      <td className="px-3 py-2"><span className={`whitespace-nowrap rounded-full px-2 py-0.5 font-semibold ${TONE[i.status] || ''}`}>{i.status}</span></td>
                      <td className="px-3 py-2"><p className="font-medium">{i.file}</p><p className="text-slate-400">{i.path}</p></td>
                      <td className="px-3 py-2">{i.category}{i.doc_type ? ` · ${i.doc_type}` : ''}{i.chunks ? <span className="text-slate-400"> · {i.chunks} passages</span> : null}</td>
                      <td className="px-3 py-2">{i.message}{i.warnings?.length > 0 && <p className="text-amber-700 dark:text-amber-400">{i.warnings.join(' · ')}</p>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {!running && status.report && (
            <div className="flex gap-2">
              <Button variant="outline" onClick={() => api.openReport(status.report, 'rapport.html')}><FileText size={16} /> Rapport HTML</Button>
              <Button variant="outline" onClick={() => api.openReport(status.report, 'rapport.csv')}><FileSpreadsheet size={16} /> Rapport CSV</Button>
            </div>
          )}
        </Card>
      )}

      <Card className="text-sm">
        <h3 className="mb-2 flex items-center gap-2 font-semibold"><Copy size={16} /> Modèle de metadata.csv</h3>
        <p className="mb-2 text-slate-500 dark:text-slate-400">Pour les fichiers que le classement automatique ne reconnaît pas. Séparateur <b>;</b> ou <b>,</b>.</p>
        <pre className="overflow-auto rounded-xl bg-slate-50 p-3 text-xs dark:bg-slate-800/60">{`fichier;filiere;semestre;module;type;source_url
Cours chapitre 3.pdf;IIR;S6;SQL Server (T-SQL);Cours;https://...
TD2.pdf;GC;S5;Béton armé;TD;`}</pre>
      </Card>

      <Reports refreshKey={refreshKey} />
    </div>
  )
}
