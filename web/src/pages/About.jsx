import { Shield, Users, Target, Lightbulb } from 'lucide-react'
import Navbar from '../components/Navbar'
import Footer from '../components/Footer'
import useStore from '../store/useStore'
import { useTranslations } from '../lib/translations'

const About = () => {
  const { language } = useStore()
  const t = useTranslations(language)
  const content = t.about

  return (
    <div className="min-h-screen bg-linear-to-br from-canvas via-surface to-canvas text-white">
      <Navbar />

      <header className="pt-32 pb-20 px-6">
        <div className="max-w-4xl mx-auto text-center">
          <span className="inline-flex items-center gap-2 px-4 py-1 rounded-full bg-white/5 border border-white/10 text-sm uppercase tracking-wide text-gray-300">
            <Shield className="w-4 h-4 text-primary-400" />
            {content.badge}
          </span>
          <h1 className="mt-6 text-4xl md:text-5xl font-bold leading-tight">
            {content.title}
          </h1>
          <p className="mt-4 text-lg text-gray-300">
            {content.description}
          </p>
        </div>
      </header>

      <section className="px-6 pb-16">
        <div className="max-w-6xl mx-auto grid md:grid-cols-3 gap-8">
          <div className="glass p-8 rounded-3xl border border-white/15">
            <Users className="w-10 h-10 text-primary-400" />
            <h2 className="mt-4 text-2xl font-semibold">{content.pillars.vision.title}</h2>
            <p className="mt-2 text-gray-300">{content.pillars.vision.description}</p>
          </div>
          <div className="glass p-8 rounded-3xl border border-white/15">
            <Target className="w-10 h-10 text-accent-400" />
            <h2 className="mt-4 text-2xl font-semibold">{content.pillars.mission.title}</h2>
            <p className="mt-2 text-gray-300">{content.pillars.mission.description}</p>
          </div>
          <div className="glass p-8 rounded-3xl border border-white/15">
            <Lightbulb className="w-10 h-10 text-emerald-400" />
            <h2 className="mt-4 text-2xl font-semibold">{content.pillars.values.title}</h2>
            <p className="mt-2 text-gray-300">{content.pillars.values.description}</p>
          </div>
        </div>
      </section>

      <section className="px-6 pb-24">
        <div className="max-w-5xl mx-auto grid md:grid-cols-2 gap-10 items-center">
          <div>
            <h2 className="text-3xl font-bold mb-4">{content.team.title}</h2>
            <p className="text-gray-300 mb-4">{content.team.paragraphs[0]}</p>
            <p className="text-gray-300">{content.team.paragraphs[1]}</p>
          </div>
          <div className="glass rounded-3xl border border-white/10 p-8 space-y-4">
            <div>
              <span className="text-sm uppercase tracking-wide text-gray-400">{content.stats.impact.label}</span>
              <h3 className="text-3xl font-semibold">{content.stats.impact.value}</h3>
              <p className="text-gray-400">{content.stats.impact.description}</p>
            </div>
            <div className="border-t border-white/10 pt-4">
              <span className="text-sm uppercase tracking-wide text-gray-400">{content.stats.coverage.label}</span>
              <h3 className="text-3xl font-semibold">{content.stats.coverage.value}</h3>
              <p className="text-gray-400">{content.stats.coverage.description}</p>
            </div>
            <div className="border-t border-white/10 pt-4">
              <span className="text-sm uppercase tracking-wide text-gray-400">{content.stats.collaboration.label}</span>
              <h3 className="text-3xl font-semibold">{content.stats.collaboration.value}</h3>
              <p className="text-gray-400">{content.stats.collaboration.description}</p>
            </div>
          </div>
        </div>
      </section>

      <Footer />
    </div>
  )
}

export default About
