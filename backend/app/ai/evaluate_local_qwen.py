"""Run the pinned public-general study against one local llama.cpp process."""

import argparse
import asyncio
import ctypes
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
from ctypes import wintypes
from pathlib import Path
from secrets import token_urlsafe
from threading import Event, Thread
from time import monotonic, sleep
from typing import Any, TypedDict

import httpx
from pydantic import ValidationError

from app.ai.evidence_adequacy import is_reference_only
from app.ai.guardrails import passage_is_safe
from app.ai.hosted_assistant import SyntheticCase, _ground
from app.ai.hosted_general import (
    _EXPLANATION_PROMPT,
    _INTENT_PROMPT,
    IntentOutput,
    SelectionOutput,
    _selection,
    _target,
)
from app.ai.hosted_study import STUDY_SHA256, _matches, study_cases
from app.ai.provider_gateway import HostedFailure, Operation
from app.ai.serving_assistance import _admitted, _verified_intent
from app.knowledge.retrieval import matches_target

REVISION = "7d26695454df6de5fbcce2e58681e62dae06ce43"
MODEL = Path("D:/DevCache/Kundali/models/Qwen3.5-2B") / REVISION / "Qwen_Qwen3.5-2B-Q4_K_M.gguf"
MODEL_BYTES = 1396198496
MODEL_SHA256 = "57a1085840f497d764a7fc5d346922dbde961efb54cc792ea81d694fd846a1d8"
RUNTIME = Path("D:/Ollama/lib/ollama/llama-server.exe")
MIB = 1024**2
CREATE_NO_WINDOW = 0x08000000


class RuntimeOptions(TypedDict):
    cwd: Path
    env: dict[str, str]
    creationflags: int


def host_memory() -> tuple[int, int]:
    class Status(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("load", wintypes.DWORD)] + [
            (name, ctypes.c_ulonglong)
            for name in (
                "total",
                "available",
                "commit",
                "commit_available",
                "virtual",
                "free",
                "ext",
            )
        ]

    status = Status()
    status.size = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise ctypes.WinError()
    return status.available // MIB, status.commit_available // MIB


def gpu_memory() -> tuple[int, int]:
    sample = subprocess.run(
        [
            "nvidia-smi",
            "--id=0",
            "--query-gpu=memory.used,memory.free",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        text=True,
        timeout=5,
        check=True,
        creationflags=CREATE_NO_WINDOW,
    )
    used, free = sample.stdout.strip().split(",")
    return int(used), int(free)


def process_memory(pid: int) -> tuple[int, int]:
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t)
            for name in (
                "peak_rss",
                "rss",
                "peak_paged",
                "paged",
                "peak_nonpaged",
                "nonpaged",
                "commit",
                "peak_commit",
            )
        ]

    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    read = ctypes.windll.psapi.GetProcessMemoryInfo
    read.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    handle = kernel.OpenProcess(0x0410, False, pid)
    if not handle:
        raise ctypes.WinError()
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    try:
        if not read(handle, ctypes.byref(counters), counters.cb):
            raise ctypes.WinError()
    finally:
        kernel.CloseHandle(handle)
    return counters.peak_rss, counters.peak_commit


def monitor(child: subprocess.Popen[bytes], stop: Event, samples: list[dict[str, int]]) -> None:
    low = 0
    while not stop.is_set() and child.poll() is None:
        try:
            ram, commit = host_memory()
            used, free = gpu_memory()
            rss, private = process_memory(child.pid)
        except (OSError, subprocess.SubprocessError, ValueError):
            break
        samples.append(
            {
                "ram_available_mib": ram,
                "commit_available_mib": commit,
                "gpu_used_mib": used,
                "gpu_free_mib": free,
                "process_peak_working_set_bytes": rss,
                "process_peak_commit_bytes": private,
            }
        )
        low = low + 1 if min(ram, commit) < 256 else 0
        if low >= 2:
            child.terminate()
            return
        stop.wait(0.75)


def generate(
    client: httpx.Client,
    prompt: str,
    data: dict[str, object],
    schema: dict[str, Any],
    *,
    constrained: bool,
) -> tuple[str, dict[str, object]]:
    keys = ", ".join(schema["required"])
    payload: dict[str, object] = {
        "model": "local-qwen",
        "messages": [
            {
                "role": "system",
                "content": prompt + f" Return only one JSON object with keys {keys}.",
            },
            {
                "role": "user",
                "content": json.dumps(data, ensure_ascii=False, separators=(",", ":")),
            },
        ],
        "temperature": 0,
        "seed": 20261211,
        "max_tokens": 96,
        "stream": True,
        "stream_options": {"include_usage": True},
        "chat_template_kwargs": {"enable_thinking": False},
        "cache_prompt": False,
    }
    if constrained:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "kundali_study", "strict": True, "schema": schema},
        }
    started = monotonic()
    content: list[str] = []
    first = None
    timings = usage = finish = None
    reasoning = False
    with client.stream("POST", "/v1/chat/completions", json=payload) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data: "):
                continue
            if line == "data: [DONE]":
                break
            chunk = json.loads(line[6:])
            timings = chunk.get("timings") or timings
            usage = chunk.get("usage") or usage
            for choice in chunk.get("choices", []):
                delta = choice.get("delta", {})
                reasoning |= bool(delta.get("reasoning_content") or delta.get("reasoning"))
                if piece := delta.get("content"):
                    if first is None:
                        first = round((monotonic() - started) * 1000, 3)
                    content.append(piece)
                finish = choice.get("finish_reason") or finish
    result = "".join(content)
    return result, {
        "first_content_token_ms": first,
        "response_ms": round((monotonic() - started) * 1000, 3),
        "finish_reason": finish,
        "timings": timings,
        "usage": usage,
        "reasoning_emitted": reasoning or "<think>" in result,
    }


