import { cn } from '../../lib/utils'

export function Badge({ className, tone = 'neutral', children }) {
  const tones = {
    neutral:
      'border-[color:var(--line)] bg-[color:var(--panel-strong)] text-[color:var(--ink-muted)]',
    success:
      'border-emerald-200 bg-emerald-50 text-emerald-700',
    danger: 'border-rose-200 bg-rose-50 text-rose-700',
    warning:
      'border-amber-200 bg-amber-50 text-amber-700',
    accent:
      'border-[color:var(--accent-soft)] bg-[color:var(--accent-faint)] text-[color:var(--accent-strong)]',
  }

  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full border px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em]',
        tones[tone] || tones.neutral,
        className,
      )}
    >
      {children}
    </span>
  )
}
