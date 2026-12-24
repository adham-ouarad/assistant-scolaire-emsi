import { useCallback, useEffect, useState } from 'react'
import { CheckCircle2, FileQuestion, MessageSquareWarning, RotateCcw, ThumbsDown, ThumbsUp } from 'lucide-react'
import { api } from '../api'
import { Button, Card, Select, Spinner } from './ui'

const when = iso => new Date(iso).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

function Row({ r, onDone, onReopen, busy }) {
  const [open, setOpen] = useState(false)
  return (
    <li className="space-y-2 px-4 py-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="font-medium text-slate-900 dark:text-white">{r.question}</p>
          <p className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-500">
            <span>{r.count} fois · dernière le {when(r.last_at)}</span>
            {r.unanswered > 0 && <span className="inline-flex items-center gap-1 text-amber-700 dark:text-amber-300"><FileQuestion size={13} /> sans réponse ×{r.unanswered}</span>}
            {r.disliked > 0 && <span className="inline-flex items-center gap-1 text-red-600 dark:text-red-300"><ThumbsDown size={13} /> mauvaise réponse ×{r.disliked}</span>}
            {r.document && <span>source : {r.document}</span>}
          </p>
        </div>
        {r.reviewed
          ? <Button variant="ghost" disabled={busy} onClick={() => onReopen(r.ids)}><RotateCcw size={15} /> Rouvrir</Button>
          : <Button variant="outline" disabled={busy} onClick={() => onDone(r.ids)}><CheckCircle2 size={15} /> Traité</Button>}
      </div>
      {r.comments.length > 0 && (
        <ul className="space-y-1">
          {r.comments.map((c, i) => <li key={i} className="rounded-md bg-red-50 px-3 py-1.5 text-sm text-red-900 dark:bg-red-950/30 dark:text-red-200">« {c} »</li>)}
        </ul>
      )}
      {r.answer && (
        <div>
          <button type="button" onClick={() => setOpen(o => !o)} className="text-xs font-medium text-brand-600 hover:underline dark:text-brand-100">
            {open ? 'Masquer la réponse donnée' : 'Voir la réponse donnée'}
          </button>
          {open && <p className="mt-1 whitespace-pre-wrap rounded-md bg-slate-50 px-3 py-2 text-sm text-slate-700 dark:bg-slate-900 dark:text-slate-300">{r.answer}</p>}
        </div>
      )}
    </li>
  )
}

// Admin → À améliorer: questions without an answer, and answers rated 👎, grouped and sorted by importance
export default function ReviewPanel() {
  const [days, setDays] = useState(30)
  const [show, setShow] = useState('todo')
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(() => api.review(days, show).then(setData).catch(e => setError(e.message)), [days, show])
  useEffect(() => { load() }, [load])

  async function act(fn, ids) {
    setBusy(true); setError('')
    try { await fn(ids); await load() } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  if (!data) return error ? <p className="text-sm text-red-600">{error}</p> : <Spinner />
  const t = data.totals
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card><p className="text-xs text-slate-500">À traiter</p><p className="mt-1 text-2xl font-semibold tabular-nums">{t.to_review}</p></Card>
        <Card><p className="flex items-center gap-1 text-xs text-slate-500"><ThumbsUp size={13} /> Bonnes réponses</p><p className="mt-1 text-2xl font-semibold tabular-nums">{t.likes}</p></Card>
        <Card><p className="flex items-center gap-1 text-xs text-slate-500"><ThumbsDown size={13} /> Mauvaises réponses</p><p className="mt-1 text-2xl font-semibold tabular-nums">{t.dislikes}</p></Card>
        <Card><p className="text-xs text-slate-500">Satisfaction</p><p className="mt-1 text-2xl font-semibold tabular-nums">{t.satisfaction == null ? '—' : `${t.satisfaction} %`}</p></Card>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Select value={days} onChange={e => setDays(+e.target.value)} className="w-auto">
          <option value={7}>7 derniers jours</option><option value={30}>30 derniers jours</option><option value={365}>12 derniers mois</option>
        </Select>
        <Select value={show} onChange={e => setShow(e.target.value)} className="w-auto">
          <option value="todo">À traiter</option><option value="all">Tout, y compris traité</option>
        </Select>
        <p className="text-sm text-slate-500">Ajoutez le document qui manque (onglet Documents ou Import), puis marquez la question comme traitée.</p>
      </div>

      {error && <p className="text-sm text-red-600">{error}</p>}
      {data.rows.length === 0 ? (
        <Card className="flex items-center gap-3 text-sm text-slate-500"><MessageSquareWarning size={18} /> Rien à améliorer sur cette période.</Card>
      ) : (
        <Card className="p-0">
          <ul className="divide-y divide-slate-200 dark:divide-slate-800">
            {data.rows.map(r => <Row key={r.ids[0]} r={r} busy={busy} onDone={ids => act(api.reviewDone, ids)} onReopen={ids => act(api.reviewReopen, ids)} />)}
          </ul>
        </Card>
      )}
    </div>
  )
}
