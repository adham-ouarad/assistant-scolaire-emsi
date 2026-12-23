// Depth effects in plain CSS (no 3D library): a tilting card, a rotating cube logo, a soft aurora backdrop.
// All of them stand still for people who ask their system for reduced motion (see index.css).
import { useRef } from 'react'
import { GraduationCap } from 'lucide-react'

/** A card that leans toward the pointer, with a soft light following it. */
export function Tilt({ children, className = '', max = 8, as: Tag = 'div', ...p }) {
  const ref = useRef(null)
  const move = e => {
    const el = ref.current
    if (!el) return
    const r = el.getBoundingClientRect()
    const x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height
    el.style.setProperty('--rx', `${(0.5 - y) * max}deg`)
    el.style.setProperty('--ry', `${(x - 0.5) * max}deg`)
    el.style.setProperty('--gx', `${x * 100}%`)
    el.style.setProperty('--gy', `${y * 100}%`)
  }
  const leave = () => {
    const el = ref.current
    if (!el) return
    el.style.setProperty('--rx', '0deg')
    el.style.setProperty('--ry', '0deg')
  }
  return (
    <Tag ref={ref} onPointerMove={move} onPointerLeave={leave} className={`tilt ${className}`} {...p}>
      {children}
      <span aria-hidden className="tilt-glare" />
    </Tag>
  )
}

/** The logo as a small cube turning in space. */
export function Cube({ size = 44 }) {
  const faces = ['front', 'back', 'right', 'left', 'top', 'bottom']
  return (
    <div className="cube-scene" style={{ width: size, height: size, '--s': `${size}px` }} aria-hidden>
      <div className="cube">
        {faces.map(f => (
          <div key={f} className={`cube-face cube-${f}`}>
            {(f === 'front' || f === 'back' || f === 'right' || f === 'left') && <GraduationCap size={size * 0.5} />}
          </div>
        ))}
      </div>
    </div>
  )
}

/** Slow coloured light behind a page, over a faint grid. */
export function Aurora({ className = '' }) {
  return (
    <div aria-hidden className={`pointer-events-none absolute inset-0 overflow-hidden ${className}`}>
      <div className="bg-grid absolute inset-0" />
      <div className="aurora aurora-a" />
      <div className="aurora aurora-b" />
      <div className="aurora aurora-c" />
    </div>
  )
}
