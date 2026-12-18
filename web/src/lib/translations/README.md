# Translations Structure

Este directorio contiene las traducciones de la aplicación organizadas por idioma.

## Estructura

```
translations/
├── index.js       # Punto de entrada principal, exporta useTranslations()
├── es.js          # Traducciones en español
├── en.js          # Traducciones en inglés
├── ru.js          # Traducciones en ruso
└── README.md      # Este archivo
```

## Uso

```javascript
import { useTranslations } from '../lib/translations'

function MyComponent() {
  const { language } = useStore()
  const t = useTranslations(language)
  
  return <h1>{t.hero.title}</h1>
}
```

## Agregar un nuevo idioma

1. Crea un nuevo archivo `{code}.js` (ej: `fr.js` para francés)
2. Exporta un objeto con la misma estructura que `es.js`
3. Importa y agrega el idioma en `index.js`:

```javascript
import fr from './fr'

const TRANSLATIONS = {
  es,
  en,
  ru,
  fr,  // Nuevo idioma
}
```

## Estructura de traducciones

Cada archivo de idioma debe exportar un objeto con las siguientes secciones:

- `nav`: Enlaces de navegación
- `footer`: Contenido del pie de página
- `about`: Página "Sobre nosotros"
- `services`: Página de servicios
- `pricing`: Página de precios
- `hero`: Sección hero de la landing
- `privacyPolicy`: Política de privacidad
- `cookiePolicy`: Política de cookies
- `badgeDemo`: Demostración de la placa protegida
- `extortionMode`: Modo extorsión

## Notas

- Mantén la misma estructura de objetos en todos los idiomas
- Usa comillas simples (`'`) para strings
- Escapa apóstrofes con `\'` cuando sea necesario
- Los arrays de objetos deben mantener el mismo orden en todos los idiomas
