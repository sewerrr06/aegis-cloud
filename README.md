# Aegis Cloud

Explore the dependencies behind an outage. Replay the same failure before and after an architecture change.

![Aegis Cloud topology](output/playwright/topology.png)

## Run locally

Use Docker Compose v2, Make and Node.js 22 with npm. The first build needs network access to package registries. No AWS credentials or account required.

```sh
make demo
```

Open [Aegis Cloud](http://127.0.0.1:8765) or [OpenAPI](http://127.0.0.1:8765/docs). Stop with `make down`. PostgreSQL data survives restarts in a named Docker volume. After the first build, `docker compose up -d` starts the existing images.

## Two-minute walkthrough

1. In Topology, select main-postgres and simulate failure. Focus shows its connected logical component. Logical displays applications, databases and primary queues. Physical includes structural associations and routing. Arrows point toward dependencies.
2. Move Time Machine to November 15. Select payments-api and follow the impact path. On November 16, it uses payments-db instead. Changes shows added and removed dependencies relative to the selected baseline.
3. Explore the resource inventory, filter by type, inspect configuration history and review findings. Export JSON captures the selected snapshot, comparison and simulation.
4. In Settings, choose a lowercase workspace ID with 3–32 letters, digits or hyphens and a new local password of at least ten characters. Check Create a new workspace. Run Scan demo, then import [the sample](examples/aegis.yaml). Each action appends a snapshot. Replaying a day resets the copy to the fixture configuration.
5. In Activity, reopen previous jobs. Owners can issue one-use admin or viewer invitations valid for 30 minutes. The recipient uses Join by invitation in a separate demo session. Sessions expire after one day.

![Outage simulation](output/playwright/outage.png)

## Scope

This local MVP uses 30 synthetic days of Orbit Commerce in eu-west-1. The latest day contains 53 resources. Metadata comes from generated fixtures and offline Botocore Stubber responses for ECS, RDS, EC2 networking, ELBv2 and SQS. Neither the app nor the worker has a live AWS connection. Names are local identifiers. No real availability estimates, CloudTrail attribution, cloud mutations, billing or SaaS deployment.

## Engineering

- [Architecture and assumptions](docs/architecture.md)
- [Security boundary](SECURITY.md)
- [Validation](docs/validation.md)

```sh
(cd ui && npx playwright install chromium)
make test
make benchmark
make lint   # requires uv
```

Tests create disposable QA workspaces in the local database. Test against a dedicated local instance. For Python-only engine tests, install lock.txt in an isolated Python 3.13 environment and run `python -m pytest test_demo.py`.

Apache-2.0
