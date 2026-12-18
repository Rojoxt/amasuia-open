# 🛡️ AmasuIA Web — Sistema Integrado de Vigilancia Inteligente

> Red de vigilancia inteligente que conecta cámaras de seguridad existentes
> (Dahua, Hikvision, EZVIZ, ONVIF, XVR/NVR) con IA en el edge para detectar
> amenazas, rastrear incidentes y coordinar respuestas en tiempo real.

**Proyecto unificado** que incluye:
- 🌐 **Landing Page** pública con información del sistema
- 👮 **Dashboard operativo** con mapas en tiempo real e incidentes activos
- 🏘️ **Intranet ciudadana** — mi cuenta, incidencias, evidencia, soporte
- 🎯 **Portal de instaladores** y vistas municipales

**Versión**: 2.0.0 | **Stack**: React 18 + Vite 7 + Tailwind CSS 4 + Zustand

> ⚠️ **Arquitectura actualizada (spec v1.0)**: el backend no es monolítico
> Django+Rekognition. Es **edge-first**: `amasuia-agent` (box o cámara
> DHOP/HEOP) analiza video+audio en sitio y sube solo eventos; el backend es
> el microservicio `amasuia-api` (FastAPI + PostGIS). Ver
> [specs/amasuia-platform/](./specs/amasuia-platform/requirements.md).

## ✨ Características

### Landing Page Pública
- 🎨 **Diseño de Seguridad**: UI/UX con tema de vigilancia y seguridad
- 🔄 **Scroll Horizontal**: Flujo de trabajo con scroll horizontal sticky
- 🎭 **Animaciones**: Transiciones suaves con Framer Motion
- 📱 **Responsive**: Optimizado para todos los dispositivos
- 🌍 **i18n**: Español / English / Русский

### Dashboard Operativo (staff)
- 🗺️ **Mapa Interactivo**: Leaflet.js con incidentes en tiempo real
- 📡 **WebSocket**: Actualización en vivo (polling 5 s solo como fallback)
- 🎯 **Tracking Multi-cámara**: Seguimiento por atributos (sin biometría)
- 🚨 **Panel de Alertas**: Notificaciones priorizadas por severidad
- ✅ **Verify-queue**: Confirmación humana de eventos high/critical
- 🔐 **Autenticación**: JWT access token en memoria + refresh en cookie
  HttpOnly (`amasuia_rt`) gestionada por `amasuia-api` (patrón BFF)

### Intranet Ciudadana
- 🏠 **Mi cuenta**: sitios, cámaras, agentes edge, referidos, verificación
- 📋 **Mis incidencias**: reporte ciudadano y seguimiento
- 🔏 **Mi evidencia**: galería de eventos cifrados E2E (X25519/SealedBox)
- 📹 **En vivo**: capturas y stream MJPEG de cámaras propias, visor ampliado y efectos Jutsu procesados en el navegador. [Guía de gestos](specs/amasuia-platform/JUTSU-EN-VIVO.md).
- 🎧 **Soporte**: tickets de ayuda

### Stack Técnico
- ⚡ **Vite 7**: Build ultrarrápido con code-splitting por ruta
- ⚛️ **React 18**: Framework UI + React Router 7
- 🎨 **Tailwind CSS 4**: Estilos con tema oscuro glass
- 🗃️ **Zustand**: State management ligero
- 🔌 **Axios**: Cliente HTTP con interceptores (refresh automático)
- 🗺️ **Leaflet + React-Leaflet**: Mapas
- 📈 **Recharts**: Gráficos de tendencias
- 🔐 **libsodium-wrappers**: Cripto E2E de evidencia (lazy-loaded)

## 🚀 Inicio Rápido

### Prerrequisitos

- Node.js 20+ y npm
- Acceso a `amasuia-api` (local: `services/amasuia-api` con docker-compose)

### Instalación

```bash
# Navegar al proyecto
cd apps/amasuia-web

# Instalar dependencias
npm install

# Copiar variables de entorno
cp .env.example .env

# Editar .env — apuntar a la API local o prod
# VITE_AMASUIA_API_URL=http://localhost:8110

# Iniciar servidor de desarrollo (puerto 3001)
npm run dev
```

La aplicación estará disponible en `http://localhost:3001`

## 🛣️ Rutas

### Públicas (landing)
- `/` — Landing page
- `/about` · `/services` · `/pricing` · `/blog`
- `/terms` · `/privacy-policy` · `/privacity` · `/cookies` · `/legal`
- `/camaras` — cámaras públicas opt-in
- `/lanzamiento` — landing del lanzamiento
- `/compatibilidad` — checker de compatibilidad de cámaras
- `/api-docs` — documentación de la API
- `/instaladores` — portal de instaladores certificados

### Auth y onboarding
- `/login` · `/registro` · `/recuperar` · `/verificar`
- `/conectar-camara` — wizard de alta de cámara/sitio

### Intranet (requiere sesión)
- `/dashboard` — operaciones staff (mapa, incidentes, alertas)
- `/incidents/:id` — detalle de incidente (staff)
- `/mi-cuenta` — portal ciudadano
- `/mis-incidencias` · `/mis-incidencias/:id`
- `/alertas` · `/en-vivo` · `/mi-evidencia` · `/soporte`
- `/perfil` · `/configuracion`
- `/admin` — administración de plataforma
- `/municipal` — feed municipal federado
- `/extortion-mode` — modo extorsión

## 🏗️ Estructura del Proyecto

