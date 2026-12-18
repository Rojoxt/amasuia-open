import { motion } from 'framer-motion'
import { Shield, ShieldCheck, Calendar, Mail, Lock, Eye, Database, UserCheck, Camera, AlertTriangle } from 'lucide-react'

const HIGHLIGHT_ICONS = {
  shield: ShieldCheck,
  eye: Eye,
  lock: Lock,
}
import Navbar from '../components/Navbar'
import Footer from '../components/Footer'
import useStore from '../store/useStore'
import { useTranslations } from '../lib/translations'

const PrivacyPolicy = () => {
  const { language } = useStore()
  const t = useTranslations(language)
  const content = t.privacyPolicy
  return (
    <div className="min-h-screen bg-linear-to-br from-canvas via-surface to-canvas text-white">
      <Navbar />

      {/* Content */}
      <div className="container mx-auto px-6 pt-32 pb-16 max-w-4xl">
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          {/* Title */}
          <div className="mb-12">
            <div className="flex items-center space-x-3 mb-4">
              <Shield className="w-8 h-8 text-primary-400" />
              <h1 className="text-4xl md:text-5xl font-bold">
                {content.title} <span className="gradient-text">{content.titleHighlight}</span>
              </h1>
            </div>
            <p className="text-xl text-gray-400 mb-4">
              {content.subtitle}
            </p>
            <div className="flex items-center space-x-4 text-gray-400">
              <div className="flex items-center space-x-2">
                <Calendar className="w-4 h-4" />
                <span>{content.lastUpdated}</span>
              </div>
            </div>
          </div>

          {/* Highlights */}
          <section className="grid md:grid-cols-3 gap-6 mb-12">
            {t.privacySummary?.highlights?.map(({ icon, title, description }) => {
              const Icon = HIGHLIGHT_ICONS[icon] ?? Shield
              return (
                <div key={title} className="glass rounded-2xl p-6 border border-white/10">
                  <Icon className="w-8 h-8 text-primary-400 mb-4" />
                  <h3 className="text-xl font-semibold text-white mb-2">{title}</h3>
                  <p className="text-sm text-gray-300 leading-relaxed">{description}</p>
                </div>
              )
            })}
          </section>

          {/* Content Sections */}
          <div className="space-y-8 text-gray-300">
            <section>
              <h2 className="text-2xl font-bold text-white mb-4">{content.sections.introduction.title}</h2>
              <p className="leading-relaxed mb-4">
                {content.sections.introduction.intro}
              </p>
              <ul className="list-disc list-inside space-y-2 ml-4">
                {content.sections.introduction.regulations.map((reg) => (
                  <li key={reg}>{reg}</li>
                ))}
              </ul>
              <div className="glass rounded-xl p-6 border-l-4 border-primary-500 mt-4">
                <p className="font-semibold text-white mb-2 flex items-center space-x-2">
                  <AlertTriangle className="w-5 h-5" />
                  <span>{content.sections.introduction.warningTitle}</span>
                </p>
                <p className="text-sm">
                  {content.sections.introduction.warningText}
                </p>
              </div>
            </section>

            <section>
              <h2 className="text-2xl font-bold text-white mb-4 flex items-center space-x-2">
                <Database className="w-6 h-6 text-primary-400" />
                <span>2. Datos que Recopilamos</span>
              </h2>
              
              <h3 className="text-xl font-semibold text-white mb-3 mt-6">2.1 Datos de Propietarios de Cámaras</h3>
              <ul className="list-disc list-inside space-y-2 ml-4">
                <li><strong>Identificación:</strong> Nombre completo, DNI, teléfono, email</li>
                <li><strong>Ubicación de cámara:</strong> Dirección física, coordenadas GPS</li>
                <li><strong>Datos técnicos:</strong> URL de streaming RTSP, modelo de cámara</li>
                <li><strong>Credenciales:</strong> Usuario y contraseña de acceso a cámara (encriptados)</li>
              </ul>

              <h3 className="text-xl font-semibold text-white mb-3 mt-6">2.2 Datos Capturados por Cámaras</h3>
              <div className="glass rounded-xl p-6 mb-4">
                <p className="font-semibold text-white mb-3 flex items-center space-x-2">
                  <Camera className="w-5 h-5 text-primary-400" />
                  <span>Datos Visuales (sin biometría)</span>
                </p>
                <ul className="list-disc list-inside space-y-2 ml-4 text-sm">
                  <li><strong>Imágenes con personas:</strong> Procesadas localmente en el edge; el sistema NO realiza reconocimiento facial</li>
                  <li><strong>Atributos generales:</strong> Clase de objeto (persona/vehículo), color, dirección de movimiento</li>
                  <li><strong>Vehículos:</strong> Solo atributos generales; NO se realiza lectura OCR de placas</li>
                  <li><strong>Ubicación:</strong> Coordenadas GPS del incidente</li>
                  <li><strong>Timestamp:</strong> Fecha y hora exacta de detección</li>
                </ul>
              </div>
              <p className="text-sm glass rounded-xl p-4">
                <strong>Nota:</strong> El video se procesa en el edge de tu propia red. Solo viajan a la nube los eventos verificados (snapshot + clip del incidente con firma de integridad). Nadie — ni autoridades ni AmasuIA — puede ver tu transmisión en vivo.
              </p>

              <h3 className="text-xl font-semibold text-white mb-3 mt-6">2.3 Datos de Incidentes</h3>
              <ul className="list-disc list-inside space-y-2 ml-4">
                <li><strong>Tipo de amenaza:</strong> Robo, asalto, sospecha, etc.</li>
                <li><strong>Severidad:</strong> Baja, media, alta, crítica</li>
                <li><strong>Descripción:</strong> Detalles generados por IA</li>
                <li><strong>Evidencia:</strong> Snapshot y clip del incidente con firma de integridad</li>
                <li><strong>Correlación:</strong> Eventos relacionados entre cámaras vecinas</li>
              </ul>

              <h3 className="text-xl font-semibold text-white mb-3 mt-6">2.4 Datos de Autoridades</h3>
              <ul className="list-disc list-inside space-y-2 ml-4">
                <li><strong>Identificación:</strong> Nombre, placa, unidad policial</li>
                <li><strong>Acciones:</strong> Reconocimiento de alertas, resolución de incidentes</li>
                <li><strong>Reportes:</strong> Detalles de intervención policial</li>
              </ul>
            </section>

            <section>
              <h2 className="text-2xl font-bold text-white mb-4 flex items-center space-x-2">
                <Eye className="w-6 h-6 text-primary-400" />
                <span>3. Cómo Usamos los Datos</span>
              </h2>
              <div className="space-y-4">
                <div className="glass rounded-xl p-4">
                  <h4 className="font-semibold text-white mb-2">3.1 Verificación de Eventos</h4>
                  <ul className="list-disc list-inside space-y-1 ml-4 text-sm">
                    <li>Verificación local (edge) de eventos de cámara: personas, vehículos y sonidos críticos</li>
                    <li>Filtrado de falsas alarmas antes de notificar — sin enviar video a la nube</li>
                    <li>Correlación por atributos (sin identificación biométrica de personas)</li>
                    <li>Generación de incidentes con evidencia firmada (hash de integridad)</li>
                  </ul>
                </div>

                <div className="glass rounded-xl p-4">
                  <h4 className="font-semibold text-white mb-2">3.2 Gestión de Incidentes</h4>
                  <ul className="list-disc list-inside space-y-1 ml-4 text-sm">
                    <li>Correlación de eventos entre cámaras vecinas por atributos y ventanas de tiempo</li>
                    <li>Notificación de incidentes verificados a autoridades acreditadas por geozona</li>
                    <li>Dashboard de operación con timeline unificado por incidente</li>
                  </ul>
                </div>

                <div className="glass rounded-xl p-4">
                  <h4 className="font-semibold text-white mb-2">3.3 Análisis y Prevención</h4>
                  <ul className="list-disc list-inside space-y-1 ml-4 text-sm">
                    <li>Generación de heatmaps de criminalidad</li>
                    <li>Identificación de zonas de alto riesgo</li>
                    <li>Análisis de tendencias horarias y geográficas</li>
                    <li>Predicción de incidentes futuros</li>
                  </ul>
                </div>

                <div className="glass rounded-xl p-4">
                  <h4 className="font-semibold text-white mb-2">3.4 Evidencia Legal</h4>
                  <ul className="list-disc list-inside space-y-1 ml-4 text-sm">
                    <li>Almacenamiento de evidencia para investigaciones</li>
                    <li>Provisión de grabaciones a autoridades judiciales</li>
                    <li>Cumplimiento de requerimientos legales</li>
                  </ul>
                </div>
              </div>
            </section>

            <section>
              <h2 className="text-2xl font-bold text-white mb-4 flex items-center space-x-2">
                <Lock className="w-6 h-6 text-primary-400" />
                <span>4. Seguridad de los Datos</span>
              </h2>
              <p className="leading-relaxed mb-4">
                Implementamos las siguientes medidas de seguridad:
              </p>
              <ul className="list-disc list-inside space-y-2 ml-4">
                <li><strong>Transporte cifrado:</strong> Todo el tráfico edge → nube viaja por HTTPS/TLS</li>
                <li><strong>Almacenamiento seguro:</strong> Evidencia en AWS S3 con encriptación AES-256</li>
                <li><strong>Firma de evidencia:</strong> Cada evento se firma en el edge (Ed25519 / SHA-256)</li>
                <li><strong>Control de acceso:</strong> Acceso por roles; las autoridades solo ven fragmentos verificados</li>
                <li><strong>Auditoría:</strong> Registro de accesos a evidencia por incidente</li>
                <li><strong>Zero-access por diseño:</strong> La nube no almacena transmisiones en vivo ni video crudo continuo</li>
              </ul>
            </section>

            <section>
              <h2 className="text-2xl font-bold text-white mb-4">5. Compartir Datos con Terceros</h2>
              <p className="leading-relaxed mb-4">
                Los datos solo se comparten con:
              </p>
              <ul className="list-disc list-inside space-y-2 ml-4">
                <li><strong>Autoridades acreditadas:</strong> Solo fragmentos de incidentes verificados, con tu opt-in</li>
                <li><strong>Poder Judicial:</strong> Cuando sea requerido por orden judicial</li>
                <li><strong>Fiscalía:</strong> Para investigaciones penales</li>
              </ul>
              <p className="leading-relaxed mt-4 text-sm">
                El procesamiento de IA ocurre en el edge de tu propia red — no enviamos tu video a servicios de análisis en la nube.
              </p>
              <p className="leading-relaxed mt-4 text-sm glass rounded-xl p-4">
                <strong>Importante:</strong> NO compartimos datos con empresas privadas, agencias de marketing o terceros no autorizados. NO vendemos datos personales bajo ninguna circunstancia.
              </p>
            </section>

            <section>
              <h2 className="text-2xl font-bold text-white mb-4 flex items-center space-x-2">
                <UserCheck className="w-6 h-6 text-primary-400" />
                <span>6. Derechos de los Ciudadanos (ARCO)</span>
              </h2>
              <p className="leading-relaxed mb-4">
                Si usted aparece en grabaciones del Sistema, tiene derecho a:
              </p>
              <div className="grid md:grid-cols-2 gap-4">
                <div className="glass rounded-xl p-4">
                  <h4 className="font-semibold text-white mb-2">Acceso</h4>
                  <p className="text-sm">Solicitar copias de grabaciones donde aparezca (sujeto a restricciones de seguridad)</p>
                </div>
                <div className="glass rounded-xl p-4">
                  <h4 className="font-semibold text-white mb-2">Rectificación</h4>
                  <p className="text-sm">Corregir datos personales asociados a incidentes</p>
                </div>
                <div className="glass rounded-xl p-4">
                  <h4 className="font-semibold text-white mb-2">Cancelación</h4>
                  <p className="text-sm">Solicitar eliminación de grabaciones (excepto evidencia legal)</p>
                </div>
                <div className="glass rounded-xl p-4">
                  <h4 className="font-semibold text-white mb-2">Oposición</h4>
                  <p className="text-sm">Oponerse al procesamiento (limitado por interés público)</p>
                </div>
              </div>
              <p className="leading-relaxed mt-4">
                Para ejercer estos derechos, envíe un correo a <a href="mailto:privacidad@amasuai.pe" className="text-primary-400 hover:text-primary-300 underline">privacidad@amasuai.pe</a> con:
              </p>
              <ul className="list-disc list-inside space-y-1 ml-4 mt-2 text-sm">
                <li>Copia de DNI</li>
                <li>Fecha y hora aproximada del incidente</li>
                <li>Ubicación de la cámara</li>
                <li>Descripción del motivo de la solicitud</li>
              </ul>
            </section>

            <section>
              <h2 className="text-2xl font-bold text-white mb-4">7. Retención de Datos</h2>
              <div className="space-y-3">
                <div className="glass rounded-xl p-4">
                  <h4 className="font-semibold text-white mb-2">Grabaciones de Incidentes</h4>
                  <p className="text-sm">Se conservan por <strong>5 años</strong> como evidencia potencial para investigaciones</p>
                </div>
                <div className="glass rounded-xl p-4">
                  <h4 className="font-semibold text-white mb-2">Frames Normales (sin amenazas)</h4>
                  <p className="text-sm">Se descartan <strong>inmediatamente</strong> después del análisis (no se almacenan)</p>
                </div>
                <div className="glass rounded-xl p-4">
                  <h4 className="font-semibold text-white mb-2">Datos de Propietarios de Cámaras</h4>
                  <p className="text-sm">Mientras la cámara esté activa + <strong>2 años</strong> después de desactivación</p>
                </div>
                <div className="glass rounded-xl p-4">
                  <h4 className="font-semibold text-white mb-2">Logs de Acceso</h4>
                  <p className="text-sm">Se conservan por <strong>3 años</strong> para auditoría</p>
                </div>
              </div>
            </section>

            <section>
              <h2 className="text-2xl font-bold text-white mb-4">8. Legitimación del Tratamiento</h2>
              <p className="leading-relaxed mb-4">
                El procesamiento de datos se justifica por:
              </p>
              <ul className="list-disc list-inside space-y-2 ml-4">
                <li><strong>Interés público:</strong> Seguridad ciudadana y prevención del delito</li>
                <li><strong>Consentimiento:</strong> Propietarios de cámaras aceptan términos al registrarse</li>
                <li><strong>Obligación legal:</strong> Cumplimiento de normativas de seguridad</li>
                <li><strong>Interés vital:</strong> Protección de la vida y seguridad de personas</li>
              </ul>
            </section>

            <section>
              <h2 className="text-2xl font-bold text-white mb-4">9. Transparencia y Señalización</h2>
              <p className="leading-relaxed mb-4">
                Todas las zonas videovigiladas deben tener:
              </p>
              <ul className="list-disc list-inside space-y-2 ml-4">
                <li>Carteles visibles de &quot;Zona Videovigilada&quot;</li>
                <li>Información sobre el responsable del tratamiento</li>
                <li>Contacto para ejercer derechos ARCO</li>
                <li>Finalidad de la videovigilancia</li>
              </ul>
            </section>

            <section>
              <h2 className="text-2xl font-bold text-white mb-4">10. Transferencias Internacionales</h2>
              <p className="leading-relaxed mb-4">
                Los datos se procesan en:
              </p>
              <ul className="list-disc list-inside space-y-2 ml-4">
                <li><strong>Edge (tu red local):</strong> Todo el análisis de video ocurre localmente</li>
                <li><strong>AWS (us-east-1):</strong> API, base de datos y evidencia firmada de incidentes verificados</li>
              </ul>
              <p className="leading-relaxed mt-4">
                Solo los metadatos y la evidencia de incidentes verificados salen de tu red; el video crudo nunca se transfiere.
              </p>
            </section>

            <section>
              <h2 className="text-2xl font-bold text-white mb-4">11. Evaluación de Impacto (DPIA)</h2>
              <p className="leading-relaxed">
                Hemos realizado una Evaluación de Impacto en la Protección de Datos (DPIA) que concluye que los riesgos para la privacidad están mitigados mediante:
              </p>
              <ul className="list-disc list-inside space-y-2 ml-4 mt-4">
                <li>Minimización de datos (solo se almacenan incidentes)</li>
                <li>Encriptación robusta</li>
                <li>Control de acceso estricto</li>
                <li>Auditoría completa</li>
                <li>Proporcionalidad (seguridad pública vs. privacidad)</li>
              </ul>
            </section>

            <section>
              <h2 className="text-2xl font-bold text-white mb-4">12. Contacto y Oficial de Protección de Datos</h2>
              <p className="leading-relaxed mb-4">
                Para consultas sobre privacidad y protección de datos:
              </p>
              <div className="glass rounded-xl p-6 space-y-3">
                <div className="flex items-center space-x-3">
                  <Mail className="w-5 h-5 text-primary-400" />
                  <div>
                    <p className="font-semibold text-white">Email de Privacidad</p>
                    <a href="mailto:privacidad@amasuai.pe" className="text-primary-400 hover:text-primary-300">
                      privacidad@amasuai.pe
                    </a>
                  </div>
                </div>
                <div className="flex items-center space-x-3">
                  <Shield className="w-5 h-5 text-primary-400" />
                  <div>
                    <p className="font-semibold text-white">Oficial de Protección de Datos (DPO)</p>
                    <p className="text-sm">AmasuAI - Lima, Perú</p>
                    <a href="mailto:dpo@amasuai.pe" className="text-primary-400 hover:text-primary-300 text-sm">
                      dpo@amasuai.pe
                    </a>
                  </div>
                </div>
              </div>
            </section>

            <section className="border-t border-white/10 pt-8">
              <p className="text-sm text-gray-500">
                Última actualización: Octubre 2026<br />
                Versión 2.0<br />
                Conforme a Ley N° 29733 - Ley de Protección de Datos Personales del Perú<br />
                GDPR Compliant - Reglamento General de Protección de Datos (UE)
              </p>
            </section>
          </div>
        </motion.div>
      </div>
      
      <Footer />
    </div>
  )
}

export default PrivacyPolicy
