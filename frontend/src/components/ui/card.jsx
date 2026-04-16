import { cn } from '../../lib/utils'

export function Card({ className, children }) {
  return (
    <section
      className={cn(
        'rounded-[28px] border border-[color:var(--line)] bg-[color:var(--panel)] p-5 shadow-[0_18px_70px_rgba(34,31,26,0.08)] backdrop-blur',
        className,
      )}
    >
      {children}
    </section>
  )
}

export function CardTitle({ className, children }) {
  return (
    <h2
      className={cn(
        'font-["Iowan_Old_Style","Palatino_Linotype",Georgia,serif] text-2xl text-[color:var(--ink)]',
        className,
      )}
    >
      {children}
    </h2>
  )
}
