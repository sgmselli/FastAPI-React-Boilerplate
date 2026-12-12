# Local Setup

Everything — `reverse_proxy`, `frontend`, `backend`, `worker`, `db`, `redis` — runs via Docker Compose, as defined in [`compose/docker-compose.yml`](../compose/docker-compose.yml).

## 1. Create your `.env`

```bash
cd backend
cp .example.env .env
```

Fill in the values. The database and Redis values must match the `db`/`redis` service names in `docker-compose.yml` — not `localhost` — since containers reach each other over Docker's internal network by service name:

```
APP_ENV=DEVELOPMENT
DATABASE_NAME=boilerplatedb
DATABASE_USER=dbadmin
DATABASE_PASSWORD=password
DATABASE_HOST=db
REDIS_HOST=redis
REDIS_PORT=6379
REDIS_DB=0
```

Fill in the remaining keys (JWT secrets, Google OAuth, bucket, Brevo) with whatever values you're using — none of them need to be real to boot the app locally, but auth/email/upload flows won't work without them.

`OTP_SECRET_KEY` is the one to set even for a quick local run: registration hashes its verification code with it, so without it every sign up fails with a 500. Any random string works locally.

> **`.env` is baked into the image, not mounted.** The Dockerfile does `COPY . .` at build time, so editing `.env` after the image is built has no effect until you rebuild.

## 2. Start everything

```bash
docker compose -f compose/docker-compose.yml up --build
```

No `psql` step needed here — the official `postgres` image auto-creates the `boilerplatedb` database and `dbadmin` role itself from the `POSTGRES_DB`/`POSTGRES_USER` values already set in `docker-compose.yml`'s `db` service.

- **App: [http://localhost:3000](http://localhost:3000)** — the Vite dev server. It proxies `/api/*` to the reverse proxy on port 80, which routes it to the backend.
- Backend directly: [http://localhost:8000](http://localhost:8000) (docs at `/docs`)

## 3. Payments (optional)

Subscriptions need Stripe test keys in `.env` and the Stripe CLI forwarding webhooks to the backend. Leave this running alongside the stack:

```bash
stripe listen \
  --events customer.subscription.created,customer.subscription.updated,customer.subscription.deleted \
  --forward-to localhost:8000/api/v1/billing/webhook
```

Its `whsec_...` secret is `STRIPE_WEBHOOK_SECRET`. Full setup is in [Stripe Payments](stripe.md).

---

Setting up a test database and running the test suite is covered separately in [Automated Testing](automated-testing.md).