# AmasuIA

Plataforma open-source de vigilancia vecinal con custodia de evidencia de
extremo a extremo: las cámaras del barrio procesan video en el edge, la
evidencia se firma con Ed25519 y se encadena por hash antes de salir del
dispositivo, y la nube solo recibe datos cifrados — nunca plaintext.

## Estructura

| Carpeta | Descripción |
|---|---|
| `api/` | Backend FastAPI — ingestion de eventos, cadena de custodia, reportes ciudadanos por WhatsApp, verificación de evidencia |
| `web/` | Frontend React + Vite — mapa en tiempo real, portal ciudadano, panel de operadores |

## Principios de diseño

- **E2E primero**: el procesamiento visual (detección, pHash, re-id) corre
  en el edge o el cliente. El servidor nunca ve el contenido de la
  evidencia en claro.
- **Fail-closed**: todo endpoint sin auth válida responde 401/403.
- **Custodia verificable**: cada evento encadena `prev_chain_hash` →
  `chain_hash` y firma Ed25519; las anchors se sellan y son auditables.

## Desarrollo local

Cada subproyecto tiene su propio README con instrucciones
(`api/README.md`, `web/README.md`). El backend se levanta con
`docker compose -f docker-compose.local.yml` dentro de `api/`.

## Licencia

MIT — ver [LICENSE](LICENSE).
