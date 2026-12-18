import Brand from '../Brand'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'

// Barra mínima compartida por las vistas de lanzamiento (/lanzamiento,
// /api-docs). No usa Navbar porque sus anchors son de la landing.
const LaunchHeader = ({ backLabel, kicker, to }) => {
  const navigate = useNavigate()
  return (
    <header className="public-nav fixed top-0 inset-x-0 z-[70] bg-canvas border-b border-white/5">
      <div className="container mx-auto px-6 h-16 flex items-center justify-between">
        <button
          onClick={() => navigate(to || -1)}
          className="flex items-center gap-2 text-sm text-gray-400 hover:text-white transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          {backLabel}
        </button>
        <div className="flex items-center gap-2 font-bold">
          <Brand className="w-32 sm:w-48" />
          {kicker && <span className="text-xs font-normal text-gray-500 hidden sm:inline">{kicker}</span>}
        </div>
      </div>
    </header>
  )
}

export default LaunchHeader
