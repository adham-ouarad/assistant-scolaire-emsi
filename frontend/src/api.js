const token = () => sessionStorage.getItem('adminToken') || ''

async function request(url, { admin = false, json, ...opts } = {}) {
  const headers = { ...(opts.headers || {}) }
  if (admin) headers['X-Admin-Token'] = token()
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
    throw err
  }
  return data
}

export const api = {
  setToken: t => sessionStorage.setItem('adminToken', t),
  hasToken: () => !!token(),
  logout: () => sessionStorage.removeItem('adminToken'),

  chat: (question, history) => request('/api/chat', { method: 'POST', json: { question, history } }),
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
  insights: days => request(`/api/admin/insights?days=${days}`, { admin: true }),

  stats: () => request('/api/stats', { admin: true }),
  documents: () => request('/api/documents', { admin: true }),
  uploadDocument: form => request('/api/documents', { method: 'POST', body: form, admin: true }),
  deleteDocument: id => request(`/api/documents/${id}`, { method: 'DELETE', admin: true }),
  tickets: status => request('/api/tickets' + (status ? `?status=${status}` : ''), { admin: true }),
  updateTicket: (id, patch) => request(`/api/tickets/${id}`, { method: 'PATCH', json: patch, admin: true }),
}
