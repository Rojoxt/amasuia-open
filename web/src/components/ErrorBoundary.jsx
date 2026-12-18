import { Component } from 'react'
import ErrorPage from './ErrorPage'

// Error boundary por ruta: un crash de render en una página lazy no
// tumba toda la app — muestra fallback con retry. El error se loguea
// a consola para diagnóstico (sin stack en UI por seguridad).
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    console.error('ErrorBoundary:', error, info.componentStack)
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <ErrorPage
        code="500"
        title="Algo salió mal"
        message="Esta sección encontró un error inesperado. Puedes reintentar o volver al inicio."
        onRetry={() => this.setState({ error: null })}
      />
    )
  }
}
