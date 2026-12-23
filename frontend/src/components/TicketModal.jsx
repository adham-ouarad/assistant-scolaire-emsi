import { useEffect, useState } from 'react'
import { api } from '../api'
import { Button, Input, Label, Modal, Select, Spinner, Textarea } from './ui'

export default function TicketModal({ open, onClose, onCreated, question = '', aiAnswer = null }) {
  const [form, setForm] = useState({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (open) {
      setForm({ student_name: '', student_email: '', subject: question.slice(0, 80), question, priority: 'normal', category: 'general' })
      setError('')
    }
  }, [open, question])

  const set = k => e => setForm(f => ({ ...f, [k]: e.target.value }))

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    try {
      const t = await api.createTicket({ ...form, student_email: form.student_email || null, ai_answer: aiAnswer })
      onCreated?.(t)
      onClose()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Créer un ticket">
      <form onSubmit={submit} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <div><Label>Nom complet *</Label><Input required value={form.student_name || ''} onChange={set('student_name')} /></div>
          <div><Label>Email (pour être notifié)</Label><Input type="email" value={form.student_email || ''} onChange={set('student_email')} /></div>
        </div>
        <div><Label>Sujet *</Label><Input required value={form.subject || ''} onChange={set('subject')} /></div>
        <div><Label>Votre question *</Label><Textarea required rows={4} value={form.question || ''} onChange={set('question')} /></div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <Label>Catégorie</Label>
            <Select value={form.category} onChange={set('category')}>
              <option value="general">Général</option>
              <option value="examens">Examens</option>
              <option value="absences">Absences</option>
              <option value="administratif">Administratif</option>
              <option value="autre">Autre</option>
            </Select>
          </div>
          <div>
            <Label>Priorité</Label>
            <Select value={form.priority} onChange={set('priority')}>
              <option value="low">Basse</option>
              <option value="normal">Normale</option>
              <option value="high">Haute</option>
            </Select>
          </div>
        </div>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="ghost" onClick={onClose}>Annuler</Button>
          <Button disabled={busy}>{busy && <Spinner />} Envoyer</Button>
        </div>
      </form>
    </Modal>
  )
}
