import {
  Activity,
  BrainCircuit,
  FileSearch,
  FlaskConical,
  ShieldCheck,
  TimerReset,
} from 'lucide-react'

import { currency, decisionTone } from '../lib/claims'
import { Badge } from './ui/badge'
import { Button } from './ui/button'
import { Card, CardTitle } from './ui/card'

function Metric({ icon, label, value, compact = false }) {
  const Icon = icon

  return (
    <div className="rounded-[24px] border border-[color:var(--line)] bg-white/70 p-4">
      <div className="flex items-center gap-2 text-[color:var(--accent)]">
        <Icon className="size-4" />
        <span className="text-[11px] font-semibold uppercase tracking-[0.2em] text-[color:var(--ink-soft)]">
          {label}
        </span>
      </div>
      <p className={`mt-3 font-["Iowan_Old_Style","Palatino_Linotype",Georgia,serif] text-[color:var(--ink)] ${compact ? 'text-2xl' : 'text-3xl'}`}>
        {value}
      </p>
    </div>
  )
}

function RuleLine({ label, value }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-2xl border border-[color:var(--line)] bg-white/65 px-4 py-3">
      <span className="text-sm text-[color:var(--ink-muted)]">{label}</span>
      <span className="font-semibold text-[color:var(--ink)]">{value}</span>
    </div>
  )
}

export function HeroSection({
  policy,
  reviewQueue,
  fixtureResults,
  fixtureLoading,
  onRunFixtures,
}) {
  const passed = fixtureResults.filter((item) => item.passed).length
  const failed = fixtureResults.length - passed

  return (
    <section className="grid gap-5 xl:grid-cols-[1.4fr_0.9fr]">
      <Card className="overflow-hidden">
        <div className="grid gap-6 lg:grid-cols-[1.35fr_0.95fr]">
          <div className="space-y-5">
            <Badge tone="accent">OPD Claim Adjudication Agent</Badge>
            <div className="space-y-3">
              <h1 className='max-w-3xl font-["Iowan_Old_Style","Palatino_Linotype",Georgia,serif] text-4xl leading-tight text-[color:var(--ink)] md:text-6xl'>
                Claims intake, extraction, and adjudication in one ops view.
              </h1>
              <p className="max-w-2xl text-sm leading-7 text-[color:var(--ink-muted)] md:text-base">
                Upload OPD documents, normalize them through an OpenAI-compatible
                backend, and inspect deterministic policy decisions with traceable
                rule hits.
              </p>
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              <Metric
                icon={ShieldCheck}
                label="Annual limit"
                value={currency(policy?.annual_limit || 0)}
              />
              <Metric
                icon={BrainCircuit}
                label="Per claim"
                value={currency(policy?.per_claim_limit || 0)}
              />
              <Metric
                icon={TimerReset}
                label="Review queue"
                value={String(reviewQueue.length).padStart(2, '0')}
              />
            </div>
          </div>
          <div className="rounded-[26px] border border-[color:var(--line)] bg-[color:var(--panel-strong)] p-5">
            <div className="mb-5 flex items-start justify-between gap-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.24em] text-[color:var(--ink-soft)]">
                  Policy highlights
                </p>
                <p className="mt-2 text-sm leading-6 text-[color:var(--ink-muted)]">
                  {policy?.policy_name || 'Loading policy details...'}
                </p>
              </div>
              <Activity className="mt-1 size-5 text-[color:var(--accent)]" />
            </div>
            <div className="space-y-3">
              <RuleLine
                label="Cashless hospitals"
                value={String(policy?.network_hospitals?.length || 0)}
              />
              <RuleLine
                label="Submission window"
                value={`${policy?.claim_requirements?.submission_timeline_days || 0} days`}
              />
              <RuleLine
                label="Minimum claim"
                value={currency(policy?.claim_requirements?.minimum_claim_amount || 0)}
              />
            </div>
          </div>
        </div>
      </Card>

      <Card className="space-y-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <CardTitle>Fixture Suite</CardTitle>
            <p className="mt-2 text-sm text-[color:var(--ink-muted)]">
              Run the provided Plum cases against the live adjudicator.
            </p>
          </div>
          <FlaskConical className="size-5 text-[color:var(--accent)]" />
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          <Metric icon={ShieldCheck} label="Passed" value={String(passed)} compact />
          <Metric icon={FileSearch} label="Failed" value={String(failed)} compact />
          <Metric icon={BrainCircuit} label="Total" value={String(fixtureResults.length)} compact />
        </div>
        <Button onClick={onRunFixtures} disabled={fixtureLoading}>
          {fixtureLoading ? 'Running fixtures...' : 'Run Fixture Evaluation'}
        </Button>
        <div className="space-y-2">
          {fixtureResults.slice(0, 4).map((result) => (
            <div
              key={result.case_id}
              className="rounded-2xl border border-[color:var(--line)] bg-white/70 px-4 py-3"
            >
              <div className="flex items-center justify-between gap-3">
                <p className="text-sm font-semibold text-[color:var(--ink)]">
                  {result.case_id}
                </p>
                <Badge tone={result.passed ? 'success' : decisionTone(result.actual_decision)}>
                  {result.actual_decision}
                </Badge>
              </div>
              <p className="mt-1 text-xs leading-5 text-[color:var(--ink-muted)]">
                {result.case_name}
              </p>
            </div>
          ))}
        </div>
      </Card>
    </section>
  )
}
