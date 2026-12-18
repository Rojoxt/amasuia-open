import { Hand } from 'lucide-react'
import { elements } from '../lib/elementGestures'
import './gestureGuide.css'

export default function GestureGuide({ element, onSelect }) {
  return (
    <div className="absolute inset-x-2 top-2 z-10 mx-auto w-fit max-w-full rounded-xl border border-white/15 bg-slate-950/90 px-3 py-2 text-white">
      <div className="flex justify-center gap-1" role="group" aria-label="Elemento del jutsu">
        {Object.entries(elements).map(([id, { label }]) => (
          <button key={id} type="button" aria-pressed={element === id} onClick={() => onSelect(id)}
            className="rounded-lg px-2 py-1 text-xs text-slate-200 hover:bg-white/10 aria-pressed:bg-white/20 aria-pressed:font-semibold sm:text-sm">
            {label}
          </button>
        ))}
      </div>
      <div className="mt-1 flex items-center gap-3">
        <div aria-hidden="true" className={`gesture-example gesture-${element}`}>
          <Hand size={20} />
          {elements[element].hands === 2 && <Hand size={20} />}
        </div>
        <p className="max-w-60 text-xs leading-snug sm:text-sm">{elements[element].cue}</p>
      </div>
    </div>
  )
}
