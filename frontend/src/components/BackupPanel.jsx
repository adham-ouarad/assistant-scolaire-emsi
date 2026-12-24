import { useEffect, useState } from 'react'
import { AlertTriangle, DatabaseBackup, FolderOpen } from 'lucide-react'
import { api } from '../api'
import { Button, Card, Spinner } from './ui'

const when = iso => new Date(iso).toLocaleString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

// Admin → Sauvegardes: the daily backups of the database and the documents (app/backup.py)
export default function BackupPanel() {
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')

  const load = () => api.backups().then(setData).catch(e => setError(e.message))
  useEffect(() => { load() }, [])

  async function backupNow() {
    setBusy(true); setError(''); setMsg('')
    try { const r = await api.backupNow(); setMsg(`Sauvegarde créée : ${r.name}`); await load() }
    catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  if (!data) return error ? <p className="text-sm text-red-600">{error}</p> : <Spinner />
  return (
    <div className="space-y-6">
      <Card className="space-y-3">
        <h3 className="flex items-center gap-2 font-semibold"><DatabaseBackup size={18} /> Sauvegarde automatique</h3>
        <p className="text-sm text-slate-500">
          {data.enabled
            ? `Une sauvegarde par jour (base de données, fichiers des documents, réglages), gardée ${data.keep_days} jours. Le fichier .env (mots de passe) n’est jamais copié.`
            : 'La sauvegarde automatique est désactivée (BACKUP_ENABLED=false dans .env).'}
        </p>
        <p className="flex items-center gap-2 break-all text-sm text-slate-600 dark:text-slate-300"><FolderOpen size={15} className="shrink-0" /> {data.folder}</p>
        {data.last_error && <p className="flex items-center gap-2 text-sm text-red-600"><AlertTriangle size={15} /> Dernière tentative échouée : {data.last_error}</p>}
        <Button disabled={busy} onClick={backupNow}>{busy ? <Spinner /> : <DatabaseBackup size={16} />} Sauvegarder maintenant</Button>
        {msg && <p className="text-sm text-emerald-600">{msg}</p>}
        {error && <p className="text-sm text-red-600">{error}</p>}
      </Card>

      <Card className="p-0">
        <p className="border-b border-slate-200 px-4 py-3 text-sm font-semibold dark:border-slate-800">Sauvegardes ({data.backups.length})</p>
        {data.backups.length === 0
          ? <p className="px-4 py-3 text-sm text-slate-500">Aucune sauvegarde pour l’instant : la première est faite quelques minutes après le démarrage.</p>
          : (
            <ul className="divide-y divide-slate-200 dark:divide-slate-800">
              {data.backups.map(b => (
                <li key={b.name} className="flex items-center justify-between gap-3 px-4 py-2 text-sm">
                  <span className="truncate">{when(b.created_at)}{b.name.includes('-manuel') && <span className="ml-2 text-xs text-slate-500">(manuelle)</span>}</span>
                  <span className="shrink-0 tabular-nums text-slate-500">{b.size_mb} Mo</span>
                </li>
              ))}
            </ul>
          )}
      </Card>
      <p className="text-xs text-slate-500">Pour restaurer : arrêtez l’assistant, décompressez une sauvegarde dans le dossier data (elle remplace assistant.db), puis relancez restart-server.ps1.</p>
    </div>
  )
}
