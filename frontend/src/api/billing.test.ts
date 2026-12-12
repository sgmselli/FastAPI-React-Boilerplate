import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { API_URL as API } from '../test/constants'
import { CHECKOUT_URL } from '../test/handlers'
import { server } from '../test/setup'
import { cancelSubscription, createCheckoutSession, resumeSubscription } from './billing'

describe('createCheckoutSession', () => {
  it('returns the checkout URL', async () => {
    expect(await createCheckoutSession()).toBe(CHECKOUT_URL)
  })

  it('rejects when the user is already subscribed', async () => {
    server.use(
      http.post(`${API}/billing/checkout-session`, () =>
        HttpResponse.json({ detail: 'You already have a subscription.' }, { status: 409 }),
      ),
    )

    await expect(createCheckoutSession()).rejects.toThrow()
  })
})

describe('cancelSubscription', () => {
  it('returns the user with the cancellation scheduled', async () => {
    const user = await cancelSubscription()
    expect(user.subscription?.cancels_at).toBe('2030-03-17T00:00:00Z')
  })
})

describe('resumeSubscription', () => {
  it('returns the user with no cancellation scheduled', async () => {
    const user = await resumeSubscription()
    expect(user.subscription?.cancels_at).toBeNull()
  })
})
