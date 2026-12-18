// Namespace 'lanzamiento' — carga lazy desde las rutas que lo usan
// (useLazyNamespace en index.js). Vive fuera del bundle eager.
export default {
  es:
{
    "back": "Volver",
    "kicker": "lanzamiento · piloto fase 1",
    "event": {
      "kicker": "Evento de lanzamiento",
      "title": "Presentación del piloto",
      "dateLabel": "Fecha",
      "date": "Viernes 18 de diciembre del 2026",
      "timeLabel": "Hora",
      "time": "11:00 am",
      "placeLabel": "Lugar",
      "place": "Colegio de Ingenieros del Perú — sede Lima",
      "address": "Calle Barcelona 240, San Isidro",
      "mapsLabel": "Ver en Google Maps",
      "cta": "Registrarme"
    },
    "hero": {
      "maxims": ["ama sua", "ama llulla", "ama quella"],
      "maximsSub": "Tres máximas ordenaban el Tahuantinsuyo. De esas tres, tomamos una.",
      "subtitle": "La primera red abierta que convierte las cámaras de seguridad que ya existen — de cualquier marca — en evidencia que no puede mentir.",
      "scroll": "Desliza para conocerla"
    },
    "story": {
      "title": "La historia de todos los días",
      "description": "Asaltan a una persona frente a tres cámaras. Tres. Y en la comisaría la respuesta es la misma de siempre.",
      "chatName": "Comisaría de la zona",
      "chatTime": "ayer, 11:47 p.m.",
      "chatMsg1": "Aquí está el video del asalto, se ve todo.",
      "chatMsg2": "Lo sentimos. Ese video no prueba nada: no dice quién lo grabó, ni si fue editado, ni de cuándo es.",
      "lead": "Tenemos más leyes que nunca — códigos, decretos, reglamentos — y menos capacidad de probar un robo que nunca.",
      "thesis": ["El problema nunca fueron las leyes.", "Es la prueba."]
    },
    "silos": {
      "title": "Cámaras por todas partes.",
      "highlight": "Pruebas en ninguna.",
      "description": "Cada fabricante metió su cámara en su propia nube cerrada. La cámara de la bodega y la de la farmacia ven al mismo delincuente — y nunca se hablan.",
      "vendors": ["Dahua · DMSS", "Hikvision · Hik-Connect", "EZVIZ App", "Genérica RTSP"],
      "ownCloud": "solo ve su propia app",
      "punchline": "Son como testigos que no pueden declarar."
    },
    "world": {
      "title": "El mundo ya lo intentó —",
      "highlight": "y cometió dos errores",
      "description": "Antes de construir, estudiamos lo que ya falló.",
      "items": [
        {
          "name": "Flock Safety",
          "place": "EE.UU.",
          "text": "120 mil cámaras en red para la policía. Funcionó — hasta que se supo quién más accedía a los datos. Ciudades cancelando contratos; un operador con todo el poder es un operador que tarde o temprano lo abusa.",
          "icon": "ShieldAlert"
        },
        {
          "name": "Ring / Amazon",
          "place": "EE.UU. · 2024",
          "text": "El mayor silo de cámaras hogar tuvo que retirar la herramienta con la que la policía pedía video a los vecinos, tras años de presión por acceso sin orden judicial.",
          "icon": "Camera"
        },
        {
          "name": "Newark CCTV",
          "place": "NIJ CrimeSolutions",
          "text": "Evaluada con rigor científico y calificada «ineffective»: las cámaras solas no redujeron robos ni tiroteos. Video que no llega como prueba es gasto en ojos que no declaran.",
          "icon": "FileWarning"
        }
      ],
      "detroit": {
        "caption": "pero cuando el video sí llega como evidencia…",
        "text": "En Detroit, el esclarecimiento por arresto en robo de vehículos se duplicó cuando el video llegó a la investigación.",
        "source": "Circo & McGarrell — evaluación MSU/NIJ, Project Green Light",
        "punchline": "Las cámaras no disuaden al delincuente. La prueba lo condena."
      }
    },
    "pillars": {
      "title": "Qué es AmasuIA",
      "description": "Tres cosas que nadie junta en un solo sistema.",
      "items": [
        {
          "icon": "Network",
          "title": "Federada",
          "text": "Conecta cámaras de cualquier marca — Dahua, Hikvision, EZVIZ, cualquier ONVIF — en una sola red. La cámara de la bodega y la de la farmacia por fin trabajan juntas."
        },
        {
          "icon": "Cpu",
          "title": "IA en el borde",
          "text": "La inteligencia analiza el video dentro del hogar — en una TV box, una Raspberry o una PC vieja — no en nuestra nube. El 95% del video nunca sale de la casa."
        },
        {
          "icon": "FileCheck",
          "title": "Evidencia",
          "text": "Cada evento se firma, se cifra y se encadena en el borde — antes de tocar internet. No produce archivos sueltos: produce prueba."
        }
      ],
      "punchline": "Privacidad por arquitectura, no por promesa."
    },
    "pipeline": {
      "title": "Cómo funciona",
      "highlight": "en un recorrido",
      "steps": [
        {
          "icon": "Camera",
          "title": "La cámara graba como siempre",
          "text": "No la tocamos ni la modificamos: Dahua, Hikvision, EZVIZ o cualquier estándar ONVIF."
        },
        {
          "icon": "Cpu",
          "title": "El edge decide localmente",
          "text": "Un dispositivo en tu casa verifica con IA si hay una persona real, y aplica tus reglas: zona, horario, cruce de línea."
        },
        {
          "icon": "PenLine",
          "title": "El evento sale firmado y cifrado",
          "text": "Ed25519 + X25519 desde el borde — como el sello de cera de un notario: un píxel alterado rompe el sello."
        },
        {
          "icon": "Layers",
          "title": "La nube correlaciona",
          "text": "Tres cámaras que vieron lo mismo en cinco minutos se convierten en un solo incidente, no en tres archivos sueltos."
        },
        {
          "icon": "FileText",
          "title": "El resultado es una denuncia",
          "text": "PDF formal con cadena de custodia y folio verificable — listo para comisaría. Se acabó el video por WhatsApp."
        }
      ]
    },
    "architecture": {
      "title": "La ruta de la evidencia",
      "highlight": "de la cámara a la corte",
      "description": "El video crudo nunca sale de tu casa. Esto es lo que viaja — y lo que te espera al final.",
      "lanBadge": "WiFi LAN · tu red local",
      "nodes": [
        {
          "icon": "Camera",
          "title": "Cámaras + XVR",
          "text": "Cualquier marca: Dahua, Hikvision, EZVIZ u ONVIF. No las tocamos ni las reemplazamos."
        },
        {
          "icon": "Cpu",
          "title": "Edge en tu casa",
          "text": "Un box local corre la IA: decide qué es un evento real, aplica tus reglas y firma la evidencia (Ed25519)."
        },
        {
          "icon": "Cloud",
          "title": "Cloud AmasuIA",
          "text": "Solo recibe eventos firmados y cifrados: correlaciona cámaras, ancla la cadena y entrega la denuncia."
        }
      ],
      "assistantsKicker": "Y un equipo de asistentes",
      "assistants": [
        {
          "icon": "Briefcase",
          "title": "Comercial",
          "text": "Planes, cobertura, precios y compatibilidad de tu zona — sin letra chica."
        },
        {
          "icon": "Wrench",
          "title": "Técnico",
          "text": "Instalación, configuración del edge, cámaras compatibles y diagnóstico de fallas."
        },
        {
          "icon": "LifeBuoy",
          "title": "Soporte",
          "text": "Tickets, tu evidencia, denuncias y todo lo que necesites después del alta."
        }
      ],
      "assistantsNote": "Un solo chat: el router entiende tu mensaje y lo dirige al especialista correcto."
    },
    "chain": {
      "title": "Evidencia",
      "highlight": "que no puede mentir",
      "description": "Cada evento se encadena al anterior — como un libro contable cosido. Altera un eslabón y la cadena entera lo delata. Pruébalo:",
      "anchor": "ancla pública",
      "tamper": "Alterar la evidencia",
      "restore": "Restaurar",
      "okText": "Cada evento referencia matemáticamente al anterior. La cadena está íntegra — y cualquiera puede verificarla sin confiar en nosotros.",
      "brokenText": "El eslabón alterado rompió la cadena: la verificación falla y queda rastro matemático del intento. Así funciona tamper-evident.",
      "checks": ["signature_valid", "content_integrity", "chain_ok", "tamper_evident"],
      "punchline": "La integridad de la evidencia depende de las matemáticas, no de la honestidad del operador."
    },
    "zero": {
      "title": "Ni nosotros",
      "highlight": "podemos leerla",
      "description": "La evidencia viaja cifrada de punta a punta (X25519, la misma familia que usa Signal). La nube solo guarda el resultado cifrado.",
      "citizen": "El ciudadano",
      "hasKey": "tiene la única llave",
      "blobLabel": "ciphertext: la nube solo ve esto",
      "cloud": "La nube",
      "onlySees": "solo almacena ciphertext",
      "matrix": {
        "head": ["", "Video crudo", "Evidencia", "Metadatos"],
        "partial": "solo lo entregado",
        "rows": [
          { "who": "Ciudadano", "icon": "User", "cells": ["yes", "yes", "yes"] },
          { "who": "Policía / serenazgo", "icon": "ShieldCheck", "cells": ["no", "partial", "partial"] },
          { "who": "Operador", "icon": "Building2", "cells": ["no", "no", "yes"] },
          { "who": "AmasuIA", "icon": "Cloud", "cells": ["no", "no", "yes"] }
        ]
      },
      "ops": {
        "title": "Zero-access operativo, no declarativo",
        "items": [
          { "icon": "QrCode", "title": "Una llave, varios equipos", "text": "Tu teléfono se vincula escaneando un QR. La autorización es un manifiesto firmado con tu llave — el servidor no puede fabricarla ni alterarla." },
          { "icon": "LifeBuoy", "title": "Kit de emergencia", "text": "Pierdes todos tus equipos a la vez y aun así recuperas tu evidencia: el respaldo cifrado la restaura paso a paso. Sin custodia de por medio." }
        ]
      },
      "punchline": "El primer error del mundo fue darle los datos al operador. Aquí, el operador matemáticamente no los tiene."
    },
    "limits": {
      "title": "Lo que AmasuIA",
      "highlight": "NO hace",
      "description": "Un sistema que promete evidencia que no miente no puede empezar mintiendo sobre sí mismo.",
      "items": [
        {
          "title": "Sin reconocimiento facial — nunca",
          "text": "Detecta que hay una persona, hacia dónde va, qué lleva puesto. No quién es. Sin biometría, fuera del debate de vigilancia masiva."
        },
        {
          "title": "No es monitoreo continuo",
          "text": "El live-view es un frame cada ~3 segundos, no video. Suficiente para ver tu casa; el streaming continuo viene después."
        },
        {
          "title": "No escucha en todas partes",
          "text": "Las cámaras económicas no exponen el micrófono por protocolos abiertos. Donde el hardware lo permite, el pipeline de audio ya existe."
        },
        {
          "title": "Necesita algo encendido en tu casa",
          "text": "Un box (en comodato, se presta no se vende), tu PC vieja — o una cámara profesional con notificación nativa, que entra sin box."
        },
        {
          "title": "La ley va detrás de la tecnología",
          "text": "El marco legal municipal — evaluación de impacto de datos y convenios — está en construcción, no terminado."
        }
      ],
      "punchline": "Preferimos una promesa de menos y un hecho de más."
    },
    "open": {
      "title": "Estándar abierto —",
      "highlight": "la conformidad no se pide, se demuestra",
      "description": "La especificación, la implementación de referencia y la suite de tests son públicos. Cualquier empresa puede implementarlo, operarlo y vender servicios sobre él.",
      "terminal": {
        "cmd": "git clone amasuia/estandar-abierto && npm test",
        "lines": [
          "spec v1 — protocolo de evidencia",
          "suite de conformidad — 4 checks cripto",
          "cero biometría — reconocimiento facial prohibido",
          "anclas públicas — verificación sin login",
          "registro de operadores — lista abierta"
        ]
      },
      "declaration": {
        "title": "Declarado desde la tarima",
        "items": [
          "El promotor fue socio de la empresa que escribió la primera implementación — y lo declara públicamente.",
          "Esa empresa liberó el código como estándar abierto y no vende este producto ni operará servicios sobre él.",
          "No patrocina la norma que habilite el estándar — la llevarán otros congresistas.",
          "Su rol es divulgar tecnología abierta — no negociarla."
        ]
      },
      "rules": {
        "title": "Requisitos para operar",
        "items": [
          "Cifrado E2E obligatorio para la evidencia",
          "Firma Ed25519 + cadena de integridad",
          "Prohibición absoluta de reconocimiento facial",
          "Auditoría de accesos + anclas públicas",
          "Datos en territorio peruano (contratos municipales)"
        ]
      },
      "apk": {
        "title": "Invitación a fabricantes",
        "text": "Dahua (DHOP) e Hikvision (HEOP) ya permiten aplicaciones de terceros dentro de la cámara. La versión municipal puede correr sin box: la IA y la firma de evidencia, en el hardware que ya cuelga del poste."
      },
      "buttons": [
        { "icon": "Download", "label": "Descargar repositorio", "href": "#" },
        { "icon": "BookOpen", "label": "Documentación de APIs", "href": "/api-docs" },
        { "icon": "ListChecks", "label": "Suite de conformidad", "href": "#" },
        { "icon": "Users", "label": "Registro de operadores", "href": "#" }
      ]
    },
    "numbers": {
      "title": "Etapa del proyecto:",
      "highlight": "medido, no prometido",
      "description": "La fase 1 del piloto cerró en producción real — y el firmware actual ya mide su propio consumo de red por operación, se auto-actualiza con manifiestos firmados y admite modelos de detección especializados en videovigilancia por sitio.",
      "stats": [
        { "value": 5000, "fmt": "int", "label": "cámaras simuladas", "sub": "tráfico HTTP real, 18 distritos UBIGEO" },
        { "value": 13768, "fmt": "int", "label": "eventos aceptados", "sub": "0 rechazados · 0 errores · 0 forks de cadena" },
        { "value": 900, "fmt": "int", "label": "tests en verde", "sub": "suites API + edge + web" },
        { "valueText": "S/0.5–0.9", "label": "costo nube / cámara / mes", "sub": "medido — el cuello real es el box, no la nube" }
      ],
      "municipal": "El feed municipal funcionó exactamente como debe: el distrito con convenio recibió su feed; el distrito sin convenio recibió un prohibido. Una autoridad fuera de su jurisdicción recibe un rechazo, no datos."
    },
    "family": {
      "title": "AmasuIA no es un producto:",
      "highlight": "es una familia de proyectos",
      "description": "IA al servicio de la lucha contra la delincuencia — y la ciberdelincuencia. Sobre la misma infraestructura abierta de evidencia.",
      "projects": [
        {
          "name": "Cámaras inteligentes",
          "badge": "HOY",
          "state": "now",
          "icon": "Camera",
          "text": "La red federada de evidencia — corriendo en producción, verificada con hardware real."
        },
        {
          "name": "PolicIA",
          "badge": "SIGUIENTE",
          "state": "next",
          "icon": "FileText",
          "text": "Gestión y transcripción de denuncias con IA. Hoy ya genera el PDF formal con folio; el siguiente paso: que la redacte contigo por WhatsApp o voz."
        },
        {
          "name": "El horizonte",
          "badge": "EN EL HORIZONTE",
          "state": "horizon",
          "icon": "Sparkles",
          "text": "Antiextorsión, estafas por mensaje, ciberdelincuencia — donde la IA pueda ponerse del lado del ciudadano. Dirección, no promesas con fecha."
        }
      ],
      "punchline": "La infraestructura de evidencia que ves hoy es la base — y también está abierta para que otros construyan los suyos."
    },
    "close": {
      "title": "Una promesa que por fin",
      "highlight": "tiene herramientas",
      "text": "El ama sua dejó de ser solo un mandato moral que el ladrón podía ignorar. Cámaras inteligentes hoy, denuncias con IA mañana — todo abierto, todo verificable, todo construido para que cualquiera pueda sumarse. El registro está abierto desde hoy.",
      "ctaPrimary": "Conecta tu cámara",
      "ctaSecondary": "Explora el estándar",
      "footnote": "AmasuIA — ama sua + inteligencia artificial · estándar abierto · fase piloto"
    },
    "apiDocs": {
      "back": "Volver",
      "title": "APIs públicas",
      "highlight": "del estándar AmasuIA",
      "description": "Endpoints abiertos del protocolo de evidencia — sin autenticación, sin datos personales. La verificación es pública por diseño.",
      "sections": [
        {
          "title": "Verificación de evidencia",
          "icon": "evidence",
          "text": "Cualquiera puede verificar integridad y cadena — sin cuenta ni permiso.",
          "endpoints": [
            { "method": "GET", "path": "/incidents/{id}/evidence/verify/", "desc": "Verificación criptográfica del incidente: firma, contenido, cadena", "auth": "público" },
            { "method": "GET", "path": "/evidence/anchor-pubkey/", "desc": "Clave pública Ed25519 del sistema de anclas", "auth": "público" },
            { "method": "GET", "path": "/evidence/anchors/{id}/document/", "desc": "Documento del ancla: solo hashes + firma, cero PII", "auth": "público" },
            { "method": "GET", "path": "/evidence/anchors/{id}/verify/", "desc": "Re-verificación del ancla", "auth": "público" }
          ]
        },
        {
          "title": "Red pública",
          "icon": "public",
          "text": "Cámaras opt-in públicas y estadísticas agregadas — nada privado.",
          "endpoints": [
            { "method": "GET", "path": "/public/cameras/", "desc": "Cámaras públicas opt-in (jitter ±110 m, sin PII)", "auth": "público" },
            { "method": "GET", "path": "/public/cameras/{id}/snapshot/", "desc": "Snapshot público rate-limited", "auth": "rate-limit" },
            { "method": "GET", "path": "/vigilancia/public/stats/", "desc": "Stats de la red: incidentes, cámaras federadas, edges", "auth": "público" },
            { "method": "GET", "path": "/compat/?brand&model", "desc": "Matriz de compatibilidad por marca/modelo", "auth": "público" }
          ]
        },
        {
          "title": "Ingesta del agente (device-key)",
          "icon": "edge",
          "text": "Solo referencia para implementadores del estándar — requiere device-key por sitio.",
          "endpoints": [
            { "method": "POST", "path": "/edge/heartbeat/", "desc": "Telemetría del edge", "auth": "device-key" },
            { "method": "POST", "path": "/ingest/events/", "desc": "Batch de eventos firmados (+ ciphertext e2e-v1)", "auth": "device-key" },
            { "method": "POST", "path": "/edge/clips/", "desc": "Clip de evidencia del evento", "auth": "device-key" },
            { "method": "GET", "path": "/edge/config/", "desc": "Config pull: cámaras + reglas del sitio", "auth": "device-key" }
          ]
        }
      ],
      "footnote": "Spec v1 — la suite de conformidad valida implementaciones de terceros contra estos endpoints."
    }
  }
,
  en:
{
    "back": "Back",
    "kicker": "launch · phase 1 pilot",
    "event": {
      "kicker": "Launch event",
      "title": "Pilot presentation",
      "dateLabel": "Date",
      "date": "Friday, December 18, 2026",
      "timeLabel": "Time",
      "time": "11:00 am",
      "placeLabel": "Venue",
      "place": "Colegio de Ingenieros del Perú — Lima",
      "address": "Calle Barcelona 240, San Isidro",
      "mapsLabel": "Open in Google Maps",
      "cta": "Register"
    },
    "hero": {
      "maxims": ["ama sua", "ama llulla", "ama quella"],
      "maximsSub": "Three maxims ordered the Tahuantinsuyo. Of those three, we took one.",
      "subtitle": "The first open network that turns the security cameras already installed — of any brand — into evidence that cannot lie.",
      "scroll": "Scroll to discover it"
    },
    "story": {
      "title": "The everyday story",
      "description": "Someone is robbed in front of three cameras. Three. And at the police station the answer is always the same.",
      "chatName": "Local police station",
      "chatTime": "yesterday, 11:47 p.m.",
      "chatMsg1": "Here's the robbery video, you can see everything.",
      "chatMsg2": "We're sorry. That video proves nothing: it doesn't say who recorded it, whether it was edited, or when it's from.",
      "lead": "We have more laws than ever — codes, decrees, regulations — and less ability to prove a robbery than ever.",
      "thesis": ["The problem was never the laws.", "It's the proof."]
    },
    "silos": {
      "title": "Cameras everywhere.",
      "highlight": "Proof nowhere.",
      "description": "Every manufacturer locked its camera inside its own closed cloud. The corner store's camera and the pharmacy's see the same criminal — and never talk to each other.",
      "vendors": ["Dahua · DMSS", "Hikvision · Hik-Connect", "EZVIZ App", "Generic RTSP"],
      "ownCloud": "only sees its own app",
      "punchline": "They're like witnesses who can't testify."
    },
    "world": {
      "title": "The world already tried —",
      "highlight": "and made two mistakes",
      "description": "Before building, we studied what already failed.",
      "items": [
        {
          "name": "Flock Safety",
          "place": "USA",
          "text": "120k networked cameras for police. It worked — until it became known who else accessed the data. Cities canceling contracts; an operator holding all the power is an operator who sooner or later abuses it.",
          "icon": "ShieldAlert"
        },
        {
          "name": "Ring / Amazon",
          "place": "USA · 2024",
          "text": "The biggest home-camera silo had to retire the tool police used to request footage from neighbors, after years of pressure over warrantless access.",
          "icon": "Camera"
        },
        {
          "name": "Newark CCTV",
          "place": "NIJ CrimeSolutions",
          "text": "Rigorously evaluated and rated 'ineffective': cameras alone didn't reduce thefts or shootings. Video that never becomes proof is money spent on eyes that can't testify.",
          "icon": "FileWarning"
        }
      ],
      "detroit": {
        "caption": "but when video does arrive as evidence…",
        "text": "In Detroit, clearance by arrest for carjackings doubled when video actually reached the investigation.",
        "source": "Circo & McGarrell — MSU/NIJ evaluation, Project Green Light",
        "punchline": "Cameras don't deter the criminal. Proof convicts him."
      }
    },
    "pillars": {
      "title": "What AmasuIA is",
      "description": "Three things nobody combines in one system.",
      "items": [
        {
          "icon": "Network",
          "title": "Federated",
          "text": "Connects cameras of any brand — Dahua, Hikvision, EZVIZ, any ONVIF — in a single network. The corner store's camera and the pharmacy's finally work together."
        },
        {
          "icon": "Cpu",
          "title": "AI at the edge",
          "text": "Intelligence analyzes video inside your home — on a TV box, a Raspberry Pi or an old PC — not in our cloud. 95% of video never leaves the house."
        },
        {
          "icon": "FileCheck",
          "title": "Evidence",
          "text": "Every event is signed, encrypted and chained at the edge — before touching the internet. It doesn't produce loose files: it produces proof."
        }
      ],
      "punchline": "Privacy by architecture, not by promise."
    },
    "pipeline": {
      "title": "How it works",
      "highlight": "in one journey",
      "steps": [
        {
          "icon": "Camera",
          "title": "The camera records as always",
          "text": "We don't touch or modify it: Dahua, Hikvision, EZVIZ or any ONVIF standard."
        },
        {
          "icon": "Cpu",
          "title": "The edge decides locally",
          "text": "A device in your home verifies with AI whether there's a real person, and applies your rules: zone, schedule, line crossing."
        },
        {
          "icon": "PenLine",
          "title": "The event leaves signed and encrypted",
          "text": "Ed25519 + X25519 from the edge — like a notary's wax seal: one altered pixel breaks the seal."
        },
        {
          "icon": "Layers",
          "title": "The cloud correlates",
          "text": "Three cameras that saw the same thing within five minutes become a single incident, not three loose files."
        },
        {
          "icon": "FileText",
          "title": "The result is a formal complaint",
          "text": "Formal PDF with chain of custody and verifiable record — ready for the police station. The WhatsApp video era is over."
        }
      ]
    },
    "architecture": {
      "title": "The evidence route",
      "highlight": "from camera to court",
      "description": "Raw video never leaves your home. This is what travels — and what waits for you at the end.",
      "lanBadge": "WiFi LAN · your local network",
      "nodes": [
        {
          "icon": "Camera",
          "title": "Cameras + XVR",
          "text": "Any brand: Dahua, Hikvision, EZVIZ or ONVIF. We don't touch or replace them."
        },
        {
          "icon": "Cpu",
          "title": "Edge at home",
          "text": "A local box runs the AI: decides what's a real event, applies your rules and signs the evidence (Ed25519)."
        },
        {
          "icon": "Cloud",
          "title": "AmasuIA Cloud",
          "text": "Only receives signed, encrypted events: correlates cameras, anchors the chain and delivers the complaint."
        }
      ],
      "assistantsKicker": "And a team of assistants",
      "assistants": [
        {
          "icon": "Briefcase",
          "title": "Sales",
          "text": "Plans, coverage, pricing and compatibility in your area — no fine print."
        },
        {
          "icon": "Wrench",
          "title": "Technical",
          "text": "Installation, edge setup, compatible cameras and troubleshooting."
        },
        {
          "icon": "LifeBuoy",
          "title": "Support",
          "text": "Tickets, your evidence, complaints and everything you need after onboarding."
        }
      ],
      "assistantsNote": "A single chat: the router understands your message and routes it to the right specialist."
    },
    "chain": {
      "title": "Evidence",
      "highlight": "that cannot lie",
      "description": "Every event chains to the previous one — like a sewn ledger. Tamper with one link and the whole chain exposes it. Try it:",
      "anchor": "public anchor",
      "tamper": "Tamper with the evidence",
      "restore": "Restore",
      "okText": "Each event mathematically references the previous one. The chain is intact — and anyone can verify it without trusting us.",
      "brokenText": "The tampered link broke the chain: verification fails and a mathematical trace of the attempt remains. That's how tamper-evident works.",
      "checks": ["signature_valid", "content_integrity", "chain_ok", "tamper_evident"],
      "punchline": "Evidence integrity depends on mathematics, not on the operator's honesty."
    },
    "zero": {
      "title": "Not even we",
      "highlight": "can read it",
      "description": "Evidence travels encrypted end-to-end (X25519, the same family as Signal). The cloud only stores the ciphertext.",
      "citizen": "The citizen",
      "hasKey": "holds the only key",
      "blobLabel": "ciphertext: this is all the cloud sees",
      "cloud": "The cloud",
      "onlySees": "only stores ciphertext",
      "matrix": {
        "head": ["", "Raw video", "Evidence", "Metadata"],
        "partial": "only what's delivered",
        "rows": [
          { "who": "Citizen", "icon": "User", "cells": ["yes", "yes", "yes"] },
          { "who": "Police / watchmen", "icon": "ShieldCheck", "cells": ["no", "partial", "partial"] },
          { "who": "Operator", "icon": "Building2", "cells": ["no", "no", "yes"] },
          { "who": "AmasuIA", "icon": "Cloud", "cells": ["no", "no", "yes"] }
        ]
      },
      "ops": {
        "title": "Operational zero-access, not just a claim",
        "items": [
          { "icon": "QrCode", "title": "One key, many devices", "text": "Your phone links by scanning a QR. Authorization is a manifest signed with your key — the server can neither fabricate nor alter it." },
          { "icon": "LifeBuoy", "title": "Emergency kit", "text": "Lose every device at once and still recover your evidence: the encrypted backup restores it step by step. No custodian involved." }
        ]
      },
      "punchline": "The world's first mistake was giving the data to the operator. Here, the operator mathematically doesn't have it."
    },
    "limits": {
      "title": "What AmasuIA",
      "highlight": "does NOT do",
      "description": "A system promising evidence that can't lie can't start by lying about itself.",
      "items": [
        {
          "title": "No facial recognition — ever",
          "text": "It detects a person, where they're heading, what they're wearing. Not who they are. No biometrics, out of the mass-surveillance debate."
        },
        {
          "title": "Not continuous monitoring",
          "text": "Live view is one frame every ~3 seconds, not video. Enough to check your home; continuous streaming comes later."
        },
        {
          "title": "It doesn't listen everywhere",
          "text": "Budget cameras don't expose the microphone through open protocols. Where hardware allows it, the audio pipeline already exists."
        },
        {
          "title": "It needs something on in your home",
          "text": "A box (loaned, not sold), your old PC — or a professional camera with native push, which connects without a box."
        },
        {
          "title": "The law trails the technology",
          "text": "The municipal legal framework — data impact assessment and agreements — is under construction, not finished."
        }
      ],
      "punchline": "We'd rather promise less and deliver more."
    },
    "open": {
      "title": "Open standard —",
      "highlight": "conformance isn't requested, it's demonstrated",
      "description": "The specification, reference implementation and test suite are public. Any company can implement it, operate it and sell services on top.",
      "terminal": {
        "cmd": "git clone amasuia/open-standard && npm test",
        "lines": [
          "spec v1 — evidence protocol",
          "conformance suite — 4 crypto checks",
          "zero biometrics — facial recognition banned",
          "public anchors — verification without login",
          "operator registry — open list"
        ]
      },
      "declaration": {
        "title": "Declared from the stage",
        "items": [
          "The promoter was a partner of the company that wrote the first implementation — and declares it publicly.",
          "That company released the code as an open standard and does not sell this product nor will it operate services on it.",
          "He will not sponsor the norm enabling the standard — other congressmen will carry it.",
          "His role is to spread open technology — not to negotiate it."
        ]
      },
      "rules": {
        "title": "Requirements to operate",
        "items": [
          "Mandatory E2E encryption for evidence",
          "Ed25519 signature + integrity chain",
          "Absolute ban on facial recognition",
          "Access auditing + public anchors",
          "Data in Peruvian territory (municipal contracts)"
        ]
      },
      "apk": {
        "title": "Invitation to manufacturers",
        "text": "Dahua (DHOP) and Hikvision (HEOP) already allow third-party apps inside the camera. The municipal version can run without a box: AI and evidence signing, in the hardware already on the pole."
      },
      "buttons": [
        { "icon": "Download", "label": "Download repository", "href": "#" },
        { "icon": "BookOpen", "label": "API documentation", "href": "/api-docs" },
        { "icon": "ListChecks", "label": "Conformance suite", "href": "#" },
        { "icon": "Users", "label": "Operator registry", "href": "#" }
      ]
    },
    "numbers": {
      "title": "Project stage:",
      "highlight": "measured, not promised",
      "description": "Pilot phase 1 closed in real production — and current firmware already measures its own network consumption per operation, self-updates with signed manifests and supports CCTV-specialized detection models per site.",
      "stats": [
        { "value": 5000, "fmt": "int", "label": "simulated cameras", "sub": "real HTTP traffic, 18 real UBIGEO districts" },
        { "value": 13768, "fmt": "int", "label": "accepted events", "sub": "0 rejected · 0 errors · 0 chain forks" },
        { "value": 900, "fmt": "int", "label": "tests green", "sub": "API + edge + web suites" },
        { "valueText": "S/0.5–0.9", "label": "cloud cost / camera / month", "sub": "measured — the real bottleneck is the box, not the cloud" }
      ],
      "municipal": "The municipal feed worked exactly as it should: the district with an agreement received its feed; the district without one got a forbidden. An authority asking outside its jurisdiction gets a rejection, not data."
    },
    "family": {
      "title": "AmasuIA is not a product:",
      "highlight": "it's a family of projects",
      "description": "AI in the fight against crime — and cybercrime. On the same open evidence infrastructure.",
      "projects": [
        {
          "name": "Smart cameras",
          "badge": "TODAY",
          "state": "now",
          "icon": "Camera",
          "text": "The federated evidence network — running in production, verified with real hardware."
        },
        {
          "name": "PolicIA",
          "badge": "NEXT",
          "state": "next",
          "icon": "FileText",
          "text": "AI-managed complaint intake and transcription. Today it already generates the formal PDF with verifiable record; next: it drafts it with you via WhatsApp or voice."
        },
        {
          "name": "The horizon",
          "badge": "ON THE HORIZON",
          "state": "horizon",
          "icon": "Sparkles",
          "text": "Anti-extortion, message scams, cybercrime — wherever AI can stand on the citizen's side. Direction, not promises with dates."
        }
      ],
      "punchline": "The evidence infrastructure you see today is the base — and it's also open for others to build theirs."
    },
    "close": {
      "title": "A promise that finally",
      "highlight": "has tools",
      "text": "Ama sua stopped being only a moral mandate the thief could ignore. Smart cameras today, AI complaints tomorrow — all open, all verifiable, all built so anyone can join. Registration opens today.",
      "ctaPrimary": "Connect your camera",
      "ctaSecondary": "Explore the standard",
      "footnote": "AmasuIA — ama sua + artificial intelligence · open standard · pilot phase"
    },
    "apiDocs": {
      "back": "Back",
      "title": "Public APIs",
      "highlight": "of the AmasuIA standard",
      "description": "Open endpoints of the evidence protocol — no authentication, no personal data. Verification is public by design.",
      "sections": [
        {
          "title": "Evidence verification",
          "icon": "evidence",
          "text": "Anyone can verify integrity and chain — no account, no permission.",
          "endpoints": [
            { "method": "GET", "path": "/incidents/{id}/evidence/verify/", "desc": "Cryptographic incident verification: signature, content, chain", "auth": "public" },
            { "method": "GET", "path": "/evidence/anchor-pubkey/", "desc": "Ed25519 public key of the anchor system", "auth": "public" },
            { "method": "GET", "path": "/evidence/anchors/{id}/document/", "desc": "Anchor document: hashes + signature only, zero PII", "auth": "public" },
            { "method": "GET", "path": "/evidence/anchors/{id}/verify/", "desc": "Anchor re-verification", "auth": "public" }
          ]
        },
        {
          "title": "Public network",
          "icon": "public",
          "text": "Opt-in public cameras and aggregated stats — nothing private.",
          "endpoints": [
            { "method": "GET", "path": "/public/cameras/", "desc": "Public opt-in cameras (±110 m jitter, no PII)", "auth": "public" },
            { "method": "GET", "path": "/public/cameras/{id}/snapshot/", "desc": "Rate-limited public snapshot", "auth": "rate-limit" },
            { "method": "GET", "path": "/vigilancia/public/stats/", "desc": "Network stats: incidents, federated cameras, edges", "auth": "public" },
            { "method": "GET", "path": "/compat/?brand&model", "desc": "Compatibility matrix by brand/model", "auth": "public" }
          ]
        },
        {
          "title": "Agent ingest (device-key)",
          "icon": "edge",
          "text": "Reference for standard implementers — requires a per-site device-key.",
          "endpoints": [
            { "method": "POST", "path": "/edge/heartbeat/", "desc": "Edge telemetry", "auth": "device-key" },
            { "method": "POST", "path": "/ingest/events/", "desc": "Signed event batch (+ e2e-v1 ciphertext)", "auth": "device-key" },
            { "method": "POST", "path": "/edge/clips/", "desc": "Event evidence clip", "auth": "device-key" },
            { "method": "GET", "path": "/edge/config/", "desc": "Config pull: site cameras + rules", "auth": "device-key" }
          ]
        }
      ],
      "footnote": "Spec v1 — the conformance suite validates third-party implementations against these endpoints."
    }
  }
,
  ru:
{
    "back": "Назад",
    "kicker": "запуск · пилот фаза 1",
    "event": {
      "kicker": "Презентация запуска",
      "title": "Презентация пилота",
      "dateLabel": "Дата",
      "date": "Пятница, 18 декабря 2026",
      "timeLabel": "Время",
      "time": "11:00",
      "placeLabel": "Место",
      "place": "Колледж инженеров Перу — Лима",
      "address": "Calle Barcelona 240, San Isidro",
      "mapsLabel": "Открыть в Google Maps",
      "cta": "Зарегистрироваться"
    },
    "hero": {
      "maxims": ["ама суа", "ама юлья", "ама кэлья"],
      "maximsSub": "Тремя максимами управлялся Тауантинсуйу. Из этих трёх мы взяли одну.",
      "subtitle": "Первая открытая сеть, превращающая уже установленные камеры — любой марки — в доказательства, которые не могут лгать.",
      "scroll": "Прокрутите, чтобы узнать"
    },
    "story": {
      "title": "История каждого дня",
      "description": "Человека грабят перед тремя камерами. Тремя. И в участке ответ всегда один и тот же.",
      "chatName": "Местный участок",
      "chatTime": "вчера, 23:47",
      "chatMsg1": "Вот видео ограбления, всё видно.",
      "chatMsg2": "К сожалению, это видео ничего не доказывает: не видно, кто снял, редактировалось ли оно и когда.",
      "lead": "Законов больше, чем когда-либо — кодексы, декреты, регламенты — а доказать кражу сложнее, чем когда-либо.",
      "thesis": ["Проблема никогда была в законах.", "Она в доказательстве."]
    },
    "silos": {
      "title": "Камеры повсюду.",
      "highlight": "Доказательств нигде.",
      "description": "Каждый производитель запер свою камеру в собственном закрытом облаке. Камера магазина и аптеки видят одного преступника — и никогда не общаются.",
      "vendors": ["Dahua · DMSS", "Hikvision · Hik-Connect", "EZVIZ App", "Обычная RTSP"],
      "ownCloud": "видит только своё приложение",
      "punchline": "Они как свидетели, которые не могут дать показания."
    },
    "world": {
      "title": "Мир уже пробовал —",
      "highlight": "и совершил две ошибки",
      "description": "Прежде чем строить, мы изучили то, что уже провалилось.",
      "items": [
        {
          "name": "Flock Safety",
          "place": "США",
          "text": "120 тыс. камер в сети для полиции. Работало — пока не выяснилось, кто ещё получал доступ к данным. Города расторгают контракты: оператор со всей властью рано или поздно злоупотребит ей.",
          "icon": "ShieldAlert"
        },
        {
          "name": "Ring / Amazon",
          "place": "США · 2024",
          "text": "Крупнейший камерный сило убрал инструмент, которым полиция запрашивала видео у соседей, после лет давления из-за доступа без ордера.",
          "icon": "Camera"
        },
        {
          "name": "Newark CCTV",
          "place": "NIJ CrimeSolutions",
          "text": "Строгая оценка — рейтинг «ineffective»: камеры сами по себе не снизили кражи и стрельбу. Видео, не ставшее доказательством, — деньги на глаза, которые не свидетельствуют.",
          "icon": "FileWarning"
        }
      ],
      "detroit": {
        "caption": "но когда видео доходит как доказательство…",
        "text": "В Детройте раскрываемость угонов автомобилей с арестом удвоилась, когда видео реально доходило до следствия.",
        "source": "Circo & McGarrell — оценка MSU/NIJ, Project Green Light",
        "punchline": "Камеры не отпугивают преступника. Доказательство его осуждает."
      }
    },
    "pillars": {
      "title": "Что такое AmasuIA",
      "description": "Три вещи, которые никто не объединяет в одной системе.",
      "items": [
        {
          "icon": "Network",
          "title": "Федеративная",
          "text": "Соединяет камеры любой марки — Dahua, Hikvision, EZVIZ, любой ONVIF — в единую сеть. Камеры магазина и аптеки наконец работают вместе."
        },
        {
          "icon": "Cpu",
          "title": "ИИ на границе",
          "text": "Интеллект анализирует видео внутри дома — на ТВ-боксе, Raspberry Pi или старом ПК — а не в нашем облаке. 95% видео не покидает дом."
        },
        {
          "icon": "FileCheck",
          "title": "Доказательство",
          "text": "Каждое событие подписывается, шифруется и связывается на границе — до выхода в интернет. Не россыпь файлов: доказательство."
        }
      ],
      "punchline": "Приватность архитектурой, а не обещанием."
    },
    "pipeline": {
      "title": "Как это работает",
      "highlight": "одним маршрутом",
      "steps": [
        {
          "icon": "Camera",
          "title": "Камера пишет как обычно",
          "text": "Мы её не трогаем и не модифицируем: Dahua, Hikvision, EZVIZ или любой ONVIF."
        },
        {
          "icon": "Cpu",
          "title": "Edge решает локально",
          "text": "Устройство в вашем доме проверяет ИИ, реальный ли это человек, и применяет ваши правила: зона, расписание, линия."
        },
        {
          "icon": "PenLine",
          "title": "Событие уходит подписанным и зашифрованным",
          "text": "Ed25519 + X25519 на границе — как сургуч нотариуса: один изменённый пиксель ломает печать."
        },
        {
          "icon": "Layers",
          "title": "Облако коррелирует",
          "text": "Три камеры, увидевшие одно и то же за пять минут, становятся одним инцидентом, а не тремя файлами."
        },
        {
          "icon": "FileText",
          "title": "Результат — официальная жалоба",
          "text": "PDF с цепочкой хранения и проверяемым фолио — готово для участка. Эпохе видео в WhatsApp конец."
        }
      ]
    },
    "architecture": {
      "title": "Маршрут доказательства",
      "highlight": "от камеры до суда",
      "description": "Исходное видео не покидает ваш дом. Вот что путешествует — и что вас ждёт в конце.",
      "lanBadge": "WiFi LAN · ваша локальная сеть",
      "nodes": [
        {
          "icon": "Camera",
          "title": "Камеры + XVR",
          "text": "Любой бренд: Dahua, Hikvision, EZVIZ или ONVIF. Мы их не трогаем и не меняем."
        },
        {
          "icon": "Cpu",
          "title": "Edge у вас дома",
          "text": "Локальный бокс запускает ИИ: решает, что является реальным событием, применяет ваши правила и подписывает доказательство (Ed25519)."
        },
        {
          "icon": "Cloud",
          "title": "Облако AmasuIA",
          "text": "Получает только подписанные и зашифрованные события: коррелирует камеры, закрепляет цепочку и выдаёт жалобу."
        }
      ],
      "assistantsKicker": "И команда ассистентов",
      "assistants": [
        {
          "icon": "Briefcase",
          "title": "Коммерческий",
          "text": "Тарифы, покрытие, цены и совместимость в вашем районе — без мелкого шрифта."
        },
        {
          "icon": "Wrench",
          "title": "Технический",
          "text": "Установка, настройка edge, совместимые камеры и диагностика сбоев."
        },
        {
          "icon": "LifeBuoy",
          "title": "Поддержка",
          "text": "Тикеты, ваши доказательства, жалобы и всё, что нужно после подключения."
        }
      ],
      "assistantsNote": "Единый чат: роутер понимает сообщение и направляет его нужному специалисту."
    },
    "chain": {
      "title": "Доказательство,",
      "highlight": "которое не может лгать",
      "description": "Каждое событие связывается с предыдущим — как прошитая бухгалтерская книга. Измените звено — и вся цепь выдаст это. Попробуйте:",
      "anchor": "публичный якорь",
      "tamper": "Изменить доказательство",
      "restore": "Восстановить",
      "okText": "Каждое событие математически ссылается на предыдущее. Цепь цела — и любой может проверить, не доверяя нам.",
      "brokenText": "Изменённое звено разорвало цепь: проверка не проходит, остаётся математический след попытки. Так работает tamper-evident.",
      "checks": ["signature_valid", "content_integrity", "chain_ok", "tamper_evident"],
      "punchline": "Целостность доказательства зависит от математики, а не от честности оператора."
    },
    "zero": {
      "title": "Даже мы",
      "highlight": "не можем её прочитать",
      "description": "Доказательство идёт сквозным шифрованием (X25519 — то же семейство, что у Signal). Облако хранит только шифротекст.",
      "citizen": "Гражданин",
      "hasKey": "держит единственный ключ",
      "blobLabel": "шифротекст: это всё, что видит облако",
      "cloud": "Облако",
      "onlySees": "только хранит шифротекст",
      "matrix": {
        "head": ["", "Сырое видео", "Доказательство", "Метаданные"],
        "partial": "только переданное",
        "rows": [
          { "who": "Гражданин", "icon": "User", "cells": ["yes", "yes", "yes"] },
          { "who": "Полиция / охрана", "icon": "ShieldCheck", "cells": ["no", "partial", "partial"] },
          { "who": "Оператор", "icon": "Building2", "cells": ["no", "no", "yes"] },
          { "who": "AmasuIA", "icon": "Cloud", "cells": ["no", "no", "yes"] }
        ]
      },
      "ops": {
        "title": "Zero-access в работе, а не на словах",
        "items": [
          { "icon": "QrCode", "title": "Один ключ, несколько устройств", "text": "Телефон привязывается сканированием QR. Авторизация — манифест, подписанный вашим ключом: сервер не может ни подделать, ни изменить его." },
          { "icon": "LifeBuoy", "title": "Аварийный комплект", "text": "Потеряйте все устройства сразу — и всё равно восстановите доказательства: зашифрованная копия ведёт по шагам. Без посредников." }
        ]
      },
      "punchline": "Первая ошибка мира — отдать данные оператору. Здесь у оператора их математически нет."
    },
    "limits": {
      "title": "Чего AmasuIA",
      "highlight": "НЕ делает",
      "description": "Система, обещающая доказательство без лжи, не может начать с лжи о себе.",
      "items": [
        {
          "title": "Без распознавания лиц — никогда",
          "text": "Определяет, что есть человек, куда идёт, во что одет. Не кто он. Без биометрии — вне дебатов о тотальной слежке."
        },
        {
          "title": "Без непрерывного мониторинга",
          "text": "Live-view — кадр раз в ~3 секунды, не видео. Хватит проверить дом; непрерывный стрим — позже."
        },
        {
          "title": "Не слушает везде",
          "text": "Бюджетные камеры не отдают микрофон по открытым протоколам. Где железо позволяет — аудиопайплайн уже есть."
        },
        {
          "title": "Нужно что-то включённое дома",
          "text": "Бокс (в комодато, взаймы, не в продажу), старый ПК — или профкамера с нативным push, которая заходит без бокса."
        },
        {
          "title": "Закон отстаёт от технологий",
          "text": "Муниципальная правовая рамка — оценка влияния на данные и соглашения — строится, не завершена."
        }
      ],
      "punchline": "Предпочитаем обещать меньше и делать больше."
    },
    "open": {
      "title": "Открытый стандарт —",
      "highlight": "соответствие не просят, его доказывают",
      "description": "Спецификация, эталонная реализация и набор тестов публичны. Любая компания может внедрить, эксплуатировать и продавать сервисы поверх.",
      "terminal": {
        "cmd": "git clone amasuia/открытый-стандарт && npm test",
        "lines": [
          "spec v1 — протокол доказательств",
          "набор соответствия — 4 криптопроверки",
          "ноль биометрии — распознавание лиц запрещено",
          "публичные якоря — проверка без логина",
          "реестр операторов — открытый список"
        ]
      },
      "declaration": {
        "title": "Заявлено со сцены",
        "items": [
          "Инициатор был партнёром компании, написавшей первую реализацию — и заявляет это публично.",
          "Эта компания открыла код как стандарт и не продаёт продукт и не будет оказывать сервисы на нём.",
          "Он не будет спонсором нормы — её повезут другие конгрессмены.",
          "Его роль — распространять открытую технологию, а не торговать ей."
        ]
      },
      "rules": {
        "title": "Требования к операторам",
        "items": [
          "Обязательное E2E-шифрование доказательств",
          "Подпись Ed25519 + цепь целостности",
          "Полный запрет распознавания лиц",
          "Аудит доступа + публичные якоря",
          "Данные на территории Перу (муниципальные контракты)"
        ]
      },
      "apk": {
        "title": "Приглашение производителям",
        "text": "Dahua (DHOP) и Hikvision (HEOP) уже позволяют сторонним приложениям работать внутри камеры. Муниципальная версия может работать без бокса: ИИ и подпись доказательств — в железе, уже висящем на столбе."
      },
      "buttons": [
        { "icon": "Download", "label": "Скачать репозиторий", "href": "#" },
        { "icon": "BookOpen", "label": "Документация API", "href": "/api-docs" },
        { "icon": "ListChecks", "label": "Набор соответствия", "href": "#" },
        { "icon": "Users", "label": "Реестр операторов", "href": "#" }
      ]
    },
    "numbers": {
      "title": "Стадия проекта:",
      "highlight": "измерено, не обещано",
      "description": "Фаза 1 пилота завершилась в реальной эксплуатации — а текущая прошивка уже измеряет собственное сетевое потребление по операциям, самообновляется подписанными манифестами и поддерживает специализированные модели видеонаблюдения для каждого объекта.",
      "stats": [
        { "value": 5000, "fmt": "int", "label": "смоделированных камер", "sub": "реальный HTTP-трафик, 18 реальных районов UBIGEO" },
        { "value": 13768, "fmt": "int", "label": "принятых событий", "sub": "0 отклонено · 0 ошибок · 0 развилок цепи" },
        { "value": 900, "fmt": "int", "label": "тестов зелёных", "sub": "автоматические наборы API + edge + web" },
        { "valueText": "S/0.5–0.9", "label": "облако / камера / месяц", "sub": "измерено — узкое место бокс, не облако" }
      ],
      "municipal": "Муниципальный фид сработал как должен: район с соглашением получил фид; район без него — запрет. Власть за пределами юрисдикции получает отказ, а не данные."
    },
    "family": {
      "title": "AmasuIA — не продукт:",
      "highlight": "это семейство проектов",
      "description": "ИИ на службе борьбы с преступностью — и киберпреступностью. На той же открытой инфраструктуре доказательств.",
      "projects": [
        {
          "name": "Умные камеры",
          "badge": "СЕГОДНЯ",
          "state": "now",
          "icon": "Camera",
          "text": "Федеративная сеть доказательств — в продакшене, проверена на реальном железе."
        },
        {
          "name": "PolicIA",
          "badge": "СЛЕДУЮЩИЙ",
          "state": "next",
          "icon": "FileText",
          "text": "Приём и транскрипция жалоб с ИИ. Сегодня уже генерирует официальный PDF с фолио; дальше — пишет её с вами в WhatsApp или голосом."
        },
        {
          "name": "Горизонт",
          "badge": "НА ГОРИЗОНТЕ",
          "state": "horizon",
          "icon": "Sparkles",
          "text": "Антивымогательство, мошенничество в сообщениях, киберпреступность — где ИИ может встать на сторону гражданина. Направление, не обещания с датами."
        }
      ],
      "punchline": "Инфраструктура доказательств, что вы видите, — основа, и она открыта для чужих проектов."
    },
    "close": {
      "title": "Обещание, у которого наконец",
      "highlight": "есть инструменты",
      "text": "Ама суа перестала быть лишь моральным запретом, который вор мог игнорировать. Умные камеры сегодня, жалобы с ИИ завтра — всё открыто, всё проверяемо, всё построено так, чтобы любой мог присоединиться.",
      "ctaPrimary": "Подключите камеру",
      "ctaSecondary": "Изучить стандарт",
      "footnote": "AmasuIA — ама суа + искусственный интеллект · открытый стандарт · пилотная фаза"
    },
    "apiDocs": {
      "back": "Назад",
      "title": "Публичные API",
      "highlight": "стандарта AmasuIA",
      "description": "Открытые эндпоинты протокола доказательств — без аутентификации и персональных данных. Проверка публична по дизайну.",
      "sections": [
        {
          "title": "Проверка доказательств",
          "icon": "evidence",
          "text": "Любой может проверить целостность и цепь — без аккаунта и разрешений.",
          "endpoints": [
            { "method": "GET", "path": "/incidents/{id}/evidence/verify/", "desc": "Криптопроверка инцидента: подпись, контент, цепь", "auth": "публично" },
            { "method": "GET", "path": "/evidence/anchor-pubkey/", "desc": "Публичный ключ Ed25519 системы якорей", "auth": "публично" },
            { "method": "GET", "path": "/evidence/anchors/{id}/document/", "desc": "Документ якоря: только хеши + подпись, без PII", "auth": "публично" },
            { "method": "GET", "path": "/evidence/anchors/{id}/verify/", "desc": "Повторная проверка якоря", "auth": "публично" }
          ]
        },
        {
          "title": "Публичная сеть",
          "icon": "public",
          "text": "Публичные камеры opt-in и агрегированная статистика — ничего частного.",
          "endpoints": [
            { "method": "GET", "path": "/public/cameras/", "desc": "Публичные камеры opt-in (джиттер ±110 м, без PII)", "auth": "публично" },
            { "method": "GET", "path": "/public/cameras/{id}/snapshot/", "desc": "Публичный снапшот с rate-limit", "auth": "rate-limit" },
            { "method": "GET", "path": "/vigilancia/public/stats/", "desc": "Статистика сети: инциденты, камеры, edge", "auth": "публично" },
            { "method": "GET", "path": "/compat/?brand&model", "desc": "Матрица совместимости по марке/модели", "auth": "публично" }
          ]
        },
        {
          "title": "Инжест агента (device-key)",
          "icon": "edge",
          "text": "Справка для разработчиков стандарта — нужен device-key на сайт.",
          "endpoints": [
            { "method": "POST", "path": "/edge/heartbeat/", "desc": "Телеметрия edge", "auth": "device-key" },
            { "method": "POST", "path": "/ingest/events/", "desc": "Пакет подписанных событий (+ шифротекст e2e-v1)", "auth": "device-key" },
            { "method": "POST", "path": "/edge/clips/", "desc": "Клип доказательства события", "auth": "device-key" },
            { "method": "GET", "path": "/edge/config/", "desc": "Конфиг pull: камеры и правила сайта", "auth": "device-key" }
          ]
        }
      ],
      "footnote": "Spec v1 — набор соответствия проверяет сторонние реализации по этим эндпоинтам."
    }
  }
}
