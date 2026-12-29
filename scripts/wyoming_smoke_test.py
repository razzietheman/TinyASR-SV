#!/usr/bin/env python3
"""Real-model Wyoming smoke test for TinyASR SV (stdlib only, no pip packages needed).

Starts wyoming-tinyasr with the real TinyASR model + Silero VAD on a free local port and checks:
  1. describe -> info (TinyASR SV service present, Swedish supported)
  2. ping -> pong
  3. Swedish speech sample -> non-empty transcript with low WER (default reference <= 20 % WER)
  4. Regional language code "sv-SE" accepted (maps to "sv")
  5. Pure digital silence -> empty transcript (Silero VAD gating, no hallucinations)
  6. Unsupported language ("en") -> Wyoming error event (language guard)

Usage:
  python3 scripts/wyoming_smoke_test.py \
    --binary tinyasr/target/release/wyoming-tinyasr \
    --model /path/model.tzf --vad /path/silero_vad.onnx \
    [--phrases-file phrases.txt --phrases-score 2.0]
"""

import argparse
from pathlib import Path
import json
import re
import socket
import subprocess
import sys
import tempfile
import time
import wave

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FIXTURE = REPO_ROOT / "tinyasr/tests/fixtures/sv_sample.wav"
DEFAULT_REF_TEXT = "det har gett oss tåget, bilen och många andra transportmedel"


def normalize(text: str) -> list[str]:
    text = text.lower()
    text = re.sub(r"[^\w\såäöéü]", " ", text, flags=re.UNICODE)
    return " ".join(text.split()).split()


