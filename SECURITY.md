# Local preview

Bind only to loopback. This compose file has a development database password, HTTP cookies and no public ingress protections. Do not publish it directly. Use synthetic declarations only. The owner login is workspace-scoped. Admin and viewer access is temporary and invite-based. Demo sessions only read seeded data and submit isolated simulations. Demo jobs older than a day are pruned at login.

Before network exposure add TLS, secure cookies, managed secrets, per-user identities, revocation, rate limits, storage quotas, independent isolation review and backups. Never attach AWS credentials to the demo. Report issues privately to the maintainer without credentials or customer data.
