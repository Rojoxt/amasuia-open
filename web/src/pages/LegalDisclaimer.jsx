import Navbar from '../components/Navbar'
import Footer from '../components/Footer'

const sections = [
  {
    title: 'Responsabilidad del Usuario',
    items: [
      'El uso de la plataforma debe cumplir la legislación vigente de protección de datos y videovigilancia.',
      'Cada organización es responsable de notificar a ciudadanos y colaboradores sobre el uso de cámaras conectadas.',
      'Está prohibido utilizar las herramientas de amasuIA para fines de persecución, discriminación o vigilancia ilegal.'
    ]
  },
  {
    title: 'Tratamiento de Datos',
    items: [
      'amasuIA procesa video y audio con fines de seguridad ciudadana y empresaria.',
      'Las grabaciones se almacenan cifradas y se retienen únicamente por el período configurado según plan contratado.',
      'Los datos pueden compartirse con autoridades competentes solo ante incidentes confirmados o mandatos judiciales.'
    ]
  },
  {
    title: 'Limitaciones y Garantías',
    items: [
      'La detección con IA reduce riesgos, pero no garantiza la eliminación total de incidentes.',
      'Los modelos se actualizan continuamente; sin embargo, pueden existir falsos positivos o negativos.',
      'El servicio puede verse afectado por conectividad del usuario, mantenimiento o factores externos.'
    ]
  }
]

const LegalDisclaimer = () => {
  return (
    <div className="min-h-screen bg-linear-to-br from-canvas via-surface to-canvas text-white">
      <Navbar />

      <header className="pt-32 pb-16 px-6 text-center">
        <div className="max-w-3xl mx-auto">
          <span className="inline-flex items-center gap-2 px-4 py-1 rounded-full bg-white/5 border border-white/10 text-sm uppercase tracking-wide text-gray-300">
            Aviso legal
          </span>
          <h1 className="mt-6 text-4xl md:text-5xl font-bold leading-tight">
            Condiciones de uso y tratamiento de datos en amasuIA
          </h1>
          <p className="mt-4 text-lg text-gray-300">
            Este aviso resume responsabilidades, obligaciones y salvaguardas relacionadas con el uso de la plataforma.
          </p>
        </div>
      </header>

      <section className="px-6 pb-24">
        <div className="max-w-5xl mx-auto space-y-10">
          {sections.map((section) => (
            <div key={section.title} className="glass p-8 rounded-3xl border border-white/10">
              <h2 className="text-2xl font-semibold text-white">{section.title}</h2>
              <ul className="mt-4 space-y-3 text-gray-300 text-sm leading-relaxed">
                {section.items.map((item) => (
                  <li key={item}>• {item}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <section className="px-6 pb-24">
        <div className="max-w-4xl mx-auto glass p-8 rounded-3xl border border-white/10 text-sm text-gray-300 space-y-4">
          <p>
            amasuIA se compromete a mantener procesos auditables, cifrado de extremo a extremo y acceso mínimo requerido (principio de menor privilegio).
          </p>
          <p>
            El usuario puede solicitar reportes de actividades, logs de acceso y la eliminación de datos, respetando los plazos legales aplicables.
          </p>
          <p>
            Para dudas o solicitudes legales, contactar a <a href="mailto:legal@amasuIA.pe" className="text-primary-300 underline">legal@amasuIA.pe</a>.
          </p>
        </div>
      </section>

      <Footer />
    </div>
  )
}

export default LegalDisclaimer
