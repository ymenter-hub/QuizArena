const STATUS_STYLES = {
  PUBLISHED: { label: 'Open', className: 'bg-emerald-100 text-emerald-800' },
  CLOSED: { label: 'Closed', className: 'bg-slate-200 text-slate-700' },
  DRAFT: { label: 'Draft', className: 'bg-amber-100 text-amber-800' },
  IN_PROGRESS: { label: 'In progress', className: 'bg-indigo-100 text-indigo-800' },
  SUBMITTED: { label: 'Submitted', className: 'bg-emerald-100 text-emerald-800' },
  EXPIRED: { label: 'Expired', className: 'bg-red-100 text-red-800' },
}

export default function StatusBadge({ status }) {
  const style = STATUS_STYLES[status] || {
    label: status || 'Unknown',
    className: 'bg-slate-100 text-slate-700',
  }

  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${style.className}`}
    >
      {style.label}
    </span>
  )
}
