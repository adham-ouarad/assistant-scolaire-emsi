import { useEffect, useMemo, useState } from 'react'
import { ArrowRight, BookOpenCheck, CheckCircle2, FileText, RotateCcw, Sparkles, XCircle } from 'lucide-react'
import { api } from '../api'
import { Button, Card, Input, Label, Select, Spinner } from '../components/ui'

const WAIT_MSGS = ['Lecture des passages du cours…', 'Rédaction des questions…', 'Préparation des propositions…', 'Encore un instant, le modèle tourne en local…']

function Setup({ onReady }) {
  const [modules, setModules] = useState([])
  const [sem, setSem] = useState('')
  const [category, setCategory] = useState('')
  const [topic, setTopic] = useState('')
  const [n, setN] = useState(5)
  const [busy, setBusy] = useState(false)
  const [tick, setTick] = useState(0)
  const [error, setError] = useState('')

  useEffect(() => {
    api.quizModules().then(m => { setModules(m); setSem(m[0]?.semester || ''); setCategory(m[0]?.category || '') })
      .catch(e => setError(e.message))
  }, [])
  useEffect(() => {
    if (!busy) return
    const t = setInterval(() => setTick(x => x + 1), 1000)
    return () => clearInterval(t)
  }, [busy])

  const semesters = useMemo(() => [...new Set(modules.map(m => m.semester))], [modules])
  const inSem = modules.filter(m => m.semester === sem)

  async function go(e) {
    e.preventDefault()
    setBusy(true); setTick(0); setError('')
    try { onReady(await api.makeQuiz(category, n, topic)) } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="text-center">
        <div className="mx-auto mb-4 grid h-14 w-14 place-items-center rounded-2xl bg-gradient-to-br from-brand-500 to-indigo-600 text-white shadow-lg shadow-brand-500/30">
          <BookOpenCheck size={28} />
        </div>
        <h1 className="text-3xl font-bold tracking-tight">Quiz du cours</h1>
        <p className="mx-auto mt-2 max-w-xl text-slate-500 dark:text-slate-400">
          Choisis un module : l'assistant lit les cours de l'école et te prépare un QCM, avec la correction et le document source de chaque question.
        </p>
      </div>
      <Card>
        <form onSubmit={go} className="space-y-5">
          <div>
            <Label>Semestre</Label>
            <div className="flex flex-wrap gap-2">
              {semesters.map(s => (
                <button type="button" key={s} onClick={() => { setSem(s); setCategory(modules.find(m => m.semester === s)?.category || '') }}
                  className={`rounded-xl border-2 px-4 py-2 text-sm font-medium transition ${sem === s
                    ? 'border-brand-500 bg-brand-50 dark:bg-brand-700/20' : 'border-slate-200 hover:border-slate-300 dark:border-slate-800'}`}>{s}</button>
              ))}
            </div>
          </div>
          <div>
            <Label>Module</Label>
            <Select value={category} onChange={e => setCategory(e.target.value)}>
              {inSem.map(m => <option key={m.category} value={m.category}>{m.name} ({m.documents} doc{m.documents > 1 ? 's' : ''})</option>)}
            </Select>
          </div>
          <div className="grid gap-4 sm:grid-cols-[1fr_140px]">
            <div><Label>Notion précise (facultatif)</Label><Input value={topic} onChange={e => setTopic(e.target.value)} placeholder="ex. curseurs, triggers, pooling…" /></div>
            <div><Label>Questions</Label><Select value={n} onChange={e => setN(Number(e.target.value))}>{[3, 5, 8].map(x => <option key={x} value={x}>{x}</option>)}</Select></div>
          </div>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <Button disabled={busy || !category} className="w-full !py-3">
            {busy ? <><Spinner /> {WAIT_MSGS[Math.min(Math.floor(tick / 20), WAIT_MSGS.length - 1)]} ({tick} s)</> : <><Sparkles size={18} /> Générer le quiz</>}
          </Button>
          {busy && <p className="text-center text-xs text-slate-500">Le modèle tourne sur cet ordinateur : compte 1 à 3 minutes.</p>}
        </form>
      </Card>
    </div>
  )
}

function Play({ quiz, onRestart }) {
  const [picks, setPicks] = useState({})
  const [done, setDone] = useState(false)
  const qs = quiz.questions
  const score = qs.filter((q, i) => picks[i] === q.answer).length
  const all = Object.keys(picks).length === qs.length

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-brand-600">Quiz du cours</p>
          <h1 className="text-2xl font-bold">{quiz.name}</h1>
        </div>
        {done && <p className="rounded-2xl bg-brand-600 px-4 py-2 text-lg font-bold text-white">{score} / {qs.length}</p>}
      </div>
      {qs.map((q, i) => (
        <Card key={i} className="space-y-3">
          <p className="font-semibold"><span className="mr-2 text-brand-600">{i + 1}.</span>{q.question}</p>
          <div className="grid gap-2">
            {q.choices.map((c, j) => {
              const picked = picks[i] === j
              const good = done && j === q.answer
              const bad = done && picked && j !== q.answer
              return (
                <button key={j} disabled={done} onClick={() => setPicks({ ...picks, [i]: j })}
                  className={`flex items-center justify-between gap-3 rounded-xl border-2 px-4 py-3 text-left text-sm transition ${
                    good ? 'border-emerald-500 bg-emerald-50 dark:bg-emerald-900/20'
                      : bad ? 'border-red-500 bg-red-50 dark:bg-red-900/20'
                        : picked ? 'border-brand-500 bg-brand-50 dark:bg-brand-700/20' : 'border-slate-200 hover:border-slate-300 dark:border-slate-800'}`}>
                  <span>{c}</span>
                  {good && <span className="flex shrink-0 items-center gap-1 text-xs font-semibold text-emerald-700 dark:text-emerald-300"><CheckCircle2 size={16} /> Bonne réponse</span>}
                  {bad && <span className="flex shrink-0 items-center gap-1 text-xs font-semibold text-red-700 dark:text-red-300"><XCircle size={16} /> Ta réponse</span>}
                </button>
              )
            })}
          </div>
          {done && (
            <div className="space-y-2 rounded-xl bg-slate-50 p-3 text-sm dark:bg-slate-800/50">
              {q.explanation && <p>{q.explanation}</p>}
              <details>
                <summary className="flex cursor-pointer items-center gap-1 text-xs font-medium text-slate-500"><FileText size={14} /> Source : {q.source}</summary>
                <p className="mt-2 text-xs italic text-slate-500">« {q.excerpt}… »</p>
              </details>
            </div>
          )}
        </Card>
      ))}
      <p className="text-center text-xs text-slate-500">Questions générées par IA à partir des cours : en cas de doute, vérifie dans le document source.</p>
      <div className="flex justify-center gap-3">
        {!done
          ? <Button disabled={!all} onClick={() => setDone(true)}><ArrowRight size={16} /> Corriger ({Object.keys(picks).length}/{qs.length})</Button>
          : <Button variant="outline" onClick={onRestart}><RotateCcw size={16} /> Nouveau quiz</Button>}
      </div>
    </div>
  )
}

export default function Quiz() {
  const [quiz, setQuiz] = useState(null)
  return quiz ? <Play quiz={quiz} onRestart={() => setQuiz(null)} /> : <Setup onReady={setQuiz} />
}
