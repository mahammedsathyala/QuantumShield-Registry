from app.routes.audit import audit_bp
from app.routes.benchmarks import benchmarks_bp
from app.routes.crypto import crypto_bp
from app.routes.dashboard import dashboard_bp
from app.routes.gov import gov_bp
from app.routes.records import records_bp
from app.routes.system import system_bp
from app.routes.transfers import transfers_bp

__all__ = [
    "audit_bp",
    "benchmarks_bp",
    "crypto_bp",
    "dashboard_bp",
    "gov_bp",
    "records_bp",
    "system_bp",
    "transfers_bp",
]
