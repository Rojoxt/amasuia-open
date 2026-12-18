import ErrorPage from '../components/ErrorPage'

export default function NotFound() {
  return (
    <ErrorPage
      code="404"
      title="Página no encontrada"
      message="La ruta que buscas no existe o fue movida. Puedes volver al inicio y seguir navegando."
    />
  )
}
