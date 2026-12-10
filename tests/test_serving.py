import threading
import urllib.request

import pytest
from click.testing import CliRunner

from forkbench import docker, serving
from forkbench.cli import main
from test_docker import fake_docker


@pytest.fixture
def site(tmp_path):
    (tmp_path / "site" / "pagefind").mkdir(parents=True)
    (tmp_path / "site" / "pagefind" / "pagefind.js").write_text("// engine")
    (tmp_path / "site" / "doc.html").write_text("<p>doc</p>")
    return tmp_path


def fetch(server, path):
    url = f"http://127.0.0.1:{server.server_address[1]}{path}"
    with urllib.request.urlopen(url) as r:
        return r.status, r.read().decode()


def test_search_page_is_generated_and_files_are_served(site):
    server = serving.make_server(site / "site", "127.0.0.1", 0, {"pageLength": 0.5})
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for path in ("/", "/search.html"):
            status, body = fetch(server, path)
            assert status == 200 and '{"pageLength": 0.5}' in body
        assert fetch(server, "/pagefind/pagefind.js")[1] == "// engine"
        assert fetch(server, "/doc.html")[1] == "<p>doc</p>"
    finally:
        server.shutdown()
        server.server_close()
    assert not (site / "site" / "search.html").exists()


def test_parse_ranking():
    assert serving.parse_ranking(["pageLength=0.5", "termSaturation=1"]) == {"pageLength": 0.5, "termSaturation": 1.0}
    for bad in ("pageLength", "pageLength=abc"):
        with pytest.raises(ValueError):
            serving.parse_ranking([bad])


def test_serve_requires_a_built_index(tmp_path):
    r = CliRunner().invoke(main, ["serve", str(tmp_path)])
    assert r.exit_code != 0 and "forkbench build" in r.output


def test_serve_rejects_bad_ranking(site):
    r = CliRunner().invoke(main, ["serve", str(site), "-r", "oops"])
    assert r.exit_code != 0 and "KEY=NUMBER" in r.output


def test_serve_on_the_host_publishes_the_port_on_loopback(monkeypatch, site):
    calls = fake_docker(monkeypatch)
    monkeypatch.delenv("FORKBENCH_IN_DOCKER")
    monkeypatch.setattr("sys.argv", ["forkbench", "serve", str(site), "-p", "8123"])
    r = CliRunner().invoke(main, ["serve", str(site), "-p", "8123"])
    assert r.exit_code == 0
    cmd = [c for c in calls if c[:2] == ["docker", "run"]][-1]
    assert "127.0.0.1:8123:8123" in cmd
    assert cmd[cmd.index(docker.IMAGE) + 1] == "serve"
