// Traduce los códigos de error de identity-service (vía proxy amasuia-api)
// a mensajes accionables para el usuario final.
const MESSAGES = {
  invalid_email: 'El correo no tiene un formato válido',
  weak_password: 'La contraseña es débil: mínimo 8 caracteres con mayúscula, minúscula, número y símbolo',
  email_already_exists: 'Ese correo ya tiene una cuenta Tectopia — inicia sesión con la misma contraseña o recupérala',
  phone_already_exists: 'Ese teléfono ya está registrado en otra cuenta',
  invalid_phone: 'El teléfono debe estar en formato internacional (+51999888777)',
  invalid_token: 'El enlace es inválido o ya expiró — solicita uno nuevo',
  missing_token: 'Falta el token del enlace',
  user_not_found: 'No encontramos una cuenta con esos datos',
  invalid_credentials: 'Correo o contraseña incorrectos',
  account_pending_verification: 'Tu cuenta aún no está verificada — revisa tu correo',
  account_suspended: 'Tu cuenta está suspendida — contacta a soporte',
  account_locked: 'Cuenta bloqueada temporalmente por intentos fallidos',
  target_locked: 'Demasiados intentos — espera 15 minutos',
  same_password: 'La nueva contraseña no puede ser igual a la actual',
  token_compromised: 'Detectamos un problema de seguridad — inicia sesión de nuevo',
  // OAuth social (identity-service /auth/{provider}/callback)
  invalid_state: 'El enlace de acceso expiró — intenta de nuevo',
  invalid_provider: 'Proveedor de acceso no soportado',
  oauth_init_failed: 'No se pudo iniciar el acceso con Google — intenta de nuevo',
  missing_email: 'Google no compartió un correo verificado — regístrate con email y contraseña',
  account_not_allowed: 'La cuenta no está habilitada para iniciar sesión',
  provider_error: 'No pudimos hablar con Google — intenta más tarde',
}

export function authErrorMessage(error, fallback = 'Algo salió mal — intenta de nuevo') {
  const detail = error?.response?.data?.detail
  const code = typeof detail === 'object' ? detail?.error : null
  if (code && MESSAGES[code]) return MESSAGES[code]
  if (error?.response?.status === 429) return 'Demasiados intentos — espera unos minutos'
  if (error?.response?.status === 502) return 'El servicio de identidad no responde — intenta más tarde'
  if (typeof detail === 'string' && detail) return detail
  return fallback
}
