"""Pure inventory, diff and outage model. Edges point towards dependencies."""

import re
from collections import deque

import networkx as nx
import yaml


def orbit(day):
    nodes, edges = {}, []

    def add(name, kind, **config):
        nodes[name] = dict(name=name, kind=kind, config=config)

    def link(src, dst, required=True, kind="depends_on"):
        edges.append(
            dict(
                src=src,
                dst=dst,
                required=required,
                type=kind,
                source="demo declaration" if kind == "depends_on" else "demo inventory",
            )
        )

    apps = ["auth-api", "orders-api", "media-api", "payments-api", "event-worker", "checkout-api", "catalog-api", "reporting-api", "invoice-worker", "email-worker", "search-api", "partner-api"]
    if day < 8:
        apps.remove("event-worker")
    for zone in ["core", "ops"]:
        add(zone + "-vpc", "VPC")
        add(zone + "-cluster", "Cluster")
        add(zone + "-alb", "ALB", listeners=2)
        link(zone + "-alb", zone + "-vpc", False, "located_in")
        for i in range(3):
            name = f"{zone}-subnet-{i + 1}"
            add(name, "Subnet", az="eu-west-1" + "abc"[i])
            link(name, zone + "-vpc", False, "located_in")
    for i, name in enumerate(apps):
        zone = "core" if i < 7 else "ops"
        add(
            name,
            "ECS",
            tasks=(1 if name == "email-worker" else 2 + (day + i) % 4 if i < 3 else 2),
            revision=1 + day // 10,
        )
        add(name + "-sg", "SG")
        link(name, zone + "-cluster", False, "belongs_to")
        link(name, name + "-sg", False, "associated_with")
        link(name + "-sg", zone + "-vpc", False, "located_in")
        link(name, zone + "-subnet-" + str(i % 3 + 1), False, "located_in")
    for i, name in enumerate([n for n in apps if not n.endswith("worker")][:8]):
        zone = "core" if i < 5 else "ops"
        add(name + "-tg", "Target")
        link(zone + "-alb", name + "-tg", False, "routes_to")
        link(name + "-tg", name, False, "routes_to")
    for db in ["main-postgres", "payments-db", "catalog-db"]:
        add(db, "RDS", engine="PostgreSQL", multi_az=db != "main-postgres")
        link(db, "core-subnet-1", False, "located_in")
    for q in ["events", "invoices", "mail", "events-dlq", "mail-dlq", "reports"]:
        add(
            q,
            "SQS",
            retention_hours=96,
            dlq=q + "-dlq" if q in ["events", "mail"] else None,
        )
        if nodes[q]["config"]["dlq"]:
            link(q, q + "-dlq", False, "redrives_to")
    for src, dst in [
        ("auth-api", "main-postgres"),
        ("orders-api", "main-postgres"),
        ("orders-api", "payments-api"),
        ("checkout-api", "orders-api"),
        ("payments-api", "payments-db" if day >= 16 else "main-postgres"),
        ("catalog-api", "catalog-db"),
        ("search-api", "catalog-api"),
        ("invoice-worker", "invoices"),
        ("email-worker", "mail"),
        ("partner-api", "auth-api"),
        ("media-api", "events"),
        ("reporting-api", "orders-api"),
    ]:
        link(src, dst, src not in ["reporting-api", "media-api"])
    if day >= 8:
        link("event-worker", "events")
    if day >= 22:
        link("orders-api", "events", False)
    return dict(nodes=nodes, edges=edges)


