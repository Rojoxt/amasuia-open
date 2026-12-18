# amasuia-api

Backend dedicado de **Amasuia** — red de vigilancia ciudadana federada
(hogares + negocios + municipalidades) sobre cámaras existentes.

Microservicio independiente (no forma parte de `fen-api`). Patrón idéntico:
FastAPI + SQLAlchemy async + Alembic + PostgreSQL/PostGIS + Redis.

## Arquitectura (ADR-0003)

Edge-first: el pipeline es **evento → snapshot → verificación IA local →
clip on-demand → metadata a la nube**. La API solo recibe eventos ya
verificados por el `amasuia-agent` en sitio — nunca streams continuos.

Tres targets del mismo agente:

| Target | Hardware | Cobertura |
|---|---|---|
| `box` | RK3566/68 SBC (~S/.180 BOM) | Cualquier cámara ONVIF/RTSP (~75-85% del mercado PE) |
| `dhop` | App embebida en cámaras Dahua WizMind/Ultra | Solo modelos certificados |
| `heop` | App embebida en cámaras Hikvision HEOP-enabled | Solo modelos certificados |

Además tier **config-only** (`/vigilancia/ingest/push/`): cámaras que
empujan eventos IVS/SMD por HTTP directo, sin hardware extra.

## Dominio `vigilancia`

| Recurso | Descripción |
|---|---|
| `sites` | Predio protegido (hogar/negocio/municipal) |
| `agents` | Edge box o agente embebido; auth por `X-Device-Key` |
| `cameras` | Cámara registrada (credenciales NUNCA en la nube, R11) |
| `events` | Evento verificado por IA local + snapshot/clip keys |
| `incidents` | Correlación espacio-temporal de eventos (ventana 5 min) |
| `tracking_sessions` | Seguimiento por atributos (sin biometría) |
| `verify_queue` | Verificación humana de severidad alta/crítica |
| `alerts` | Despacho WhatsApp/SMS vía comms-gateway |
| `authorities` | PNP/serenazgo con cobertura geoespacial |
| `municipal_agreements` | Convenios por distrito (Ley 30120) |
| `audit_log` | Accesos a evidencia, inmutable |

## Autenticación

| Consumidor | Mecanismo |
|---|---|
| Ciudadano web | JWT access (memoria) + refresh en **cookie HttpOnly** `amasuia_rt` (`Path=/public/auth`, Secure, SameSite=Lax) — patrón BFF: el navegador no ve el refresh token. Login/refresh envían `X-Auth-Mode: cookie`; sin él (móvil) ambos tokens van en el body |
| Ciudadano app | JWT RS256 de identity-service (`products` incluye `amasuia`) |
| Staff/operador | JWT staff o `X-Admin-API-Key` |
| Edge agent | `X-Ingest-Key` (canal) + `X-Device-Key` (por sitio, sha256) |

Los endpoints `/public/auth/{login,refresh,logout}` validan
`Origin`/`Referer` contra `CORS_ORIGINS` cuando el header viene
(presencia del cookie-mode ⇒ browser ⇒ CSRF check). Logout sin Bearer
válido canjea el refresh de la cookie y revoca la sesión en identity.

## Audio

`events.audio_hits`: `[{class: gunshot|scream|glass|alarm, score}]`.
`source: "audio_fused"` = audio + video confirmados → severidad `high`
automática y cola de verificación humana.

## Endpoints principales

| Grupo | Rutas |
|---|---|
| Ciudadano | `sites/` (CRUD + `municipal-consent/`), `cameras/` (CRUD, rules, test-connection, `{id}/live/`), `incidents/` (list, active, nearby, resolve, `my/`, `my/{id}/`, `{id}/share/`, `report/`), `events/my/` + `{id}/media/{kind}/` + `{id}/verify/`, `alerts/` + `my-alerts/` + ack, `devices/`, `compat/`, `usage/my/`, `support/` + `support/my/`, `agents/register/`, `me/` (profile, verifications, verify-phone OTP, referrals), `onboarding/`, `geo/` (reverse/units/suggest) |
| Auth (proxy → identity) | `public/auth/` → login, register, verify-email, password-reset(+confirm), refresh (RTR), logout (revocación), password-change, sessions, profile — modo cookie vía `X-Auth-Mode: cookie` |
| Edge agent | `edge/heartbeat/`, `edge/config/`, `edge/clips/`, `edge/ota/` (manifiesto firmado si existe `ota/manifest.yaml.sig` en storage), `edge/live-frame/` |
| Ingest | `ingest/events/` (batch, dedup sha256), `ingest/push/` (config-only), `comms/inbound/` (evidence intake WhatsApp vía comms-gateway) |
| Staff | `staff/verify-queue/`, `staff/cameras/` (+`live/`,`live-link/`), `staff/agents/`, `staff/authorities/`, `staff/agreements/`, `staff/scopes/`, `staff/municipal/feed/`, `staff/audit-log/`, `staff/fleet/`, `staff/usage/`, `staff/verifications/` (+review/extract), `staff/users/`, `staff/evidence-deliveries/` (+revoke), `staff/events/{id}/evidence-url/` + `evidence-package/` + `complaint/` |
| Instaladores | `installers/register/`, `installers/me/` (+installations, commissions), `installers/nearby/` |
| Público | `public/cameras/` (opt-in), `public/cameras/{id}/snapshot/`, `public/stats/` (métricas reales de la landing), `public/auth/*` |
| Realtime | `WS /vigilancia/realtime/` (subprotocolo `bearer.<jwt>`) |

