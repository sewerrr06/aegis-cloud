# Architecture

```mermaid
flowchart LR
  UI[Next.js static export + React Flow + ELK] --> API[FastAPI]
  API --> PG[(PostgreSQL 17)]
  API --> Redis[(Redis 7)]
  Redis --> Worker[Celery]
  Worker --> Engine[Graph algorithms + NetworkX]
  Worker --> Stubs[Local Botocore fixtures]
  Worker --> PG
```

## Storage

The workspace ID and sequence number identify an immutable JSONB snapshot. One database transaction inserts a new version and finishes the job. The worker serializes sequence allocation per workspace and checks job state under a row lock before writing. Duplicate delivery of a completed task does not publish a second snapshot. Partial fixture discovery publishes no snapshot. The initial schema is bootstrapped by schema.sql. Schema evolution needs migrations before upgrades.

## Simulation

The work queue travels backwards over dependency edges. Severity only increases from healthy through unknown and degraded to unavailable. A required consumer inherits its dependency's state. Optional edges cap severity at degraded. Missing required YAML references propagate unknown. Structural membership, network association and DLQ configuration are excluded. Routing paths are modeled as optional. Each increase records one witness path. The finite state lattice bounds propagation even with cycles. Paths are copied for explanations, so long chains can require quadratic memory. The animation illustrates path length, not elapsed outage time.

## API

Sign in through POST /api/login using JSON. Demo accepts {"space":"demo"}. Session cookies authorize /api/v1/workspaces/{space}. Read snapshots and snapshots/{seq}/graph?compare=15, or POST simulations with {"seq":15,"failed":"main-postgres"}. Poll jobs/{id}. Scans accept seq and day. Import accepts seq and declaration as a YAML string. YAML v1 names use type:identifier. Existing pairs are replaced in the new copy. No resource secrets should be included.

## Limits

All data fits in memory for this demo. Broker submission and SQL commit are separate operations. A process crash between them may leave a pending job. Readiness checks PostgreSQL and the broker. Check worker logs separately. Health endpoints are /health/live and /health/ready. Prometheus exposition is at /metrics.
