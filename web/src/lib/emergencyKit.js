/** Kit de emergencia E2E y aviso de fragilidad (spec E2E-MULTIDISPOSITIVO).
 *
 * El respaldo deja de ser el mecanismo cotidiano — es el kit de
 * catástrofe: «si pierdes todos tus equipos a la vez». El aviso de
 * fragilidad se muestra una vez, discretamente, solo cuando la llave
 * existe únicamente en este navegador sin kit confirmado ni segundo
 * dispositivo autorizado. Lógica pura — la persistencia de las marcas
 * (kit descargado, aviso descartado) vive en el componente.
 */

const HEX64 = /^[0-9a-f]{64}$/

/** Texto del kit de emergencia descargable. Incluye la privkey (es el
 * punto del kit), la pubkey para verificar una restauración y las
 * instrucciones — nada más. Quien tenga este archivo tiene la llave:
 * el texto lo dice explícitamente. */
export function buildKitText({ privkeyHex, pubkeyHex }) {
  if (!HEX64.test(privkeyHex || '')) throw new Error('privkey inválida')
  if (!HEX64.test(pubkeyHex || '')) throw new Error('pubkey inválida')
  return `AMASUIA — KIT DE EMERGENCIA DE EVIDENCIA CIFRADA
=================================================

Este archivo es la ÚNICA forma de recuperar tu evidencia cifrada si
pierdes todos tus equipos a la vez (robo, formateo, reinstalación del
navegador). Sin este kit, esa evidencia es irrecuperable para siempre
— ni la plataforma puede leerla ni reconstruirla. Así funciona el
cifrado extremo a extremo.

NO LA COMPARTAS con nadie. Quien tenga esta llave puede leer toda tu
evidencia. No la compartas por WhatsApp, correo ni fotos; guárdala
fuera de este navegador (USB, papel en lugar seguro, gestor de
contraseñas).

TU LLAVE PRIVADA (64 caracteres hex):
${privkeyHex}

CLAVE PÚBLICA DE VERIFICACIÓN (no es secreta — sirve para confirmar
que la llave importada es la correcta):
${pubkeyHex}

CÓMO RESTAURARLA EN UN EQUIPO NUEVO
1. Entra al portal con tu cuenta y ve a Configuración → Cifrado
   extremo a extremo.
2. Elige «Importar llave» y pega la llave privada de arriba.
3. Si coincide con la del sitio, el portal lo confirmará y podrás
   abrir tu evidencia cifrada.
`
}

/** Evalúa si la llave del sitio está en riesgo de pérdida total.
 * Solo reporta frágil cuando estamos seguros: la llave que cifra la
 * evidencia coincide con la de ESTE navegador y no hay ni kit
 * confirmado ni otro dispositivo autorizado. Ante la duda (sin llave
 * local, llave que no coincide) no se acusa fragilidad — un aviso
 * falso enseña a ignorar avisos. */
export function assessFragility({ siteHasE2E, keyMatches, kitDownloaded, otherDevices }) {
  if (!siteHasE2E || keyMatches !== true) return { fragile: false }
  if (kitDownloaded || otherDevices > 0) return { fragile: false }
  return {
    fragile: true,
    reason: 'Tu llave de evidencia solo existe en este navegador',
  }
}
