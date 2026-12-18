import { useState } from 'react'
import { HardDrive, Terminal, Key, Copy, Smartphone, X, AlertTriangle, Trash2 } from 'lucide-react'
import QRCode from 'react-qr-code'

import { formatAgo } from '../../lib/utils'

// "Mi edge": agentes del sitio con heartbeat, provisión one-shot de
// device_key y QR de pareo para la app AmasuIA Edge (teléfono viejo).
export default function EdgePanel({
  agents, provisioning, pairing, setPairing,
  onProvision, onPairing, onCopy, onRepin, onDelete,
}) {
  // Confirmación pre-pareo: vincular rota la clave del agente — si ya
  // hay un equipo funcionando con ella, el usuario debe saberlo ANTES
  // de generar el código (caso real: rotar "por probar" desconectó el
  // box en producción y nadie entendía por qué).
  const [confirmPairing, setConfirmPairing] = useState(null)
  const [confirmRepin, setConfirmRepin] = useState(null)
  const [repinBusy, setRepinBusy] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(null)
  const [deleteBusy, setDeleteBusy] = useState(false)

  async function doDelete() {
    setDeleteBusy(true)
    const ok = await onDelete(confirmDelete.id)
    setDeleteBusy(false)
    if (ok) setConfirmDelete(null)
  }

  async function doRepin() {
    setRepinBusy(true)
    const ok = await onRepin(confirmRepin.id)
    setRepinBusy(false)
    if (ok) setConfirmRepin(null)
  }

  function requestPairing(agent) {
    if (agent.last_seen_at) {
      setConfirmPairing(agent)
    } else {
      onPairing(agent.id)
    }
  }

  return (
    <div className="glass rounded-2xl p-6 border border-white/10">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-xl font-semibold flex items-center gap-2">
          <HardDrive className="w-5 h-5 text-primary-400" /> Mi edge {agents.length > 0 && `(${agents.length})`}
        </h2>
        <button onClick={onProvision}
          title="Registra un equipo nuevo (teléfono Android, PC, mini-PC o TV box) que vigilará tus cámaras desde tu red"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-primary-300 hover:bg-white/10 transition">
          <Terminal className="w-3.5 h-3.5" /> Conectar equipo
        </button>
      </div>
      <p className="text-xs text-gray-500 mb-3">
        El edge es un equipo encendido en tu casa que vigila tus cámaras y
        firma la evidencia localmente: un teléfono Android viejo enchufado
        (app AmasuIA en modo edge), una PC, mini-PC o TV box.
      </p>
      {agents.length === 0 ? (
        <p className="text-sm text-gray-400">
          Aún no conectaste ninguno — toca «Conectar equipo» para registrarlo
          y obtener su código de vinculación.
        </p>
      ) : (
        <div className="space-y-2">
          {agents.map(a => {
            const ago = formatAgo(a.last_seen_at)
            const online = ago !== null
              && Date.now() - new Date(a.last_seen_at) < 5 * 60000
            return (
              <div key={a.id} className="flex items-center justify-between rounded-lg p-3 bg-white/5 border border-white/10">
                <div className="flex items-center gap-3">
                  <span className={`w-2.5 h-2.5 rounded-full ${online ? 'bg-green-400' : 'bg-gray-600'}`} />
                  <div>
                    <p className="font-medium text-sm">Agente #{a.id} — {a.kind}{a.model ? ` · ${a.model}` : ''}</p>
                    <p className="text-xs text-gray-400">
                      {ago === null ? 'nunca conectado' : online ? 'online ahora' : `visto ${ago}`}
                    </p>
                  </div>
                </div>
                <div className="flex flex-col items-end gap-1.5 shrink-0">
                  <span className={`text-[11px] px-2 py-0.5 rounded-full ${
                    online ? 'bg-green-500/10 text-green-300' : 'bg-white/10 text-gray-400'}`}>
                    {online ? 'online' : a.status}
                  </span>
                  <button
                    onClick={() => requestPairing(a)}
                    title="Genera el código de vinculación — QR para la app o payload para AmasuIAEdge.exe en PC"
                    className="inline-flex items-center gap-1 text-xs text-primary-300 hover:text-white transition">
                    <Smartphone className="w-3.5 h-3.5" /> Vincular equipo
                  </button>
                  <button
                    onClick={() => setConfirmRepin(a)}
                    title="Re-pin de la clave de evidencia — recuperación cuando las firmas salen inválidas tras reinstalar el edge"
                    className="inline-flex items-center gap-1 text-xs text-amber-300/80 hover:text-white transition">
                    <Key className="w-3.5 h-3.5" /> Re-pin evidencia
                  </button>
                  <button
                    onClick={() => setConfirmDelete(a)}
                    title="Eliminar este equipo del inventario — para edges registrados por error o retirados"
                    className="inline-flex items-center gap-1 text-xs text-red-300/80 hover:text-white transition">
                    <Trash2 className="w-3.5 h-3.5" /> Eliminar
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      )}

      {/* Confirmación pre-pareo: vincular rota la clave del agente */}
      {confirmPairing && (
        <div className="mt-4 p-4 rounded-lg bg-yellow-500/10 border border-yellow-500/30">
          <p className="text-sm font-medium text-white mb-2 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-yellow-400" />
            ¿Vincular un equipo nuevo al agente #{confirmPairing.id}?
          </p>
          <p className="text-xs text-gray-300 mb-3">
            Este agente ya tiene un equipo conectado
            {confirmPairing.last_seen_at && ` (visto ${formatAgo(confirmPairing.last_seen_at)})`}.
            El código nuevo <strong>reemplaza su clave</strong>: en cuanto lo uses en el
            equipo nuevo, el anterior quedará desconectado. Si solo quieres ver el
            estado de tu edge actual, cancela.
          </p>
          <div className="flex items-center gap-3">
            <button
              onClick={() => { onPairing(confirmPairing.id); setConfirmPairing(null) }}
              className="text-xs px-3 py-1.5 rounded-full bg-yellow-500/20 text-yellow-200 hover:bg-yellow-500/30 transition">
              Sí, generar código nuevo
            </button>
            <button
              onClick={() => setConfirmPairing(null)}
              className="text-xs px-3 py-1.5 rounded-full bg-white/10 text-gray-300 hover:bg-white/20 transition">
              Cancelar
            </button>
          </div>
        </div>
      )}

      {/* Device key one-shot tras provisionar */}
      {provisioning && (
        <div className="mt-4 p-4 rounded-lg bg-primary-500/10 border border-primary-500/30">
          <p className="text-sm font-medium text-white mb-2 flex items-center gap-2">
            <Key className="w-4 h-4 text-primary-400" />
            Equipo #{provisioning.agent_id} registrado
          </p>
          <p className="text-xs text-gray-300 mb-3">
            <strong>No copies claves a mano.</strong> Toca «Vincular equipo» en la fila
            de arriba: ese código te lo pide el asistente de AmasuIAEdge.exe y configura
            todo solo. El bloque de abajo es solo para instalaciones Docker avanzadas.
          </p>
          <code className="block text-xs bg-white/5 border border-white/10 text-gray-300 p-3 rounded break-all select-all mb-3">
            {provisioning.device_key}
          </code>
          <button
            onClick={() => onPairing(provisioning.agent_id)}
            className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full bg-primary-500/20 text-primary-200 hover:bg-primary-500/30 transition mb-2">
            <Smartphone className="w-3.5 h-3.5" /> Obtener código de vinculación completo
          </button>
        </div>
      )}

      {/* QR de pareo para la app edge (teléfono viejo) */}
      {pairing && (
        <div className="mt-4 p-4 rounded-lg bg-white/5 border border-white/10">
          <div className="flex items-center justify-between mb-3">
            <p className="text-sm font-medium flex items-center gap-2">
              <Smartphone className="w-4 h-4 text-primary-400" />
              Código de vinculación
            </p>
            <button type="button" onClick={() => setPairing(null)} aria-label="Cerrar" className="text-gray-400 hover:text-white">
              <X className="w-4 h-4" />
            </button>
          </div>
          {pairing.busy ? (
            <p className="text-sm text-gray-400">Generando código…</p>
          ) : pairing.payload && (
            <div className="space-y-4">
              <div className="flex justify-center">
                <div className="bg-white p-4 rounded-2xl shadow-lg shadow-black/40">
                  <QRCode value={JSON.stringify(pairing.payload)} size={140} />
                </div>
              </div>
              <div className="text-sm text-gray-300 space-y-2">
                <p>
                  <strong>Con la app</strong> (teléfono viejo): abre AmasuIA Edge y toca <em>Escanear QR</em>.
                </p>
                <p>
                  <strong>Con una PC:</strong> copia el código de abajo — el asistente de
                  AmasuIAEdge.exe lo pide al primer arranque como <em>Código de vinculación</em>.
                </p>
              </div>
              <div>
                <code className="block text-[11px] bg-black/40 border border-white/10 text-gray-300 p-3 rounded-lg break-all select-all max-h-24 overflow-y-auto">
                  {JSON.stringify(pairing.payload)}
                </code>
                <button
                  type="button"
                  onClick={() => onCopy(JSON.stringify(pairing.payload), 'Código copiado — pégalo en el asistente de AmasuIAEdge.exe')}
                  className="mt-2 inline-flex items-center gap-1.5 text-xs text-primary-300 hover:text-white transition"
                >
                  <Copy className="w-3.5 h-3.5" /> Copiar código para PC
                </button>
              </div>
              <p className="text-[11px] text-gray-500">
                Tu equipo actual sigue funcionando mientras no uses este código —
                queda desconectado recién cuando el equipo nuevo se vincule. Un edge = un equipo.
              </p>
            </div>
          )}
        </div>
      )}
      {/* Confirmación de re-pin: la rotación es una sola vez y queda
          auditada — solo para recuperación de custodia, no rutina */}
      {confirmRepin && (
        <div className="fixed inset-0 z-[100] [&>div]:max-h-[calc(100dvh-2rem)] [&>div]:overflow-y-auto flex items-center justify-center bg-black/70 p-4">
          <div className="bg-surface rounded-2xl border border-amber-500/30 p-6 max-w-md w-full">
            <h3 className="text-lg font-semibold flex items-center gap-2 text-amber-300">
              <AlertTriangle className="w-5 h-5" /> Re-pin de clave de evidencia
            </h3>
            <p className="text-sm text-gray-300 mt-3">
              Esto autoriza al agente #{confirmRepin.id} a rotar su clave de firma
              Ed25519 <strong>una sola vez</strong> en su próximo heartbeat.
            </p>
            <p className="text-sm text-gray-400 mt-2">
              Úsalo solo si los eventos recientes salen con <em>firma inválida</em> en
              «Mi evidencia» (típico tras reinstalar el edge: el instalador viejo borraba
              la llave). Los eventos firmados con la clave anterior no se revalidan —
              la cadena de custodia nueva arranca desde la rotación.
            </p>
            <div className="flex gap-3 mt-5">
              <button
                onClick={() => setConfirmRepin(null)}
                className="flex-1 rounded-lg bg-white/10 hover:bg-white/20 py-2 text-sm transition">
                Cancelar
              </button>
              <button
                onClick={doRepin}
                disabled={repinBusy}
                className="flex-1 rounded-lg bg-amber-600 hover:bg-amber-500 disabled:opacity-50 py-2 text-sm font-semibold transition">
                {repinBusy ? 'Autorizando…' : 'Autorizar rotación'}
              </button>
            </div>
          </div>
        </div>
      )}
      {/* Confirmación de borrado: la evidencia firmada sobrevive por
          custodia, pero el equipo se desconecta al instante */}
      {confirmDelete && (
        <div className="fixed inset-0 z-[100] [&>div]:max-h-[calc(100dvh-2rem)] [&>div]:overflow-y-auto flex items-center justify-center bg-black/70 p-4">
          <div className="bg-surface rounded-2xl border border-red-500/30 p-6 max-w-md w-full">
            <h3 className="text-lg font-semibold flex items-center gap-2 text-red-300">
              <Trash2 className="w-5 h-5" /> Eliminar agente #{confirmDelete.id}
            </h3>
            <p className="text-sm text-gray-300 mt-3">
              El equipo queda <strong>desconectado al instante</strong>: su clave deja
              de funcionar y desaparece de esta lista.
            </p>
            <p className="text-sm text-gray-400 mt-2">
              {confirmDelete.last_seen_at
                ? 'Este edge ya conectó alguna vez — si tiene evidencia firmada, el registro se conserva internamente por la cadena de custodia (invisible aquí). Para volver a usar el equipo habrá que registrarlo de nuevo.'
                : 'Este edge nunca conectó — se borra por completo. Es la forma limpia de deshacer un registro accidental.'}
            </p>
            <div className="flex gap-3 mt-5">
              <button
                onClick={() => setConfirmDelete(null)}
                className="flex-1 rounded-lg bg-white/10 hover:bg-white/20 py-2 text-sm transition">
                Cancelar
              </button>
              <button
                onClick={doDelete}
                disabled={deleteBusy}
                className="flex-1 rounded-lg bg-red-600 hover:bg-red-500 disabled:opacity-50 py-2 text-sm font-semibold transition">
                {deleteBusy ? 'Eliminando…' : 'Sí, eliminar'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