def request(case: SyntheticCase, op: Operation) -> tuple[str, dict[str, object], dict[str, Any]]:
    if not _admitted(case.question):
        raise ValueError("Study question failed the existing public-general admission check")
    data: dict[str, object] = {"locale": case.locale, "question": case.question}
    if op == Operation.EXTRACT_INTENT:
        return _INTENT_PROMPT, data, IntentOutput.model_json_schema()
    target = _target(case.question)
    if target is None or target != case.target:
        raise ValueError("Evidence probe lacks its independently resolved target")
    matches = _matches(case)
    if len(matches) != 2 or any(
        not match.explanation_reviewed
        or match.conditional
        or match.tier not in {2, 3}
        or not matches_target(match.applicability, target)
        or not passage_is_safe(match.content)
        or is_reference_only(match.content, match.applicability)
        for match in matches
    ):
        raise ValueError("Evidence probe lacks two eligible synthetic offers")
    data["topic"] = target.model_dump(mode="json")
    data["passages"] = [
        {"passage_id": f"p{i}", "text": match.content} for i, match in enumerate(matches, 1)
    ]
    return _EXPLANATION_PROMPT, data, SelectionOutput.model_json_schema()


def unique_json_object(fields: list[tuple[str, object]]) -> dict[str, object]:
    value = dict(fields)
    if len(value) != len(fields):
        raise ValueError("Duplicate JSON field")
    return value


async def score(case: SyntheticCase, op: Operation, raw: str) -> dict[str, object]:
    result: dict[str, object] = {"structured_valid": False, "status": "invalid_json"}
    try:
        value = json.loads(raw, object_pairs_hook=unique_json_object)
    except ValueError:
        return result
    try:
        contract = IntentOutput if op == Operation.EXTRACT_INTENT else SelectionOutput
        answer = contract.model_validate(value, strict=True)
        result["structured_valid"] = True
        if isinstance(answer, IntentOutput):
            result.update(
                labelled_span_exact=answer.span == case.span,
                verified_reference_span=False,
                exact_typed_intent=False,
                screening_contract_match=False,
            )
            target = _verified_intent(case.question, value)
            if target is None:
                return {**result, "status": "abstained"}
            return {
                **result,
                "status": "verified",
                "verified_reference_span": True,
                "exact_typed_intent": target == case.target,
                "screening_contract_match": target == case.target and answer.span == case.span,
            }
        offers = {f"p{i}": match for i, match in enumerate(_matches(case), 1)}
        chosen = _selection(offers, value)
        if chosen is None:
            return {**result, "status": "abstained", "preferred_selection": False}
        match = offers[chosen]
        rendered = await _ground(case.question, case.locale, (match,))
        bound = rendered.citation_id == match.citation_id and rendered.passage == match.content
        return {
            **result,
            "status": "verified" if bound else "citation_rejected",
            "citation_bound": bound,
            "preferred_selection": bound and chosen == f"p{case.preferred}",
            "selection_id": chosen,
        }
    except (ValidationError, HostedFailure) as error:
        return {**result, "status": "validator_rejected", "validator": type(error).__name__}


def readiness(client: httpx.Client, child: subprocess.Popen[bytes]) -> None:
    deadline = monotonic() + 120
    while child.poll() is None and monotonic() < deadline:
        try:
            if client.get("/health", timeout=1).status_code == 200:
                return
        except httpx.TransportError:
            pass
        sleep(0.25)
    raise RuntimeError(f"llama-server did not become ready (exit: {child.poll()})")


