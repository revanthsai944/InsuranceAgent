import { Badge } from './ui/badge'
import { Button } from './ui/button'
import { Card, CardTitle } from './ui/card'
import { Input } from './ui/input'
import { currency, decisionTone } from '../lib/claims'

function EmptyState() {
  return (
    <div className="rounded-[24px] border border-dashed border-[color:var(--line-strong)] bg-white/45 px-4 py-5 text-center">
      <p className='font-["Iowan_Old_Style","Palatino_Linotype",Georgia,serif] text-2xl text-[color:var(--ink)]'>
        Queue clear
      </p>
      <p className="mt-3 text-sm leading-6 text-[color:var(--ink-muted)]">
        No claims are waiting on a human review pass.
      </p>
    </div>
  )
}

export function OperationsRail({
  claims,
  filters,
  onFilterChange,
  onLoadClaim,
  reviewQueue,
  onReviewStatus,
}) {
  return (
    <div className="space-y-6">
      <Card className="space-y-4">
        <div className="flex items-center justify-between gap-3">
          <CardTitle>Claims History</CardTitle>
          <Badge tone="neutral">{claims.length}</Badge>
        </div>
        <div className="space-y-3">
          <Input
            placeholder="Search claim, member, or ID"
            value={filters.search}
            onChange={(event) => onFilterChange('search', event.target.value)}
          />
          <select
            className="h-11 w-full rounded-2xl border border-[color:var(--line)] bg-white/80 px-4 text-sm text-[color:var(--ink)] outline-none"
            value={filters.decision}
            onChange={(event) => onFilterChange('decision', event.target.value)}
          >
            <option value="ALL">All decisions</option>
            <option value="APPROVED">Approved</option>
            <option value="PARTIAL">Partial</option>
            <option value="REJECTED">Rejected</option>
            <option value="MANUAL_REVIEW">Manual review</option>
          </select>
        </div>
        <div className="max-h-[360px] space-y-3 overflow-y-auto pr-1">
          {claims.map((claim) => (
            <button
              key={claim.claim_id}
              className="w-full rounded-2xl border border-[color:var(--line)] bg-white/75 p-4 text-left transition hover:-translate-y-0.5 hover:border-[color:var(--accent)]"
              onClick={() => onLoadClaim(claim.claim_id)}
            >
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-semibold text-[color:var(--ink)]">
                    {claim.member_name}
                  </p>
                  <p className="mt-1 text-xs uppercase tracking-[0.16em] text-[color:var(--ink-soft)]">
                    {claim.claim_id}
                  </p>
                </div>
                <Badge tone={decisionTone(claim.decision)}>{claim.decision}</Badge>
              </div>
              <div className="mt-3 flex items-center justify-between text-xs text-[color:var(--ink-muted)]">
                <span>{claim.treatment_date}</span>
                <span>{currency(claim.claim_amount)}</span>
              </div>
            </button>
          ))}
        </div>
      </Card>

      <Card className="space-y-4">
        <div className="flex items-center justify-between gap-3">
          <CardTitle>Manual Review Queue</CardTitle>
          <Badge tone="warning">{reviewQueue.length}</Badge>
        </div>
        <div className="space-y-3">
          {reviewQueue.length ? (
            reviewQueue.map((item) => (
              <div
                key={item.claim_id}
                className="rounded-2xl border border-[color:var(--line)] bg-white/75 p-4"
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="text-sm font-semibold text-[color:var(--ink)]">
                      {item.member_name}
                    </p>
                    <p className="mt-1 text-xs uppercase tracking-[0.16em] text-[color:var(--ink-soft)]">
                      {item.claim_id}
                    </p>
                  </div>
                  <Badge tone="warning">{item.review_status}</Badge>
                </div>
                <p className="mt-3 text-xs leading-5 text-[color:var(--ink-muted)]">
                  {item.notes}
                </p>
                <div className="mt-4 flex flex-wrap gap-2">
                  <Button size="sm" variant="secondary" onClick={() => onLoadClaim(item.claim_id)}>
                    Open
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => onReviewStatus(item.claim_id, 'IN_REVIEW')}>
                    Mark in review
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => onReviewStatus(item.claim_id, 'RESOLVED')}>
                    Resolve queue item
                  </Button>
                </div>
              </div>
            ))
          ) : (
            <EmptyState />
          )}
        </div>
      </Card>
    </div>
  )
}
