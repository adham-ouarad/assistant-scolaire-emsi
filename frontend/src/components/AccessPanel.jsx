import { useEffect, useState } from 'react'
import { KeyRound, LogOut, ShieldCheck, Trash2, UserPlus, Users } from 'lucide-react'
import { api } from '../api'
import { Button, Card, Input, Label, Spinner, Textarea } from './ui'

function randomCode() {
  const letters = 'abcdefghjkmnpqrstuvwxyz23456789'  // no 0/o, 1/l/i: easy to read aloud
  return Array.from(crypto.getRandomValues(new Uint32Array(8)), n => letters[n % letters.length]).join('')
}

// Admin → Accès: the emails allowed to sign in and the invitation code (app/access.py)
export default function AccessPanel() {
  const [data, setData] = useState(null)
  const [emails, setEmails] = useState('')
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')

  const load = () => api.accessList().then(d => { setData(d); setCode(d.invite_code) }).catch(e => setError(e.message))
  useEffect(() => { load() }, [])

  async function run(fn, ok) {
    setBusy(true); setError(''); setMsg('')
    try { await fn(); setMsg(ok); await load() } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  if (!data) return error ? <p className="text-sm text-red-600">{error}</p> : <Spinner />
  const open = data.emails.length === 0 && !data.invite_code

  return (
    <div className="space-y-6">
      <Card className={open ? 'border-amber-300 bg-amber-50 dark:border-amber-900 dark:bg-amber-950/30' : 'border-emerald-300 bg-emerald-50 dark:border-emerald-900 dark:bg-emerald-950/30'}>
        <p className="flex items-start gap-2 text-sm">
          <ShieldCheck size={18} className="mt-0.5 shrink-0" />
          {open
            ? 'Accès ouvert : toute personne qui a le lien peut se connecter. Ajoutez des emails et/ou un code d’invitation.'
            : `Accès limité : ${data.emails.length ? `${data.emails.length} email(s) autorisé(s)` : 'tous les emails'}${data.invite_code ? ', avec code d’invitation' : ''}.`}
        </p>
      </Card>

      <Card className="space-y-4">
        <h3 className="flex items-center gap-2 font-semibold"><KeyRound size={18} /> Code d’invitation</h3>
        <p className="text-sm text-slate-500">Envoyez-le avec le lien. Sans lui, personne ne reçoit de code de connexion. Laissez vide pour ne pas en demander.</p>
        <div className="flex flex-wrap gap-2">
          <Input className="max-w-xs font-mono" value={code} onChange={e => setCode(e.target.value)} placeholder="ex. emsi2026" />
          <Button variant="outline" onClick={() => setCode(randomCode())}>Générer</Button>
          <Button disabled={busy} onClick={() => run(() => api.accessSetCode(code), code ? 'Code enregistré.' : 'Code supprimé.')}>Enregistrer</Button>
        </div>
      </Card>

      <Card className="space-y-4">
        <h3 className="flex items-center gap-2 font-semibold"><Users size={18} /> Emails autorisés ({data.emails.length})</h3>
        <p className="text-sm text-slate-500">Si la liste n’est pas vide, seules ces adresses peuvent se connecter. Retirer une adresse coupe son accès.</p>
        <div>
          <Label>Ajouter (une adresse par ligne, ou séparées par des virgules)</Label>
          <Textarea rows={3} value={emails} onChange={e => setEmails(e.target.value)} placeholder={'prenom.nom@exemple.ma\nami@gmail.com'} />
        </div>
        <Button disabled={busy || !emails.trim()} onClick={() => run(async () => { await api.accessAdd([emails]); setEmails('') }, 'Adresses ajoutées.')}>
          <UserPlus size={16} /> Ajouter
        </Button>
        {data.emails.length > 0 && (
          <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
            {data.emails.map(e => (
              <li key={e} className="flex items-center justify-between px-3 py-2 text-sm">
                <span className="truncate">{e}</span>
                <button type="button" title="Retirer" disabled={busy} onClick={() => run(() => api.accessRemove(e), 'Adresse retirée.')}
                  className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"><Trash2 size={15} /></button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="space-y-3">
        <h3 className="flex items-center gap-2 font-semibold"><LogOut size={18} /> Déconnecter tout le monde</h3>
        <p className="text-sm text-slate-500">Si le lien ou le code d’invitation a circulé, changez le code puis déconnectez tous les élèves : chacun devra se reconnecter. Les sessions durent sinon 7 jours.</p>
        <Button variant="outline" disabled={busy} onClick={() => run(() => api.accessLogoutAll(), 'Tous les élèves ont été déconnectés.')}>
          <LogOut size={16} /> Déconnecter toutes les sessions
        </Button>
      </Card>

      {msg && <p className="text-sm text-emerald-600">{msg}</p>}
      {error && <p className="text-sm text-red-600">{error}</p>}
    </div>
  )
}
