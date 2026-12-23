export const format = (value) => Math.round(value).toLocaleString('en-IN')

// Share of a settlement's predicted demand that is covered (0 to 1).
export const coverage = (s) => (s.water_demand > 0 ? Math.min(1, s.water_allocated / s.water_demand) : 1)

export function riskLevel(risk) {
  if (risk >= 0.65) return 'High'
  if (risk >= 0.35) return 'Medium'
  return 'Low'
}

// These sentences are only used when the backend sends no "recommendation" text.
export function waterAdvice(s) {
  if (s.recommendation) return s.recommendation
  const shortage = s.water_demand - s.water_allocated
  if (shortage <= 0) return 'Demand is fully covered. Keep the current allocation.'
  if (coverage(s) < 0.8) return `Short by ${format(shortage)} units. Send water here first.`
  return `Short by ${format(shortage)} units. Top up once the worst shortages are covered.`
}

export function spiceAdvice(z) {
  if (z.recommendation) return z.recommendation
  const level = riskLevel(z.risk)
  if (level === 'High') return 'High risk. Wait for safer conditions before extracting.'
  if (level === 'Medium') return 'Extract with monitoring, and keep a retreat route ready.'
  return 'Conditions are good. Extract here.'
}
