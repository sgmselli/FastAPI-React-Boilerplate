import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'

import { API_URL as API } from '../../test/constants'
import { CHECKOUT_URL, withSubscription } from '../../test/handlers'
import { server } from '../../test/setup'
import { renderWithProviders, screen, within } from '../../test/renderWithProviders'
import { redirectTo } from '../../utils/navigation'
import type { UserResponse } from '../../types/user'
import { Membership } from './Membership'

vi.mock('../../utils/navigation', () => ({ redirectTo: vi.fn() }))

function renderAs(user?: UserResponse) {
  if (user) server.use(http.get(`${API}/user/current`, () => HttpResponse.json(user)))
  renderWithProviders(<Membership />)
}

describe('Membership', () => {
  it('is its own page', async () => {
    renderAs()

    expect(screen.getByRole('heading', { level: 1, name: 'Membership' })).toBeInTheDocument()
    expect(document.title).toBe('Membership')
  })

  beforeEach(() => vi.mocked(redirectTo).mockClear())

  it('offers a subscription when there is none', async () => {
    renderAs()

    expect(await screen.findByText("You're not subscribed.")).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Subscribe button' })).toHaveTextContent('Subscribe for £9.99/month')
  })

  it('sends the user to checkout', async () => {
    renderAs()

    await userEvent.click(await screen.findByRole('button', { name: 'Subscribe button' }))

    expect(redirectTo).toHaveBeenCalledWith(CHECKOUT_URL)
  })

  it('shows the error and re-enables the button when checkout fails', async () => {
    server.use(
      http.post(`${API}/billing/checkout-session`, () =>
        HttpResponse.json({ detail: "We couldn't reach our payment provider. Please try again." }, { status: 502 }),
      ),
    )
    renderAs()

    await userEvent.click(await screen.findByRole('button', { name: 'Subscribe button' }))

    expect(await screen.findByText("We couldn't reach our payment provider. Please try again.")).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Subscribe button' })).toBeEnabled()
    expect(redirectTo).not.toHaveBeenCalled()
  })

  it('offers a new subscription once the old one has ended', async () => {
    renderAs(withSubscription({ status: 'canceled' }))

    expect(await screen.findByRole('button', { name: 'Subscribe button' })).toBeInTheDocument()
  })

  it('shows an active subscription and its renewal date', async () => {
    renderAs(withSubscription())

    expect(await screen.findByText('17 February 2030')).toBeInTheDocument()
    expect(screen.getByText('Renews on')).toBeInTheDocument()
    expect(screen.getByText('17 March 2030')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Subscribe button' })).not.toBeInTheDocument()
  })

  it('shows when a cancelled subscription ends', async () => {
    renderAs(withSubscription({ cancels_at: '2030-03-01T00:00:00Z' }))

    expect(await screen.findByText('Ends on')).toBeInTheDocument()
    expect(screen.getByText('1 March 2030')).toBeInTheDocument()
    expect(screen.queryByText('Renews on')).not.toBeInTheDocument()
  })

  it('cancels after confirming, keeping access until the period ends', async () => {
    renderAs(withSubscription())

    await userEvent.click(await screen.findByRole('button', { name: 'Cancel subscription button' }))
    const dialog = screen.getByRole('dialog', { name: 'Cancel your subscription?' })
    expect(within(dialog).getByText(/keep access until 17 March 2030/)).toBeInTheDocument()

    await userEvent.click(within(dialog).getByRole('button', { name: 'Confirm cancel subscription button' }))

    expect(await screen.findByText('Ends on')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByText('Your subscription has been cancelled.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Resume subscription button' })).toBeInTheDocument()
  })

  it('keeps the subscription when the dialog is dismissed', async () => {
    let cancelled = false
    server.use(http.post(`${API}/billing/cancel`, () => {
      cancelled = true
      return HttpResponse.json(withSubscription({ cancels_at: '2030-03-17T00:00:00Z' }))
    }))
    renderAs(withSubscription())

    await userEvent.click(await screen.findByRole('button', { name: 'Cancel subscription button' }))
    await userEvent.click(screen.getByRole('button', { name: 'Keep subscription button' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(cancelled).toBe(false)
    expect(screen.getByText('Renews on')).toBeInTheDocument()
  })

  it('shows the error in the dialog when cancelling fails', async () => {
    server.use(http.post(`${API}/billing/cancel`, () =>
      HttpResponse.json({ detail: "We couldn't reach our payment provider. Please try again." }, { status: 502 }),
    ))
    renderAs(withSubscription())

    await userEvent.click(await screen.findByRole('button', { name: 'Cancel subscription button' }))
    await userEvent.click(screen.getByRole('button', { name: 'Confirm cancel subscription button' }))

    const dialog = screen.getByRole('dialog', { name: 'Cancel your subscription?' })
    expect(await within(dialog).findByText("We couldn't reach our payment provider. Please try again.")).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Confirm cancel subscription button' })).toBeEnabled()
  })

  it('resumes a cancelled subscription', async () => {
    renderAs(withSubscription({ cancels_at: '2030-03-17T00:00:00Z' }))

    await userEvent.click(await screen.findByRole('button', { name: 'Resume subscription button' }))

    expect(await screen.findByText('Renews on')).toBeInTheDocument()
    expect(screen.getByText('Your subscription will renew as normal.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Cancel subscription button' })).toBeInTheDocument()
  })

  it('points a user with a failed payment to Stripe', async () => {
    renderAs(withSubscription({ status: 'past_due' }))

    expect(await screen.findByText(/Check your email from Stripe/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Subscribe button' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancel subscription button' })).not.toBeInTheDocument()
  })
})
