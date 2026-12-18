import IntranetNavbar from '../components/IntranetNavbar'
import EvidenceGallery from '../components/EvidenceGallery'

export default function MiEvidencia() {
  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-5xl mx-auto px-4 pt-32 pb-20">
        <EvidenceGallery />
      </div>
    </div>
  )
}
