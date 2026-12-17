import time

import pytest

from engine import analyze, diff, orbit, overlay, simulate


def test_inventory():
    g = orbit(30)
    assert len(g["nodes"]) == 53
    assert all(e[k] in g["nodes"] for e in g["edges"] for k in ["src", "dst"])


@pytest.mark.parametrize("day", range(1, 31))
def test_migration(day):
    g = orbit(day)
    impact = simulate(g, "main-postgres")
    assert ("payments-api" in impact) == (day < 16)
    assert impact["reporting-api"]["level"] == 2
    assert impact["checkout-api"]["level"] == 3
    assert "media-api" not in impact
    assert len(simulate(g, "core-vpc")) == 1
    for root in g["nodes"]:
        for n, v in simulate(g, root).items():
            path = v["path"]
            assert (path[0], path[-1]) == (n, root)
            assert len(path) == len(set(path))
    assert g == orbit(day)


def test_diff():
    assert ["payments-api", "Added depends_on → payments-db (required)"] in diff(
        orbit(15), orbit(16)
    )
    assert not diff(orbit(9), orbit(9))


def test_yaml():
    g = overlay(
        orbit(30),
        """version: 1
services:
  x:
    resource: ecs:payments-api
    dependencies:
      - {target: 'ecs:orders-api', required: true}
      - {target: 'ecs:missing', required: true}""",
    )
    assert {r["code"] for r in analyze(g)} == {f"AEGIS-{i:03}" for i in range(1, 7)}
    assert simulate(g, "mail")["payments-api"]["level"] == 1
    assert simulate(g, "orders-api")["payments-api"]["level"] == 3


def test_large():
    g = {
        "nodes": {i: {"config": {}} for i in range(1000)},
        "edges": [
            dict(src=i, dst=(i + j) % 1000, type="depends_on", required=True)
            for i in range(1000)
            for j in range(1, 6)
        ],
    }
    start = time.perf_counter()
    assert len(simulate(g, 0)) == 1000
    mid = time.perf_counter()
    assert not diff(g, g)
    print(
        "Simulation/diff ms", (mid - start) * 1000, (time.perf_counter() - mid) * 1000
    )


def test_collectors():
    from discovery import replay

    g = orbit(30)
    report = replay(g)
    assert report["status"] == "COMPLETED"
    assert set(report["inventory"]) == set(g["nodes"])
    partial = replay(g, True)
    assert partial["status"] == "PARTIAL"
    assert partial["collectors"]["rds"] == "AccessDenied"
    assert partial["inventory"] == g["nodes"]
