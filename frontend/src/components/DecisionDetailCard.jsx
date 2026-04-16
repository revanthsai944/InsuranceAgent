import { Badge } from './ui/badge'
import { Card, CardTitle } from './ui/card'
import { currency, decisionTone, formatDeductions, traceTone } from '../lib/claims'

function Metric({ label, value }) {
  return (
    <div className="rounded-[24px] border border-[color:var(--line)] bg-white/70 p-4">
      <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-[color:var(--ink-soft)]">
        {label}
      </p>
      <p className='mt-3 font-["Iowan_Old_Style","Palatino_Linotype",Georgia,serif] text-2xl text-[color:var(--ink)]'>
        {value}
      </p>
    </div>
  )
}

function DetailBlock({ title, children }) {
  return (
    <div className="rounded-[26px] border border-[color:var(--line)] bg-white/70 p-4">
      <p className="text-xs font-semibold uppercase tracking-[0.2em] text-[color:var(--ink-soft)]">
        {title}
      </p>
      <div className="mt-3 space-y-3">{children}</div>
    </div>
  )
}

function KeyValue({ label, value }) {
  return (
    <div>
      <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[color:var(--ink-soft)]">
        {label}
      </p>
      <p className="mt-1 text-sm leading-6 text-[color:var(--ink-muted)]">
        {value || 'Not available'}
      </p>
    </div>
  )
}

function EmptyState() {
  return (
    <div className="rounded-[24px] border border-dashed border-[color:var(--line-strong)] bg-white/45 px-6 py-10 text-center">
      <p className='font-["Iowan_Old_Style","Palatino_Linotype",Georgia,serif] text-2xl text-[color:var(--ink)]'>
        No claim selected
      </p>
      <p className="mt-3 text-sm leading-6 text-[color:var(--ink-muted)]">
        Submit a new claim or choose one from the history rail to inspect the
        adjudication payload.
      </p>
    </div>
  )
}

export function DecisionDetailCard({ activeClaim }) {
  return (
    <Card className="space-y-5">
      <div className="flex items-center justify-between gap-3">
        <div>
          <CardTitle>Decision Detail</CardTitle>
          <p className="mt-2 text-sm text-[color:var(--ink-muted)]">
            Inspect extraction fields, rule traces, and payout rationale.
          </p>
        </div>
        {activeClaim ? (
          <Badge tone={decisionTone(activeClaim.decision)}>
            {activeClaim.decision}
          </Badge>
        ) : null}
      </div>

      {activeClaim ? (
        <div className="space-y-5">
          <div className="grid gap-3 md:grid-cols-3">
            <Metric label="Claimed" value={currency(activeClaim.claim_amount)} />
            <Metric label="Approved" value={currency(activeClaim.approved_amount)} />
            <Metric
              label="Confidence"
              value={`${Math.round(activeClaim.confidence_score * 100)}%`}
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <DetailBlock title="Decision notes">
              <p className="text-sm leading-6 text-[color:var(--ink-muted)]">
                {activeClaim.decision_payload.notes}
              </p>
            </DetailBlock>
            <DetailBlock title="Next steps">
              <p className="text-sm leading-6 text-[color:var(--ink-muted)]">
                {activeClaim.decision_payload.next_steps}
              </p>
            </DetailBlock>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <DetailBlock title="Structured extraction">
              <KeyValue label="Diagnosis" value={activeClaim.extracted_data.diagnosis} />
              <KeyValue label="Doctor" value={activeClaim.extracted_data.doctor_name} />
              <KeyValue label="Reg no." value={activeClaim.extracted_data.doctor_reg} />
              <KeyValue
                label="Medicines"
                value={activeClaim.extracted_data.medicines_prescribed.join(', ')}
              />
              <KeyValue
                label="Tests"
                value={activeClaim.extracted_data.tests_prescribed.join(', ')}
              />
            </DetailBlock>
            <DetailBlock title="Decision payload">
              <KeyValue
                label="Rejection reasons"
                value={activeClaim.decision_payload.rejection_reasons.join(', ')}
              />
              <KeyValue
                label="Rejected items"
                value={activeClaim.decision_payload.rejected_items.join(', ')}
              />
              <KeyValue label="Flags" value={activeClaim.decision_payload.flags.join(', ')} />
              <KeyValue
                label="Deductions"
                value={formatDeductions(activeClaim.decision_payload.deductions)}
              />
            </DetailBlock>
          </div>

          <DetailBlock title="Documents">
            <div className="grid gap-3">
              {activeClaim.documents.map((document) => (
                <div
                  key={`${document.filename}-${document.id || 'new'}`}
                  className="rounded-2xl border border-[color:var(--line)] bg-white/80 p-4"
                >
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-sm font-semibold text-[color:var(--ink)]">
                      {document.filename}
                    </p>
                    <Badge tone="neutral">{document.document_type}</Badge>
                  </div>
                  <p className="mt-2 line-clamp-5 whitespace-pre-wrap text-xs leading-5 text-[color:var(--ink-muted)]">
                    {document.extracted_text || 'No text extracted.'}
                  </p>
                </div>
              ))}
            </div>
          </DetailBlock>

          <DetailBlock title="Rule trace">
            <div className="space-y-3">
              {activeClaim.decision_payload.trace.map((item, index) => (
                <div
                  key={`${item.stage}-${index}`}
                  className="rounded-2xl border border-[color:var(--line)] bg-white/70 px-4 py-3"
                >
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-sm font-semibold capitalize text-[color:var(--ink)]">
                      {item.stage.replace('_', ' ')}
                    </p>
                    <Badge tone={traceTone(item.status)}>{item.status}</Badge>
                  </div>
                  <p className="mt-2 text-xs leading-5 text-[color:var(--ink-muted)]">
                    {item.message}
                  </p>
                </div>
              ))}
            </div>
          </DetailBlock>
        </div>
      ) : (
        <EmptyState />
      )}
    </Card>
  )
}
