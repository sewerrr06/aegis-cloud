# Validation · December 14, 2026

Docker Desktop Linux aarch64, 8 CPUs and approximately 7.65 GiB available to Docker. Python 3.13. Local deployment, no real AWS resources.

- Rebuilt with make demo, including npm ci, static export, Docker Compose and readiness check.
- make test passed 36 Python cases and two Chromium workflows. The date tests cover all 30 snapshots. Workflows cover the payment migration and creating a workspace, scanning, importing and signing out.
- Local Python statement coverage from coverage run --source=engine,discovery -m pytest test_demo.py was 94% for engine and 98% for discovery. This excludes the HTTP layer and worker.
- make lint passed TypeScript and Ruff E9/F checks.
- make benchmark, three runs. Single-source propagation on a directed cyclic graph with 1,000 vertices and 5,000 edges took 5.23, 5.11 and 3.09 ms. Self-comparison of this unchanged graph took 7.52, 3.26 and 2.30 ms. These are in-memory operations excluding queue, network, database and UI time.
- Dashboard API p95 was 64.55, 152.95 and 53.15 ms. Each run issued 200 requests using ten concurrent HTTP sessions on container loopback. Authentication was outside the timed section.

These are local smoke benchmarks, not production capacity estimates. No live AWS access, remote CI, public deployment or production security validation was performed.
