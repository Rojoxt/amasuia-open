// Espejo de ValidatePassword de identity-service (pkg/validator):
// >=8, una mayúscula, una minúscula, un dígito y un símbolo (unicode).
export const PASSWORD_RULES = [
  { id: 'length', test: (p) => p.length >= 8 },
  { id: 'upper', test: (p) => /\p{Lu}/u.test(p) },
  { id: 'lower', test: (p) => /\p{Ll}/u.test(p) },
  { id: 'digit', test: (p) => /\p{Nd}/u.test(p) },
  { id: 'symbol', test: (p) => /[\p{P}\p{S}]/u.test(p) },
]

export function passwordMeetsRules(password) {
  return PASSWORD_RULES.every((rule) => rule.test(password))
}