Doble opt-in municipal (N6): el feed exige `municipal_opt_in` **y**
`municipal_opt_in_at` — el timestamp se sella al consentir vía
`POST /sites/{id}/municipal-consent/` o al registrar el sitio con opt-in.

### Búsqueda histórica desde el asistente de WhatsApp

`POST /vigilancia/agent/evidence-requests/retro/` recibe el token del
agent-runtime, el actor `wa:<número internacional>` y los campos
`lat`, `lon`, `ts_from` y `ts_to`. Acepta además `class_hint`,
`radius_m`, `note` y el `incident_id` de un caso propio. Usa la cuenta
activa vinculada de forma inequívoca al número mediante OTP. Si falta
vincularlo devuelve 403. Si falta la clave pública del perfil devuelve 409.

La respuesta contiene el identificador y estado de la solicitud. El cupo
diario es compartido con Red Vecinal y las cámaras requieren consentimiento
antes de que el Edge reciba la orden. El titular encuentra la búsqueda y abre
las capturas cifradas desde su cuenta web. El perfil del gateway y la
herramienta del runtime deben configurarse para invocar esta ruta.

Con `AGENT_RUNTIME_MODE=workflow` o `auto` y la herramienta histórica
registrada en el runtime, el vecino puede enviar
`BUSCAR 2026-12-07 09:00 2026-12-07 10:00 vehículo` en hora de Lima.
El asistente pide el pin del incidente. Tras compartirlo, el vecino
repite el comando y confirma con `SÍ` o cancela con `NO`. Las fechas del
ejemplo deben ajustarse a la ventana histórica admitida por el API.

### Revisión de reportes ciudadanos

El personal de plataforma consulta o registra una decisión en
`/vigilancia/staff/incidents/{incident_id}/report-review/`. Un reporte
sin revisión figura como pendiente. Para registrar una revisión se
envían `verdict` (`pending`, `corroborated` o `confirmed_abuse`) y
`reason`. Para corregir una decisión se incluye su identificador en
`previous_review_id`. Si la revisión cambió mientras estaba abierta,
el API responde 409. Cada cambio queda en el registro de auditoría.

### Puntaje antiabuso de reportes

Los reportes web guardan `reporter_sub` y el puntaje se deriva del
último veredicto por incidencia en una ventana móvil de 30 días. Solo
`confirmed_abuse` puntúa (3 puntos); `corroborated` y `pending` no
penalizan. Al cruzar el umbral de 5 puntos la creación de reportes se
suspende por 3 días (`reports_suspended_until`); corregir el veredicto
y bajar del umbral levanta la suspensión. El ciudadano consulta
`/vigilancia/me/report-standing/` y plataforma consulta
`/vigilancia/staff/users/{sub}/report-standing/`. Durante la suspensión
el historial y `POST /support/` siguen abiertos.

El autor puede presentar y consultar apelaciones en
`/vigilancia/me/reports/{incident_id}/appeals/`. Envía el `review_id`
vigente y el motivo de la apelación. El autor consulta qué veredicto puede
apelar en `GET /vigilancia/me/reports/{incident_id}/appeal-eligibility/`.
La elegibilidad se determina por el veredicto y el historial de apelaciones.
Plataforma consulta la bandeja en
`GET /vigilancia/staff/report-appeals/` con paginación por `after_id` y
resuelve mediante `POST /vigilancia/staff/incidents/{incident_id}/report-review/`
con `appeal_id`, `previous_review_id`, veredicto y motivo. La respuesta
al ciudadano distingue apelaciones pendientes, confirmadas, corregidas
y desplazadas por una revisión posterior. La corrección usa el mismo
recálculo de suspensión que cualquier revisión del reporte. Ratificar
el abuso conserva la fecha original para calcular el puntaje.

## Dev

```bash
docker compose -f docker-compose.local.yml up -d        # postgres+redis+dev
docker compose -f docker-compose.local.yml exec dev pytest
docker compose -f docker-compose.local.yml exec dev ruff check .
# API ejecutable:
docker compose -f docker-compose.local.yml --profile dev-run up -d api
# → http://localhost:8110/docs
```

Puertos: `8110` API · `5443` Postgres · `6393` Redis
(no colisionan con fen-api: 8100/5442/6392).

## Spec

`apps/amasuia-web/specs/amasuia-platform/` (requirements, architecture,
data-model, tasks, review) — fuente de verdad.
