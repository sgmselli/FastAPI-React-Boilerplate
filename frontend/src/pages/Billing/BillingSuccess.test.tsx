import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { API_URL as API } from '../../test/constants'
import { testUser, withSubscription } from '../../test/handlers'
import { server } from '../../test/setup'
import { act, renderWithProviders, screen } from '../../test/renderWithProviders'
import { BillingSuccess } from './BillingSuccess'

// Answers unsubscribed until the given call, as if the webhook landed then
function subscribedFromCall(call: number) {
  let calls = 0
  server.use(
    http.get(`${API}/user/current`, () => {
      calls++
      return HttpResponse.json(calls >= call ? withSubscription() : testUser)
    }),
  )
}

describe('BillingSuccess', () => {
  beforeEach(() => vi.useFakeTimers({ shouldAdvanceTime: true }))
  afterEach(() => vi.useRealTimers())

  it('confirms straight away when the subscription is already synced', async () => {
    subscribedFromCall(1)
    renderWithProviders(<BillingSuccess />)

    expect(await screen.findByRole('heading', { name: "You're subscribed" })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Read the Stripe payments guide' })).toHaveAttribute('href', '/docs/stripe-payments')
  })

  it('waits for the webhook before confirming', async () => {
    subscribedFromCall(4)
    renderWithProviders(<BillingSuccess />)

    expect(await screen.findByRole('heading', { name: 'Confirming your subscription' })).toBeInTheDocument()

    await act(() => vi.advanceTimersByTimeAsync(5000))

    expect(await screen.findByRole('heading', { name: "You're subscribed" })).toBeInTheDocument()
  })

  it('gives up after a while and says what to do', async () => {
    subscribedFromCall(Infinity)
    renderWithProviders(<BillingSuccess />)

    await act(() => vi.advanceTimersByTimeAsync(20000))

    expect(await screen.findByRole('heading', { name: 'Still confirming your subscription' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Membership' })).toHaveAttribute('href', '/membership')
  })
})
