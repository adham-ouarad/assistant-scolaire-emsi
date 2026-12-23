// Small shared UI primitives (Tailwind)

export const Card = ({ className = '', ...p }) => (
  <div className={`rounded-xl border border-slate-200 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] dark:border-slate-800 dark:bg-slate-900 ${className}`} {...p} />
)

export const Button = ({ variant = 'primary', className = '', ...p }) => {
  const styles = {
    primary: 'bg-brand-600 text-white hover:bg-brand-700 shadow-sm focus-visible:ring-4 focus-visible:ring-brand-500/20',
    ghost: 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800',
    outline: 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:bg-transparent dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800',
    danger: 'text-red-600 hover:bg-red-50 dark:hover:bg-red-950',
  }
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium outline-none transition disabled:cursor-not-allowed disabled:opacity-50 ${styles[variant]} ${className}`}
      {...p}
    />
  )
}

const field = 'w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none transition placeholder:text-slate-400 focus:border-brand-500 focus:ring-4 focus:ring-brand-500/10 dark:border-slate-700 dark:bg-slate-900'
export const Input = ({ className = '', ...p }) => <input className={`${field} ${className}`} {...p} />
export const Textarea = ({ className = '', ...p }) => <textarea className={`${field} ${className}`} {...p} />
export const Select = ({ className = '', ...p }) => <select className={`${field} ${className}`} {...p} />

export const Label = ({ children, ...p }) => (
  <label className="mb-1.5 block text-[13px] font-medium text-slate-700 dark:text-slate-300" {...p}>{children}</label>
)

export const STATUS = {
  open: { label: 'Ouvert', cls: 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300' },
  in_progress: { label: 'En cours', cls: 'bg-sky-100 text-sky-800 dark:bg-sky-900/40 dark:text-sky-300' },
  resolved: { label: 'Résolu', cls: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300' },
  closed: { label: 'Fermé', cls: 'bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300' },
}
export const PRIORITY = {
  low: { label: 'Basse', cls: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300' },
  normal: { label: 'Normale', cls: 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/40 dark:text-indigo-300' },
  high: { label: 'Haute', cls: 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300' },
}

export const Badge = ({ map, value }) => {
  const b = map[value] || { label: value, cls: '' }
  return <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${b.cls}`}>{b.label}</span>
}

export const Spinner = ({ size = 16 }) => (
  <span style={{ width: size, height: size }}
    className="inline-block animate-spin rounded-full border-2 border-current border-t-transparent" />
)

export function Modal({ open, onClose, title, children }) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-slate-900/50 p-4 backdrop-blur-sm" onClick={onClose}>
      <div className="animate-pop w-full max-w-lg rounded-xl border border-slate-200 bg-white p-6 shadow-2xl dark:border-slate-800 dark:bg-slate-900" onClick={e => e.stopPropagation()}>
        <h2 className="mb-4 text-lg font-semibold">{title}</h2>
        {children}
      </div>
    </div>
  )
}
