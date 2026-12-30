"""Task 3 Benchmark tests: warm-up discard, mean/median/p95 stats, live timing, and auth."""

from __future__ import annotations


def test_benchmarks_require_auth(client):
    assert client.get("/api/benchmarks?iterations=5").status_code == 401


def test_benchmarks_discard_warmup_and_report_mean_median_p95(collector_client):
    resp = collector_client.get("/api/benchmarks?iterations=6&warmup=3")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["iterations"] == 6
    assert body["warmup_iterations"] == 3
    assert len(body["results"]) == 5

    for entry in body["results"]:
        assert entry["warmup_iterations"] == 3
        for op in ("keygen", "sign", "verify"):
            stats = entry[op]
            for key in ("mean_ms", "median_ms", "p95_ms", "min_ms", "max_ms"):
                assert key in stats
                assert stats[key] >= 0.0
            assert stats["min_ms"] <= stats["median_ms"] <= stats["max_ms"]
            assert stats["min_ms"] <= stats["p95_ms"] <= stats["max_ms"]
            assert stats["min_ms"] <= stats["mean_ms"] <= stats["max_ms"]

    # Invalid warmup bounds rejected cleanly
    assert collector_client.get("/api/benchmarks?iterations=5&warmup=0").status_code == 400
    assert collector_client.get("/api/benchmarks?iterations=5&warmup=50").status_code == 400

    # Two live runs execute independently (distinct timestamps)
    resp2 = collector_client.get("/api/benchmarks?iterations=5&warmup=2")
    assert resp2.status_code == 200
    assert resp2.get_json()["measured_at"] != body["measured_at"]
