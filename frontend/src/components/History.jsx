import { useEffect, useState } from 'react'
import { SquarePen, Trash2 } from 'lucide-react'
import { clearChats, groupChats, listChats, removeChat } from '../chats'

// Past conversations in the side menu: open one, delete one, or delete all.
export default function History({ student, current, onOpen, onNew }) {
  const [chats, setChats] = useState(() => listChats(student))
  useEffect(() => {
    const refresh = () => setChats(listChats(student))
    refresh()
    window.addEventListener('chats:changed', refresh)
    window.addEventListener('storage', refresh)  // another tab
    return () => { window.removeEventListener('chats:changed', refresh); window.removeEventListener('storage', refresh) }
  }, [student])

  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between pl-3 pr-1">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">Historique</p>
        <button type="button" onClick={onNew} title="Nouvelle conversation" aria-label="Nouvelle conversation"
          className="rounded-md p-1.5 text-slate-500 transition hover:bg-slate-200 hover:text-slate-800 dark:hover:bg-slate-800 dark:hover:text-slate-200">
          <SquarePen size={15} />
        </button>
      </div>
      {!chats.length && <p className="px-3 text-xs text-slate-500 dark:text-slate-400">Vos conversations apparaîtront ici.</p>}
      {groupChats(chats).map(([label, items]) => (
        <div key={label} className="mb-3">
          <p className="px-3 py-1 text-xs text-slate-500 dark:text-slate-400">{label}</p>
          {items.map(c => (
            <div key={c.id} className={`group flex items-center rounded-lg transition ${c.id === current
              ? 'bg-slate-200/70 dark:bg-slate-800' : 'hover:bg-slate-200/60 dark:hover:bg-slate-800/60'}`}>
              <button type="button" onClick={() => onOpen(c.id)} title={c.title} aria-current={c.id === current || undefined}
                className="min-w-0 flex-1 truncate px-3 py-2 text-left text-[13px] text-slate-700 dark:text-slate-300">{c.title}</button>
              <button type="button" title="Supprimer cette conversation" aria-label={`Supprimer la conversation : ${c.title}`}
                onClick={() => { if (confirm('Supprimer cette conversation ?')) { removeChat(student, c.id); if (c.id === current) onNew() } }}
                className="mr-1 shrink-0 rounded-md p-1.5 text-slate-400 transition hover:text-red-600 focus-visible:opacity-100 md:opacity-0 md:group-hover:opacity-100">
                <Trash2 size={14} />
              </button>
            </div>
          ))}
        </div>
      ))}
      {chats.length > 1 && (
        <button type="button" onClick={() => { if (confirm('Supprimer toutes vos conversations de cet appareil ?')) { clearChats(student); onNew() } }}
          className="px-3 py-1 text-xs text-slate-500 transition hover:text-red-600 dark:text-slate-400">Tout supprimer</button>
      )}
    </div>
  )
}
