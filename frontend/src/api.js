const token = () => sessionStorage.getItem('adminToken') || ''
const studentToken = () => localStorage.getItem('studentToken') || ''

async function request(url, { admin = false, json, ...opts } = {}) {
  const headers = { ...(opts.headers || {}) }
  if (admin) headers['X-Admin-Token'] = token()
  else if (studentToken()) headers.Authorization = `Bearer ${studentToken()}`
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(json)
  }
  const r = await fetch(url, { ...opts, headers })
  if (r.status === 204) return null
  const data = await r.json().catch(() => ({}))
  if (!r.ok) {
    const err = new Error(typeof data.detail === 'string' ? data.detail : `Erreur ${r.status}`)
    err.status = r.status
    if (r.status === 401 && !admin && !url.startsWith('/api/auth/')) {  // session expired: back to the cover page
      localStorage.removeItem('studentToken')
      window.dispatchEvent(new Event('auth:expired'))
    }
    throw err
  }
  return data
}

// Answer written live: calls onEvent({delta}) / ({sources}) as the text arrives, resolves with the final answer.
async function chatStream(question, history, onEvent) {
  const headers = { 'Content-Type': 'application/json' }
  if (studentToken()) headers.Authorization = `Bearer ${studentToken()}`
  const r = await fetch('/api/chat/stream', { method: 'POST', headers, body: JSON.stringify({ question, history }) })
  if (!r.ok) {
    const data = await r.json().catch(() => ({}))
    if (r.status === 401) { localStorage.removeItem('studentToken'); window.dispatchEvent(new Event('auth:expired')) }
    throw new Error(typeof data.detail === 'string' ? data.detail : `Erreur ${r.status}`)
  }
  const reader = r.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    let nl
    while ((nl = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, nl).trim()
      buf = buf.slice(nl + 1)
      if (!line) continue
      const ev = JSON.parse(line)
      if (ev.error) throw new Error(ev.error)
      if (ev.done) return ev.done
      onEvent(ev)
    }
  }
  throw new Error('Réponse interrompue')
}

export const api = {
  authConfig: () => request('/api/auth/config'),
  requestCode: (email, invite = '') => request('/api/auth/request', { method: 'POST', json: { email, invite } }),
  verifyCode: (email, code) => request('/api/auth/verify', { method: 'POST', json: { email, code } }),
  me: () => request('/api/auth/me'),
  setStudent: (t, email) => { localStorage.setItem('studentToken', t); localStorage.setItem('studentEmail', email) },
  student: () => (studentToken() ? localStorage.getItem('studentEmail') : null),
  signOut: () => { localStorage.removeItem('studentToken'); localStorage.removeItem('studentEmail') },

  setToken: t => sessionStorage.setItem('adminToken', t),
  hasToken: () => !!token(),
  logout: () => sessionStorage.removeItem('adminToken'),

  chat: (question, history) => request('/api/chat', { method: 'POST', json: { question, history } }),
  chatStream,
  feedback: (log_id, key, rating, comment = '') => request('/api/chat/feedback', { method: 'POST', json: { log_id, key, rating, comment } }),
  review: (days, show) => request(`/api/admin/review?days=${days}&show=${show}`, { admin: true }),
  reviewDone: ids => request('/api/admin/review/done', { method: 'POST', admin: true, json: { ids } }),
  reviewReopen: ids => request('/api/admin/review/reopen', { method: 'POST', admin: true, json: { ids } }),
  createTicket: t => request('/api/tickets', { method: 'POST', json: t }),
  lookupTicket: (id, email) => request(`/api/tickets/${id}?email=${encodeURIComponent(email)}`),

  subjects: () => request('/api/assessments/subjects'),
  startTest: (student_name, subject) => request('/api/assessments', { method: 'POST', json: { student_name, subject } }),
  answerTest: (id, question_id, choice) => request(`/api/assessments/${id}/answer`, { method: 'POST', json: { question_id, choice } }),
  testResult: id => request(`/api/assessments/${id}`),
  quizModules: () => request('/api/quiz/modules'),
  makeQuiz: (category, n, topic) => request('/api/quiz', { method: 'POST', json: { category, n, topic } }),
  orientation: () => request('/api/orientation'),
  orient: (student_name, answers) => request('/api/orientation', { method: 'POST', json: { student_name, answers } }),
  testResults: () => request('/api/admin/assessments', { admin: true }),
  backups: () => request('/api/admin/backups', { admin: true }),
  backupNow: () => request('/api/admin/backups', { method: 'POST', admin: true }),
  accessList: () => request('/api/admin/access', { admin: true }),
  accessAdd: emails => request('/api/admin/access', { method: 'POST', admin: true, json: { emails } }),
  accessRemove: email => request(`/api/admin/access/${encodeURIComponent(email)}`, { method: 'DELETE', admin: true }),
  accessLogoutAll: () => request('/api/admin/access/logout-all', { method: 'POST', admin: true }),
  accessSetCode: code => request('/api/admin/access/code', { method: 'PUT', admin: true, json: { code } }),
  watchStatus: () => request('/api/admin/watch', { admin: true }),
  watchSet: body => request('/api/admin/watch', { method: 'PUT', admin: true, json: body }),
  importStart: body => request('/api/admin/import', { method: 'POST', admin: true, json: body }),
  importStatus: () => request('/api/admin/import/status', { admin: true }),
  importCancel: () => request('/api/admin/import/cancel', { method: 'POST', admin: true }),
  importReports: () => request('/api/admin/import/reports', { admin: true }),
  // reports need the admin header, so fetch them and open the file from memory
  openReport: async (id, name) => {
    const r = await fetch(`/api/admin/import/reports/${id}/${name}`, { headers: { 'X-Admin-Token': token() } })
    if (!r.ok) throw new Error(`Erreur ${r.status}`)
    const url = URL.createObjectURL(await r.blob())
    const a = Object.assign(document.createElement('a'), name.endsWith('.csv') ? { href: url, download: `import-${id}.csv` } : { href: url, target: '_blank' })
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  },
  // the file needs our token, so fetch it and show it from memory (PDFs open in the browser's viewer)
  openDocument: async id => {
    const tab = window.open('', '_blank')  // opened now, inside the click, so pop-up blockers allow it
    const headers = token() ? { 'X-Admin-Token': token() } : studentToken() ? { Authorization: `Bearer ${studentToken()}` } : {}
    const r = await fetch(`/api/documents/${id}/open`, { headers })
    if (!r.ok) { tab?.close(); throw new Error(r.status === 404 ? 'Document introuvable' : `Erreur ${r.status}`) }
    const url = URL.createObjectURL(await r.blob())
    if (tab) tab.location.href = url; else window.location.href = url
    setTimeout(() => URL.revokeObjectURL(url), 120000)
  },
  insights: days => request(`/api/admin/insights?days=${days}`, { admin: true }),

  stats: () => request('/api/stats', { admin: true }),
  documents: () => request('/api/documents', { admin: true }),
  uploadDocument: form => request('/api/documents', { method: 'POST', body: form, admin: true }),
  deleteDocument: id => request(`/api/documents/${id}`, { method: 'DELETE', admin: true }),
  tickets: status => request('/api/tickets' + (status ? `?status=${status}` : ''), { admin: true }),
  updateTicket: (id, patch) => request(`/api/tickets/${id}`, { method: 'PATCH', json: patch, admin: true }),
}
