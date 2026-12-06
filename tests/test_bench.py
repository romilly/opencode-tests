import csv

from bench import (append_csv, bench_llamacpp, bench_ollama, code_prompt, from_llamacpp,
                   from_ollama, median_of)


def test_code_prompt_is_roughly_the_requested_size_and_unique():
    first, second = code_prompt(2000, "a"), code_prompt(2000, "b")
    assert 7000 < len(first) < 9000
    assert first != second
    assert first.startswith("Run a.")


def test_reads_ollama_timings():
    response = {"prompt_eval_count": 8000, "prompt_eval_duration": 4_000_000_000,
                "eval_count": 500, "eval_duration": 20_000_000_000}
    assert from_ollama(response) == {"prompt_tokens": 8000, "prompt_tps": 2000.0,
                                     "gen_tokens": 500, "gen_tps": 25.0}


def test_reads_llamacpp_timings():
    response = {"timings": {"prompt_n": 8000, "prompt_per_second": 1234.5,
                            "predicted_n": 500, "predicted_per_second": 31.25}}
    assert from_llamacpp(response) == {"prompt_tokens": 8000, "prompt_tps": 1234.5,
                                       "gen_tokens": 500, "gen_tps": 31.2}


def test_takes_the_median_of_each_measure():
    runs = [{"prompt_tokens": 10, "prompt_tps": 100.0, "gen_tokens": 5, "gen_tps": 20.0},
            {"prompt_tokens": 10, "prompt_tps": 300.0, "gen_tokens": 5, "gen_tps": 10.0},
            {"prompt_tokens": 10, "prompt_tps": 200.0, "gen_tokens": 5, "gen_tps": 30.0}]
    assert median_of(runs) == {"prompt_tokens": 10, "prompt_tps": 200.0,
                               "gen_tokens": 5, "gen_tps": 20.0}


def test_appends_rows_with_one_header(tmp_path):
    path = tmp_path / "bench" / "bench.csv"
    append_csv(path, {"label": "a", "gen_tps": 1.0})
    append_csv(path, {"label": "b", "gen_tps": 2.0})
    with path.open() as f:
        assert [row["label"] for row in csv.DictReader(f)] == ["a", "b"]


class FakePost:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, url, body, timeout=0):
        self.calls.append((url, body))
        for suffix, response in self.responses.items():
            if url.endswith(suffix):
                return response(body) if callable(response) else response
        raise AssertionError(url)


def ollama_reply(tps):
    return {"prompt_eval_count": 100, "prompt_eval_duration": 1_000_000_000,
            "eval_count": 50, "eval_duration": int(50 / tps * 1e9)}


def test_bench_ollama_warms_up_then_reports_the_median_and_gpu_share(tmp_path):
    rates = iter([5.0, 20.0, 30.0, 25.0])
    post = FakePost({"/api/chat": lambda body: ollama_reply(next(rates)),
                     "/api/ps": {"models": [{"name": "m:latest", "size": 400,
                                             "size_vram": 100}]}})
    result = bench_ollama("m", label="base", repeats=3, prompt_tokens=100,
                          csv_path=tmp_path / "b.csv", post=post, show=False)
    assert result["gen_tps"] == 25.0
    assert result["gpu_share"] == 0.25
    assert result["label"] == "base" and result["server"] == "ollama"
    chats = [body for url, body in post.calls if url.endswith("/api/chat")]
    assert len(chats) == 4
    assert chats[1]["options"]["num_predict"] == 500
    assert len({c["messages"][0]["content"] for c in chats}) == 4


def test_bench_llamacpp_disables_prompt_caching(tmp_path):
    reply = {"timings": {"prompt_n": 100, "prompt_per_second": 500.0,
                         "predicted_n": 50, "predicted_per_second": 40.0}}
    post = FakePost({"/v1/chat/completions": reply})
    result = bench_llamacpp("ncmoe-30", repeats=1, prompt_tokens=100,
                            csv_path=tmp_path / "b.csv", post=post, show=False)
    assert result["gen_tps"] == 40.0 and result["server"] == "llama.cpp"
    assert all(body["cache_prompt"] is False for _, body in post.calls)


def test_trial_reports_a_server_that_fails_to_start(tmp_path):
    from bench import trial_llamacpp
    result = trial_llamacpp("m", ncmoe=20, command=["sh", "-c", "echo out of memory; exit 1"],
                            url="http://127.0.0.1:9", log_dir=tmp_path, show=False)
    assert result is None
    assert "out of memory" in (tmp_path / "server-m-ctx64k-ncmoe20-lazy-on.log").read_text()


def test_trial_label_describes_the_settings():
    from bench import trial_label
    assert trial_label(28, "on", True, 2, 131072) == "ctx128k-ncmoe28-lazy-on-mtp2"
    assert trial_label(99, "off", False, 2) == "ctx64k-ncmoe99-lazy-off"