```
amasuia-web/
├── src/
│   ├── components/            # Componentes reutilizables
│   │   ├── Navbar.jsx, Footer.jsx, Hero.jsx, Features.jsx
│   │   ├── Map.jsx, AlertsPanel.jsx, IncidentList.jsx
│   │   ├── micuenta/          # Componentes del portal ciudadano
│   │   ├── lanzamiento/       # Secciones de la landing /lanzamiento
│   │   └── ...
│   ├── pages/                 # Páginas (todas lazy-loaded)
│   ├── services/api.js        # Cliente Axios + endpoints + auth
│   ├── store/useStore.js      # Zustand (tokens solo en memoria)
│   ├── hooks/                 # useRealtime, useLiveStream, useMiCuenta…
│   ├── lib/                   # e2e (libsodium), jwt, translations, utils
│   └── config/firebase.js     # Solo Analytics (opcional)
├── docs/                      # Documentación detallada
├── specs/amasuia-platform/    # Specs y backlog (fuente de verdad)
├── public/assets/             # Logos SVG y assets estáticos
└── .github/workflows/         # ci.yml + cd.yml
```

> 📚 **Documentación completa**: [docs/DOCUMENTATION.md](./docs/DOCUMENTATION.md)
> · **Índice de docs**: [docs/README.md](./docs/README.md)

## 🎨 Secciones de la Landing (`/`)

1. **Hero**: Presentación con radar de seguridad animado
2. **Features**: Características principales del sistema
3. **How It Works**: Flujo de trabajo con scroll horizontal
4. **Stats**: Métricas y estadísticas
5. **Tech Stack**: Stack real (FastAPI, Postgres+PostGIS, Redis, ONNX, edge)
6. **Security Features**: Capacidades avanzadas (E2E, cadena de custodia)
7. **CTA**: Formulario de contacto
8. **Footer**: Enlaces legales y contacto

## 🔧 Comandos Disponibles

```bash
npm run dev          # Servidor de desarrollo (puerto 3001)
npm run build        # Build para producción → dist/
npm run preview      # Preview del build
npm run lint         # ESLint estricto (0 warnings)
```

## 🚀 Deploy

**Automático**: al mergear a `main`, GitHub Actions (`cd.yml`) hace
`npm ci && npm run build` → `aws s3 sync dist/` → invalidación CloudFront.

**Manual**:

```bash
npm run build
aws s3 sync dist/ s3://<bucket-web>/ --delete
aws cloudfront create-invalidation --distribution-id <id> --paths "/*"
```

Producción: **https://amasuia.jairmanrique.com**
API: **https://api.amasuia.jairmanrique.com**

### Variables de Entorno

```env
VITE_AMASUIA_API_URL=http://localhost:8110   # Dev local
VITE_AMASUIA_API_URL=https://api.amasuia.jairmanrique.com  # Prod

# Firebase — SOLO Analytics opcional (no es hosting)
VITE_FIREBASE_API_KEY=...
```

Las variables `VITE_*` se compilan en el build — ver `.env.example`.

## 🔌 Autenticación

Patrón **BFF**: el navegador solo habla con `amasuia-api`, que proxifica
`identity-service` (Tectopia).

- **Login/registro** envían `X-Auth-Mode: cookie` → el API setea
  `amasuia_rt` (HttpOnly, Secure, SameSite=Lax, Path=/public/auth, 30 días)
  y responde **sin** `refresh_token` en el body.
- **Access token** JWT vive solo en memoria (Zustand) — nunca en
  localStorage — y se envía como Bearer a la API y al WebSocket.
- **Refresh**: cookie automática; el interceptor de Axios reintenta una
  vez tras un 401. Lock cross-tab en `localStorage` evita rotaciones
  concurrentes (RTR de identity).
- **Logout**: `logoutSession()` limpia la cookie aunque el access token
  haya expirado (fallback `fetch keepalive`).
- **Bootstrap**: `bootstrapSession()` canjea access token al arrancar;
  `sessionReadyPromise` bloquea requests hasta resolver (máx. 10 s).

Clientes no-web (móvil) siguen recibiendo ambos tokens en el body —
retrocompatible.

## 🔐 Evidencia E2E

- Snapshots cifrados en el edge (X25519 + SealedBox) — la nube nunca ve
  plaintext.
- Firma Ed25519 del agente sobre el ciphertext final.
- Cadena de custodia hash-chain verificable en `/evidence/verify/`.
- La clave privada del ciudadano vive en `localStorage` sin passphrase —
  **deuda aceptada** (ver `specs/amasuia-platform/LIMITACIONES.md` L24).

## 📱 Responsive

- 📱 Mobile: 320px - 767px
- 📱 Tablet: 768px - 1023px
- 💻 Desktop: 1024px+

## ⚡ Performance

- Lazy loading de todas las rutas (`React.lazy`)
- Code splitting manual: `vendor` + `map` chunks
- `libsodium-wrappers` (737 kB) solo se descarga al usar evidencia E2E
- Minificación de assets, `sourcemap: false` en prod

## 📝 Documentación

- **[Documentación Completa](./docs/DOCUMENTATION.md)** — arquitectura, páginas, componentes, estilos
- **[Índice de docs](./docs/README.md)** — todas las guías
- **[Specs de plataforma](./specs/amasuia-platform/)** — fuente de verdad:
  `FUNCIONALIDADES.md`, `LIMITACIONES.md`, `EVIDENCIA-PILOTO.md`,
  `COMERCIAL.md`, `ESTRATEGIA.md`, `tasks.md`
- **[Build APK Android](./docs/BUILD_APK_ANDROID.md)** — guía de empaquetado

## 📄 Licencia

© 2024 AmasuIA. Todos los derechos reservados.

## 👥 Soporte

- **Email**: contacto@amasuai.pe
- **Legal**: legal@amasuai.pe
- **Privacidad**: privacidad@amasuai.pe

---

**Desarrollado con ❤️ para proteger nuestras comunidades**
