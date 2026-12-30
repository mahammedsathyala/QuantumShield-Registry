"""Live cryptographic benchmark API endpoint."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.services.benchmark_service import run_benchmarks

benchmarks_bp = Blueprint("benchmarks", __name__, url_prefix="/api/benchmarks")


@benchmarks_bp.get("")
def get_benchmarks():
    raw_iters = request.args.get("iterations", "20")
    try:
        iterations = int(raw_iters)
    except ValueError:
        return jsonify({"error": "iterations must be an integer between 5 and 100."}), 400
    if iterations < 5 or iterations > 100:
        return jsonify({"error": "iterations must be between 5 and 100."}), 400

    return jsonify(run_benchmarks(iterations=iterations))
