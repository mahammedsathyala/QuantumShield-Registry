"""Live cryptographic benchmark API endpoint."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.services.benchmark_service import run_benchmarks
from app.utils.auth import require_auth

benchmarks_bp = Blueprint("benchmarks", __name__, url_prefix="/api/benchmarks")


@benchmarks_bp.get("")
@require_auth
def get_benchmarks():
    raw_iters = request.args.get("iterations", "100")
    try:
        iterations = int(raw_iters)
    except ValueError:
        return jsonify({"error_code": "VALIDATION_ERROR", "error": "iterations must be an integer between 5 and 200."}), 400
    if iterations < 5 or iterations > 200:
        return jsonify({"error_code": "VALIDATION_ERROR", "error": "iterations must be between 5 and 200."}), 400

    return jsonify(run_benchmarks(iterations=iterations))
