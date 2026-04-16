import { startTransition, useDeferredValue, useEffect, useState } from 'react'
import { useAtom } from 'jotai'

import { ClaimIntakeCard } from './components/ClaimIntakeCard'
import { DecisionDetailCard } from './components/DecisionDetailCard'
import { HeroSection } from './components/HeroSection'
import { OperationsRail } from './components/OperationsRail'
import {
  activeClaimAtom,
  apiBaseAtom,
  claimsAtom,
  filtersAtom,
  fixtureResultsAtom,
  policyAtom,
  reviewQueueAtom,
  uploadStateAtom,
} from './state/claims'

const emptyForm = {
  member_id: '',
  member_name: '',
  member_join_date: '',
  treatment_date: '',
  claim_amount: '',
  hospital: '',
  cashless_request: false,
  previous_claims_same_day: 0,
  pre_authorized: false,
}

async function readErrorMessage(response) {
  const contentType = response.headers.get('content-type') || ''

  if (contentType.includes('application/json')) {
    const payload = await response.json().catch(() => null)
    if (typeof payload?.detail === 'string' && payload.detail) {
      return payload.detail
    }
    if (typeof payload?.message === 'string' && payload.message) {
      return payload.message
    }
    if (payload) {
      return JSON.stringify(payload)
    }
  }

  return (await response.text()) || 'Request failed'
}

