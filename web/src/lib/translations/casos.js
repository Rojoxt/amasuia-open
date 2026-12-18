// Namespace 'casos' — carga lazy (useLazyNamespace). Vive fuera del
// bundle eager como los de lanzamiento y cronograma.
export default {
  es: {
    badge: 'Casos de uso',
    title: 'Búsquedas vecinales y alertas en evaluación',
    description:
      'El piloto prueba búsquedas de hechos pasados con cámaras participantes. También evalúa alertas automáticas para distintos sucesos en la vía pública.',
    realtimeTitle: 'Alertas en evaluación',
    realtimeIntro:
      'El piloto evalúa qué señales pueden generar una alerta para que un operador la revise y cuánto tarda en recibirla.',
    realtime: [
      {
        art: 'assault',
        color: '#ef4444',
        title: 'Asaltos y robos',
        description:
          'Se evalúan señales de forcejeos y arrebatos que podrían ayudar a un operador a revisar un incidente.',
        tag: 'En evaluación',
      },
      {
        art: 'fight',
        color: '#f59e0b',
        title: 'Peleas y riñas',
        description:
          'Se prueba si las señales de una posible riña pueden distinguirse de la actividad normal en la calle.',
        tag: 'En evaluación',
      },
      {
        art: 'crowd',
        color: '#f87171',
        title: 'Turbas y aglomeraciones violentas',
        description:
          'Se evalúan patrones de movimiento en grupos y cuántas alertas podrían generarse durante reuniones normales.',
        tag: 'En evaluación',
      },
    ],
    investigateTitle: 'Busca capturas de un hecho pasado',
    investigateIntro:
      'En Red Vecinal eliges un lugar, un intervalo y, si corresponde, una categoría. Con permiso de sus propietarios, los equipos de las cámaras participantes revisan las capturas guardadas localmente. La cobertura depende del historial disponible.',
    investigate: [
      {
        art: 'pet',
        color: '#10b981',
        title: 'Mascotas perdidas',
        description:
          'Elige perro o gato para buscar posibles avistamientos. Revisa las capturas para determinar si muestran a tu mascota.',
        tag: 'Búsqueda en piloto',
      },
      {
        art: 'person',
        color: '#fb923c',
        title: 'Personas en un lugar y horario',
        description:
          'Elige la categoría persona para revisar capturas de ese intervalo. Los resultados indican que se detectó una persona en la imagen.',
        tag: 'Búsqueda en piloto',
      },
      {
        art: 'search',
        color: '#fdba74',
        title: 'Robos y vehículos reportados',
        description:
          'Marca la zona y el horario del hecho. Si buscas un auto, filtra por vehículo. Las capturas coincidentes sirven para revisar lo que quedó registrado.',
        tag: 'Búsqueda en piloto',
      },
    ],
    futureTitle: 'Próximas casuísticas',
    futureIntro:
      'Escenarios propuestos. Su incorporación depende de la validación del piloto y de las autorizaciones aplicables.',
    future: [
      'Personas desaparecidas: revisión institucional de expedientes y acceso autorizado a resultados',
      'Búsqueda con foto de referencia: comparación visual en el equipo local',
      'Accidentes de tránsito: choques y atropellos con evidencia inmediata para seguros y autoridades',
      'Incendios y humo: detección temprana en vía pública antes de la primera llamada',
      'Vandalismo y grafiti: evidencia firmada para la denuncia y el patrullaje preventivo',
      'Emergencias en la vía pública: caídas y personas que necesitan ayuda inmediata',
      'Coordinación con serenazgo y centrales municipales: la red como capa de evidencia ciudadana federada',
    ],
    ctaTitle: '¿Quieres esto en tu cuadra?',
    ctaDescription:
      'Conoce el piloto vecinal y cómo conectar tus cámaras a la red.',
    ctaPrimary: 'Registrarme al evento',
    ctaSecondary: 'Descargar',
    privacyTitle: 'La privacidad no es opcional',
    privacy:
      'Cada búsqueda histórica requiere la aprobación del propietario. El equipo revisa las capturas localmente, aplica filtros por categoría sin reconocimiento facial y cifra las coincidencias para el solicitante.',
  },
  en: {
    badge: 'Use cases',
    title: 'Community searches and alerts under evaluation',
    description:
      'The pilot tests searches for past events with participating cameras. It also evaluates automatic alerts for different events in public spaces.',
    realtimeTitle: 'Alerts under evaluation',
    realtimeIntro:
      'The pilot evaluates which signals can trigger an alert for an operator to review and how long the alert takes to arrive.',
    realtime: [
      {
        art: 'assault',
        color: '#ef4444',
        title: 'Muggings and robberies',
        description:
          'The pilot evaluates signals from struggles and snatch thefts that could help an operator review an incident.',
        tag: 'Under evaluation',
      },
      {
        art: 'fight',
        color: '#f59e0b',
        title: 'Fights and brawls',
        description:
          'The pilot tests whether signs of a possible fight can be distinguished from everyday street activity.',
        tag: 'Under evaluation',
      },
      {
        art: 'crowd',
        color: '#f87171',
        title: 'Mobs and violent crowds',
        description:
          'The pilot evaluates group movement patterns and how many alerts ordinary gatherings might trigger.',
        tag: 'Under evaluation',
      },
    ],
    investigateTitle: 'Search for images from a past event',
    investigateIntro:
      'In the community portal, choose a place, a time window and, when relevant, a category. With owner approval, equipment connected to participating cameras searches locally stored images. Coverage depends on the available history.',
    investigate: [
      {
        art: 'pet',
        color: '#10b981',
        title: 'Lost pets',
        description:
          'Choose dog or cat to find possible sightings. Review the images to see whether they show your pet.',
        tag: 'Pilot search',
      },
      {
        art: 'person',
        color: '#fb923c',
        title: 'People in an area and time window',
        description:
          'Choose the person category to review images from that time window. Results show that a person was detected in the image.',
        tag: 'Pilot search',
      },
      {
        art: 'search',
        color: '#fdba74',
        title: 'Reported thefts and vehicles',
        description:
          'Mark the location and time window. For a car search, filter by vehicle. Matching images let you review what was captured.',
        tag: 'Pilot search',
      },
    ],
    futureTitle: 'Upcoming scenarios',
    futureIntro:
      'Proposed scenarios. Their inclusion depends on pilot validation and applicable authorizations.',
    future: [
      'Missing persons: institutional case review and authorized access to results',
      'Reference photo search: visual comparison on local equipment',
      'Traffic accidents: crashes and hit-and-runs with immediate evidence for insurers and authorities',
      'Fires and smoke: early detection in public spaces before the first phone call',
      'Vandalism and graffiti: signed evidence for reporting and preventive patrols',
      'Public-space emergencies: falls and people in need of immediate help',
      'Coordination with municipal patrols: the network as a federated citizen-evidence layer',
    ],
    ctaTitle: 'Want this on your block?',
    ctaDescription:
      'Learn about the community pilot and how to connect your cameras to the network.',
    ctaPrimary: 'Register for the event',
    ctaSecondary: 'Download',
    privacyTitle: 'Privacy is not optional',
    privacy:
      'Each historical search requires the camera owner’s approval. The equipment reviews images locally, filters by category without facial recognition and encrypts matches for the requester.',
  },
  ru: {
    badge: 'Сценарии',
    title: 'Поиск по соседским камерам и испытание оповещений',
    description:
      'Пилотный проект проверяет поиск по подключённым камерам после происшествия и испытывает автоматические оповещения о событиях в общественных местах.',
    realtimeTitle: 'Оповещения на этапе испытаний',
    realtimeIntro:
      'В пилотном проекте оценивают, какие сигналы могут вызвать оповещение для проверки оператором и сколько времени занимает его доставка.',
    realtime: [
      {
        art: 'assault',
        color: '#ef4444',
        title: 'Ограбления и нападения',
        description:
          'Проверяются признаки борьбы и уличных краж, которые могут помочь оператору при проверке происшествия.',
        tag: 'На испытаниях',
      },
      {
        art: 'fight',
        color: '#f59e0b',
        title: 'Драки',
        description:
          'Проверяется, можно ли отличить признаки возможной драки от обычной активности на улице.',
        tag: 'На испытаниях',
      },
      {
        art: 'crowd',
        color: '#f87171',
        title: 'Толпы и насилие',
        description:
          'Оцениваются особенности движения групп и число оповещений, которые могут вызвать обычные собрания людей.',
        tag: 'На испытаниях',
      },
    ],
    investigateTitle: 'Поиск снимков после происшествия',
    investigateIntro:
      'На портале выберите место, интервал времени и при необходимости категорию. С разрешения владельцев оборудование просматривает снимки, сохранённые на месте. Охват зависит от доступного архива.',
    investigate: [
      {
        art: 'pet',
        color: '#10b981',
        title: 'Потерянные питомцы',
        description:
          'Выберите категорию собаки или кошки и просмотрите найденные снимки, чтобы проверить, есть ли на них ваш питомец.',
        tag: 'Пилотный поиск',
      },
      {
        art: 'person',
        color: '#fb923c',
        title: 'Люди в выбранном месте и интервале',
        description:
          'Выберите категорию «человек», чтобы просмотреть снимки за указанный интервал. Результаты показывают, что на снимке был обнаружен человек.',
        tag: 'Пилотный поиск',
      },
      {
        art: 'search',
        color: '#fdba74',
        title: 'Заявления о кражах и поиск автомобилей',
        description:
          'Укажите место и время события. Для поиска автомобиля выберите соответствующую категорию. По найденным снимкам можно проверить, что попало в кадр.',
        tag: 'Пилотный поиск',
      },
    ],
    futureTitle: 'Будущие сценарии',
    futureIntro:
      'Предлагаемые сценарии. Их внедрение зависит от результатов пилота и получения необходимых разрешений.',
    future: [
      'Пропавшие люди: проверка дел уполномоченными организациями и доступ к результатам по разрешению',
      'Поиск по фотографии: сравнение изображений на локальном оборудовании',
      'Дорожные аварии: столкновения и наезды с немедленными доказательствами для страховых и органов',
      'Пожары и дым: раннее обнаружение в общественных местах до первого звонка',
      'Вандализм и граффити: подписанные доказательства для жалоб и превентивного патрулирования',
      'Чрезвычайные ситуации: падения и люди, нуждающиеся в немедленной помощи',
      'Координация с муниципальными патрулями: сеть как федеративный слой гражданских доказательств',
    ],
    ctaTitle: 'Хотите такое в своём квартале?',
    ctaDescription:
      'Узнайте о пилотном проекте и о том, как подключить свои камеры к сети.',
    ctaPrimary: 'Зарегистрироваться на событие',
    ctaSecondary: 'Скачать',
    privacyTitle: 'Приватность не является опцией',
    privacy:
      'Для каждого поиска по архиву требуется разрешение владельца камеры. Снимки проверяются на месте и фильтруются по категории без распознавания лиц. Найденные снимки шифруются для заявителя.',
  },
}
