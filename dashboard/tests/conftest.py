import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

DASH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASH))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixture  # noqa: E402
import serve  # noqa: E402
import sources  # noqa: E402


@pytest.fixture()
def repo(tmp_path):
    return fixture.build(tmp_path / "repo")


@pytest.fixture()
def server(repo):
    """A running dashboard on the fixture repository, with Jira off. Yields (base_url, app, repo)."""
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), None)
    port = httpd.server_address[1]
    app = serve.App(repo, port, None, jira=sources.Jira(site="", email="", token=""))
    httpd.RequestHandlerClass = serve.make_handler(app)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{port}", app, repo
    httpd.shutdown()
    httpd.server_close()
