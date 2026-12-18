export default {
  "nav": {
    "home": "Inicio",
    "about": "Nosotros",
    "services": "Servicios",
    "login": "Ingresar"
  },
  "footer": {
    "tagline": "Red de cámaras inteligentes con IA para detectar amenazas, coordinar respuestas y proteger comunidades en tiempo real.",
    "project": "AmasuIA",
    "home": "Inicio",
    "aboutProject": "Sobre el proyecto",
    "howItWorks": "Cómo funciona",
    "features": "Características",
    "cronograma": "Cronograma",
    "launch": "Lanzamiento",
    "technical": "Técnico",
    "cases": "Casos de uso",
    "casesRealtime": "Alertas en tiempo real",
    "casesInvestigate": "Investigar un hecho",
    "casesFuture": "Próximas casuísticas",
    "casesAll": "Ver todos",
    "docs": "Documentación",
    "sourceCode": "Código Fuente",
    "download": "Descargar",
    "support": "Soporte",
    "legal": "Legal",
    "privacy": "Privacidad",
    "terms": "Términos",
    "cookies": "Cookies",
    "legalDisclaimer": "Descargo legal",
    "rights": "Todos los derechos reservados.",
    "trustEvidence": "Evidencia firmada y encadenada por hash",
    "trustLaw": "Diseño conforme a Ley N° 29733",
    "trustNoFace": "Sin reconocimiento facial"
  },
  "about": {
    "badge": "El proyecto",
    "title": "Las cámaras que ya existen, convertidas en evidencia",
    "description": "amasuIA nació de una pregunta simple: si medio Perú ya tiene cámaras Dahua, Hikvision y EZVIZ instaladas, ¿por qué cada una vive encerrada en su propia app? Construimos la capa que las une — sin cambiar hardware y sin que nadie, ni siquiera nosotros, pueda ver el video crudo.",
    "pillars": {
      "vision": {
        "title": "Visión",
        "description": "Una red federada de cámaras heterogéneas donde cada cámara nueva aumenta la capacidad colectiva de prevención — y donde la evidencia ciudadana vale en una comisaría."
      },
      "mission": {
        "title": "Misión",
        "description": "Detectar y verificar incidentes con IA en el propio borde de la red, y convertirlos en evidencia firmada criptográficamente que la autoridad puede usar — sin vigilancia masiva."
      },
      "values": {
        "title": "Valores",
        "description": "Zero-access por diseño: ni la policía, ni operadores, ni amasuIA ven video crudo. Solo fragmentos de evidencia verificados, auditados y bajo consentimiento del propietario."
      }
    },
    "team": {
      "title": "Construido en Perú, probado en hardware real",
      "paragraphs": [
        "El piloto corre hoy sobre equipos reales del parque peruano: una EZVIZ WiFi de ~S/150 integrada sin modificarla (RTSP → IA en el edge → incidente con evidencia firmada Ed25519 → clip y live-frame por un gateway auditado) y un XVR Dahua configurado por su propia API CGI.",
        "El proyecto lo impulsa Tectopia Perú dentro del ecosistema Yachai, con asesoría de un despacho congresal para el marco legal (Ley 29733, Ley 30120). La separación operador/despacho/empresa está documentada y es parte del diseño, no un adorno."
      ]
    },
    "stats": {
      "impact": {
        "label": "Piloto",
        "value": "Evidencia verificable en producción",
        "description": "eventos reales firmados Ed25519 con cadena de hash íntegra, clips y live-frames servidos por media-gateway auditado."
      },
      "coverage": {
        "label": "Cobertura objetivo",
        "value": "≥70% del parque instalado",
        "description": "Dahua, Hikvision, EZVIZ, ONVIF/RTSP y XVR — validado en campo con una cámara consumer de S/150."
      },
      "collaboration": {
        "label": "Principio",
        "value": "Evidencia, no vigilancia",
        "description": "la autoridad recibe fragmentos firmados con folio verificable — nunca streams abiertos ni exportación masiva."
      }
    }
  },
"security": {
    "heading": "Capacidades",
    "highlight": "reales",
    "description": "Lo que el sistema hace hoy — sin promesas de marketing.",
    "items": [
      {
        "icon": "Shield",
        "title": "Detección verificada",
        "description": "Persona, vehículo, animal y sonidos críticos (detonación, grito, vidrio) confirmados por IA en el edge.",
        "capabilities": [
          "Sin reconocimiento facial",
          "Filtro de falsas alarmas",
          "Fusión audio + video"
        ]
      },
      {
        "icon": "MapPin",
        "title": "Correlación multi-cámara",
        "description": "Cámaras vecinas relacionan eventos por atributos — clase, color, dirección — en ventanas tiempo-espacio.",
        "capabilities": [
          "Sin biometría",
          "Ventana configurable",
          "Trazabilidad por incidente"
        ]
      },
      {
        "icon": "Eye",
        "title": "Monitoreo continuo",
        "description": "Eventos nativos del equipo (IVS, SMD, ISAPI, ONVIF) más polling como respaldo.",
        "capabilities": [
          "Dahua / Hikvision / ONVIF",
          "XVR multi-canal",
          "Sin interrupciones offline"
        ]
      },
      {
        "icon": "Activity",
        "title": "Densidad por zona",
        "description": "El público ve cuántas cámaras colaboran por área (~1 km) — nunca ubicaciones exactas.",
        "capabilities": [
          "Doble opt-in municipal",
          "Coordenadas redondeadas",
          "Privacidad por defecto"
        ]
      },
      {
        "icon": "Users",
        "title": "Autoridades cercanas",
        "description": "Comisarías y serenazgo asignables por geocerca al incidente.",
        "capabilities": [
          "Búsqueda por proximidad",
          "Solo fragmentos verificados",
          "Auditoría de cada acceso"
        ]
      },
      {
        "icon": "Lock",
        "title": "Privacidad por diseño",
        "description": "Permisos por rol, evidencia firmada, cifrada y con registro completo de accesos.",
        "capabilities": [
          "Cifrado E2E X25519 (e2e-v1)",
          "Firma Ed25519 + hash-chain",
          "Anclas públicas verificables"
        ]
      }
    ]
  },

"hero": {
    "badge": "ama sua + IA — estándar abierto de evidencia ciudadana",
    "title": [
      "Protege tu barrio",
      "mientras chambeas",
      "en tu laptop."
    ],
    "description": "AmasuIA conecta cámaras Dahua, Hikvision, EZVIZ y ONVIF que ya tienes instaladas. La IA corre en tu edge local; la nube solo recibe eventos verificados, firmados y cifrados — ni nosotros podemos ver el video crudo.",
    "primaryCta": "Ver la presentación",
    "secondaryCta": "Conectar mi Cámara",
    "scene": {
      "detection": "Persona detectada · cam 2",
      "signed": "✓ evidencia firmada y cifrada"
    },
    "stats": [
      { "value": "12,632", "label": "eventos reales · 0 fallos de entrega" },
      { "value": "E2E", "label": "evidencia cifrada punta a punta" },
      { "value": "0", "label": "video crudo expuesto" }
    ],
    "slide1": {
      "title": "Detección verificada en el edge",
      "subtitle": "La IA local confirma el evento antes de subir nada.",
      "alert": "Evento verificado: persona",
      "indicators": {
        "motion": "Evento del dispositivo",
        "analysis": "Verificación IA local",
        "alert": "Incidente + evidencia firmada"
      }
    },
    "slide2": {
      "title": "Incidentes en mapa en tiempo real",
      "subtitle": "Cámaras federadas correlacionan eventos por zona."
    },
    "slide3": {
      "title": "Denuncia con evidencia lista",
      "subtitle": "El ciudadano recibe la denuncia redactada con folio de integridad."
    }
  },

  "privacySummary": {
    "highlights": [
      {
        "icon": "shield",
        "title": "Protección Legal Total",
        "description": "Cumplimos con la Ley N° 29733 de Protección de Datos Personales del Perú, GDPR y estándares internacionales de videovigilancia."
      },
      {
        "icon": "eye",
        "title": "Transparencia en Videovigilancia",
        "description": "Sólo procesamos imágenes vinculadas a incidentes. Los frames sin amenazas se eliminan automáticamente para cuidar tu privacidad."
      },
      {
        "icon": "lock",
        "title": "Seguridad de Nivel Militar",
        "description": "Encriptación end-to-end (TLS 1.3), almacenamiento seguro en AWS y autenticación multifactor para accesos sensibles."
      }
    ],
  },
  "terms": {
    "title": {
      "main": "Términos y",
      "highlight": "Condiciones"
    },
    "lastUpdatedLabel": "Última actualización: Diciembre 2026",
    "sections": [
      {
        "heading": "1. Aceptación de los Términos",
        "paragraphs": [
          "Al acceder y utilizar amasuIA (en adelante, \"el Sistema\"), usted acepta estar legalmente vinculado por estos Términos y Condiciones. Si no está de acuerdo con alguno de estos términos, no debe utilizar el Sistema.",
          "amasuIA es un sistema inteligente de vigilancia ciudadana que conecta cámaras de seguridad con inteligencia artificial para detectar amenazas, rastrear incidentes y coordinar respuestas en tiempo real."
        ]
      },
      {
        "heading": "2. Descripción del Sistema",
        "paragraphs": [
          "amasuIA proporciona las siguientes funcionalidades:"
        ],
        "list": [
          "Red federada de cámaras de seguridad existentes (Dahua, Hikvision, EZVIZ, ONVIF)",
          "Verificación local de eventos con IA en el edge (personas, vehículos, sonidos críticos)",
          "Correlación multi-cámara por atributos, sin biometría",
          "Gestión de incidentes con evidencia firmada (snapshot, clip, hash de integridad)",
          "Alertas a autoridades acreditadas sobre incidentes verificados",
          "Dashboard en tiempo real con mapas de incidentes",
          "Mapa público de densidad de cámaras por zona (sin direcciones exactas)",
          "Acceso por roles con registro de auditoría"
        ]
      },
      {
        "heading": "3. Usuarios del Sistema",
        "paragraphs": [
          "El Sistema está diseñado para tres tipos de usuarios:"
        ],
        "cards": [
          {
            "title": "3.1 Ciudadanos Propietarios de Cámaras",
            "description": "Personas que registran sus cámaras de seguridad privadas para contribuir a la red de vigilancia comunitaria."
          },
          {
            "title": "3.2 Autoridades Policiales",
            "description": "Personal policial autorizado que monitorea incidentes y coordina respuestas."
          },
          {
            "title": "3.3 Administradores Municipales",
            "description": "Funcionarios municipales que gestionan cámaras públicas y supervisan el sistema."
          }
        ]
      },
      {
        "heading": "4. Registro de Cámaras",
        "paragraphs": [
          "Para registrar una cámara en el Sistema, el usuario debe:"
        ],
        "list": [
          "Ser propietario legítimo de la cámara o tener autorización del propietario",
          "Proporcionar información veraz sobre la ubicación de la cámara",
          "Garantizar que la cámara cumple con normativas de privacidad",
          "Mantener la cámara en funcionamiento y con conexión estable",
          "Notificar cualquier cambio en la ubicación o desactivación"
        ]
      },
      {
        "heading": "5. Privacidad y Protección de Datos",
        "paragraphs": [
          "El Sistema procesa imágenes y videos que pueden contener datos personales:"
        ],
        "list": [
          {
            "label": "Imágenes con personas",
            "description": "Los fragmentos se procesan localmente en el edge; el sistema no realiza reconocimiento facial ni biometría."
          },
          {
            "label": "Vehículos",
            "description": "Se detectan atributos generales (clase, color, dirección); no se realiza lectura OCR de placas."
          },
          {
            "label": "Ubicaciones",
            "description": "Coordenadas GPS de cámaras e incidentes."
          },
          {
            "label": "Grabaciones",
            "description": "Se almacenan solo incidentes confirmados."
          }
        ],
        "link": {
          "prefix": "Para más detalles, consulte nuestra ",
          "label": "Política de Privacidad",
          "href": "/privacy-policy",
          "suffix": "."
        }
      },
      {
        "heading": "6. Uso Aceptable",
        "paragraphs": [
          "El usuario se compromete a NO utilizar el Sistema para:"
        ],
        "list": [
          "Vigilancia ilegal o invasión de privacidad",
          "Discriminación o perfilamiento racial",
          "Acoso o persecución de individuos",
          "Generar falsas alarmas intencionalmente",
          "Interferir con el funcionamiento del Sistema",
          "Acceder a datos sin autorización",
          "Compartir credenciales de acceso"
        ]
      },
      {
        "heading": "7. Detección y Alertas",
        "paragraphs": [
          "El Sistema utiliza IA para detectar amenazas, pero:"
        ],
        "notice": {
          "title": "Limitación de Responsabilidad",
          "description": "amasuIA NO garantiza la detección del 100% de incidentes. La IA puede generar falsos positivos o negativos. Las autoridades deben verificar cada alerta antes de actuar."
        }
      },
      {
        "heading": "8. Responsabilidades de Propietarios de Cámaras",
        "list": [
          "Cumplir con leyes locales sobre videovigilancia",
          "Colocar avisos visibles de \"Zona Videovigilada\"",
          "No enfocar cámaras hacia propiedades privadas ajenas",
          "Mantener la cámara en buen estado de funcionamiento",
          "Proteger las credenciales de acceso a la cámara",
          "Reportar cualquier mal funcionamiento"
        ]
      },
      {
        "heading": "9. Responsabilidades de Autoridades",
        "list": [
          "Verificar alertas antes de proceder con intervenciones",
          "Respetar protocolos de privacidad al acceder a grabaciones",
          "Actualizar el estado de incidentes en tiempo real",
          "No compartir información sensible fuera del Sistema",
          "Reportar incidentes resueltos con detalles apropiados"
        ]
      },
      {
        "heading": "10. Limitación de Responsabilidad",
        "paragraphs": [
          "amasuIA NO será responsable por:"
        ],
        "list": [
          "Incidentes no detectados por el Sistema",
          "Falsas alarmas generadas por la IA",
          "Interrupciones del servicio por mantenimiento o fallas técnicas",
          "Pérdida de grabaciones por fallas de hardware",
          "Acciones tomadas por autoridades basadas en alertas del Sistema",
          "Daños causados por uso indebido del Sistema",
          "Violaciones de privacidad por parte de propietarios de cámaras"
        ]
      },
      {
        "heading": "11. Propiedad Intelectual",
        "paragraphs": [
          "Todo el software, algoritmos de IA, diseño de interfaz y documentación del Sistema son propiedad exclusiva de amasuIA y están protegidos por leyes de propiedad intelectual del Perú y tratados internacionales."
        ]
      },
      {
        "heading": "12. Terminación del Servicio",
        "paragraphs": [
          "Podemos suspender o terminar el acceso al Sistema por:"
        ],
        "list": [
          "Violación de estos Términos y Condiciones",
          "Uso indebido o fraudulento del Sistema",
          "Solicitud del usuario",
          "Requerimiento legal o gubernamental",
          "Discontinuación del servicio"
        ]
      },
      {
        "heading": "13. Ley Aplicable y Jurisdicción",
        "paragraphs": [
          "Estos Términos se regirán e interpretarán de acuerdo con las leyes de la República del Perú, incluyendo la Ley N° 29733 de Protección de Datos Personales. Cualquier disputa estará sujeta a la jurisdicción exclusiva de los tribunales de Lima, Perú."
        ]
      },
      {
        "heading": "14. Contacto",
        "paragraphs": [
          "Para preguntas sobre estos Términos y Condiciones:"
        ],
        "contactInfo": [
          {
            "label": "terms-es-email",
            "type": "email",
            "value": "legal@amasuai.pe"
          },
          {
            "label": "terms-es-location",
            "type": "location",
            "value": "AmasuIA - Lima, Perú"
          }
        ]
      }
    ],
    "metadata": {
      "updated": "Última actualización: Diciembre 2026",
      "version": "Versión 1.0"
    }
  },
  "privacyPolicy": {
    "title": "Política de",
    "titleHighlight": "Privacidad",
    "subtitle": "Tratamiento de Datos Personales y Videovigilancia",
    "lastUpdated": "Última actualización: Diciembre 2026",
    "sections": {
      "introduction": {
        "title": "1. Introducción",
        "intro": "AmasuAI (en adelante, \"el Sistema\") se compromete a proteger la privacidad y los datos personales procesados a través de nuestra red de videovigilancia inteligente. Esta Política describe cómo recopilamos, usamos, almacenamos y protegemos datos personales de acuerdo con:",
        "regulations": [
          "Ley N° 29733 - Ley de Protección de Datos Personales del Perú",
          "Decreto Supremo N° 003-2013-JUS - Reglamento de la Ley N° 29733",
          "GDPR (Reglamento General de Protección de Datos de la UE)",
          "Normativas internacionales de videovigilancia"
        ],
        "warningTitle": "Aviso Importante sobre Videovigilancia",
        "warningText": "Este Sistema procesa imágenes y videos que pueden contener datos biométricos (rostros) y otros datos personales. El procesamiento se realiza exclusivamente para fines de seguridad pública y prevención del delito."
      }
    }
  },
  "cookiePolicy": {
    "title": "Política de",
    "titleHighlight": "Cookies",
    "subtitle": "Transparencia sobre el uso de cookies y tecnologías similares en amasuIA",
    "lastUpdated": "Última actualización: Diciembre 2026",
    "compliance": "Cumple con Ley N° 29733 y GDPR",
    "sections": {
      "introduction": {
        "title": "1. ¿Qué son las cookies?",
        "description": "Las cookies son pequeños archivos de texto que se almacenan en el navegador cuando visitas nuestro sitio web. Nos permiten:",
        "bullets": [
          "Recordar tu sesión y preferencias de idioma.",
          "Entender cómo interactúas con la landing y con el dashboard.",
          "Proteger el acceso a secciones sensibles relacionadas con vigilancia e incidentes.",
          "Personalizar la experiencia de demostraciones como la placa “Protegido por amasuIA”."
        ]
      },
      "cookieTypes": {
        "title": "2. Tipos de cookies que utilizamos",
        "labels": {
          "examples": "Ejemplos:",
          "retention": "Retención:"
        },
        "categories": [
          {
            "title": "Cookies Esenciales",
            "description": "Necesarias para el funcionamiento básico del sitio y del dashboard. Incluyen autenticación, seguridad y mantenimiento de sesión.",
            "examples": [
              "sessionid",
              "csrftoken"
            ],
            "retention": "Mientras dure la sesión activa."
          },
          {
            "title": "Cookies de Preferencias",
            "description": "Guardan configuraciones personalizadas como idioma, modo oscuro o últimas secciones visitadas para mejorar la experiencia.",
            "examples": [
              "language",
              "theme"
            ],
            "retention": "30 días o hasta que las elimines manualmente."
          },
          {
            "title": "Cookies Analíticas",
            "description": "Nos ayudan a medir el rendimiento de nuestras campañas y el uso del sitio para priorizar mejoras en seguridad ciudadana.",
            "examples": [
              "_ga",
              "_gid"
            ],
            "retention": "12 meses."
          },
          {
            "title": "Cookies de Rendimiento del Dashboard",
            "description": "Optimiza tiempos de carga y sincronización de cámaras, incidentes y mapas en el panel operativo.",
            "examples": [
              "cache_dashboard",
              "streaming_prefetch"
            ],
            "retention": "Durante la sesión o mientras persistan las cachés necesarias."
          }
        ]
      },
      "consent": {
        "title": "3. Consentimiento y panel de configuración",
        "paragraphs": [
          "Al ingresar a nuestra landing, mostramos un banner informativo para elegir qué cookies permitir. Puedes modificar tu decisión en cualquier momento usando el panel “Preferencias de Cookies” disponible en el pie de página."
        ],
        "notice": "Estamos implementando un panel granular que permitirá activar o desactivar categorías no esenciales de forma independiente. Mientras tanto, ofrecemos instrucciones para gestionar cookies manualmente desde tu navegador."
      },
      "browserManagement": {
        "title": "4. Gestión desde tu navegador",
        "description": "Puedes eliminar o bloquear cookies directamente desde la configuración de tu navegador. A continuación algunos enlaces útiles:",
        "links": [
          {
            "label": "Google Chrome",
            "href": "https://support.google.com/chrome/answer/95647"
          },
          {
            "label": "Mozilla Firefox",
            "href": "https://support.mozilla.org/es/kb/Borrar%20cookies"
          },
          {
            "label": "Safari",
            "href": "https://support.apple.com/es-es/HT201265"
          },
          {
            "label": "Microsoft Edge",
            "href": "https://support.microsoft.com/es-es/microsoft-edge/eliminar-cookies-en-microsoft-edge-63947406-40ac-c3b8-57b9-2a946a29ae09"
          }
        ]
      },
      "ecosystem": {
        "title": "5. Cookies en el ecosistema amasuIA",
        "areas": [
          {
            "title": "Landing Web",
            "description": "Medimos interacciones para entender interés en productos como la placa “Protegido por amasuIA”, demos y formularios."
          },
          {
            "title": "Dashboard Operativo",
            "description": "Cookies de autenticación y seguridad para mantener sesiones de autoridades y operadores de vigilancia."
          },
          {
            "title": "Servicios Conversacionales",
            "description": "El chatbot para reportar incidentes puede usar cookies para recordar el idioma preferido y el estado de onboarding."
          }
        ]
      },
      "contact": {
        "title": "6. Contacto y consultas",
        "description": "Para dudas sobre esta política o sobre cómo gestionamos cookies y datos personales, escríbenos a:",
        "emailLabel": "Email:",
        "email": "privacidad@amasuai.pe",
        "note": "Asunto sugerido: “Consulta sobre cookies”."
      },
      "footer": "Última actualización: Diciembre 2026 · Versión 1.0 · Conforme a Ley N° 29733 y GDPR"
    }
  },
  "extortionMode": {
    "badge": "Modo Extorsión",
    "title": "Protección silenciosa contra extorsión",
    "subtitle": "Cuando enfrentas amenazas de extorsión, amasuIA activa vigilancia intensiva y coordinación con autoridades, sin alertar a los agresores.",
    "featuresTitle": "Funcionalidades especiales activadas",
    "featuresDescription": "El modo extorsión transforma tu red de cámaras en un sistema de protección activo.",
    "features": [
      {
        "icon": "AlertTriangle",
        "title": "Activación Silenciosa",
        "description": "Se activa sin notificaciones visibles. Nadie sabrá que está activo.",
        "color": "text-red-400"
      },
      {
        "icon": "Eye",
        "title": "Vigilancia Intensificada",
        "description": "Análisis cada 2 segundos detectando movimientos sospechosos.",
        "color": "text-orange-400"
      },
      {
        "icon": "Lock",
        "title": "Grabación Cifrada",
        "description": "Respaldo automático en la nube. Evidencia protegida siempre.",
        "color": "text-yellow-400"
      },
      {
        "icon": "Zap",
        "title": "Alerta Prioritaria",
        "description": "Incidentes escalados a prioridad crítica automáticamente.",
        "color": "text-amber-400"
      },
      {
        "icon": "Phone",
        "title": "Botón de Pánico",
        "description": "Activa alertas sin llamar la atención.",
        "color": "text-rose-400"
      },
      {
        "icon": "MapPin",
        "title": "Tracking de Sospechosos",
        "description": "Identifica y rastrea visitantes repetitivos.",
        "color": "text-pink-400"
      }
    ],
    "warningTitle": "¿Por qué NO usar placas físicas?",
    "warningText": "Exhibir protección especial puede alertar a extorsionadores. El modo opera en segundo plano sin señales visibles.",
    "warningBenefits": [
      {
        "icon": "Camera",
        "color": "text-emerald-400",
        "colorText": "text-emerald-300",
        "title": "Vigilancia invisible",
        "description": "Las cámaras operan normalmente sin cambios externos detectables."
      },
      {
        "icon": "Clock",
        "color": "text-blue-400",
        "colorText": "text-blue-300",
        "title": "Activación instantánea",
        "description": "Se activa desde el dashboard en menos de 5 segundos."
      },
      {
        "icon": "Users",
        "color": "text-purple-400",
        "colorText": "text-purple-300",
        "title": "Coordinación discreta",
        "description": "Las autoridades reciben alertas sin notificaciones públicas."
      },
      {
        "icon": "Lock",
        "color": "text-amber-400",
        "colorText": "text-amber-300",
        "title": "Evidencia protegida",
        "description": "Respaldos cifrados inaccesibles para terceros."
      }
    ],
    "benefitsTitle": "Beneficios clave",
    "benefits": [
      {
        "title": "Protección sin exposición",
        "description": "Opera en segundo plano sin placas visibles."
      },
      {
        "title": "Coordinación con fiscalía",
        "description": "Evidencia forense compartida automáticamente."
      },
      {
        "title": "Red de apoyo cifrada",
        "description": "Vecinos reciben alertas discretas."
      }
    ],
    "ctaTitle": "¿Necesitas activar el modo extorsión?",
    "ctaDescription": "Contacta a nuestro equipo de seguridad. La activación es inmediata y confidencial.",
    "ctaButton": "Contactar Equipo de Seguridad",
    "ctaPhone": "Escribir a Soporte de Emergencia"
  },
"navbar": {
    "brand": "amasuIA",
    "languageLabel": "Idioma",
    "more": "Más",
    "links": [
      { "label": "Inicio", "href": "/" },
      { "label": "Casos de uso", "href": "/casos-de-uso" },
      { "label": "Cómo funciona", "href": "/#how-it-works" },
      { "label": "Compatibilidad", "href": "/compatibilidad" },
      { "label": "Lanzamiento", "href": "/lanzamiento" },
      { "label": "Cronograma", "href": "/cronograma" },
      { "label": "Documentación", "href": "/developers" }
    ],
    "extraLinks": [],
    "login": "Iniciar sesión",
    "cta": "Registrarse",
    "ctaSecondary": "Descargar"
  },

  "registration": {
    "title": "Crear cuenta",
    "email": "Correo electrónico",
    "password": "Contraseña",
    "confirm": "Confirmar contraseña",
    "rules": {
      "length": "Mínimo 8 caracteres",
      "upper": "Una mayúscula",
      "lower": "Una minúscula",
      "digit": "Un número",
      "symbol": "Un símbolo (!@#$…)"
    },
    "rulesError": "La contraseña no cumple todos los requisitos.",
    "mismatch": "Las contraseñas no coinciden.",
    "duplicate": "Este correo ya tiene una cuenta. Inicia sesión o recupera tu contraseña.",
    "failure": "No se pudo crear la cuenta. Revisa los datos e inténtalo más tarde.",
    "verify": "Revisa tu correo y verifica tu cuenta antes de iniciar sesión.",
    "saving": "Creando cuenta…"
  },
  "pilot": {
    "badge": "Registro cerrado por ahora",
    "title": "Estamos en periodo de Piloto",
    "description": "El registro abierto se habilitará después del lanzamiento. Mientras tanto, únete a la presentación del piloto:",
    "eventWhen": "18 de diciembre del 2026 · 11:00 am",
    "eventWhere": "Colegio de Ingenieros del Perú — sede Lima",
    "cta": "Registrarme al evento",
    "close": "Cerrar",
    "loginHint": "¿Ya tienes cuenta?",
    "login": "Inicia sesión"
  },

  "openSource": {
    "badge": "Estándar abierto",
    "title": "Código abierto,",
    "highlight": "verificable por todos",
    "description": "El estándar de evidencia ciudadana y la implementación de referencia se liberan como código abierto: cualquier empresa, municipio o comunidad puede auditarlos, implementarlos y construir sobre ellos. Compatible se demuestra corriendo los tests — no pagando un permiso.",
    "cta": "GitHub del proyecto",
    "note": "Los repositorios se liberan progresivamente desde hoy — síguenos en la organización."
  },

"features": {
    "heading": "Una sola capa de",
    "highlight": "inteligencia",
    "description": "Sin reemplazar tu hardware. Sin vigilancia del video crudo.",
    "items": [
      {
        "icon": "Camera",
        "title": "Multi-vendor real",
        "description": "Dahua, Hikvision, EZVIZ y ONVIF en la misma red. Cada cámara nueva amplifica la cobertura colectiva."
      },
      {
        "icon": "Brain",
        "title": "IA en el edge",
        "description": "Persona, vehículo y audio (detonaciones, gritos) verificados en tu local. La nube recibe eventos, no video."
      },
      {
        "icon": "Shield",
        "title": "Evidencia zero-access",
        "description": "Fragmentos firmados (Ed25519), encadenados y cifrados E2E (X25519). Ni la policía ni nosotros podemos leerlos sin tu llave."
      },
      {
        "icon": "Zap",
        "title": "Alertas en segundos",
        "description": "Evento → incidente → notificación. Buffer de 72h si se cae tu internet; nada se pierde."
      },
      {
        "icon": "Map",
        "title": "Mapa por roles",
        "description": "El público ve densidad por zona. El detalle exacto solo lo ven autoridades acreditadas y tú en tus propias cámaras."
      },
      {
        "icon": "CheckCircle",
        "title": "Denuncia asistida",
        "description": "La evidencia verificada se convierte en denuncia formal redactada, con folio de integridad, lista para comisaría."
      }
    ]
  },

"howItWorks": {
    "heading": "¿Cómo",
    "highlight": "Funciona?",
    "steps": [
      {
        "icon": "Camera",
        "step": "01",
        "title": "Conecta lo que ya tienes",
        "description": "El agente descubre tus cámaras y grabadores en la red y se conecta por sus protocolos nativos — sin abrir puertos ni cambiar hardware.",
        "details": [
          "Descubrimiento ONVIF automático",
          "Dahua / Hikvision nativo",
          "Push directo si tu cámara lo soporta"
        ]
      },
      {
        "icon": "Brain",
        "step": "02",
        "title": "El edge verifica",
        "description": "La IA local confirma persona, vehículo o sonido crítico y descarta falsas alarmas antes de subir nada.",
        "details": [
          "ONNX en CPU, sin GPU",
          "Reglas por zona y horario",
          "Buffer local de 72 horas"
        ]
      },
      {
        "icon": "Shield",
        "step": "03",
        "title": "La nube gestiona evidencia",
        "description": "El evento verificado crea un incidente con snapshot y clip firmados y cifrados — la nube solo guarda ciphertext. Nadie accede al stream en vivo.",
        "details": [
          "Deduplicación multi-cámara",
          "Timeline unificado",
          "Acceso por rol auditado"
        ]
      },
      {
        "icon": "CheckCircle",
        "step": "04",
        "title": "Denuncia respaldada",
        "description": "La autoridad recibe solo el fragmento verificado; tú obtienes la denuncia redactada con evidencia adjunta.",
        "details": [
          "Folio de integridad",
          "PolicIA por WhatsApp",
          "Seguimiento del caso"
        ]
      }
    ]
  },



}
