import { Link } from 'react-router-dom'
import { Shield, KeyRound, Cpu, Lock, Link2, GitBranch } from 'lucide-react'
import Navbar from '../components/Navbar'
import Footer from '../components/Footer'
import { EDGE_PC_CURRENT } from '../lib/edgeVersions'

// /developers — portal de documentación técnica del estándar AmasuIA.
// Contenido estático derivado del código real (spec DESCARGAS-PORTAL-DEVS).
// Español-first como el resto de vistas de lanzamiento.

const Section = ({ icon: Icon, title, children }) => (
  <section className="rounded-2xl border border-white/10 bg-white/[0.02] p-6 md:p-8">
    <div className="flex items-center gap-3 mb-4">
      <span className="rounded-xl bg-primary-500/10 border border-primary-500/20 p-2">
        <Icon className="w-5 h-5 text-primary-400" />
      </span>
      <h2 className="text-xl md:text-2xl font-bold">{title}</h2>
    </div>
    <div className="space-y-3 text-sm md:text-base text-gray-300 leading-relaxed">{children}</div>
  </section>
)

const Code = ({ children }) => (
  <code className="block rounded-lg bg-canvas border border-white/10 px-4 py-3 font-mono text-xs md:text-sm text-emerald-300 overflow-x-auto whitespace-pre">
    {children}
  </code>
)

const Developers = () => (
  <div className="min-h-screen bg-canvas text-white">
    <Navbar />

    <main className="container mx-auto max-w-4xl px-6 pt-32 pb-20">
      <header className="mb-12">
        <p className="text-xs font-medium uppercase tracking-widest text-primary-400">Documentación técnica</p>
        <h1 className="mt-3 text-4xl md:text-5xl font-bold">
          Developers
          <span className="block mt-2 text-2xl md:text-3xl text-gray-400 font-semibold">El estándar abierto de evidencia vecinal</span>
        </h1>
        <p className="mt-4 text-gray-400 max-w-2xl">
          Cómo funciona AmasuIA por dentro: cifrado extremo a extremo, cadena de
          custodia verificable y el protocolo del agente edge. Todo el procesamiento
          visual corre en el borde — la nube jamás recibe un byte en claro.
        </p>
      </header>

      <div className="space-y-8">
        <Section icon={Shield} title="Arquitectura E2E">
          <p>
            La evidencia nace y muere cifrada. El agente edge (PC o Android del hogar)
            detecta eventos con YOLO local, los firma y los cifra <em>antes</em> de subirlos.
          </p>
          <Code>{`cámara ──RTSP──▶ edge (YOLO + firma + cifrado) ──ciphertext──▶ API/S3
                                       │
                                       └─ claves del dueño NUNCA salen del edge`}</Code>
          <p>
            El servidor almacena ciphertext opaco y metadatos mínimos. Ni el operador
            de la plataforma ni un atacante con acceso total a la nube pueden ver la
            evidencia — solo el dueño de las cámaras (o un reportero autorizado con
            consentimiento) puede descifrarla en su propio dispositivo.
          </p>
        </Section>

        <Section icon={Lock} title="Modelo criptográfico">
          <ul className="list-disc pl-5 space-y-2">
            <li>
              <strong>Cifrado de evidencia</strong>: XSalsa20-Poly1305 (libsodium) con
              content-key aleatoria por evento.
            </li>
            <li>
              <strong>Sellado de content-key</strong>: X25519 sealed box hacia la clave
              pública del destinatario — la wrapped key viaja junto al ciphertext.
            </li>
            <li>
              <strong>Claves del ciudadano</strong>: la privada X25519 se protege en el
              browser con PBKDF2 + passphrase; el servidor solo conoce la pública.
            </li>
            <li>
              <strong>Firma</strong>: cada evento se firma con Ed25519 en el edge — la
              verificación no requiere confiar en la plataforma.
            </li>
          </ul>
        </Section>

        <Section icon={Link2} title="Cadena de custodia">
          <p>
            Cada evento enlaza al anterior con <code className="text-primary-300">prev_chain_hash</code> —
            una hash-chain por cámara sellada periódicamente en anchors. Alterar o
            borrar un evento rompe la cadena de forma detectable.
          </p>
          <Code>{`chain_hash(n) = SHA-256( chain_hash(n-1) ‖ event_hash(n) ‖ signature(n) )`}</Code>
          <p>
            Todo acceso a evidencia queda registrado (audit-on-read): quién, cuándo
            y sobre qué evento — la custodia es parte del formato, no un add-on.
          </p>
        </Section>

        <Section icon={Cpu} title="Protocolo del agente edge">
          <p>El agente (v{EDGE_PC_CURRENT.version} actual) habla con la API en cuatro flujos:</p>
          <ul className="list-disc pl-5 space-y-2">
            <li>
              <strong>Pairing</strong>: el QR del portal entrega el payload de pareo;
              el edge genera su par Ed25519 y queda ligado al hogar.
            </li>
            <li>
              <strong>Heartbeat</strong>: reporta versión, cámaras y salud cada ~30s;
              la versión instalada es visible en la nube.
            </li>
            <li>
              <strong>Uplink con ack estricto</strong>: la evidencia sube en batch y solo
              se borra del buffer local cuando el servidor confirma cada evento por id —
              nunca por posición.
            </li>
            <li>
              <strong>Retro-scan</strong>: ante una búsqueda histórica consentida, el edge
              escanea su buffer local con filtro YOLO y sella los matches a la clave del
              reportero. Sin clave del reportero, la orden se descarta (fail-closed).
            </li>
          </ul>
        </Section>

        <Section icon={KeyRound} title="Autenticación">
          <ul className="list-disc pl-5 space-y-2">
            <li>
              <strong>Ciudadanos</strong>: JWT de sesión con <code className="text-primary-300">iss</code> y{' '}
              <code className="text-primary-300">exp</code> obligatorios.
            </li>
            <li>
              <strong>Edges</strong>: token por agente con comparación constant-time;
              cualquier endpoint sin auth válida responde 401/403 — nada es fail-open.
            </li>
            <li>
              <strong>Webhooks entrantes</strong>: firma/token validados siempre.
            </li>
          </ul>
        </Section>

        <Section icon={GitBranch} title="Endpoints y versionado">
          <p>
            El catálogo de endpoints públicos del estándar (densidad de mapa,
            compatibilidad, cámaras públicas) está en{' '}
            <Link to="/api-docs" className="text-primary-400 hover:text-primary-300 underline underline-offset-4">
              API pública
            </Link>
            . Los binarios del edge y su historial de versiones en{' '}
            <Link to="/descargar" className="text-primary-400 hover:text-primary-300 underline underline-offset-4">
              Descargas
            </Link>
            .
          </p>
          <p className="text-gray-500 text-sm">
            El versionado del edge es semántico. Cada release publica su SHA-256
            verificable junto al binario — verifícalo antes de instalar.
          </p>
        </Section>
      </div>
    </main>

    <Footer />
  </div>
)

export default Developers