def wer_errors(ref: str, hyp: str) -> tuple[int, int]:
    r, h = normalize(ref), normalize(hyp)
    if not r:
        return (0 if not h else 1), 0
    prev = list(range(len(h) + 1))
    for i, rw in enumerate(r, 1):
        cur = [i]
        for j, hw in enumerate(h, 1):
            cost = 0 if rw == hw else 1
            cur.append(min(cur[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1], len(r)


class WyomingClient:
    """Minimal blocking Wyoming client over a TCP socket."""

    def __init__(self, host: str, port: int, timeout: float = 60.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        self.f = self.sock.makefile("rb")

    def close(self):
        try:
            self.f.close()
        finally:
            self.sock.close()

    def send(self, kind: str, data=None, payload: bytes = b""):
        hdr: dict = {"type": kind}
        if data is not None:
            hdr["data"] = data
        if payload:
            hdr["payload_length"] = len(payload)
        blob = (json.dumps(hdr) + "\n").encode("utf-8")
        if payload:
            blob += payload
        self.sock.sendall(blob)

    def _read_exact(self, n: int) -> bytes:
        out = bytearray()
        while len(out) < n:
            chunk = self.f.read(n - len(out))
            if not chunk:
                raise ConnectionError("Anslutningen stängdes mitt i ett Wyoming-svar")
            out.extend(chunk)
        return bytes(out)

    def recv(self):
        line = self.f.readline()
        if not line:
            raise ConnectionError("Servern stängde anslutningen utan svar")
        hdr = json.loads(line.decode("utf-8"))
        data = dict(hdr.get("data") or {})
        if hdr.get("data_length"):
            extra = json.loads(self._read_exact(hdr["data_length"]).decode("utf-8"))
            if isinstance(extra, dict):
                data.update(extra)
        payload = b""
        if hdr.get("payload_length"):
            payload = self._read_exact(hdr["payload_length"])
        return hdr["type"], data

    def wait_for(self, expected: set[str], timeout: float = 60.0) -> tuple[str, dict]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            kind, data = self.recv()
            if kind in expected:
                return kind, data
            if kind == "error" and "error" not in expected:
                raise AssertionError(f"Oväntat Wyoming error-svar: {data}")
        raise AssertionError(f"Timeout: inget av {sorted(expected)} mottogs inom {timeout} s")

    def transcribe(self, pcm: bytes, language: str | None = "sv") -> tuple[str, dict]:
        tdata = {}
        if language is not None:
            tdata["language"] = language
        self.send("transcribe", tdata)
        self.send("audio-start", {"rate": 16000, "width": 2, "channels": 1})
        step = 16000 * 2  # 1 second chunks
        for i in range(0, len(pcm), step):
            self.send(
                "audio-chunk",
                {"rate": 16000, "width": 2, "channels": 1},
                pcm[i : i + step],
            )
        self.send("audio-stop", {})
        return self.wait_for({"transcript", "error"})


def main() -> int:
    parser = argparse.ArgumentParser(description="TinyASR SV real-model Wyoming smoke test")
    parser.add_argument("--binary", required=True, help="Path to compiled wyoming-tinyasr binary")
    parser.add_argument("--model", required=True, help="Path to unpacked model.tzf")
    parser.add_argument("--vad", required=True, help="Path to silero_vad.onnx")
    parser.add_argument("--phrases-file", help="Optional phrases file to pass via --phrases")
    parser.add_argument("--phrases-score", default="2.0", help="Value for --phrases-score")
    parser.add_argument("--threads", default="4", help="Value for --threads")
    parser.add_argument("--beam", default="4", help="Value for --beam")
    parser.add_argument("--fixture", default=str(DEFAULT_FIXTURE), help="16 kHz mono PCM16 WAV")
    parser.add_argument("--ref-text", default=DEFAULT_REF_TEXT, help="Expected Swedish reference text")
    parser.add_argument("--max-wer", type=float, default=0.2, help="Max allowed WER (0.2 = 20 %%)")
    parser.add_argument("--startup-timeout", type=float, default=90.0)
    args = parser.parse_args()

    if not Path(args.binary).is_file():
        print(
            f"Hittar inte kompilerad serverbinär: {args.binary}\n"
            "Kör 'cargo build --release --locked' först (cargo test bygger bara testbinären).",
            file=sys.stderr,
        )
        return 2

    with wave.open(args.fixture, "rb") as w:
        assert w.getnchannels() == 1, "Fixture must be mono"
        assert w.getsampwidth() == 2, "Fixture must be 16-bit PCM"
        assert w.getframerate() == 16000, "Fixture must be 16 kHz"
        speech_pcm = w.readframes(w.getnframes())

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    cmd = [
        args.binary,
        "--model", args.model,
        "--vad", args.vad,
        "--listen", f"127.0.0.1:{port}",
        "--language", "sv",
        "--threads", str(args.threads),
        "--beam", str(args.beam),
    ]
    if args.phrases_file:
        cmd += ["--phrases", args.phrases_file, "--phrases-score", str(args.phrases_score)]

    print(f"[smoke] Startar {args.binary} på 127.0.0.1:{port} ...", flush=True)
    log_file = tempfile.NamedTemporaryFile(mode="w+t", prefix="tinyasr-smoke-", suffix=".log", delete=False)
    log_path = Path(log_file.name)
    failed = True
    proc = None
    client = None
    try:
        proc = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + args.startup_timeout
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"Servern avslutades direkt med kod {proc.returncode}")
            try:
                client = WyomingClient("127.0.0.1", port, timeout=45.0)
                break
            except OSError:
                time.sleep(0.2)
        if client is None:
            raise RuntimeError(f"Servern svarade inte på port {port} inom {args.startup_timeout} s")

        # 1. describe -> info
        client.send("describe", {})
        kind, data = client.wait_for({"info"})
        assert kind == "info"
        asr = data.get("asr") or []
        assert asr, "info innehåller ingen ASR-tjänst"
        models = asr[0].get("models") or []
        all_langs = [lang for m in models for lang in (m.get("languages") or [])]
        assert "sv" in all_langs, f"Svenska 'sv' saknas i annonserade språk: {all_langs}"
        print(f"[smoke] OK 1/6 describe/info: namn={asr[0].get('name')!r}, språk={all_langs}", flush=True)

        # 2. ping -> pong
        client.send("ping", {"text": "hej"})
        kind, data = client.wait_for({"pong"})
        assert data.get("text") == "hej", f"pong returnerade fel text: {data}"
        print("[smoke] OK 2/6 ping/pong", flush=True)

        # 3. Real Swedish speech
        kind, data = client.transcribe(speech_pcm, "sv")
        assert kind == "transcript", f"Förväntade transcript för svensk tal, fick {kind}: {data}"
        text = data.get("text", "")
        errs, nwords = wer_errors(args.ref_text, text)
        ratio = errs / nwords if nwords else 1.0
        print(f"[smoke] Tal: {text!r} (referens {nwords} ord, WER={ratio:.0%})", flush=True)
        assert len(normalize(text)) >= 5, f"För kort/tom transkribering: {text!r}"
        assert ratio <= args.max_wer, f"WER {ratio:.0%} överstiger gränsen {args.max_wer:.0%} ({errs}/{nwords} fel)"
        print(f"[smoke] OK 3/6 svensk transkribering (WER {ratio:.0%} <= {args.max_wer:.0%})", flush=True)

        # 4. Regional variant sv-SE
        kind, data = client.transcribe(speech_pcm, "sv-SE")
        assert kind == "transcript", f"sv-SE avvisades: {data}"
        assert data.get("language") == "sv", f"sv-SE mappades inte till sv: {data}"
        assert data.get("text", "").strip(), "sv-SE gav tom text på tydligt tal"
        print("[smoke] OK 4/6 språkvariant sv-SE", flush=True)

        # 5. Silence -> VAD gate -> empty transcript
        silence_pcm = b"\x00\x00" * 16000  # 1.0 s of digital silence
        kind, data = client.transcribe(silence_pcm, "sv")
        assert kind == "transcript", f"Tystnad gav error: {data}"
        assert data.get("text", "").strip() == "", f"Tystnad gav hallucinerad text: {data}"
        print("[smoke] OK 5/6 tystnad filtreras av VAD (tom text)", flush=True)

        # 6. Unsupported language -> error
        kind, data = client.transcribe(speech_pcm, "en")
        assert kind == "error", f"Engelska 'en' borde ge error, fick {kind}: {data}"
        print(f"[smoke] OK 6/6 språkspärr avvisar 'en' ({data.get('code')})", flush=True)

        failed = False
        print("\n[smoke] ALLA 6 RÖKTESTER GODKÄNDA!", flush=True)
        return 0
    except Exception as exc:
        print(f"\n[smoke] FEL: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        if client is not None:
            client.close()
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        log_file.close()
        try:
            content = log_path.read_text(encoding="utf-8", errors="replace")
            print("--- Serverlogg (sista 25 raderna) ---", file=sys.stderr if failed else sys.stdout)
            stream = sys.stderr if failed else sys.stdout
            for line in content.splitlines()[-25:]:
                print(line, file=stream)
            stream.flush()
        finally:
            log_path.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
