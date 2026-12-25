"""Owner-launched isolated discovery preview, not an installed service."""
import os
from pathlib import Path
import socket

import uvicorn

ROOT = Path(__file__).resolve().parents[2]

def main():
    os.umask(0o077)
    os.environ.pop("JOBAGENT_PRODUCTION", None)
    if not os.getenv("JOBAGENT_DATA_DIR"):
        raise SystemExit("Use scripts/discovery-preview to choose an isolated data directory.")
    from app.main import create_app
    dist = ROOT / "frontend" / "dist"
    if not (dist / "index.html").is_file():
        raise SystemExit("Build with scripts/discovery-preview.")
    with socket.socket() as server_socket:
        server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server_socket.bind(("127.0.0.2", 8001))
        except OSError:
            raise SystemExit("Preview port 8001 is unavailable; the normal JobAgent service is untouched.") from None
        server = uvicorn.Server(uvicorn.Config(
            create_app(frontend=dist, preview=True), workers=1, host="127.0.0.2", port=8001,
            proxy_headers=False, access_log=False, timeout_graceful_shutdown=15,
        ))
        server.run(sockets=[server_socket])
        if not server.started:
            raise SystemExit(1)

if __name__ == "__main__":
    main()
