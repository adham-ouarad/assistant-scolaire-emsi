import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, Briefcase, Compass, GraduationCap, RotateCcw, Sparkles, TrendingUp } from 'lucide-react'
import { api } from '../api'
import { Button, Card, Input, Label, Spinner } from '../components/ui'

const MARKET = ['', 'Faible', 'Modérée', 'Correcte', 'Forte', 'Très forte']

function MarketBar({ level }) {
  return (
    <div className="flex items-center gap-2">
      <div className="flex gap-1">
        {[1, 2, 3, 4, 5].map(i => (
          <span key={i} className={`h-2 w-5 rounded-full ${i <= level ? 'bg-emerald-500' : 'bg-slate-200 dark:bg-slate-700'}`} />
        ))}
      </div>
      <span className="text-xs font-medium text-slate-600 dark:text-slate-300">Demande : {MARKET[level]}</span>
    </div>
  )
}

function OptionCard({ o, score, rankNo }) {
  const [open, setOpen] = useState(rankNo === 1)
  return (
    <Card className={rankNo === 1 ? 'ring-2 ring-brand-500' : ''}>
      <button className="flex w-full items-start justify-between gap-4 text-left" onClick={() => setOpen(!open)}>
        <div>
          <div className="flex flex-wrap items-center gap-2">
            {rankNo && <span className="rounded-full bg-brand-600 px-2 py-0.5 text-xs font-semibold text-white">#{rankNo}</span>}
            <h3 className="font-semibold">{o.name}</h3>
          </div>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{o.short}</p>
          <div className="mt-2"><MarketBar level={o.marche_niveau} /></div>
        </div>
        {score !== undefined && (
          <div className="text-right">
            <p className="text-2xl font-bold text-brand-600">{score}%</p>
            <p className="text-xs text-slate-500">compatibilité</p>
          </div>
        )}
      </button>
      {open && (
        <div className="mt-4 space-y-4 border-t border-slate-200 pt-4 text-sm dark:border-slate-800">
          <p>{o.description}</p>
          <p className="italic text-slate-600 dark:text-slate-300">Pour toi si : {o.profil}</p>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <p className="mb-1 flex items-center gap-1 font-semibold"><GraduationCap size={15} /> Modules clés</p>
              <ul className="list-disc space-y-0.5 pl-5 text-slate-600 dark:text-slate-300">{o.modules.map(m => <li key={m}>{m}</li>)}</ul>
            </div>
            <div>
              <p className="mb-1 flex items-center gap-1 font-semibold"><Briefcase size={15} /> Métiers</p>
              <ul className="list-disc space-y-0.5 pl-5 text-slate-600 dark:text-slate-300">{o.debouches.map(m => <li key={m}>{m}</li>)}</ul>
            </div>
          </div>
          <div className="rounded-xl bg-emerald-50 p-3 dark:bg-emerald-900/20">
            <p className="mb-1 flex items-center gap-1 font-semibold text-emerald-800 dark:text-emerald-300"><TrendingUp size={15} /> Marché de l'emploi</p>
            <p className="text-emerald-900 dark:text-emerald-100">{o.marche}</p>
          </div>
        </div>
      )}
    </Card>
  )
}

export default function Orientation() {
  const [data, setData] = useState(null)
  const [step, setStep] = useState(-1) // -1 intro, 0..n-1 questions
  const [answers, setAnswers] = useState({})
  const [name, setName] = useState(sessionStorage.getItem('studentName') || '')
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { api.orientation().then(setData).catch(e => setError(e.message)) }, [])
  if (!data) return <div className="grid place-items-center py-20">{error ? <p className="text-red-600">{error}</p> : <Spinner size={24} />}</div>

  const qs = data.questions
  const byId = Object.fromEntries(data.options.map(o => [o.id, o]))

  async function choose(qid, cid) {
    const next = { ...answers, [qid]: cid }
    setAnswers(next)
    if (step < qs.length - 1) { setStep(step + 1); return }
    setBusy(true); setError('')
    try {
      sessionStorage.setItem('studentName', name)
      setResult(await api.orient(name, next))
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  function restart() { setAnswers({}); setResult(null); setStep(-1) }

  const header = (
    <div className="text-center">
      <div className="mx-auto mb-4 grid h-14 w-14 place-items-center rounded-2xl bg-gradient-to-br from-brand-500 to-indigo-600 text-white shadow-lg shadow-brand-500/30">
        <Compass size={28} />
      </div>
      <h1 className="text-3xl font-bold tracking-tight">Orientation 3e année</h1>
      <p className="mx-auto mt-2 max-w-xl text-slate-500 dark:text-slate-400">
        Tu passes en cycle ingénieur et tu hésites entre les options ? Réponds à {qs.length} questions :
        on te dit quelles options te correspondent, ce qu'on y apprend et ce qu'elles valent sur le marché.
      </p>
    </div>
  )

  if (result) {
    return (
      <div className="mx-auto max-w-3xl space-y-5">
        {header}
        <Card className="bg-gradient-to-br from-brand-50 to-indigo-50 dark:from-brand-700/20 dark:to-indigo-900/20">
          <p className="mb-2 flex items-center gap-2 font-semibold"><Sparkles size={18} className="text-brand-500" /> Conseil personnalisé</p>
          <p className="whitespace-pre-line text-sm leading-relaxed">{result.advice}</p>
        </Card>
        {result.ranking.map((r, i) => <OptionCard key={r.id} o={byId[r.id]} score={r.score} rankNo={i + 1} />)}
        <p className="text-center text-xs text-slate-500">{data.note}</p>
        <div className="text-center"><Button variant="outline" onClick={restart}><RotateCcw size={16} /> Recommencer</Button></div>
      </div>
    )
  }

  if (step === -1) {
    return (
      <div className="mx-auto max-w-3xl space-y-6">
        {header}
        <Card className="space-y-4">
          <div><Label>Ton prénom (facultatif)</Label><Input value={name} onChange={e => setName(e.target.value)} placeholder="ex. Salma" /></div>
          <Button className="w-full !py-3" onClick={() => setStep(0)}><ArrowRight size={18} /> Commencer le questionnaire</Button>
        </Card>
        <h2 className="text-lg font-semibold">Les options du cycle ingénieur</h2>
        <div className="space-y-3">{data.options.map(o => <OptionCard key={o.id} o={o} />)}</div>
        <p className="text-center text-xs text-slate-500">{data.note}</p>
      </div>
    )
  }

  const q = qs[step]
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      {header}
      <Card className="space-y-5">
        <div className="flex items-center justify-between text-sm text-slate-500">
          <span>Question {step + 1} / {qs.length}</span>
          {step > 0 && !busy && <button className="flex items-center gap-1 hover:text-brand-600" onClick={() => setStep(step - 1)}><ArrowLeft size={14} /> Retour</button>}
        </div>
        <div className="h-1.5 rounded-full bg-slate-200 dark:bg-slate-800">
          <div className="h-1.5 rounded-full bg-brand-500 transition-all" style={{ width: `${(step / qs.length) * 100}%` }} />
        </div>
        <h2 className="text-xl font-semibold">{q.text}</h2>
        <div className="grid gap-3">
          {q.choices.map(c => (
            <button key={c.id} disabled={busy} onClick={() => choose(q.id, c.id)}
              className={`rounded-2xl border-2 p-4 text-left transition hover:border-brand-400 ${answers[q.id] === c.id
                ? 'border-brand-500 bg-brand-50 dark:bg-brand-700/20' : 'border-slate-200 dark:border-slate-800'}`}>
              {c.label}
            </button>
          ))}
        </div>
        {busy && <p className="flex items-center justify-center gap-2 text-sm text-slate-500"><Spinner /> Analyse de tes réponses…</p>}
        {error && <p className="text-sm text-red-600">{error}</p>}
      </Card>
    </div>
  )
}
