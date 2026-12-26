import atexit
import json
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

DEFAULT_TRACE_FILE = Path("logs/agent_trace.jsonl")

_lock = threading.RLock()
_logs: list[dict] = []
_step_traces: list[dict] = []
_active_stages: list[str] = []
_hooks_installed = False
_hydrated_files: set[Path] = set()


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _append_jsonl(payload: dict, trace_file: Path) -> None:
    trace_file.parent.mkdir(parents=True, exist_ok=True)
    with trace_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload) + "\n")
        f.flush()


def _hydrate_from_disk(trace_file: Path) -> None:
    resolved = trace_file.resolve()
    if resolved in _hydrated_files or not trace_file.exists():
        return
    loaded_logs: list[dict] = []
    loaded_steps: list[dict] = []
    with trace_file.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            rec_type = record.get("type")
            payload = {k: v for k, v in record.items() if k != "type"}
            if rec_type == "interaction":
                loaded_logs.append(payload)
            elif rec_type == "step":
                loaded_steps.append(payload)
    _logs[:0] = loaded_logs
    _step_traces[:0] = loaded_steps
    _hydrated_files.add(resolved)


def log_step(
    stage: str,
    status: str = "start",
    detail: Optional[str] = None,
    duration_ms: Optional[float] = None,
    trace_file: Path = DEFAULT_TRACE_FILE,
    print_live: bool = True,
) -> dict:
    entry = {
        "timestamp": _utc_now(),
        "stage": stage,
        "status": status,
        "duration_ms": round(duration_ms, 1) if duration_ms is not None else None,
        "detail": detail,
    }
    with _lock:
        _hydrate_from_disk(trace_file)
        if status == "start":
            _active_stages.append(stage)
        elif status in ("end", "error") and stage in _active_stages:
            _active_stages.remove(stage)
        _step_traces.append(entry)
        _append_jsonl({"type": "step", **entry}, trace_file)
    if print_live:
        timing = f" ({entry['duration_ms']} ms)" if entry["duration_ms"] is not None else ""
        msg = f" - {detail}" if detail else ""
        print(f"[{entry['timestamp']}] [{stage}] {status}{timing}{msg}", flush=True)
    return entry


def last_active_stage() -> Optional[str]:
    with _lock:
        return _active_stages[-1] if _active_stages else None


def log_interaction(
    user_input: str,
    classification: str,
    agent_path: str,
    response: str,
    ticket_number: Optional[str] = None,
    success: bool = True,
    error: Optional[str] = None,
    trace_file: Path = DEFAULT_TRACE_FILE,
) -> dict:
    entry = {
        "timestamp": _utc_now(),
        "user_input": user_input,
        "classification": classification,
        "agent_path": agent_path,
        "response": response,
        "ticket_number": ticket_number,
        "success": success,
        "error": error,
    }
    with _lock:
        _hydrate_from_disk(trace_file)
        _logs.append(entry)
        _append_jsonl({"type": "interaction", **entry}, trace_file)
    return entry


def get_logs(trace_file: Path = DEFAULT_TRACE_FILE) -> list[dict]:
    with _lock:
        _hydrate_from_disk(trace_file)
        return list(reversed(_logs))


def clear_logs(trace_file: Path = DEFAULT_TRACE_FILE, archive: bool = True) -> None:
    with _lock:
        _logs.clear()
        _step_traces.clear()
        _active_stages.clear()
        if trace_file.exists():
            if archive:
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                archive_path = trace_file.with_name(f"{trace_file.stem}.{stamp}.jsonl")
                trace_file.replace(archive_path)
            else:
                trace_file.write_text("", encoding="utf-8")
        _hydrated_files.discard(trace_file.resolve())


def success_rate(trace_file: Path = DEFAULT_TRACE_FILE) -> float:
    with _lock:
        _hydrate_from_disk(trace_file)
        if not _logs:
            return 0.0
        successes = sum(1 for item in _logs if item.get("success"))
        return round(100 * successes / len(_logs), 1)


def time_stage(stage: str, trace_file: Path = DEFAULT_TRACE_FILE):
    class _StageTimer:
        def __enter__(self):
            self.start = time.perf_counter()
            log_step(stage, status="start", trace_file=trace_file)
            return self

        def __exit__(self, exc_type, exc_val, _tb):
            elapsed_ms = (time.perf_counter() - self.start) * 1000
            if exc_type is not None:
                log_step(stage, status="error", detail=str(exc_val), duration_ms=elapsed_ms, trace_file=trace_file)
            else:
                log_step(stage, status="end", duration_ms=elapsed_ms, trace_file=trace_file)
            return False

    return _StageTimer()


def install_crash_hooks(trace_file: Path = DEFAULT_TRACE_FILE) -> None:
    global _hooks_installed
    if _hooks_installed:
        return
    _hooks_installed = True
    prev_hook = sys.excepthook

    def _excepthook(exc_type, exc_value, exc_tb):
        stage = last_active_stage() or "unknown"
        log_step(stage, status="crashed", detail=f"{exc_type.__name__}: {exc_value}", trace_file=trace_file)
        prev_hook(exc_type, exc_value, exc_tb)

    def _on_exit():
        stage = last_active_stage()
        if stage:
            log_step(stage, status="stopped_before_end", trace_file=trace_file)

    sys.excepthook = _excepthook
    atexit.register(_on_exit)