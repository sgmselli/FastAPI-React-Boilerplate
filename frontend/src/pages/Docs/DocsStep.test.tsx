import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'

import { API_URL as API } from '../../test/constants'
import { CHECKOUT_URL, withSubscription } from '../../test/handlers'
import { server } from '../../test/setup'
import { renderWithProviders, screen } from '../../test/renderWithProviders'
import { redirectTo } from '../../utils/navigation'
import type { UserResponse } from '../../types/user'
import { DocsStep } from './DocsStep'

vi.mock('../../utils/navigation', () => ({ redirectTo: vi.fn() }))

vi.mock('./steps', () => ({
  docsSteps: [
    { slug: 'first', title: 'First step', subtitle: 'The first subtitle', content: () => <p>First content</p> },
    { slug: 'second', title: 'Second step', subtitle: 'The second subtitle', content: () => <p>Second content</p> },
    { slug: 'third', title: 'Third step', subtitle: 'The third subtitle', content: () => <p>Third content</p> },
    { slug: 'paid', title: 'Paid step', subtitle: 'The paid subtitle', content: () => <p>Paid content</p>, requiresSubscription: true },
  ],
  docsPath: (slug: string) => `/docs/${slug}`,
}))

function renderStep(slug: string) {
  renderWithProviders(
    <Routes>
      <Route path="/docs/:slug" element={<DocsStep />} />
    </Routes>,
    { route: `/docs/${slug}` },
  )
}

describe('DocsStep', () => {
  it('renders the step title, subtitle and content', () => {
    renderStep('second')

    expect(screen.getByRole('heading', { level: 1, name: 'Second step' })).toBeInTheDocument()
    expect(screen.getByText('The second subtitle')).toBeInTheDocument()
    expect(screen.getByText('Second content')).toBeInTheDocument()
  })

  it('sets the page title to the step title', () => {
    renderStep('second')

    expect(document.title).toBe('Second step')
  })

  it('links to the previous and next steps', () => {
    renderStep('second')

    expect(screen.getByRole('link', { name: 'Previous' })).toHaveAttribute('href', '/docs/first')
    expect(screen.getByRole('link', { name: 'Next' })).toHaveAttribute('href', '/docs/third')
  })

  it('has no previous link on the first step', () => {
    renderStep('first')

    expect(screen.queryByRole('link', { name: 'Previous' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Next' })).toHaveAttribute('href', '/docs/second')
  })

  it('has no next link on the last step', () => {
    renderStep('paid')

    expect(screen.getByRole('link', { name: 'Previous' })).toHaveAttribute('href', '/docs/third')
    expect(screen.queryByRole('link', { name: 'Next' })).not.toBeInTheDocument()
  })

  it('shows the not found content for an unknown step', () => {
    renderStep('missing')

    expect(screen.getByText(/couldn't find what you were looking for/i)).toBeInTheDocument()
  })

  describe('a subscribers only step', () => {
    function renderPaidStepAs(user: UserResponse) {
      server.use(http.get(`${API}/user/current`, () => HttpResponse.json(user)))
      renderStep('paid')
    }

    it('is locked for a user without a subscription', async () => {
      renderStep('paid')

      expect(await screen.findByText('This guide is for subscribers')).toBeInTheDocument()
      expect(screen.getByRole('heading', { level: 1, name: 'Paid step' })).toBeInTheDocument()
      expect(screen.queryByText('Paid content')).not.toBeInTheDocument()
    })

    it('sends a locked out user to checkout', async () => {
      renderStep('paid')

      await userEvent.click(await screen.findByRole('button', { name: 'Subscribe button' }))

      expect(redirectTo).toHaveBeenCalledWith(CHECKOUT_URL)
    })

    it('is unlocked for a subscriber', async () => {
      renderPaidStepAs(withSubscription())

      expect(await screen.findByText('Paid content')).toBeInTheDocument()
      expect(screen.queryByText('This guide is for subscribers')).not.toBeInTheDocument()
    })

    it('points a user with a failed payment to Stripe instead of subscribing again', async () => {
      renderPaidStepAs(withSubscription({ status: 'past_due' }))

      expect(await screen.findByText(/Check your email from Stripe/)).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Subscribe button' })).not.toBeInTheDocument()
      expect(screen.queryByText('Paid content')).not.toBeInTheDocument()
    })
  })
})
