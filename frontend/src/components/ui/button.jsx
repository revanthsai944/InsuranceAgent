import { cva } from 'class-variance-authority'

import { cn } from '../../lib/utils'

const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 rounded-full border px-4 py-2 text-sm font-semibold transition duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[color:var(--ring)] disabled:pointer-events-none disabled:opacity-50',
  {
    variants: {
      variant: {
        primary:
          'border-[color:var(--accent)] bg-[color:var(--accent)] text-white shadow-[0_16px_35px_rgba(184,77,44,0.28)] hover:-translate-y-0.5 hover:bg-[color:var(--accent-strong)]',
        secondary:
          'border-[color:var(--line-strong)] bg-[color:var(--panel-strong)] text-[color:var(--ink)] hover:-translate-y-0.5 hover:border-[color:var(--accent)]',
        ghost:
          'border-transparent bg-transparent text-[color:var(--ink-muted)] hover:bg-[color:var(--panel-strong)] hover:text-[color:var(--ink)]',
      },
      size: {
        default: 'h-11',
        sm: 'h-9 px-3 text-xs',
      },
    },
    defaultVariants: {
      variant: 'primary',
      size: 'default',
    },
  },
)

export function Button({ className, variant, size, ...props }) {
  return (
    <button
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    />
  )
}
