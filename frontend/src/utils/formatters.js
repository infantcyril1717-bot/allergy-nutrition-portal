export function getInitials(name = '') {
  const parts = String(name).trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return 'U'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
}

export function todayISO() {
  const now = new Date()
  const year = now.getFullYear()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

export function formatDateTime(value) {
  if (!value) return '—'
  try {
    return new Date(value).toLocaleString(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return String(value)
  }
}

export function reviewBadgeClass(status) {
  if (status === 'Approved') return 'badge--safe'
  if (status === 'Rejected' || status === 'Needs Revision') return 'badge--danger'
  if (status === 'Pending Review') return 'badge--warn'
  return 'badge--neutral'
}

export function engineBadgeClass(status) {
  if (status === 'CANDIDATE_GENERATED') return 'badge--safe'
  if (status === 'NO_ELIGIBLE_OPTION') return 'badge--danger'
  return 'badge--warn'
}

export function formatBound(bound, unit = '') {
  if (!bound) return 'Not set'
  const { min, max } = bound
  if (min != null && max != null) return `${min}–${max} ${unit}`.trim()
  if (min != null) return `≥ ${min} ${unit}`.trim()
  if (max != null) return `≤ ${max} ${unit}`.trim()
  return 'Not set'
}
