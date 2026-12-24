import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, BookOpenCheck, ClipboardCheck, Compass, Mail, MessageCircle, ShieldCheck } from 'lucide-react'
import { api } from '../api'
import { Button, Card, Input, Label, Spinner } from '../components/ui'
import { Cube, Tilt } from '../components/Fx'

const FEATURES = [
  [MessageCircle, 'Chat', 'Posez vos questions sur les cours, le règlement et la vie de l’école — en français ou en darija.'],
  [BookOpenCheck, 'Quiz', 'Des QCM générés à partir de vos cours, module par module.'],
  [ClipboardCheck, 'Test de niveau', 'Un test adaptatif pour savoir où vous en êtes.'],
  [Compass, 'Orientation', 'Trouvez l’option de 3ème année qui vous correspond.'],
]

export default function Login({ onSignedIn, domains = [], inviteRequired = false }) {
  const [step, setStep] = useState('email')
  const [email, setEmail] = useState(localStorage.lastEmail || '')
  const [code, setCode] = useState('')
  const [invite, setInvite] = useState('')
  const [devCode, setDevCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [wait, setWait] = useState(0)
  const codeRef = useRef(null)

  useEffect(() => {
    if (wait <= 0) return
    const t = setTimeout(() => setWait(w => w - 1), 1000)
    return () => clearTimeout(t)
  }, [wait])
  useEffect(() => { if (step === 'code') codeRef.current?.focus() }, [step])

  async function sendCode(e) {
    e?.preventDefault()
    setError(''); setBusy(true)
    try {
      const r = await api.requestCode(email, invite)
      localStorage.lastEmail = email.trim()
      setDevCode(r.dev_code || '')
      setStep('code'); setCode(''); setWait(60)
    } catch (err) {
      setError(err.message)
      const s = /(\d+) s/.exec(err.message); if (s) setWait(+s[1])
    } finally { setBusy(false) }
  }

  async function verify(e) {
    e?.preventDefault()
    setError(''); setBusy(true)
    try {
      const r = await api.verifyCode(email, code)
      api.setStudent(r.token, r.email)
      onSignedIn(r.email)
    } catch (err) { setError(err.message); setCode('') }
    finally { setBusy(false) }
  }

  // submit as soon as the 6 digits are typed or pasted
  useEffect(() => { if (step === 'code' && /^\d{6}$/.test(code) && !busy) verify() }, [code]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="relative min-h-screen overflow-hidden bg-gradient-to-br from-brand-600 via-indigo-700 to-slate-900 text-white">
      <div className="pointer-events-none absolute -left-32 -top-32 h-96 w-96 rounded-full bg-white/10 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-40 right-0 h-[28rem] w-[28rem] rounded-full bg-indigo-400/20 blur-3xl" />
      <div className="relative mx-auto grid min-h-screen max-w-6xl items-center gap-10 px-6 py-10 lg:grid-cols-[1.1fr_1fr]">
        <section>
          <div className="mb-8 flex items-center gap-3">
            <div className="drop-shadow-[0_12px_18px_rgba(0,0,0,0.35)]"><Cube size={48} /></div>
            <div className="leading-tight">
              <p className="text-lg font-semibold">Assistant scolaire</p>
              <p className="text-sm text-white/70">EMSI</p>
            </div>
          </div>
          <h1 className="text-4xl font-bold leading-tight sm:text-5xl">Une réponse à vos questions, <span className="text-sky-300">à toute heure.</span></h1>
          <p className="mt-4 max-w-lg text-lg text-white/75">Cours, examens, règlement, orientation : l’assistant répond à partir des documents de l’école et cite toujours ses sources.</p>
          <div className="mt-8 grid gap-3 sm:grid-cols-2">
            {FEATURES.map(([Icon, title, text]) => (
              <Tilt key={title} className="rounded-2xl bg-white/10 p-4 ring-1 ring-white/15 backdrop-blur">
                <Icon size={20} className="mb-2 text-sky-300" />
                <p className="font-semibold">{title}</p>
                <p className="text-sm text-white/70">{text}</p>
              </Tilt>
            ))}
          </div>
        </section>

        <Tilt max={3} className="order-first mx-auto w-full max-w-md rounded-2xl lg:order-none shadow-[0_30px_80px_-30px_rgba(0,0,0,0.6)]">
        <Card className="w-full text-slate-900 dark:text-slate-100">
          {step === 'email' ? (
            <form onSubmit={sendCode} className="space-y-5">
              <div>
                <div className="mb-3 grid h-11 w-11 place-items-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-700/30"><Mail size={22} /></div>
                <h2 className="text-xl font-semibold">Connexion</h2>
                <p className="text-sm text-slate-500 dark:text-slate-400">Entrez votre email : nous vous envoyons un code à 6 chiffres. Pas de mot de passe.</p>
              </div>
              <div>
                <Label>Adresse email</Label>
                <Input type="email" required autoFocus autoComplete="email" value={email} onChange={e => setEmail(e.target.value)}
                  placeholder={domains[0] ? `prenom.nom@${domains[0]}` : 'prenom.nom@exemple.ma'} />
                {domains.length > 0 && <p className="mt-1 text-xs text-slate-500">Adresse de l’école uniquement ({domains.map(d => '@' + d).join(', ')}).</p>}
              </div>
              {inviteRequired && (
                <div>
                  <Label>Code d’invitation</Label>
                  <Input required autoComplete="off" value={invite} onChange={e => setInvite(e.target.value)}
                    placeholder="Reçu avec le lien" />
                  <p className="mt-1 text-xs text-slate-500">Donné par la personne qui vous a invité.</p>
                </div>
              )}
              {error && <p className="text-sm text-red-600">{error}</p>}
              <Button className="w-full justify-center" disabled={busy || wait > 0 || !email || (inviteRequired && !invite)}>
                {busy ? <Spinner /> : <Mail size={16} />} {wait > 0 ? `Réessayer dans ${wait} s` : 'Recevoir mon code'}
              </Button>
            </form>
          ) : (
            <form onSubmit={verify} className="space-y-5">
              <div>
                <div className="mb-3 grid h-11 w-11 place-items-center rounded-xl bg-emerald-50 text-emerald-600 dark:bg-emerald-900/30"><ShieldCheck size={22} /></div>
                <h2 className="text-xl font-semibold">Vérification</h2>
                <p className="text-sm text-slate-500 dark:text-slate-400">Code envoyé à <b className="text-slate-700 dark:text-slate-200">{email}</b>. Il est valable 10 minutes. Pensez à regarder dans les spams.</p>
              </div>
              {devCode && (
                <p className="rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                  Mode démonstration (email non configuré) : votre code est <b className="tracking-widest">{devCode}</b>
                </p>
              )}
              <div>
                <Label>Code à 6 chiffres</Label>
                <Input ref={codeRef} inputMode="numeric" autoComplete="one-time-code" maxLength={6} required value={code}
                  onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                  className="text-center text-2xl font-semibold tracking-[0.5em]" placeholder="••••••" />
              </div>
              {error && <p className="text-sm text-red-600">{error}</p>}
              <Button className="w-full justify-center" disabled={busy || code.length !== 6}>{busy ? <Spinner /> : <ShieldCheck size={16} />} Se connecter</Button>
              <div className="flex items-center justify-between text-sm">
                <button type="button" onClick={() => { setStep('email'); setError('') }} className="flex items-center gap-1 text-slate-500 hover:text-slate-700 dark:hover:text-slate-300"><ArrowLeft size={14} /> Changer d’email</button>
                <button type="button" onClick={sendCode} disabled={wait > 0 || busy} className="font-medium text-brand-600 disabled:text-slate-400">
                  {wait > 0 ? `Renvoyer (${wait} s)` : 'Renvoyer le code'}
                </button>
              </div>
            </form>
          )}
        </Card>
        </Tilt>
      </div>
    </div>
  )
}
