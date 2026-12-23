import { useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import { Bot, ExternalLink, FileText, LifeBuoy, RotateCcw, SendHorizontal, Sparkles, User } from 'lucide-react'
import { api } from '../api'
import { Button, Spinner } from '../components/ui'
import TicketModal from '../components/TicketModal'

const SUGGESTIONS = [
  'Comment justifier une absence ?',
  'Quand ont lieu les examens semestriels ?',
  'À quelle heure ferme le portail ?',
  'Que faire si je rate un examen ?',
]

function Message({ m, onTicket }) {
  const mine = m.role === 'user'
  // one chip per document (best passage first), with its type and a link to the original when known
  const sources = [...new Map((m.sources || []).map(s => [s.document, s])).values()]
  return (
    <div className={`animate-pop flex gap-3 ${mine ? 'flex-row-reverse' : ''}`}>
      <div className={`grid h-8 w-8 shrink-0 place-items-center rounded-full ${
        mine ? 'bg-slate-200 text-slate-600 dark:bg-slate-700 dark:text-slate-200'
             : 'bg-gradient-to-br from-brand-500 to-indigo-600 text-white'}`}>
        {mine ? <User size={16} /> : <Bot size={16} />}
      </div>
      <div className={`max-w-[80%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
        mine ? 'rounded-tr-sm bg-brand-600 text-white'
             : m.error ? 'rounded-tl-sm border border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300'
             : 'rounded-tl-sm bg-white dark:bg-slate-800'}`}>
        {m.pending ? (
          <span className="flex gap-1 py-1">
            {[0, 150, 300].map(d => (
              <span key={d} style={{ animationDelay: `${d}ms` }} className="h-2 w-2 animate-bounce rounded-full bg-slate-400" />
            ))}
          </span>
        ) : (
          <div className="prose-chat"><Markdown>{m.content}</Markdown></div>
        )}
        {sources.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-100 pt-2 dark:border-slate-700">
            {sources.map(s => {
              const label = <><FileText size={12} />{s.document}{s.doc_type && <span className="opacity-70">· {s.doc_type}</span>}</>
              const cls = 'inline-flex items-center gap-1 rounded-full bg-brand-50 px-2 py-0.5 text-xs text-brand-700 dark:bg-brand-700/30 dark:text-brand-100'
              return /^https?:\/\//.test(s.source_url || '')
                ? <a key={s.document} href={s.source_url} target="_blank" rel="noopener noreferrer" title={s.category || ''} className={`${cls} hover:underline`}>{label}<ExternalLink size={11} /></a>
                : <span key={s.document} title={s.category || ''} className={cls}>{label}</span>
            })}
          </div>
        )}
        {m.suggestTicket && (
          <Button variant="outline" className="mt-3 !px-3 !py-1.5 text-xs" onClick={onTicket}>
            <LifeBuoy size={14} /> Créer un ticket
          </Button>
        )}
      </div>
    </div>
  )
}

export default function Chat() {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [ticketFor, setTicketFor] = useState(null)
  const bottom = useRef(null)

  useEffect(() => { bottom.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages])

  async function ask(q) {
    q = q.trim()
    if (!q || busy) return
    setInput('')
    setBusy(true)
    const history = messages.filter(m => !m.pending && !m.error).map(m => ({ role: m.role, content: m.content }))
    setMessages(ms => [...ms, { role: 'user', content: q }, { role: 'assistant', pending: true }])
    try {
      const r = await api.chat(q, history)
      setMessages(ms => [...ms.slice(0, -1), {
        role: 'assistant', content: r.answer, sources: r.sources, suggestTicket: r.suggest_ticket, question: q,
      }])
    } catch (e) {
      setMessages(ms => [...ms.slice(0, -1), {
        role: 'assistant', error: true, suggestTicket: true, question: q,
        content: `Le service est momentanément indisponible (${e.message}).`,
      }])
    } finally {
      setBusy(false)
    }
  }

  const empty = messages.length === 0

  return (
    <div className="mx-auto flex h-[calc(100vh-7.5rem)] max-w-3xl flex-col">
      <div className="flex-1 space-y-5 overflow-y-auto px-1 pb-4">
        {empty ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <div className="mb-5 grid h-16 w-16 place-items-center rounded-2xl bg-gradient-to-br from-brand-500 to-indigo-600 text-white shadow-lg shadow-brand-500/30">
              <Sparkles size={30} />
            </div>
            <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Bonjour ! Comment puis-je vous aider ?</h1>
            <p className="mt-2 max-w-md text-slate-500 dark:text-slate-400">
              Posez vos questions sur le règlement, les horaires, les examens… en français, en arabe ou en darija.
            </p>
            <div className="mt-8 grid w-full gap-3 sm:grid-cols-2">
              {SUGGESTIONS.map(s => (
                <button key={s} onClick={() => ask(s)}
                  className="rounded-2xl border border-slate-200 bg-white p-4 text-left text-sm transition hover:-translate-y-0.5 hover:border-brand-500 hover:shadow-md dark:border-slate-800 dark:bg-slate-900">
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((m, i) => (
            <Message key={i} m={m} onTicket={() => setTicketFor({ question: m.question, aiAnswer: m.error ? null : m.content })} />
          ))
        )}
        <div ref={bottom} />
      </div>

      <form onSubmit={e => { e.preventDefault(); ask(input) }}
        className="flex items-end gap-2 rounded-2xl border border-slate-200 bg-white p-2 shadow-lg shadow-slate-200/50 dark:border-slate-800 dark:bg-slate-900 dark:shadow-none">
        {!empty && (
          <Button type="button" variant="ghost" className="!p-2.5" title="Nouvelle conversation" onClick={() => setMessages([])}>
            <RotateCcw size={18} />
          </Button>
        )}
        <textarea rows={1} value={input} onChange={e => setInput(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(input) } }}
          placeholder="Écrivez votre question…"
          className="max-h-40 flex-1 resize-none bg-transparent px-2 py-2.5 text-sm outline-none" />
        <Button type="submit" disabled={busy || !input.trim()} className="!p-2.5">
          {busy ? <Spinner /> : <SendHorizontal size={18} />}
        </Button>
      </form>

      <TicketModal open={!!ticketFor} onClose={() => setTicketFor(null)} {...(ticketFor || {})}
        onCreated={t => setMessages(ms => [...ms, {
          role: 'assistant',
          content: `✅ Ticket **#${t.id}** créé. L'administration vous répondra bientôt${t.student_email ? ' par email' : ''}.`,
        }])} />
    </div>
  )
}