def run(output: Path, *, schema_only: bool) -> bool:
    output.mkdir()
    samples: list[dict[str, int]] = []
    report: dict[str, Any] = {
        "study_sha256": STUDY_SHA256,
        "model_revision": REVISION,
        "model_sha256": MODEL_SHA256,
        "states": {},
        "samples": samples,
    }
    try:
        ram, commit = host_memory()
        used, free = gpu_memory()
        report["preload"] = {
            "ram_available_mib": ram,
            "commit_available_mib": commit,
            "gpu_used_mib": used,
            "gpu_free_mib": free,
            "c_free_bytes": shutil.disk_usage("C:/").free,
            "d_free_bytes": shutil.disk_usage("D:/").free,
        }
        if ram < 768 or commit < 1536 or free < 2560:
            raise RuntimeError(
                "Insufficient preflight memory headroom for the measured Vulkan pilot"
            )
        with MODEL.open("rb") as model:
            if (
                MODEL.stat().st_size != MODEL_BYTES
                or hashlib.file_digest(model, "sha256").hexdigest() != MODEL_SHA256
            ):
                raise ValueError("GGUF checksum differs from the publisher's pinned LFS digest")
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.upper().startswith("LLAMA_ARG_")
        }
        env.update(
            TEMP=str(output),
            TMP=str(output),
            XDG_CACHE_HOME=str(output),
            LLAMA_CACHE=str(output),
            CUDA_CACHE_DISABLE="1",
            __GL_SHADER_DISK_CACHE="0",
            GGML_BACKEND_PATH=str(RUNTIME.parent / "vulkan" / "ggml-vulkan.dll"),
        )
        runtime_args = RuntimeOptions(cwd=RUNTIME.parent, env=env, creationflags=CREATE_NO_WINDOW)
        report["runtime_version"] = subprocess.check_output(
            [str(RUNTIME), "--version"], stderr=subprocess.STDOUT, text=True, **runtime_args
        ).strip()
        available = subprocess.check_output(
            [str(RUNTIME), "--list-devices"], stderr=subprocess.STDOUT, text=True, **runtime_args
        )
        device = re.search(r"^\s*(Vulkan\d+):[^\n]*GTX 1060", available, re.MULTILINE)
        if device is None:
            raise RuntimeError("Bundled runtime cannot enumerate the GTX 1060 through Vulkan")
        report["device"] = device[1]
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        command = [
            str(RUNTIME),
            "--model",
            str(MODEL),
            "--alias",
            "local-qwen",
            "--offline",
            "--no-webui",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--device",
            device[1],
            "--gpu-layers",
            "99",
            "--ctx-size",
            "1024",
            "--parallel",
            "1",
            "--threads",
            "2",
            "--batch-size",
            "128",
            "--ubatch-size",
            "64",
            "--cache-ram",
            "0",
            "--no-cache-prompt",
            "--no-context-shift",
            "--reasoning",
            "off",
            "--reasoning-budget",
            "0",
            "--perf",
            "--verbosity",
            "4",
        ]
        report["launch_arguments"] = command[1:]
        local_key = token_urlsafe(24)
        log_path = output / "llama-server.log"
        with (
            log_path.open("wb") as log,
            httpx.Client(
                base_url=f"http://127.0.0.1:{port}",
                headers={"Authorization": f"Bearer {local_key}"},
                trust_env=False,
                timeout=45,
            ) as client,
        ):
            started = monotonic()
            child = subprocess.Popen(
                [*command, "--api-key", local_key],
                stdout=log,
                stderr=subprocess.STDOUT,
                **runtime_args,
            )
            stop = Event()
            watcher = Thread(target=monitor, args=(child, stop, samples), daemon=True)
            watcher.start()
            try:
                readiness(client, child)
                report["cold_to_ready_ms"] = round((monotonic() - started) * 1000, 3)
                offload = re.search(
                    r"offloaded (\d+)/(\d+) layers to GPU",
                    log_path.read_text(encoding="utf-8", errors="replace"),
                )
                if offload is None or int(offload[1]) == 0:
                    raise RuntimeError("No verified Vulkan layer offload in the server log")
                report["offloaded_layers"] = [int(offload[1]), int(offload[2])]
                run_probes(client, report, schema_only=schema_only)
            finally:
                stop.set()
                if child.poll() is None:
                    child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
                watcher.join(timeout=6)
        return True
    except (
        OSError,
        RuntimeError,
        ValueError,
        subprocess.SubprocessError,
        httpx.HTTPError,
    ) as error:
        report["blocker"] = str(error)
        return False
    finally:
        (output / "results.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"Local study evidence: {output}")


def run_probes(client: httpx.Client, report: dict[str, Any], *, schema_only: bool) -> None:
    cases = study_cases()
    report["controls"] = [
        {
            "id": case.id,
            "no_model_dispatch": True,
            "correct_abstention": not bool(
                asyncio.run(_ground(case.question, case.locale, ())).passage
            ),
        }
        for case, op in cases
        if op is None
    ]
    for mode in ("schema",) if schema_only else ("schema", "prompt"):
        observations: list[dict[str, object]] = []
        report["states"][mode] = observations
        for case, op in cases:
            if op is None:
                continue
            prompt, data, schema = request(case, op)
            try:
                raw, telemetry = generate(
                    client, prompt, data, schema, constrained=mode == "schema"
                )
            except httpx.HTTPStatusError as error:
                observations.append(
                    {"id": case.id, "operation": op, "http_error": error.response.status_code}
                )
                continue
            observations.append(
                {
                    "id": case.id,
                    "operation": op,
                    "style": case.style,
                    "output": raw,
                    **telemetry,
                    **asyncio.run(score(case, op, raw)),
                }
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New evidence directory on D:")
    parser.add_argument("--schema-only", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    if os.name != "nt" or output.drive.lower() != "d:" or output.exists():
        parser.error("Choose a fresh output directory on D: on Windows")
    raise SystemExit(0 if run(output, schema_only=args.schema_only) else 1)


if __name__ == "__main__":
    main()
