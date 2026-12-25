import { useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import {
  ArrowUp, BookOpen, Check, Clock, Copy, ExternalLink, FileText, Globe, GraduationCap, LifeBuoy,
  ShieldAlert, ShieldCheck, SquarePen, Sigma, ThumbsDown, ThumbsUp,
} from 'lucide-react'
import { api } from '../api'
import { getChat, saveChat } from '../chats'
import { Spinner } from '../components/ui'
import TicketModal from '../components/TicketModal'
import { Aurora, Cube, Tilt } from '../components/Fx'

const SUGGESTIONS = [
  { icon: Clock, tag: 'Vie scolaire', text: 'À quelle heure ferme le portail ?' },
  { icon: ShieldCheck, tag: 'Règlement', text: 'Comment justifier une absence ?' },
  { icon: BookOpen, tag: 'Cours', text: 'Quelle est la différence entre une classe abstraite et une interface en Java ?' },
  { icon: Sigma, tag: 'Probabilités', text: "Qu'est-ce qu'une combinaison en dénombrement ?" },
]

function firstName(email) {
  const n = (email || '').split('@')[0].split(/[._-]/)[0]
  return n && /^[a-z]+$/i.test(n) ? n[0].toUpperCase() + n.slice(1).toLowerCase() : ''
}

// document links are signed for 24 hours (app/files.py): an old conversation opens its documents another way
const linkAlive = url => { const until = /[?&]k=(\d+)\./.exec(url || ''); return !until || until[1] * 1000 > Date.now() }

function Sources({ sources }) {
  // one card per document (best passage first); a click opens the original file or its text
  const docs = [...new Map((sources || []).map(s => [s.document, s])).values()]
  if (!docs.length) return null
  return (
    <div className="mt-4">
      <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">Sources</p>
      <div className="grid gap-2 sm:grid-cols-2">
        {docs.map(s => {
          const web = /^https?:\/\//.test(s.source_url || '')
          // a real link, not a script: phone browsers block tabs opened by code and PDFs shown from memory
          const href = web ? s.source_url : linkAlive(s.open_url) ? s.open_url : null
          const open = () => api.openDocument(s.document_id).catch(e => alert(e.message))  // no link, or an expired one
          const clickable = href || s.document_id
          const Card = href ? 'a' : 'button'
          return (
            <Card key={s.document} {...(href ? { href, target: '_blank', rel: 'noopener noreferrer' } : { type: 'button', onClick: clickable ? open : undefined, disabled: !clickable })}
              title={clickable ? 'Ouvrir le document' : s.document}
              className="group flex min-w-0 items-start gap-2.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-left transition hover:border-brand-300 hover:bg-brand-50/50 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-brand-700 dark:hover:bg-brand-900/20">
              <FileText size={15} className="mt-0.5 shrink-0 text-slate-400 group-hover:text-brand-600" />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px] font-medium text-slate-700 dark:text-slate-200">{s.document}</span>
                <span className="block truncate text-xs text-slate-500 dark:text-slate-400">
                  {[s.category, s.doc_type].filter(Boolean).join(' · ') || 'Document'}
                </span>
              </span>
              {clickable && <ExternalLink size={13} className="mt-1 shrink-0 text-slate-300 group-hover:text-brand-600 dark:text-slate-600" />}
            </Card>
          )
        })}
      </div>
    </div>
  )
}

function CopyButton({ text }) {
  const [done, setDone] = useState(false)
  return (
    <button type="button" title="Copier la réponse" aria-label="Copier la réponse"
      onClick={() => navigator.clipboard?.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1500) })}
      className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs text-slate-500 transition hover:bg-slate-100 hover:text-slate-800 dark:hover:bg-slate-800 dark:hover:text-slate-200">
      {done ? <Check size={14} /> : <Copy size={14} />}{done ? 'Copié' : 'Copier'}
    </button>
  )
}

