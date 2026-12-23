import { useEffect, useState } from 'react'
import { BookOpenCheck, Compass, HelpCircle, MessageCircle, MessageSquareWarning, Ticket, TrendingUp } from 'lucide-react'
import { api } from '../api'
import { Card, Select, Spinner } from './ui'

const LANG = { francais: 'Français', darija: 'Darija', arabe: 'Arabe' }
const fmtDay = d => new Date(d + 'T00:00:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })
const fmtDate = d => new Date(d).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

function Kpi({ icon: Icon, label, value, sub }) {
  return (
    <Card className="!p-4">
      <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400"><Icon size={14} />{label}</div>
      <p className="mt-1 text-2xl font-bold tabular-nums">{value ?? '—'}</p>
      {sub && <p className="text-xs text-slate-500 dark:text-slate-400">{sub}</p>}
    </Card>
  )
}

// One series (questions per day): single brand hue, rounded tops, hover tooltip, table fallback.
function PerDay({ rows }) {
  const max = Math.max(1, ...rows.map(r => r.questions))
  const labelEvery = Math.ceil(rows.length / 8)
  return (
    <Card>
      <h3 className="font-semibold">Questions posées par jour</h3>
      <p className="mb-4 text-xs text-slate-500 dark:text-slate-400">Survolez une barre pour le détail (dont questions sans réponse).</p>
      <div className="relative">
        <div className="absolute inset-x-0 top-0 border-t border-dashed border-slate-200 dark:border-slate-800" />
        <span className="absolute -top-2 right-0 bg-white px-1 text-[10px] tabular-nums text-slate-400 dark:bg-slate-900">{max}</span>
        <div className="flex h-40 items-end gap-[2px] border-b border-slate-300 dark:border-slate-700">
          {rows.map(r => (
            <div key={r.date} className="group relative flex h-full flex-1 items-end justify-center">
              <div className="w-full max-w-[28px] rounded-t-[4px] bg-brand-500 transition group-hover:bg-brand-700"
                style={{ height: `${(r.questions / max) * 100}%`, minHeight: r.questions ? 3 : 0 }} />
              <div className="pointer-events-none absolute bottom-full z-10 mb-1 hidden whitespace-nowrap rounded-lg bg-slate-900 px-2 py-1 text-xs text-white shadow group-hover:block dark:bg-slate-700">
                <b>{fmtDay(r.date)}</b> · {r.questions} question{r.questions > 1 ? 's' : ''}<br />{r.unanswered} sans réponse
              </div>
            </div>
          ))}
        </div>
        <div className="mt-1 flex gap-[2px]">
          {rows.map((r, i) => <span key={r.date} className="flex-1 text-center text-[10px] text-slate-400">{i % labelEvery === 0 ? fmtDay(r.date) : ''}</span>)}
        </div>
      </div>
      <details className="mt-3 text-xs">
        <summary className="cursor-pointer text-slate-500">Voir le tableau</summary>
        <table className="mt-2 w-full text-left">
          <thead><tr className="text-slate-500"><th className="py-1">Jour</th><th>Questions</th><th>Sans réponse</th></tr></thead>
          <tbody>{rows.filter(r => r.questions).map(r => <tr key={r.date} className="border-t border-slate-100 dark:border-slate-800"><td className="py-1">{fmtDay(r.date)}</td><td className="tabular-nums">{r.questions}</td><td className="tabular-nums">{r.unanswered}</td></tr>)}</tbody>
        </table>
      </details>
    </Card>
  )
}

// Ranked list: horizontal bars in one hue, value printed in text ink.
function Ranked({ title, icon: Icon, rows, empty }) {
  const max = Math.max(1, ...rows.map(r => r.count))
  return (
    <Card>
      <h3 className="mb-3 flex items-center gap-2 font-semibold"><Icon size={16} className="text-brand-500" />{title}</h3>
      {rows.length === 0 ? <p className="text-sm text-slate-400">{empty}</p> : (
        <ul className="space-y-2.5">
          {rows.map(r => (
            <li key={r.name} title={`${r.name} : ${r.count}`}>
              <div className="mb-1 flex justify-between gap-3 text-sm"><span className="truncate">{r.name.replace(/^IIR (S\d+) · /, '$1 · ')}</span><span className="tabular-nums text-slate-600 dark:text-slate-300">{r.count}</span></div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800"><div className="h-1.5 rounded-full bg-brand-500" style={{ width: `${(r.count / max) * 100}%` }} /></div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function Questions({ title, icon: Icon, rows, empty, hint, showRate }) {
  return (
    <Card>
      <h3 className="flex items-center gap-2 font-semibold"><Icon size={16} className="text-brand-500" />{title}</h3>
      {hint && <p className="mb-3 text-xs text-slate-500 dark:text-slate-400">{hint}</p>}
      {rows.length === 0 ? <p className="text-sm text-slate-400">{empty}</p> : (
        <table className="w-full text-left text-sm">
          <thead><tr className="text-xs text-slate-500"><th className="py-1 font-medium">Question</th><th className="w-16 text-right font-medium">Fois</th>{showRate && <th className="w-24 text-right font-medium">Répondue</th>}<th className="hidden w-32 text-right font-medium sm:table-cell">Dernière</th></tr></thead>
          <tbody>
            {rows.map(r => (
              <tr key={r.question + r.last_at} className="border-t border-slate-100 dark:border-slate-800">
                <td className="py-2 pr-3">{r.question}</td>
                <td className="text-right tabular-nums">{r.count}</td>
                {showRate && <td className="text-right text-xs">{r.answered === r.count ? 'Oui' : r.answered === 0 ? 'Non' : `${r.answered}/${r.count}`}</td>}
                <td className="hidden text-right text-xs text-slate-500 sm:table-cell">{fmtDate(r.last_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  )
}

export default function Insights() {
  const [days, setDays] = useState(30)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { setData(null); api.insights(days).then(setData).catch(e => setError(e.message)) }, [days])
  if (error) return <p className="text-red-600">{error}</p>
  if (!data) return <div className="grid place-items-center py-16"><Spinner size={24} /></div>
  const t = data.totals
  const langs = Object.entries(data.languages).map(([k, v]) => `${LANG[k] || k} ${v}`).join(' · ')

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-slate-500 dark:text-slate-400">Ce que les étudiants demandent, ce qui manque dans les documents, ce qu'ils révisent.</p>
        <Select value={days} onChange={e => setDays(Number(e.target.value))} className="!w-40">
          <option value={7}>7 derniers jours</option><option value={30}>30 derniers jours</option><option value={365}>12 derniers mois</option>
        </Select>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-6">
        <Kpi icon={MessageCircle} label="Questions" value={t.questions} sub={langs || null} />
        <Kpi icon={TrendingUp} label="Taux de réponse" value={t.answer_rate == null ? '—' : `${t.answer_rate} %`} sub={`${t.answered} répondues`} />
        <Kpi icon={MessageSquareWarning} label="Sans réponse" value={t.unanswered} sub="documents à ajouter ?" />
        <Kpi icon={Ticket} label="Tickets" value={t.tickets} />
        <Kpi icon={BookOpenCheck} label="Quiz générés" value={t.quizzes} />
        <Kpi icon={Compass} label="Orientations" value={t.orientations} sub={`${t.tests} tests de niveau`} />
      </div>
      <PerDay rows={data.per_day} />
      <div className="grid gap-5 lg:grid-cols-2">
        <Questions title="Questions les plus fréquentes" icon={TrendingUp} rows={data.frequent_questions} showRate
          empty="Aucune question sur la période." hint="Regroupées sans tenir compte des majuscules, accents et ponctuation." />
        <Questions title="Questions sans réponse" icon={HelpCircle} rows={data.unanswered_questions}
          empty="Toutes les questions ont trouvé une réponse." hint="L'information manque dans les documents : ajoutez-la dans l'onglet Documents." />
      </div>
      <div className="grid gap-5 lg:grid-cols-3">
        <Ranked title="Modules consultés (chat)" icon={MessageCircle} rows={data.chat_modules} empty="Pas encore de données." />
        <Ranked title="Modules révisés (quiz)" icon={BookOpenCheck} rows={data.quiz_modules} empty="Aucun quiz généré." />
        <Ranked title="Options recommandées" icon={Compass} rows={data.orientation_choices} empty="Aucun questionnaire d'orientation." />
      </div>
      {data.test_scores.length > 0 && (
        <Card>
          <h3 className="mb-3 font-semibold">Tests de niveau : score moyen par matière</h3>
          <table className="w-full text-left text-sm">
            <thead><tr className="text-xs text-slate-500"><th className="py-1 font-medium">Matière</th><th className="text-right font-medium">Tests</th><th className="text-right font-medium">Score moyen</th></tr></thead>
            <tbody>{data.test_scores.map(s => <tr key={s.subject} className="border-t border-slate-100 dark:border-slate-800"><td className="py-2">{s.subject}</td><td className="text-right tabular-nums">{s.count}</td><td className="text-right tabular-nums">{s.average} %</td></tr>)}</tbody>
          </table>
        </Card>
      )}
    </div>
  )
}
