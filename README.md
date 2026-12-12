# Typescript (React) + Python (FastAPI) Boilerplate

A boilerplate for a FastAPI backend (with Celery + Redis) and a React/TypeScript frontend, deployed via Docker Compose (backend) and Netlify (frontend).

## Documentation

- [Features](documentation/features.md) — what the boilerplate gives you out of the box
- [Tech Stack](documentation/tech-stack.md) — what the project is built with and why the pieces fit together
- [Local Setup](documentation/local-setup.md) — running the app locally via Docker Compose
- [Automated Testing](documentation/automated-testing.md) — unit, integration, and E2E testing strategy for backend and frontend
- [Database Migrations](documentation/database-migrations.md) — creating and applying Alembic migrations as models change
- [Google OAuth](documentation/google-oauth.md) — creating credentials and configuring sign-in with Google
- [Google Analytics](documentation/google-analytics.md) — creating a GA4 property and enabling the tag
- [Email Delivery](documentation/email.md) — sending transactional email via Brevo and Celery
- [File Storage](documentation/file-storage.md) — uploading, serving and deleting objects in S3-compatible storage
- [Stripe Payments](documentation/stripe.md) — subscriptions with Stripe Checkout, webhooks and in-app cancellation
- [Deployment](documentation/deployment/index.md) — the infrastructure behind the app and how to deploy it end to end
- [Monitoring](documentation/monitoring/index.md) — logging and monitoring that covers the project + set up