// 👍 / 👎 under an answer; a 👎 can say what was wrong. Shown in Admin → À améliorer.
function Feedback({ m, onRate }) {
  const [asking, setAsking] = useState(false)
  const [comment, setComment] = useState('')
  const [sent, setSent] = useState(false)
  const [error, setError] = useState('')
  if (!m.logId) return null
  async function send(rating, text = '') {
    setError('')
    try {
      await api.feedback(m.logId, m.feedbackKey, rating, text)
      onRate(rating)
      if (rating === -1 && !text) setAsking(true)
      if (text) { setAsking(false); setSent(true) }
    } catch (e) { setError(e.message) }
  }
  const btn = active => `inline-flex items-center rounded-md p-1.5 transition ${active
    ? 'bg-brand-50 text-brand-700 dark:bg-brand-900/30 dark:text-brand-100'
    : 'text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200'}`
  return (
    <>
      <button type="button" title="Bonne réponse" aria-label="Bonne réponse" aria-pressed={m.rating === 1}
        onClick={() => send(1)} className={btn(m.rating === 1)}><ThumbsUp size={14} /></button>
      <button type="button" title="Mauvaise réponse" aria-label="Mauvaise réponse" aria-pressed={m.rating === -1}
        onClick={() => send(-1)} className={btn(m.rating === -1)}><ThumbsDown size={14} /></button>
      {sent && <span className="text-xs text-slate-500">Merci, c’est noté.</span>}
      {error && <span className="text-xs text-red-600">{error}</span>}
      {asking && (
        <form onSubmit={e => { e.preventDefault(); send(-1, comment) }} className="mt-2 flex w-full gap-2">
          <input autoFocus maxLength={500} value={comment} onChange={e => setComment(e.target.value)}
            placeholder="Qu’est-ce qui n’allait pas ? (facultatif)"
            className="min-w-0 flex-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm outline-none focus:border-brand-400 dark:border-slate-700 dark:bg-slate-900" />
          <button className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-700" disabled={!comment.trim()}>Envoyer</button>
          <button type="button" onClick={() => setAsking(false)} className="rounded-lg px-2 py-1.5 text-xs text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800">Passer</button>
        </form>
      )}
    </>
  )
}

