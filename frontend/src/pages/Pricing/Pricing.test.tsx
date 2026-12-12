import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'

import { API_URL as API } from '../../test/constants'
import { CHECKOUT_URL, withSubscription } from '../../test/handlers'
import { server } from '../../test/setup'
import { renderWithProviders, screen, within } from '../../test/renderWithProviders'
import { redirectTo } from '../../utils/navigation'
import type { UserResponse } from '../../types/user'
import { Pricing } from './Pricing'

vi.mock('../../utils/navigation', () => ({ redirectTo: vi.fn() }))

const freePlan = () => within(screen.getByRole('region', { name: 'Free plan' }))
const premiumPlan = () => within(screen.getByRole('region', { name: 'Premium plan' }))

function renderAs(user: UserResponse | null) {
  if (user) {
    server.use(http.get(`${API}/user/current`, () => HttpResponse.json(user)))
  } else {
    server.use(
      http.get(`${API}/user/current`, () => new HttpResponse(null, { status: 401 })),
      http.post(`${API}/auth/refresh`, () => new HttpResponse(null, { status: 401 })),
    )
  }
  renderWithProviders(<Pricing />)
}

describe('Pricing', () => {
  beforeEach(() => vi.mocked(redirectTo).mockClear())

  it('shows both prices, with the full premium price crossed out', () => {
    renderAs(null)

    expect(freePlan().getByText('Free')).toBeInTheDocument()
    expect(premiumPlan().getByText('£9.99')).toBeInTheDocument()
    expect(premiumPlan().getByLabelText('Was £15')).toHaveTextContent('£15')
  })

  it('only includes the Stripe guide in premium', () => {
    renderAs(null)

    expect(freePlan().getByText('Stripe payments guide').closest('li')).toContainElement(freePlan().getByLabelText('Not included'))
    expect(premiumPlan().queryByLabelText('Not included')).not.toBeInTheDocument()
  })

  it('sends a signed out visitor to sign up from either plan', async () => {
    renderAs(null)

    expect(await freePlan().findByRole('link', { name: 'Get started' })).toHaveAttribute('href', '/register')
    expect(premiumPlan().getByRole('link', { name: 'Get premium' })).toHaveAttribute('href', '/register')
  })

  it('marks free as the current plan and offers an upgrade', async () => {
    renderAs(withSubscription({ status: 'canceled' }))

    expect(await freePlan().findByRole('button', { name: 'Current plan' })).toBeDisabled()
    await userEvent.click(premiumPlan().getByRole('button', { name: 'Upgrade plan' }))

    expect(redirectTo).toHaveBeenCalledWith(CHECKOUT_URL)
  })

  it('shows both plans as subscribed for a subscriber', async () => {
    renderAs(withSubscription())

    expect(await freePlan().findByRole('button', { name: 'Subscribed' })).toBeDisabled()
    expect(premiumPlan().getByRole('button', { name: 'Subscribed' })).toBeDisabled()
  })

  it('shows a failed payment as overdue instead of offering checkout', async () => {
    renderAs(withSubscription({ status: 'past_due' }))

    expect(await premiumPlan().findByRole('button', { name: 'Payment overdue' })).toBeDisabled()
    expect(premiumPlan().queryByRole('button', { name: 'Upgrade plan' })).not.toBeInTheDocument()
  })
})
