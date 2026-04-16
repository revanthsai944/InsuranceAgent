import { atom } from 'jotai'

export const apiBaseAtom = atom(
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
)

export const policyAtom = atom(null)
export const claimsAtom = atom([])
export const reviewQueueAtom = atom([])
export const activeClaimAtom = atom(null)
export const fixtureResultsAtom = atom([])
export const uploadStateAtom = atom({
  loading: false,
  error: '',
})
export const filtersAtom = atom({
  search: '',
  decision: 'ALL',
})
