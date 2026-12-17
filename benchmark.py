"""Local demo HTTP benchmark, ten clients with independent sessions."""

from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
import httpx


def measure(_):
    samples = []
    with httpx.Client(base_url="http://127.0.0.1:8765") as client:
        client.post("/api/login", json={"space": "demo"}).raise_for_status()
        for _ in range(20):
            start = perf_counter()
            client.get("/api/v1/workspaces/demo/dashboard").raise_for_status()
            samples.append((perf_counter() - start) * 1000)
    return samples


if __name__ == "__main__":
    with ThreadPoolExecutor(10) as pool:
        values = sorted(sum(pool.map(measure, range(10)), []))
    print(f"Dashboard · 200 requests · p95 {values[189]:.2f} ms")
