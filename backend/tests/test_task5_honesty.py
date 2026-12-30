"""Task 5 Honesty of Claims tests: truthful prototype metadata & removal of unsupported claims."""

from __future__ import annotations

from pathlib import Path


def test_health_and_settings_declare_non_government_prototype(client, collector_client):
    health = client.get("/api/health")
    assert health.status_code == 200
    hb = health.get_json()
    assert hb["prototype_only"] is True
    assert hb["is_government_portal"] is False
    assert "not a government portal" in hb["prototype_notice"].lower()

    settings = collector_client.get("/api/settings")
    assert settings.status_code == 200
    sb = settings.get_json()
    assert sb["prototype_only"] is True
    assert sb["is_government_portal"] is False
    assert sb["database_engine"] == "SQLite (local fallback)"
    joined = " ".join(sb["limitations"]).lower()
    assert "not an official government portal" in joined
    assert "hsm/kms" in joined
    assert "jurisdiction" in joined

    # Wrong role on /api/demo/seed still returns 403
    assert collector_client.post("/api/demo/seed").status_code == 403


def test_homepage_avoids_unsupported_scalability_claim_and_labels_prototype():
    home_tsx = Path(__file__).resolve().parent.parent.parent / "frontend" / "src" / "pages" / "HomePage.tsx"
    src = home_tsx.read_text(encoding="utf-8")
    assert "Scalable" not in src
    assert "Builds Public Trust" not in src
    assert "Not a Government Portal" in src
    assert "NOT an official government portal" in src