function App() {
  const [apiBase] = useAtom(apiBaseAtom)
  const [policy, setPolicy] = useAtom(policyAtom)
  const [claims, setClaims] = useAtom(claimsAtom)
  const [reviewQueue, setReviewQueue] = useAtom(reviewQueueAtom)
  const [activeClaim, setActiveClaim] = useAtom(activeClaimAtom)
  const [fixtureResults, setFixtureResults] = useAtom(fixtureResultsAtom)
  const [uploadState, setUploadState] = useAtom(uploadStateAtom)
  const [filters, setFilters] = useAtom(filtersAtom)
  const [form, setForm] = useState(emptyForm)
  const [files, setFiles] = useState([])
  const [fixtureLoading, setFixtureLoading] = useState(false)
  const [boardError, setBoardError] = useState('')

  const deferredSearch = useDeferredValue(filters.search)

  useEffect(() => {
    let active = true

    async function loadPolicyEffect() {
      try {
        const response = await fetch(`${apiBase}/api/policy`)
        if (!response.ok) {
          throw new Error(await readErrorMessage(response))
        }
        const data = await response.json()
        if (active) {
          startTransition(() => setPolicy(data))
        }
      } catch (error) {
        if (active) {
          setBoardError(error.message)
        }
      }
    }

    void loadPolicyEffect()
    return () => {
      active = false
    }
  }, [apiBase, setPolicy])

  useEffect(() => {
    let active = true

    async function refreshBoardEffect() {
      try {
        const query = new URLSearchParams()
        if (deferredSearch) query.set('search', deferredSearch)
        if (filters.decision !== 'ALL') query.set('decision', filters.decision)

        const [claimsResponse, reviewResponse] = await Promise.all([
          fetch(`${apiBase}/api/claims?${query.toString()}`),
          fetch(`${apiBase}/api/review-queue`),
        ])

        if (!claimsResponse.ok) {
          throw new Error(await readErrorMessage(claimsResponse))
        }
        if (!reviewResponse.ok) {
          throw new Error(await readErrorMessage(reviewResponse))
        }

        const [claimsData, reviewData] = await Promise.all([
          claimsResponse.json(),
          reviewResponse.json(),
        ])

        if (active) {
          startTransition(() => {
            setClaims(claimsData)
            setReviewQueue(reviewData)
          })
        }
      } catch (error) {
        if (active) {
          setBoardError(error.message)
        }
      }
    }

    void refreshBoardEffect()
    return () => {
      active = false
    }
  }, [apiBase, deferredSearch, filters.decision, setClaims, setReviewQueue])

  async function fetchJson(path, options = {}) {
    const response = await fetch(`${apiBase}${path}`, options)
    if (!response.ok) {
      throw new Error(await readErrorMessage(response))
    }
    return response.json()
  }

  async function refreshBoard() {
    try {
      const query = new URLSearchParams()
      if (deferredSearch) query.set('search', deferredSearch)
      if (filters.decision !== 'ALL') query.set('decision', filters.decision)

      const [claimsData, reviewData] = await Promise.all([
        fetchJson(`/api/claims?${query.toString()}`),
        fetchJson('/api/review-queue'),
      ])

      startTransition(() => {
        setClaims(claimsData)
        setReviewQueue(reviewData)
      })
    } catch (error) {
      setBoardError(error.message)
    }
  }

  async function loadClaim(claimId) {
    try {
      const data = await fetchJson(`/api/claims/${claimId}`)
      startTransition(() => setActiveClaim(data))
    } catch (error) {
      setBoardError(error.message)
    }
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setUploadState({ loading: true, error: '' })

    const payload = {
      ...form,
      previous_claims_same_day: Number(form.previous_claims_same_day || 0),
      claim_amount: form.claim_amount ? Number(form.claim_amount) : null,
      member_join_date: form.member_join_date || null,
      hospital: form.hospital || null,
      treatment_date: form.treatment_date,
    }

    const formData = new FormData()
    formData.append('metadata', JSON.stringify(payload))
    files.forEach((file) => formData.append('files', file))

    try {
      const detail = await fetchJson('/api/claims', {
        method: 'POST',
        body: formData,
      })
      startTransition(() => {
        setActiveClaim(detail)
        setForm(emptyForm)
        setFiles([])
      })
      await refreshBoard()
      setUploadState({ loading: false, error: '' })
    } catch (error) {
      setUploadState({ loading: false, error: error.message })
    }
  }

  async function handleRunFixtures() {
    setFixtureLoading(true)
    try {
      const data = await fetchJson('/api/test-cases/run', { method: 'POST' })
      startTransition(() => setFixtureResults(data.results))
    } catch (error) {
      setBoardError(error.message)
    } finally {
      setFixtureLoading(false)
    }
  }

  async function handleReviewStatus(claimId, reviewStatus) {
    try {
      const detail = await fetchJson(`/api/claims/${claimId}/review-status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ review_status: reviewStatus }),
      })
      startTransition(() => setActiveClaim(detail))
      await refreshBoard()
    } catch (error) {
      setBoardError(error.message)
    }
  }

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-[1580px] flex-col gap-6 px-4 py-6 md:px-6 xl:px-8">
      <HeroSection
        policy={policy}
        reviewQueue={reviewQueue}
        fixtureResults={fixtureResults}
        fixtureLoading={fixtureLoading}
        onRunFixtures={handleRunFixtures}
      />

      {boardError ? (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {boardError}
        </div>
      ) : null}

      <section className="grid gap-6 xl:grid-cols-[1.06fr_1.14fr_0.94fr]">
        <ClaimIntakeCard
          claimCount={claims.length}
          form={form}
          files={files}
          uploadState={uploadState}
          onChange={(field) => (event) =>
            setForm((current) => ({ ...current, [field]: event.target.value }))
          }
          onToggle={(field) => () =>
            setForm((current) => ({ ...current, [field]: !current[field] }))
          }
          onFilesChange={(event) => setFiles(Array.from(event.target.files || []))}
          onSubmit={handleSubmit}
        />
        <DecisionDetailCard activeClaim={activeClaim} />
        <OperationsRail
          claims={claims}
          filters={filters}
          onFilterChange={(field, value) =>
            setFilters((current) => ({ ...current, [field]: value }))
          }
          onLoadClaim={loadClaim}
          reviewQueue={reviewQueue}
          onReviewStatus={handleReviewStatus}
        />
      </section>
    </main>
  )
}

export default App
