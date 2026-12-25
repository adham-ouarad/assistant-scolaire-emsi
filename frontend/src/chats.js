// Past conversations, kept in this browser only, one list per signed-in email.
// Not on the server on purpose: while the sign-in code is shown on screen (AUTH_SHOW_CODE), anyone with the
// invitation code can sign in with someone else's email, and would read their conversations.
const MAX = 50  // conversations kept; the oldest leave first
const key = student => `chats:${(student || '').toLowerCase()}`

export const newChatId = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`

export function listChats(student) {
  try {
    const all = JSON.parse(localStorage.getItem(key(student)))
    return Array.isArray(all) ? all : []
  } catch { return [] }
}

function write(student, chats) {
  for (let keep = chats.slice(0, MAX); ; keep = keep.slice(0, -1)) {
    try {
      if (keep.length) localStorage.setItem(key(student), JSON.stringify(keep))
      else localStorage.removeItem(key(student))
      break
    } catch { if (!keep.length) break }  // browser storage full: drop the oldest and try again
  }
  window.dispatchEvent(new Event('chats:changed'))
}

export const getChat = (student, id) => listChats(student).find(c => c.id === id)

export function saveChat(student, id, messages) {
  const done = messages.filter(m => !m.pending)
  const first = done.find(m => m.role === 'user')
  if (!first) return
  const title = first.content.replace(/\s+/g, ' ').trim().slice(0, 80)
  write(student, [{ id, title, at: Date.now(), messages: done }, ...listChats(student).filter(c => c.id !== id)])
}

export const removeChat = (student, id) => write(student, listChats(student).filter(c => c.id !== id))
export const clearChats = student => write(student, [])

// [[label, chats]], most recent first
export function groupChats(chats, now = new Date()) {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const day = 86400000
  const label = at => (at >= today ? "Aujourd'hui" : at >= today - day ? 'Hier' : at >= today - 7 * day ? '7 derniers jours' : 'Plus ancien')
  const groups = new Map()
  for (const c of [...chats].sort((a, b) => b.at - a.at)) groups.set(label(c.at), [...(groups.get(label(c.at)) || []), c])
  return [...groups]
}
