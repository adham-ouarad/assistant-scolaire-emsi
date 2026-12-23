import { useEffect, useState } from 'react'
import { ArrowRight, BookOpen, Calculator, CheckCircle2, ClipboardCheck, RotateCcw, Sparkles, XCircle } from 'lucide-react'
import { api } from '../api'
import { Button, Card, Input, Label, Spinner } from '../components/ui'
import TestResult from '../components/TestResult'

const ICONS = { maths: Calculator, francais: BookOpen }
const DIFF = ['', 'Facile', 'Moyen', 'Difficile']
const DIFF_CLS = ['', 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300',
  'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300', 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300']

function Start({ onStart }) {
  const [subjects, setSubjects] = useState([])
  const [name, setName] = useState(sessionStorage.getItem('studentName') || '')
  const [subject, setSubject] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { api.subjects().then(s => { setSubjects(s); setSubject(s[0]?.id || '') }).catch(e => setError(e.message)) }, [])

  async function start(e) {
    e.preventDefault()
    setBusy(true); setError('')
    try {
      sessionStorage.setItem('studentName', name)
      onStart(await api.startTest(name, subject))
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="text-center">
        <div className="mx-auto mb-4 grid h-14 w-14 place-items-center rounded-2xl bg-gradient-to-br from-brand-500 to-indigo-600 text-white shadow-lg shadow-brand-500/30">
          <ClipboardCheck size={28} />
        </div>
        <h1 className="text-3xl font-bold tracking-tight">Test de niveau</h1>
        <p className="mx-auto mt-2 max-w-xl text-slate-500 dark:text-slate-400">
          10 questions qui s'adaptent à toi : une bonne réponse rend la suivante plus difficile, une erreur la rend plus facile.
          À la fin, tu découvres ton niveau et ce que tu dois travailler.
        </p>
      </div>
      <Card>
        <form onSubmit={start} className="space-y-5">
          <div><Label>Ton prénom et nom</Label><Input required value={name} onChange={e => setName(e.target.value)} placeholder="ex. Salma Bennani" /></div>
          <div>
            <Label>Matière</Label>
            <div className="grid gap-3 sm:grid-cols-2">
              {subjects.map(s => {
                const Icon = ICONS[s.id] || Sparkles
                const active = subject === s.id
                return (
                  <button type="button" key={s.id} onClick={() => setSubject(s.id)}
                    className={`rounded-2xl border-2 p-4 text-left transition ${active
                      ? 'border-brand-500 bg-brand-50 dark:bg-brand-700/20' : 'border-slate-200 hover:border-slate-300 dark:border-slate-800'}`}>
                    <div className="mb-2 flex items-center gap-2 font-semibold"><Icon size={18} className="text-brand-500" />{s.name}</div>
                    <p className="text-xs text-slate-500 dark:text-slate-400">{s.description}</p>
                  </button>
                )
              })}
            </div>
          </div>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <Button disabled={busy || !subject} className="w-full !py-3">{busy ? <Spinner /> : <ArrowRight size={18} />} Commencer le test</Button>
        </form>
      </Card>
    </div>
  )
}

function Quiz({ test, onDone }) {
  const [state, setState] = useState({ question: test.question, index: test.index, total: test.total })
  const [picked, setPicked] = useState(null)
  const [feedback, setFeedback] = useState(null)
  const [pending, setPending] = useState(null) // next step, shown after the feedback
  const [busy, setBusy] = useState(false)
  const [finishing, setFinishing] = useState(false)
  const q = state.question

  async function submit() {
    setBusy(true)
    const isLast = state.index === state.total
    if (isLast) setFinishing(true)
    try {
      const r = await api.answerTest(test.id, q.id, picked)
      setFeedback(r)
      setPending(r)
    } finally { setBusy(false); setFinishing(false) }
  }

  function next() {
    if (pending.finished) return onDone(pending.result)
    setState({ question: pending.next_question, index: pending.index, total: pending.total })
    setPicked(null); setFeedback(null); setPending(null)
  }

  const progress = ((state.index - 1 + (feedback ? 1 : 0)) / state.total) * 100

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <div>
        <div className="mb-2 flex items-center justify-between text-sm">
          <span className="font-medium">Question {state.index} / {state.total}</span>
          <span className="flex gap-2">
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs dark:bg-slate-800">{q.topic}</span>
            <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${DIFF_CLS[q.difficulty]}`}>{DIFF[q.difficulty]}</span>
          </span>
        </div>
        <div className="h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
          <div className="h-full rounded-full bg-gradient-to-r from-brand-500 to-indigo-500 transition-all duration-500" style={{ width: `${progress}%` }} />
        </div>
      </div>

      <Card key={q.id} className="animate-pop">
        <h2 className="mb-5 text-lg font-semibold leading-snug">{q.question}</h2>
        <div className="space-y-2.5">
          {q.choices.map((c, i) => {
            let cls = 'border-slate-200 hover:border-brand-500 hover:bg-brand-50/50 dark:border-slate-700 dark:hover:bg-brand-700/10'
            if (feedback) {
              if (i === feedback.correct_choice) cls = 'border-emerald-500 bg-emerald-50 dark:bg-emerald-950/40'
              else if (i === picked) cls = 'border-red-500 bg-red-50 dark:bg-red-950/40'
              else cls = 'border-slate-200 opacity-60 dark:border-slate-800'
            } else if (i === picked) cls = 'border-brand-500 bg-brand-50 ring-4 ring-brand-500/10 dark:bg-brand-700/20'
            return (
              <button key={i} disabled={!!feedback} onClick={() => setPicked(i)}
                className={`flex w-full items-center gap-3 rounded-xl border-2 px-4 py-3 text-left text-sm transition ${cls}`}>
                <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-slate-100 text-xs font-bold dark:bg-slate-800">
                  {String.fromCharCode(65 + i)}
                </span>
                <span className="flex-1">{c}</span>
                {feedback && i === feedback.correct_choice && <CheckCircle2 size={18} className="text-emerald-600" />}
                {feedback && i === picked && !feedback.correct && <XCircle size={18} className="text-red-600" />}
              </button>
            )
          })}
        </div>

        {feedback && (
          <div className={`animate-pop mt-5 rounded-xl p-4 text-sm ${feedback.correct
            ? 'bg-emerald-50 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200'
            : 'bg-amber-50 text-amber-900 dark:bg-amber-950/40 dark:text-amber-200'}`}>
            <p className="mb-1 font-semibold">{feedback.correct ? 'Bravo, bonne réponse !' : 'Pas tout à fait…'}</p>
            <p>{feedback.explanation}</p>
          </div>
        )}

        <div className="mt-6 flex justify-end">
          {!feedback ? (
            <Button disabled={picked === null || busy} onClick={submit}>
              {busy ? <Spinner /> : null} {finishing ? 'Analyse de tes réponses…' : 'Valider'}
            </Button>
          ) : (
            <Button onClick={next}>
              {pending?.finished ? 'Voir mon niveau' : 'Question suivante'} <ArrowRight size={16} />
            </Button>
          )}
        </div>
      </Card>
      {finishing && (
        <p className="text-center text-sm text-slate-500">L'assistant prépare ton plan de travail personnalisé, cela peut prendre quelques secondes…</p>
      )}
    </div>
  )
}

export default function LevelTest() {
  const [test, setTest] = useState(null)
  const [result, setResult] = useState(null)

  if (result) return (
    <div className="mx-auto max-w-5xl space-y-6">
      <TestResult result={result} />
      <div className="flex justify-center">
        <Button variant="outline" onClick={() => { setResult(null); setTest(null) }}><RotateCcw size={16} /> Passer un autre test</Button>
      </div>
    </div>
  )
  if (test) return <Quiz test={test} onDone={setResult} />
  return <Start onStart={setTest} />
}
