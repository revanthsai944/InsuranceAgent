export function decisionTone(decision) {
  if (decision === 'APPROVED') return 'success'
  if (decision === 'REJECTED') return 'danger'
  if (decision === 'MANUAL_REVIEW') return 'warning'
  return 'accent'
}

export function traceTone(status) {
  if (status === 'failed') return 'danger'
  if (status === 'flagged') return 'warning'
  if (status === 'partial') return 'accent'
  return 'success'
}

export function formatDeductions(deductions) {
  const entries = Object.entries(deductions || {})
  if (!entries.length) return 'None'
  return entries.map(([label, value]) => `${label}: ${currency(value)}`).join(', ')
}

export function currency(value) {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(Number(value || 0))
}
