"""Entry point for the QuantumShield Registry Flask API server."""

import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    host = os.environ.get("QS_HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", os.environ.get("QS_PORT", "5000")))
    debug = os.environ.get("QS_DEBUG", "false").lower() == "true"
    app.run(host=host, port=port, debug=debug, use_reloader=False)
