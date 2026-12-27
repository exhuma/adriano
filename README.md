# adriano

<p align="center">
  <img src="https://exhuma.github.io/adriano/_static/identity/adriano.png"
       alt="Adriano: a figure holding a shield" width="480">
</p>

[![docs](https://github.com/exhuma/adriano/actions/workflows/docs.yml/badge.svg)](https://github.com/exhuma/adriano/actions/workflows/docs.yml)

Adriano is a governance catalog for architecture decision records
(ADRs). It indexes ADRs from pluggable sources (currently GitLab and
the filesystem), tells published decisions from candidates, enforces a
reviewer approval workflow, and tracks errata. The backend is FastAPI
on PostgreSQL; the frontend is Vue 3 and Vuetify.

**Documentation: <https://exhuma.github.io/adriano/>**

- [User guide](https://exhuma.github.io/adriano/user/):
  search, read and review decisions.
- [Operator guide](https://exhuma.github.io/adriano/operator/):
  install, configure and run a deployment.
- [Developer guide](https://exhuma.github.io/adriano/developer/):
  architecture, decisions, API reference and how to contribute.

## Quickstart

Prerequisites: [`uv`](https://docs.astral.sh/uv/),
[Node.js](https://nodejs.org/), [Docker](https://www.docker.com/) and
[`go-task`](https://taskfile.dev/) v3.

Development setup with the sample ADRs:

```sh
cp .env.example .env
cp catalog.demo.yaml catalog.yaml
task dev                 # database, test users, backend and frontend
# in another terminal: index samples/adr-root, one namespace at a time
# (a runner per namespace does this in the container stack)
task poll -- --namespace platform
task poll -- --namespace payments
```

Open <http://localhost:5173> and sign in as `reviewer@example.com` with
the password `password`. `reader@`, `operator@` and `admin@example.com`
exist, too.

Or run the whole stack in containers (one `adriano` image serving the
API and the web UI, one ingest runner per namespace, plus PostgreSQL and
an identity provider with the same test users):

```sh
task demo                # build, start with a runner per namespace; serves http://localhost:8180
task demo:down           # discard it (own compose project: adriano-demo)
```

Never use anything from `deploy/demo` in production. See the
[getting started guide](https://exhuma.github.io/adriano/developer/getting-started.html)
for the details, and the
[operator guide](https://exhuma.github.io/adriano/operator/deploy/index.html)
for a real deployment.

## Run the published image

Releases are published as `ghcr.io/exhuma/adriano` (pin a full version
such as `2026.10.1` in production). One container serves the web UI and
the API on port 8000. It needs a PostgreSQL database, an OIDC identity
provider and a `catalog.yaml`:

```sh
docker run --rm -p 8000:8000 \
  -e ADRIANO_DATABASE_URL=postgresql://adriano:<password>@pg.example.com:5432/adriano \
  -e ADRIANO_OIDC_ISSUER=https://idp.example.com/realms/adr \
  -e ADRIANO_OIDC_AUDIENCE=adr_viewer \
  -e ADRIANO_OIDC_CLIENT_ID=adriano \
  -e ADRIANO_OIDC_CLIENT_SECRET=<client secret> \
  -e ADRIANO_ENCRYPTION_KEY=<Fernet key> \
  -e ADRIANO_CONFIG_FILE=/etc/adriano/catalog.yaml \
  -v "$PWD/catalog.yaml:/etc/adriano/catalog.yaml:ro" \
  ghcr.io/exhuma/adriano:<version>
```

The [deployment guide](https://exhuma.github.io/adriano/operator/deploy/index.html)
covers Docker Compose and Kubernetes (with example manifests).