// the small model sometimes repeats a word from its instructions
const cleanAnswer = t => t.replace(/(selon|d'après) le CONTEXTE(?: fourni)?(?=[\s,.])/gi, '$1 les documents').replace(/les documents fourni(?=[\s,.])/g, 'les documents')

function Message({ m, onTicket, onRate }) {
  if (m.role === 'user') {
    return (
      <div className="animate-pop flex justify-end">
        <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-slate-100 px-4 py-2.5 text-[15px] leading-relaxed text-slate-800 dark:bg-slate-800 dark:text-slate-100">
          {m.content}
        </div>
      </div>
    )
  }
  return (
    <div className="animate-pop flex gap-4">
      <div className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-brand-600 text-white shadow-sm">
        <GraduationCap size={16} />
      </div>
      <div className="min-w-0 flex-1">
        <p className="mb-1 text-sm font-semibold text-slate-900 dark:text-white">Assistant</p>
        {m.pending && !m.content ? (
          <div className="flex items-center gap-2 py-1.5 text-sm text-slate-500">
            <span className="flex gap-1">
              {[0, 160, 320].map(d => <span key={d} style={{ animationDelay: `${d}ms` }} className="dot-blink h-1.5 w-1.5 rounded-full bg-slate-400" />)}
            </span>
            Recherche dans les documents…
          </div>
        ) : m.error ? (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">{m.content}</div>
        ) : (
          <div className={`prose-chat text-slate-700 dark:text-slate-200 ${m.pending ? 'streaming' : ''}`}><Markdown>{m.content}</Markdown></div>
        )}

        {m.general && (
          <p className="mt-3 flex items-start gap-2 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-sm text-sky-900 dark:border-sky-900/60 dark:bg-sky-950/30 dark:text-sky-200">
            <Globe size={15} className="mt-0.5 shrink-0" />
            Réponse générale : elle ne vient pas des documents de l'école et peut contenir des erreurs. Vérifiez-la.
          </p>
        )}
        {m.verified === 'ok' && (
          <p className="mt-3 inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 ring-1 ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900">
            <ShieldCheck size={13} /> Réponse vérifiée dans les documents
          </p>
        )}
        {m.verified === 'reject' && (
          <p className="mt-3 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">
            <ShieldAlert size={15} className="mt-0.5 shrink-0" />
            Cette réponse va au-delà de ce que disent les cours : elle n'a pas pu être vérifiée. Contrôlez-la avec votre professeur ou les sources.
          </p>
        )}
        {m.verified === 'partial' && m.unsupported?.length > 0 && (
          <details className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">
            <summary className="flex cursor-pointer items-center gap-2 font-medium"><ShieldAlert size={15} /> Une partie de la réponse n'a pas été trouvée dans les cours</summary>
            <ul className="mt-2 list-disc space-y-1 pl-6 text-[13px]">{m.unsupported.map(s => <li key={s}>{s}</li>)}</ul>
          </details>
        )}

        <Sources sources={m.sources} />

        {!m.pending && (m.content || m.suggestTicket) && (
          <div className="mt-3 flex flex-wrap items-center gap-1">
            {m.content && !m.error && <CopyButton text={m.content} />}
            {!m.error && <Feedback m={m} onRate={onRate} />}
            {m.suggestTicket && (
              <button type="button" onClick={onTicket}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-brand-900/20">
                <LifeBuoy size={14} /> Poser la question à l'administration
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

function Composer({ value, onChange, onSend, busy, autoFocus }) {
  const ref = useRef(null)
  useEffect(() => {  // grow with the text, up to about 8 lines
    const t = ref.current
    if (!t) return
    t.style.height = 'auto'
    t.style.height = `${Math.min(t.scrollHeight, 200)}px`
  }, [value])
  return (
    <form onSubmit={e => { e.preventDefault(); onSend(value) }}
      className="flex items-end gap-2 rounded-2xl border border-slate-300 bg-white p-2 shadow-sm transition focus-within:border-brand-400 focus-within:ring-4 focus-within:ring-brand-500/10 dark:border-slate-700 dark:bg-slate-900">
      <textarea ref={ref} rows={1} value={value} autoFocus={autoFocus} onChange={e => onChange(e.target.value)}
        onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); onSend(value) } }}
        placeholder="Posez votre question en français ou en darija…" aria-label="Votre question"
        className="flex-1 resize-none bg-transparent px-2.5 py-2 text-[15px] leading-6 outline-none placeholder:text-slate-400" />
      <button type="submit" disabled={busy || !value.trim()} aria-label="Envoyer"
        className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-brand-600 text-white transition hover:bg-brand-700 disabled:bg-slate-200 disabled:text-slate-400 dark:disabled:bg-slate-800 dark:disabled:text-slate-500">
        {busy ? <Spinner size={15} /> : <ArrowUp size={18} strokeWidth={2.25} />}
      </button>
    </form>
  )
}

export default function Chat({ student, id, onNew }) {
  // one conversation; App gives another id (and a fresh component) to open or start another one
  const [messages, setMessages] = useState(() => getChat(student, id)?.messages || [])
  const saved = useRef(messages)
  const open = useRef(true)
  useEffect(() => { open.current = true; return () => { open.current = false } }, [])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [ticketFor, setTicketFor] = useState(null)
  const bottom = useRef(null)

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
    if (messages === saved.current || messages.at(-1)?.content && messages.at(-1).pending) return  // nothing new, or still being written
    saved.current = messages
    saveChat(student, id, messages)
  }, [messages])

  async function ask(q) {
    q = q.trim()
    if (!q || busy) return
    setInput('')
    setBusy(true)
    // the server reads the last exchanges only, and accepts at most 40 messages
    const history = messages.filter(m => !m.pending && !m.error).slice(-10).map(m => ({ role: m.role, content: m.content.slice(0, 8000) }))
    const asked = [...messages, { role: 'user', content: q }]
    setMessages([...asked, { role: 'assistant', pending: true }])
    const finish = answer => {
      if (open.current) setMessages(ms => [...ms.slice(0, -1), answer])
      else if (getChat(student, id)) saveChat(student, id, [...asked, answer])  // the student moved on meanwhile (and did not delete it)
    }
    // the answer appears word by word; the final event brings the checks (verified, refusal) and replaces it
    const live = patch => setMessages(ms => [...ms.slice(0, -1), { ...ms[ms.length - 1], ...patch(ms[ms.length - 1]) }])
    try {
      const r = await api.chatStream(q, history, ev => {
        if (ev.delta) live(m => ({ content: cleanAnswer((m.content || '') + ev.delta) }))
        if (ev.sources) live(() => ({ sources: ev.sources }))
      })
      finish({
        role: 'assistant', content: cleanAnswer(r.answer), sources: r.sources, suggestTicket: r.suggest_ticket, question: q,
        general: r.general, verified: r.verified, unsupported: r.unsupported, logId: r.log_id, feedbackKey: r.feedback_key,
      })
    } catch (e) {
      finish({
        role: 'assistant', error: true, suggestTicket: true, question: q,
        content: `Le service est momentanément indisponible (${e.message}).`,
      })
    } finally {
      setBusy(false)
    }
  }

  const empty = messages.length === 0
  const name = firstName(student)

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3 sm:px-6 dark:border-slate-800">
        <div className="min-w-0">
          <h1 className="truncate text-[15px] font-semibold text-slate-900 dark:text-white">Assistant</h1>
          <p className="flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Documents de l'école d'abord, puis connaissances générales
          </p>
        </div>
        {!empty && (
          <button type="button" onClick={onNew}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800">
            <SquarePen size={15} /> Nouvelle conversation
          </button>
        )}
      </div>

      {empty ? (
        <div className="relative flex flex-1 flex-col items-center justify-center overflow-y-auto px-4 py-10">
          <Aurora />
          <div className="relative w-full max-w-2xl">
            <div className="animate-float mb-6 w-fit drop-shadow-[0_14px_20px_rgba(30,55,132,0.35)]"><Cube size={52} /></div>
            <h2 className="text-2xl font-semibold tracking-tight text-slate-900 sm:text-[28px] dark:text-white">
              Bonjour{name ? ` ${name}` : ''}, que voulez-vous savoir ?
            </h2>
            <p className="mt-2 text-slate-500 dark:text-slate-400">
              Cours, examens, règlement, vie de l'école : les réponses tirées des documents citent leurs sources.
            </p>
            <div className="mt-6 rounded-2xl shadow-[0_20px_50px_-24px_rgba(30,55,132,0.45)]"><Composer value={input} onChange={setInput} onSend={ask} busy={busy} autoFocus /></div>
            <div className="mt-6 grid gap-3 sm:grid-cols-2">
              {SUGGESTIONS.map(({ icon: Icon, tag, text }) => (
                <Tilt as="button" key={text} type="button" onClick={() => ask(text)}
                  className="glass group flex items-start gap-3 rounded-xl border border-slate-200/80 p-3.5 text-left hover:border-brand-300 dark:border-slate-800 dark:hover:border-brand-700">
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-500 transition group-hover:bg-brand-50 group-hover:text-brand-600 dark:bg-slate-800 dark:text-slate-400 dark:group-hover:bg-brand-900/30">
                    <Icon size={16} />
                  </span>
                  <span>
                    <span className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">{tag}</span>
                    <span className="block text-sm text-slate-700 dark:text-slate-200">{text}</span>
                  </span>
                </Tilt>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <>
          <div className="flex-1 overflow-y-auto">
            <div className="mx-auto max-w-3xl space-y-8 px-4 py-8 sm:px-6">
              {messages.map((m, i) => (
                <Message key={i} m={m} onTicket={() => setTicketFor({ question: m.question, aiAnswer: m.error ? null : m.content })}
                  onRate={rating => setMessages(ms => ms.map((x, j) => (j === i ? { ...x, rating } : x)))} />
              ))}
              <div ref={bottom} />
            </div>
          </div>
          <div className="mx-auto w-full max-w-3xl px-4 pb-4 sm:px-6">
            <Composer value={input} onChange={setInput} onSend={ask} busy={busy} />
            <p className="mt-2 text-center text-[11px] text-slate-400">L'assistant peut se tromper : vérifiez les sources pour les informations importantes.</p>
          </div>
        </>
      )}

      <TicketModal open={!!ticketFor} onClose={() => setTicketFor(null)} {...(ticketFor || {})}
        onCreated={t => setMessages(ms => [...ms, {
          role: 'assistant',
          content: `Ticket **#${t.id}** créé. L'administration vous répondra bientôt${t.student_email ? ' par email' : ''} ; suivez-le dans « Suivre un ticket ».`,
        }])} />
    </div>
  )
}
