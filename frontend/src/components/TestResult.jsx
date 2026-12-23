import Markdown from 'react-markdown'
import { Award, Target, TrendingUp } from 'lucide-react'
import { Card } from './ui'

export const LEVEL_STYLE = {
  'Avancé': 'from-emerald-500 to-teal-600',
  'Intermédiaire': 'from-brand-500 to-indigo-600',
  'Débutant': 'from-amber-500 to-orange-600',
}

function bar(p) {
  return p >= 70 ? 'bg-emerald-500' : p >= 40 ? 'bg-amber-500' : 'bg-red-500'
}

export default function TestResult({ result }) {
  const topics = Object.values(result.topic_scores || {}).sort((a, b) => a.percent - b.percent)
  return (
    <div className="animate-pop space-y-6">
      <div className={`overflow-hidden rounded-2xl bg-gradient-to-br ${LEVEL_STYLE[result.level] || LEVEL_STYLE['Intermédiaire']} p-6 text-white shadow-lg`}>
        <div className="flex flex-wrap items-center gap-6">
          <div className="grid h-24 w-24 place-items-center rounded-full bg-white/20 text-3xl font-bold ring-4 ring-white/30">
            {result.score}
          </div>
          <div>
            <p className="text-sm uppercase tracking-wide text-white/80">{result.subject_name} · {result.student_name}</p>
            <p className="mt-1 flex items-center gap-2 text-3xl font-bold"><Award /> Niveau {result.level}</p>
            <p className="mt-1 text-white/80">Score pondéré par la difficulté des questions, sur 100.</p>
          </div>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_1.3fr]">
        <Card>
          <h2 className="mb-4 flex items-center gap-2 font-semibold"><Target size={18} className="text-brand-500" /> Résultats par chapitre</h2>
          <div className="space-y-4">
            {topics.map(t => (
              <div key={t.name}>
                <div className="mb-1 flex justify-between text-sm">
                  <span className="font-medium">{t.name}</span>
                  <span className="text-slate-500">{t.correct}/{t.total} · {t.percent} %</span>
                </div>
                <div className="h-2.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                  <div className={`h-full rounded-full transition-all duration-700 ${bar(t.percent)}`} style={{ width: `${Math.max(t.percent, 3)}%` }} />
                </div>
              </div>
            ))}
          </div>
        </Card>
        <Card>
          <h2 className="mb-3 flex items-center gap-2 font-semibold"><TrendingUp size={18} className="text-brand-500" /> Ton plan de travail</h2>
          <div className="prose-chat text-sm leading-relaxed"><Markdown>{result.plan || ''}</Markdown></div>
        </Card>
      </div>
    </div>
  )
}
