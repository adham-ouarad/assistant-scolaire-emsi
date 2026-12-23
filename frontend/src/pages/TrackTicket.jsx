import { useState } from 'react'
import { MessageSquareReply, Search } from 'lucide-react'
import { api } from '../api'
import { Badge, Button, Card, Input, Label, PRIORITY, STATUS, Spinner } from '../components/ui'

export default function TrackTicket() {
  const [id, setId] = useState('')
  const [email, setEmail] = useState('')
  const [ticket, setTicket] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function lookup(e) {
    e.preventDefault()
    setBusy(true); setError(''); setTicket(null)
    try { setTicket(await api.lookupTicket(id, email)) }
    catch { setError('Aucun ticket trouvé avec ce numéro et cet email.') }
    finally { setBusy(false) }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Suivre mon ticket</h1>
        <p className="text-slate-500 dark:text-slate-400">Entrez le numéro du ticket et l'email utilisé lors de sa création.</p>
      </div>
      <Card>
        <form onSubmit={lookup} className="grid gap-3 sm:grid-cols-[120px_1fr_auto] sm:items-end">
          <div><Label>N° ticket</Label><Input required type="number" min="1" value={id} onChange={e => setId(e.target.value)} /></div>
          <div><Label>Email</Label><Input required type="email" value={email} onChange={e => setEmail(e.target.value)} /></div>
          <Button disabled={busy}>{busy ? <Spinner /> : <Search size={16} />} Rechercher</Button>
        </form>
        {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
      </Card>

      {ticket && (
        <Card className="animate-pop space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="mr-auto text-lg font-semibold">#{ticket.id} — {ticket.subject}</h2>
            <Badge map={STATUS} value={ticket.status} />
            <Badge map={PRIORITY} value={ticket.priority} />
          </div>
          <p className="text-sm text-slate-600 dark:text-slate-300">{ticket.question}</p>
          <p className="text-xs text-slate-400">Créé le {new Date(ticket.created_at).toLocaleString('fr-FR')}</p>
          {ticket.staff_response ? (
            <div className="rounded-xl bg-emerald-50 p-4 dark:bg-emerald-950/40">
              <p className="mb-1 flex items-center gap-2 text-sm font-semibold text-emerald-800 dark:text-emerald-300">
                <MessageSquareReply size={16} /> Réponse de l'administration
              </p>
              <p className="text-sm">{ticket.staff_response}</p>
            </div>
          ) : (
            <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500 dark:bg-slate-800">En attente de réponse…</p>
          )}
        </Card>
      )}
    </div>
  )
}
