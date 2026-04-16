import { Badge } from './ui/badge'
import { Button } from './ui/button'
import { Card, CardTitle } from './ui/card'
import { Input } from './ui/input'

function Field({ label, hint, children }) {
  return (
    <label className="space-y-2">
      <span className="text-xs font-semibold uppercase tracking-[0.18em] text-[color:var(--ink-soft)]">
        {label}
      </span>
      {children}
      {hint ? (
        <span className="block text-xs leading-5 text-[color:var(--ink-soft)]">
          {hint}
        </span>
      ) : null}
    </label>
  )
}

function Toggle({ checked, label, onChange }) {
  return (
    <button
      type="button"
      onClick={onChange}
      className={`flex items-center justify-between rounded-2xl border px-4 py-3 text-left transition ${
        checked
          ? 'border-[color:var(--accent)] bg-[color:var(--accent-faint)]'
          : 'border-[color:var(--line)] bg-white/75'
      }`}
    >
      <span className="text-sm font-medium text-[color:var(--ink)]">{label}</span>
      <span
        className={`h-3 w-3 rounded-full ${
          checked ? 'bg-[color:var(--accent)]' : 'bg-[color:var(--line-strong)]'
        }`}
      />
    </button>
  )
}

export function ClaimIntakeCard({
  claimCount,
  form,
  files,
  uploadState,
  onChange,
  onToggle,
  onFilesChange,
  onSubmit,
}) {
  return (
    <Card className="space-y-5">
      <div className="flex items-center justify-between gap-3">
        <div>
          <CardTitle>Claim Intake</CardTitle>
          <p className="mt-2 text-sm text-[color:var(--ink-muted)]">
            Submit metadata and multiple documents for one adjudication run.
          </p>
        </div>
        <Badge tone="neutral">{claimCount} claims</Badge>
      </div>

      <form className="space-y-4" onSubmit={onSubmit}>
        <div className="rounded-2xl border border-[color:var(--line)] bg-white/65 px-4 py-3 text-sm text-[color:var(--ink-muted)]">
          Use the date picker for join and treatment dates. Sample documents now use
          ISO dates like <code className="rounded bg-[color:var(--panel-strong)] px-1.5 py-0.5 text-xs text-[color:var(--ink)]">2024-11-01</code> to avoid locale ambiguity.
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <Field label="Member ID">
            <Input required value={form.member_id} onChange={onChange('member_id')} />
          </Field>
          <Field label="Member name">
            <Input required value={form.member_name} onChange={onChange('member_name')} />
          </Field>
          <Field label="Join date" hint="Stored as YYYY-MM-DD">
            <Input type="date" value={form.member_join_date} onChange={onChange('member_join_date')} />
          </Field>
          <Field label="Treatment date" hint="Must match the dates inside uploaded documents">
            <Input required type="date" value={form.treatment_date} onChange={onChange('treatment_date')} />
          </Field>
          <Field label="Claim amount">
            <Input type="number" min="0" step="0.01" value={form.claim_amount} onChange={onChange('claim_amount')} />
          </Field>
          <Field label="Hospital">
            <Input value={form.hospital} onChange={onChange('hospital')} />
          </Field>
          <Field label="Same-day prior claims">
            <Input type="number" min="0" value={form.previous_claims_same_day} onChange={onChange('previous_claims_same_day')} />
          </Field>
          <Field label="Upload documents">
            <Input type="file" multiple onChange={onFilesChange} />
          </Field>
        </div>

        <div className="grid gap-3 md:grid-cols-2">
          <Toggle checked={form.cashless_request} label="Cashless request" onChange={onToggle('cashless_request')} />
          <Toggle checked={form.pre_authorized} label="Pre-authorized" onChange={onToggle('pre_authorized')} />
        </div>

        {uploadState.error ? (
          <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {uploadState.error}
          </div>
        ) : null}

        <div className="flex items-center justify-between gap-4">
          <p className="text-xs uppercase tracking-[0.2em] text-[color:var(--ink-soft)]">
            {files.length} file(s) attached
          </p>
          <Button type="submit" disabled={uploadState.loading}>
            {uploadState.loading ? 'Adjudicating...' : 'Submit Claim'}
          </Button>
        </div>
      </form>
    </Card>
  )
}