def overlay(graph, raw):
    if len(raw) > 32768 or any(
        isinstance(t, yaml.tokens.AliasToken) for t in yaml.scan(raw)
    ):
        raise ValueError
    doc = yaml.safe_load(raw)
    if doc["version"] != 1:
        raise ValueError

    def resolve(key):
        kind, name = key.split(":", 1)
        if not re.fullmatch("[a-z0-9-]{1,64}", name):
            raise ValueError
        if graph["nodes"].get(name, {}).get("kind", "").lower() != kind.lower():
            return None
        return name

    for service in doc["services"].values():
        src = resolve(service["resource"])
        if not src:
            raise ValueError
        for dep in service["dependencies"]:
            dst = resolve(dep["target"])
            required = dep["required"]
            kind = dep.get("type", "depends_on")
            if type(required) != bool or kind not in [
                "depends_on",
                "produces_to",
                "consumes_from",
            ]:
                raise ValueError
            if not dst:
                graph.setdefault("missing", []).append([src, dep["target"], required])
                continue
            graph["edges"] = [
                e for e in graph["edges"] if (e["src"], e["dst"]) != (src, dst)
            ]
            graph["edges"].append(
                dict(src=src, dst=dst, type=kind, required=required, source="YAML")
            )
    return graph


def analyze(g):
    findings = []

    def flag(code, name, detail):
        severity, fix = [
            ("High", "Review database failover options."),
            ("Medium", "Consider a second replica."),
            ("Medium", "Review dead-letter handling."),
            ("High", "Isolate consumers or add redundancy."),
            ("Medium", "Break the dependency cycle."),
            ("Warning", "Correct the reference and import again."),
        ][code - 1]
        findings.append(
            dict(
                code=f"AEGIS-{code:03}",
                name=name,
                detail=detail,
                severity=severity,
                fix=fix,
            )
        )

    net = nx.DiGraph((e["src"], e["dst"]) for e in g["edges"] if e["required"])
    for n, v in g["nodes"].items():
        c = v["config"]
        if c.get("multi_az") is False and n in net:
            flag(1, n, "Single-AZ database")
        if c.get("tasks") == 1:
            flag(2, n, "One desired task")
        if v["kind"] == "SQS" and not n.endswith("-dlq") and not c.get("dlq"):
            flag(3, n, "No DLQ configured")
        if n in net and net.in_degree(n) > 1:
            flag(4, n, f"{net.in_degree(n)} required consumers")
    for group in nx.strongly_connected_components(net):
        if len(group) > 1 or net.has_edge(min(group), min(group)):
            flag(5, min(group), "Cycle: " + ", ".join(sorted(group)))
    for src, dst, _ in g.get("missing", []):
        flag(6, src, "Unresolved: " + dst)
    return findings


def simulate(g, failed):
    if failed not in g["nodes"]:
        raise ValueError
    dependents = {}
    for e in g["edges"]:
        if e["type"] in ("depends_on", "routes_to", "produces_to", "consumes_from"):
            dependents.setdefault(e["dst"], []).append(e)
    queue = deque([(failed, 3, [failed])])
    for src, dst, required in g.get("missing", []):
        if required:
            queue.append((src, 1, [src, dst]))
    impact = {}
    while queue:
        n, level, path = queue.popleft()
        if impact.get(n, {}).get("level", 0) >= level:
            continue
        impact[n] = dict(
            level=level,
            path=path,
            status=["Healthy", "Unknown", "Degraded", "Unavailable"][level],
        )
        for e in dependents.get(n, []):
            s = e["src"]
            queue.append((s, min(level, 3 if e["required"] else 2), [s] + path))
    return impact


def diff(old, new):
    changes = []
    for name in sorted(old["nodes"].keys() | new["nodes"].keys()):
        if name not in old["nodes"]:
            changes.append([name, "Created"])
        elif name not in new["nodes"]:
            changes.append([name, "Removed"])
        else:
            a, b = [g["nodes"][name]["config"] for g in (old, new)]
            for key in sorted(a.keys() | b.keys()):
                if a.get(key) != b.get(key):
                    changes.append([name, f"{key}: {a.get(key)} → {b.get(key)}"])

    def pairs(g):
        return {(e["src"], e["dst"], e["type"], e["required"]) for e in g["edges"]}

    a, b = pairs(old), pairs(new)
    for delta, label in [(a - b, "Removed"), (b - a, "Added")]:
        for src, dst, kind, req in sorted(delta):
            changes.append(
                [src, f"{label} {kind} → {dst} ({'required' if req else 'optional'})"]
            )
    return changes
