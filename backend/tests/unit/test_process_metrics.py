import pytest
from prometheus_client import CollectorRegistry, Counter, generate_latest
from prometheus_client.parser import text_string_to_metric_families

from app.adapters.outbound.metrics.process_metrics import BackendProcessCollector


def process(proc, pid, ppid, *, command="gunicorn", pages=100, state="S"):
    folder = proc / str(pid)
    folder.mkdir(exist_ok=True)
    fields = ["0"] * 22
    fields[0], fields[1] = state, str(ppid)
    fields[11], fields[12], fields[19] = "100", "50", "1000"
    fields[20], fields[21] = "1000000", str(pages)
    (folder / "stat").write_text(f"{pid} ({command}) " + " ".join(fields))
    (folder / "limits").write_text("Max open files            1024                 4096                 files\n")
    (folder / "fd").mkdir(exist_ok=True)
    return folder


@pytest.fixture
def proc(tmp_path):
    (tmp_path / "stat").write_text("btime 1700000000\n")
    return tmp_path


def samples(collector):
    registry = CollectorRegistry()
    registry.register(collector)
    return [sample for family in text_string_to_metric_families(generate_latest(registry).decode()) for sample in family.samples]


def rss(collector):
    return {s.labels["pid"]: s.value for s in samples(collector) if s.name == "process_resident_memory_bytes"}


def test_all_live_workers_and_master_are_measured_from_either_scraping_worker(proc):
    process(proc, 10, 0, pages=50)
    process(proc, 11, 10, pages=100)
    process(proc, 12, 10, pages=200)
    process(proc, 99, 0, pages=10000)  # Unrelated process in the same namespace.
    first = rss(BackendProcessCollector(proc, 11))
    second = rss(BackendProcessCollector(proc, 12))
    assert first == second
    assert set(first) == {"10", "11", "12"}
    assert first["12"] == 2 * first["11"]
    assert sum(first.values()) == 3.5 * first["11"]
    all_samples = samples(BackendProcessCollector(proc, 11))
    assert len([s for s in all_samples if s.name == "process_cpu_seconds_total"]) == 3
    assert len([s for s in all_samples if s.name == "process_open_fds"]) == 3


def test_memory_is_current_and_exited_or_zombie_workers_do_not_linger(proc):
    process(proc, 10, 0)
    process(proc, 11, 10)
    other = process(proc, 12, 10, pages=200)
    collector = BackendProcessCollector(proc, 11)
    before = rss(collector)
    process(proc, 12, 10, pages=300)
    assert rss(collector)["12"] == 1.5 * before["12"]
    (other / "stat").unlink()
    assert set(rss(collector)) == {"10", "11"}
    process(proc, 12, 10, state="Z")
    assert set(rss(collector)) == {"10", "11"}
    process(proc, 13, 10)
    assert set(rss(collector)) == {"10", "11", "13"}


def test_non_gunicorn_parent_is_excluded_and_descendants_are_included(proc):
    process(proc, 10, 0, command="shell")
    process(proc, 11, 10, command="python (worker)")
    process(proc, 12, 11, command="document-parser")
    assert set(rss(BackendProcessCollector(proc, 11))) == {"11", "12"}


def test_missing_proc_or_malformed_process_does_not_break_application_metrics(tmp_path, proc):
    process(proc, 11, 0)
    (proc / "11" / "stat").write_text("invalid")
    assert rss(BackendProcessCollector(proc, 11)) == {}
    registry = CollectorRegistry()
    Counter("fixture_http_requests", "HTTP requests", registry=registry).inc()
    registry.register(BackendProcessCollector(tmp_path / "missing", 11))
    assert b"fixture_http_requests_total 1.0" in generate_latest(registry)
