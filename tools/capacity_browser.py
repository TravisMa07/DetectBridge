"""Check an actual private measurement against the production loopback viewer."""

import argparse
import json
import os
import secrets
import subprocess
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

import capacity
from management_api import make_server, secret
from management_store import Store


def verify(path):
    run = json.loads(secret(path, maximum=262144))
    key = capacity.digest(run)
    screenshots = capacity.ROOT.parent / "capacity-browser" / key
    screenshots.mkdir(parents=True, mode=0o700, exist_ok=True)
    store = Store(secret(os.environ["DETECTBRIDGE_TEST_PG_DSN_FILE"]))
    store.migrate()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        credential = folder / "token"
        token = secrets.token_hex(32)
        credential.touch(mode=0o600)
        credential.write_text(token)
        for name, data in [(key, capacity.canonical(run)), ("b" * 64, b"{}")]:
            target = folder / (name + ".json")
            target.touch(mode=0o600)
            target.write_bytes(data)
        with (
            patch.object(capacity, "ROOT", folder),
            patch.dict(
                os.environ, DETECTBRIDGE_CAPACITY_RUNS="a" * 64 + " " + key + " " + "b" * 64
            ),
            make_server(store, credential, 0) as server,
        ):
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                subprocess.run(
                    ["node", "packages/admin-ui/capacity-browser.mjs"],
                    input=json.dumps(
                        dict(
                            url=f"http://127.0.0.1:{server.server_port}",
                            token=token,
                            bursts=run["bursts"][1:],
                            capture=str(screenshots / "desktop.png"),
                            narrow=str(screenshots / "narrow.png"),
                        )
                    ),
                    text=True,
                    timeout=90,
                    check=True,
                )
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    verify(parser.parse_args().run)
