import socket
import sys
from pathlib import Path

import pytest

import experiment
from experiment import LlamaCpp, LlamaCppModel

STUB = '''import http.server, json, sys
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = {"/health": {"status": "ok"},
                "/v1/models": {"data": [{"id": "qwen4"}]}}.get(self.path)
        self.send_response(200 if body else 404)
        self.end_headers()
        self.wfile.write(json.dumps(body or {}).encode())
    def log_message(self, *args):
        pass
print("stub llama-server starting", flush=True)
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
'''

MODELS = {"qwen4": LlamaCppModel("qwen4-200k", ncmoe=28, ctx=131072, mtp=True)}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def server(tmp_path: Path):
    port = free_port()
    stub = tmp_path / "stub.py"
    stub.write_text(STUB)
    server = LlamaCpp(MODELS, url=f"http://127.0.0.1:{port}", log_dir=tmp_path,
                      command=[sys.executable, str(stub), str(port)], wait=30)
    yield server
    server.stop()


def test_knows_only_the_models_it_has_settings_for(server: LlamaCpp) -> None:
    assert server.has_model("qwen4")
    assert not server.has_model("qwen3.6")
    assert server.context_length("qwen4") == 131072


def test_starts_the_server_and_lists_its_model(server: LlamaCpp) -> None:
    assert server.loaded() == []
    server.load("qwen4")
    assert server.loaded() == ["qwen4"]
    assert "stub llama-server starting" in (server.log_dir / "llama-server-qwen4.log").read_text()


def test_counts_only_requests_made_since_the_run_started(server: LlamaCpp) -> None:
    server.load("qwen4")
    log = server.log_dir / "llama-server-qwen4.log"
    with log.open("a") as f:
        f.write(f"{experiment.LLAMACPP_REQUEST} from the warm-up\n")
    server.start_run()
    with log.open("a") as f:
        f.write(f"{experiment.LLAMACPP_REQUEST} one\nsomething else\n"
                f"{experiment.LLAMACPP_REQUEST} two\n")
    assert server.chat_requests(experiment.datetime.now()) == 2


def test_requests_are_unknown_before_a_server_is_started(server: LlamaCpp) -> None:
    assert server.chat_requests(experiment.datetime.now()) is None


def test_reports_a_server_that_fails_to_start(tmp_path: Path) -> None:
    server = LlamaCpp(MODELS, url=f"http://127.0.0.1:{free_port()}", log_dir=tmp_path,
                      command=["sh", "-c", "echo cudaMalloc failed: out of memory"], wait=10)
    with pytest.raises(RuntimeError, match="llama-server-qwen4.log"):
        server.load("qwen4")


def test_model_name_drops_any_provider() -> None:
    assert experiment.model_name("ollama/qwen4-200k") == "qwen4-200k"
    assert experiment.model_name("llamacpp/qwen4") == "qwen4"
