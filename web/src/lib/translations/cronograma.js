// Namespace 'cronograma' — carga lazy (useLazyNamespace). Vive fuera
// del bundle eager como el de lanzamiento.
export default {
  es: {
    badge: 'El proyecto',
    title: 'Fases y cronograma del proyecto',
    description:
      'La ruta del piloto a la red federada — con el estado real de cada fase y fechas tentativas explícitas.',
    disclaimerTitle: 'Aviso importante — fechas tentativas',
    disclaimer:
      'Todas las fechas posteriores a diciembre de 2026 son tentativas y dependen de factores fuera de nuestro control directo: la firma de consentimientos y convenios legales, la adopción vecinal, la disponibilidad de hardware y los resultados de cada fase. Este cronograma se publica solo con fines informativos: no constituye un compromiso contractual, una oferta comercial ni una garantía de entrega, y se actualiza públicamente a medida que el proyecto avanza.',
    status: {
      done: 'Completada',
      current: 'En curso',
      next: 'Tentativa',
    },
    phases: [
      {
        status: 'done',
        dates: 'oct – nov 2026',
        title: 'Fase 1 — Piloto técnico',
        description:
          'Validación de punta a punta con hardware real del parque peruano: la cadena completa cámara → edge → evidencia firmada ya corre en producción.',
        bullets: [
          'EZVIZ consumer de ~S/150 integrada sin modificarla (RTSP → IA en edge → incidente)',
          'XVR Dahua real end-to-end por su API CGI nativa',
          'Evidencia firmada Ed25519 con cadena de hash íntegra en producción',
          'Cifrado E2E de evidencia (e2e-v1) implementado',
        ],
      },
      {
        status: 'current',
        dates: '18 dic 2026',
        title: 'Lanzamiento del piloto',
        description:
          'Presentación pública del piloto y liberación del estándar abierto de evidencia ciudadana.',
        bullets: [
          'Evento en el Colegio de Ingenieros del Perú, sede Lima',
          'Liberación del estándar abierto y su documentación',
          'Invitación a fabricantes (apps DHOP/HEOP dentro de la cámara)',
        ],
      },
      {
        status: 'next',
        dates: 'ene – feb 2027 · tentativo',
        title: 'Fase 2 — Piloto vecinal activo',
        description:
          'Operación real con hogares: onboarding masivo y medición en vivo durante 4-6 semanas.',
        bullets: [
          'Marco legal: consentimientos, DPIA y convenio con la urbanización',
          'Onboarding masivo de hogares y capacitación vecinal',
          'Operación real con medición de métricas y soporte',
        ],
      },
      {
        status: 'next',
        dates: 'mar – abr 2027 · tentativo',
        title: 'Fase 3 — Evaluación y escala municipal',
        description:
          'Del piloto medido a la propuesta institucional.',
        bullets: [
          'Reporte público de métricas del piloto',
          'Propuesta a municipalidades y autoridades',
        ],
      },
      {
        status: 'next',
        dates: 'may – jul 2027 · tentativo',
        title: 'Fase 4 — Federación multi-distrito',
        description:
          'La red crece entre distritos con gobernanza abierta.',
        bullets: [
          'Primeros convenios de federación con municipalidades',
          'Escala multi-canal y correlación federada (GEO-IA)',
          'Gobernanza del estándar abierto y suite de conformidad',
          'Certificación de fabricantes',
        ],
      },
    ],
    ctaTitle: 'El siguiente hito es el lanzamiento',
    ctaDescription:
      'El 18 de diciembre presentamos el piloto y liberamos el estándar abierto en el Colegio de Ingenieros del Perú. Si quieres ser parte desde el inicio, este es el momento.',
    ctaPrimary: 'Registrarme al evento',
    ctaSecondary: 'Descargar',
    closing:
      'Las fases completadas están verificadas en producción; las tentativas se confirman o ajustan al cerrar cada etapa.',
  },
  en: {
    badge: 'The project',
    title: 'Project phases and timeline',
    description:
      'The path from pilot to federated network — with the real status of each phase and explicitly tentative dates.',
    disclaimerTitle: 'Important notice — tentative dates',
    disclaimer:
      'All dates after December 2026 are tentative and depend on factors outside our direct control: signing of consents and legal agreements, neighbor adoption, hardware availability, and the results of each phase. This timeline is published for informational purposes only: it is not a contractual commitment, a commercial offer, or a delivery guarantee, and it is updated publicly as the project progresses.',
    status: {
      done: 'Completed',
      current: 'In progress',
      next: 'Tentative',
    },
    phases: [
      {
        status: 'done',
        dates: 'Oct – Nov 2026',
        title: 'Phase 1 — Technical pilot',
        description:
          'End-to-end validation with real hardware from the Peruvian installed base: the full camera → edge → signed evidence chain already runs in production.',
        bullets: [
          '~S/150 consumer EZVIZ integrated unmodified (RTSP → edge AI → incident)',
          'Real Dahua XVR end-to-end via its native CGI API',
          'Ed25519-signed evidence with intact hash chain in production',
          'E2E evidence encryption (e2e-v1) implemented',
        ],
      },
      {
        status: 'current',
        dates: 'Dec 18, 2026',
        title: 'Pilot launch',
        description:
          'Public presentation of the pilot and release of the open citizen-evidence standard.',
        bullets: [
          'Event at Colegio de Ingenieros del Perú, Lima',
          'Release of the open standard and its documentation',
          'Invitation to manufacturers (DHOP/HEOP in-camera apps)',
        ],
      },
      {
        status: 'next',
        dates: 'Jan – Feb 2027 · tentative',
        title: 'Phase 2 — Active neighborhood pilot',
        description:
          'Real operation with households: mass onboarding and live measurement for 4-6 weeks.',
        bullets: [
          'Legal framework: consents, DPIA and agreement with the community',
          'Mass household onboarding and neighbor training',
          'Real operation with metrics measurement and support',
        ],
      },
      {
        status: 'next',
        dates: 'Mar – Apr 2027 · tentative',
        title: 'Phase 3 — Evaluation and municipal scale',
        description: 'From measured pilot to institutional proposal.',
        bullets: [
          'Public pilot metrics report',
          'Proposal to municipalities and authorities',
        ],
      },
      {
        status: 'next',
        dates: 'May – Jul 2027 · tentative',
        title: 'Phase 4 — Multi-district federation',
        description: 'The network grows across districts with open governance.',
        bullets: [
          'First federation agreements with municipalities',
          'Multi-channel scale and federated correlation (GEO-IA)',
          'Open standard governance and conformance suite',
          'Manufacturer certification',
        ],
      },
    ],
    ctaTitle: 'The next milestone is the launch',
    ctaDescription:
      'On December 18 we present the pilot and release the open standard at the Colegio de Ingenieros del Perú. If you want to be part of it from the start, this is the moment.',
    ctaPrimary: 'Register for the event',
    ctaSecondary: 'Download',
    closing:
      'Completed phases are verified in production; tentative ones are confirmed or adjusted as each stage closes.',
  },
  ru: {
    badge: 'Проект',
    title: 'Этапы и график проекта',
    description:
      'Путь от пилота к федеративной сети — с реальным статусом каждого этапа и явно ориентировочными датами.',
    disclaimerTitle: 'Важное уведомление — ориентировочные даты',
    disclaimer:
      'Все даты после декабря 2026 года являются ориентировочными и зависят от факторов вне нашего прямого контроля: подписания согласий и юридических соглашений, вовлечённости жителей, доступности оборудования и результатов каждого этапа. Этот график публикуется исключительно в информационных целях: он не является договорным обязательством, коммерческим предложением или гарантией поставки и обновляется публично по мере развития проекта.',
    status: {
      done: 'Завершён',
      current: 'В процессе',
      next: 'Ориентировочно',
    },
    phases: [
      {
        status: 'done',
        dates: 'окт – ноя 2026',
        title: 'Фаза 1 — Технический пилот',
        description:
          'Сквозная проверка на реальном оборудовании перуанского парка: вся цепочка камера → edge → подписанные доказательства уже работает в продакшене.',
        bullets: [
          'Бытовая EZVIZ за ~S/150 интегрирована без модификаций (RTSP → ИИ на edge → инцидент)',
          'Реальный Dahua XVR end-to-end через родной CGI API',
          'Подписанные Ed25519 доказательства с целой хэш-цепочкой в продакшене',
          'Сквозное шифрование доказательств (e2e-v1) реализовано',
        ],
      },
      {
        status: 'current',
        dates: '18 дек 2026',
        title: 'Запуск пилота',
        description:
          'Публичная презентация пилота и публикация открытого стандарта гражданских доказательств.',
        bullets: [
          'Событие в Колледже инженеров Перу, Лима',
          'Публикация открытого стандарта и документации',
          'Приглашение производителям (приложения DHOP/HEOP в камере)',
        ],
      },
      {
        status: 'next',
        dates: 'янв – фев 2027 · ориентировочно',
        title: 'Фаза 2 — Активный районный пилот',
        description:
          'Реальная эксплуатация с домохозяйствами: массовое подключение и живые измерения в течение 4-6 недель.',
        bullets: [
          'Юридическая рамка: согласия, DPIA и соглашение с районом',
          'Массовое подключение домохозяйств и обучение жителей',
          'Реальная эксплуатация с измерением метрик и поддержкой',
        ],
      },
      {
        status: 'next',
        dates: 'мар – апр 2027 · ориентировочно',
        title: 'Фаза 3 — Оценка и муниципальный масштаб',
        description: 'От измеренного пилота к институциональному предложению.',
        bullets: [
          'Публичный отчёт о метриках пилота',
          'Предложение муниципалитетам и органам власти',
        ],
      },
      {
        status: 'next',
        dates: 'май – июл 2027 · ориентировочно',
        title: 'Фаза 4 — Мультирайонная федерация',
        description: 'Сеть растёт между районами с открытым управлением.',
        bullets: [
          'Первые соглашения о федерации с муниципалитетами',
          'Мультиканальный масштаб и федеративная корреляция (GEO-IA)',
          'Управление открытым стандартом и набор тестов соответствия',
          'Сертификация производителей',
        ],
      },
    ],
    ctaTitle: 'Следующая веха — запуск',
    ctaDescription:
      '18 декабря мы представляем пилот и публикуем открытый стандарт в Колледже инженеров Перу. Если хотите участвовать с самого начала — это тот самый момент.',
    ctaPrimary: 'Зарегистрироваться на событие',
    ctaSecondary: 'Скачать',
    closing:
      'Завершённые этапы проверены в продакшене; ориентировочные подтверждаются или корректируются по закрытии каждой стадии.',
  },
}
