#!/usr/bin/env python3
"""Keep TinyASR SV in sync with its two upstream projects.

Tracked upstreams (pinned by exact commit in upstream.json):
  1. dkaraush/tinyasr            -> core library + INT4 model + Silero VAD (built in Dockerfile)
  2. jarekmor/TinyASR_HomeAssistant -> Wyoming wrapper (src/*.rs, patches/*.patch, Cargo.toml)

How a sync run works:
  - Wrapper files are three-way merged (git merge-file): our local base is current repo,
    base = wrapper_rev (old), theirs = target wrapper commit.
  - patches/*.patch are three-way merged from wrapper, then tested against the target
    dkaraush/tinyasr commit. If plain `git apply` fails, `git apply --3way` is attempted;
    if that resolves cleanly without conflicts, a fresh unified diff is regenerated.
  - A clean build tree is assembled in a temp dir (mirroring tinyasr/Dockerfile), patches
    are verified to apply with plain `git apply` (no .git needed), Cargo.lock is refreshed,
    `cargo test --release --locked` and `cargo build --release --locked` run, and the
    real-model Wyoming smoke test (scripts/wyoming_smoke_test.py) must pass.
  - ONLY IF ALL STEPS PASS are files written to the real repository: sources, patches,
    Cargo.lock, upstream.json, Dockerfile ARG defaults, NOTICE.md (root + tinyasr/) SHAs and
    TinyASR license info, version bump in tinyasr/config.yaml and a new CHANGELOG.md entry.

Exit codes:
  0 = OK (either up to date, or repo updated successfully)
  2 = Blocked by merge/patch conflict or failed tests -> workflow opens a GitHub issue
  1 = Unexpected script/tooling error

Stdlib only (uses `git` and `cargo` executables).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parent.parent

WRAPPER_EXTRA_WATCH = [
    "Dockerfile",
    "README.md",
    "compose.yaml",
    "repository.yaml",
    "phrases.txt",
    "docs",
    "tinyasr",
]


class SyncConflict(Exception):
    """Needs human resolution; do not modify repo or auto-merge."""


class SyncVerifyError(Exception):
    """Candidate upstream failed build, unit tests or real-model smoke test."""


# ---------------------------------------------------------------------------
# Pure helpers (unit-tested in tinyasr/tests/test_sync_upstream.py)
# ---------------------------------------------------------------------------

def bump_version(version: str, level: str = "patch") -> str:
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)", version.strip())
    if not m:
        raise ValueError(f"Kan inte tolka semantisk version: {version!r}")
    major, minor, patch = (int(x) for x in m.groups())
    if level == "major":
        return f"{major + 1}.0.0"
    if level == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def render_dockerfile_args(text: str, tinyasr_rev: str, model: str) -> str:
    new_text, n1 = re.subn(
        r"(?m)^ARG TINYASR_REV=.*$", f"ARG TINYASR_REV={tinyasr_rev}", text
    )
    new_text, n2 = re.subn(r"(?m)^ARG MODEL=.*$", f"ARG MODEL={model}", new_text)
    if n1 != 1 or n2 != 1:
        raise RuntimeError("Hittar inte ARG TINYASR_REV / ARG MODEL i tinyasr/Dockerfile")
    return new_text


def update_notice_shas(text: str, tinyasr_rev: str, wrapper_rev: str) -> str:
    new_text, n1 = re.subn(
        r"(- \*\*Fastställd version vid bygget:\*\* commit `)[0-9a-f]{40}(`)",
        rf"\g<1>{tinyasr_rev}\g<2>",
        text,
    )
    new_text, n2 = re.subn(
        r"(- \*\*Fastställd bas:\*\* commit `)[0-9a-f]{40}(`)",
        rf"\g<1>{wrapper_rev}\g<2>",
        new_text,
    )
    if n1 != 1 or n2 != 1:
        raise RuntimeError("Hittar inte commit-raderna i NOTICE.md för automatisk uppdatering")
    return new_text


TINYASR_INLINE_LICENSE_RE = re.compile(
    r"(\[TinyASR\]\(https://github\.com/dkaraush/tinyasr\) av Dmitrii Karaush \()"
    r"(GPL-3\.0-or-later|Apache-2\.0|MIT)"
)


def detect_tinyasr_license(
    cargo_toml: bytes | str | None,
    license_text: bytes | str | None,
) -> str:
    """Fastställ TinyASR:s SPDX-licens vid en given commit från Cargo.toml (eller LICENSE)."""
    if cargo_toml is not None:
        text = (
            cargo_toml.decode("utf-8", errors="replace")
            if isinstance(cargo_toml, bytes)
            else cargo_toml
        )
        m = re.search(r'(?m)^license\s*=\s*["\']([^"\']+)["\']', text)
        if m:
            return m.group(1).strip()
    if license_text is not None:
        text = (
            license_text.decode("utf-8", errors="replace")
            if isinstance(license_text, bytes)
            else license_text
        )
        head = text[:2000]
        if "Apache License" in head and "Version 2.0" in head:
            return "Apache-2.0"
        if "GNU GENERAL PUBLIC LICENSE" in head and "Version 3" in head:
            return "GPL-3.0-or-later"
        if "MIT License" in head:
            return "MIT"
    raise SyncVerifyError("Kunde inte fastställa TinyASR:s licens från Cargo.toml eller LICENSE")


def tinyasr_license_notice_line(spdx: str, model: str, has_license_exception: bool) -> str:
    base = (
        f"- **Licens:** {spdx} (gäller bibliotek och modellvikter enligt TinyASR:s `Cargo.toml` och `LICENSE` "
        f"vid den fastställda commiten, inklusive `{model}.tzf.gz` som packas upp i Docker-imagen)"
    )
    if spdx == "Apache-2.0":
        return (
            f"{base}. Licensfilen medföljer i imagen under "
            "`/usr/share/licenses/tinyasr-sv/LICENSE-TinyASR`."
        )
    if spdx.startswith("GPL-3.0"):
        exc = (
            ", med TinyASR:s tillägglighetsrätt enligt GPL version 3 paragraf 7 för app-butiker "
            "(`LICENSE-EXCEPTION.md`, medföljer i imagen under `/usr/share/licenses/tinyasr-sv/`)"
            if has_license_exception
            else ""
        )
        return (
            f"{base}{exc}. Licensfilen medföljer i imagen under "
            "`/usr/share/licenses/tinyasr-sv/LICENSE-TinyASR`."
        )
    return f"{base}. Se `/usr/share/licenses/tinyasr-sv/LICENSE-TinyASR` i imagen."


def update_notice_license(text: str, spdx: str, model: str, has_license_exception: bool) -> str:
    """Uppdatera licensraden i TinyASR-avsnittet av NOTICE.md utan att röra wrapperns licensrad."""
    start = text.find("### TinyASR")
    if start == -1:
        raise RuntimeError("Hittar inte avsnittet '### TinyASR' i NOTICE.md")
    nxt = text.find("\n### ", start + len("### TinyASR"))
    end = nxt if nxt != -1 else len(text)
    section = text[start:end]
    new_section, n = re.subn(
        r"(?m)^- \*\*Licens:\*\* .*$",
        lambda _m: tinyasr_license_notice_line(spdx, model, has_license_exception),
        section,
        count=1,
    )
    if n != 1:
        raise RuntimeError("Hittar inte licensraden i TinyASR-avsnittet i NOTICE.md")
    return text[:start] + new_section + text[end:]


def update_tinyasr_license_in_text(text: str, spdx: str) -> str:
    """Byt SPDX-länken/licenssträngen efter TinyASR-namnet i README/DOCS, lämna övriga licenser."""
    return TINYASR_INLINE_LICENSE_RE.sub(lambda m: m.group(1) + spdx, text)


def update_changelog(text: str, new_version: str, today: str, body: str) -> str:
    entry = f"## {new_version} ({today})\n\n{body.strip()}\n\n"
    idx = text.find("\n## ")
    if idx == -1:
        return text.rstrip() + "\n\n" + entry
    return text[: idx + 1] + entry + text[idx + 1 :]


def update_config_version(text: str, new_version: str) -> str:
    new_text, n = re.subn(
        r'(?m)^version:\s*["\']?[^"\'\n]+["\']?\s*$',
        f'version: "{new_version}"',
        text,
    )
    if n != 1:
        raise RuntimeError("Hittar inte version-raden i tinyasr/config.yaml")
    return new_text


def read_options_defaults(config_yaml_text: str) -> tuple[list[str], str]:
    """Extract options.phrases and options.phrases_score without external YAML packages."""
    lines = config_yaml_text.splitlines()
    phrases: list[str] = []
    score = "2.0"
    in_options = False
    in_phrases = False
    phrases_indent = 0
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if indent == 0:
            in_options = stripped == "options:"
            in_phrases = False
            continue
        if not in_options:
            continue
        if indent == 2:
            in_phrases = stripped == "phrases:"
            phrases_indent = indent
            if stripped.startswith("phrases_score:"):
                score = stripped.split(":", 1)[1].strip().strip('"').strip("'")
            continue
        if in_phrases and indent > phrases_indent and stripped.startswith("- "):
            val = stripped[2:].strip()
            if (val.startswith('"') and val.endswith('"')) or (
                val.startswith("'") and val.endswith("'")
            ):
                val = val[1:-1]
            phrases.append(val)
    return phrases, score


def three_way_merge_bytes(
    ours: bytes | None,
    base: bytes | None,
    theirs: bytes | None,
    label: str,
) -> bytes | None:
    """Merge changes base->theirs into ours. Returns new content (None = delete file)."""
    if base == theirs:
        return ours
    if base is None and theirs is not None:
        if ours is not None and ours != theirs:
            raise SyncConflict(f"{label}: filen är ny i upstream men finns redan lokalt med annat innehåll.")
        return theirs
    if theirs is None:
        if ours == base or ours is None:
            return None
        raise SyncConflict(
            f"{label}: filen har tagits bort i upstream men är ändrad lokalt hos oss. "
            "Avgör manuellt om filen ska tas bort eller behållas."
        )
    with tempfile.TemporaryDirectory(prefix="merge3-") as td:
        p_ours = Path(td) / "ours"
        p_base = Path(td) / "base"
        p_theirs = Path(td) / "theirs"
        p_ours.write_bytes(ours if ours is not None else b"")
        p_base.write_bytes(base)
        p_theirs.write_bytes(theirs)
        proc = subprocess.run(
            ["git", "merge-file", "-p", "--marker-size=7", str(p_ours), str(p_base), str(p_theirs)],
            capture_output=True,
        )
        if proc.returncode == 0:
            return proc.stdout
        if proc.returncode > 0:
            raise SyncConflict(
                f"{label}: {proc.returncode} kodkonflikt(er) mellan våra ändringar och upstream."
            )
        raise RuntimeError(f"git merge-file kraschade för {label}: {proc.stderr.decode(errors='replace')}")


# ---------------------------------------------------------------------------
# Subprocess & git helpers
# ---------------------------------------------------------------------------

def run(
    cmd: list[str],
    cwd: Path | None = None,
    check: bool = True,
    timeout: int = 1800,
) -> subprocess.CompletedProcess:
    printable = " ".join(str(c) for c in cmd)
    print(f"$ {printable}", flush=True)
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"Kommando misslyckades (kod {proc.returncode}): {printable}\n"
            f"{(proc.stderr or '')[-3000:]}"
        )
    return proc


def ensure_git_repo(path: Path, url: str) -> None:
    if not (path / ".git").exists():
        path.mkdir(parents=True, exist_ok=True)
        run(["git", "init", "-q"], cwd=path)
        run(["git", "remote", "add", "origin", url], cwd=path)
    run(["git", "remote", "set-url", "origin", url], cwd=path)
    run(["git", "fetch", "-q", "--filter=blob:none", "origin"], cwd=path, timeout=600)


def resolve_remote_branch(url: str, branch: str) -> str:
    out = run(["git", "ls-remote", url, f"refs/heads/{branch}"], timeout=60).stdout.strip()
    if not out:
        raise RuntimeError(f"Hittar inte branch {branch} i {url}")
    return out.split()[0]


def resolve_commit(repo: Path, rev: str) -> str:
    rev = rev.strip()
    # Make sure commit object exists locally
    proc = run(["git", "cat-file", "-e", f"{rev}^{{commit}}"], cwd=repo, check=False)
    if proc.returncode != 0:
        run(["git", "fetch", "-q", "--filter=blob:none", "origin", rev], cwd=repo, timeout=600)
    return run(["git", "rev-parse", f"{rev}^{{commit}}"], cwd=repo).stdout.strip()


def git_show(repo: Path, rev: str, path: str) -> bytes | None:
    exists = subprocess.run(
        ["git", "cat-file", "-e", f"{rev}:{path}"], cwd=repo, capture_output=True
    )
    if exists.returncode != 0:
        return None
    proc = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=repo, capture_output=True, check=True)
    return proc.stdout


def git_ls(repo: Path, rev: str, prefix: str) -> list[str]:
    out = run(["git", "ls-tree", "-r", "--name-only", rev, "--", prefix], cwd=repo).stdout
    return [line.strip() for line in out.splitlines() if line.strip()]


def git_object_sha(repo: Path, rev: str, path: str) -> str:
    """Blob- eller träd-SHA för en sökväg (fungerar även för kataloger och saknade sökvägar)."""
    proc = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{rev}:{path}"],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip() if proc.returncode == 0 else ""


def git_commits(repo: Path, old: str, new: str, limit: int = 25) -> list[str]:
    out = run(
        ["git", "log", "--no-merges", f"--format=%h %s", f"--max-count={limit + 1}", f"{old}..{new}"],
        cwd=repo,
    ).stdout.strip()
    if not out:
        return []
    lines = out.splitlines()
    if len(lines) > limit:
        return lines[:limit] + [f"… samt {len(lines) - limit} ytterligare commits (se compare-länk)"]
    return lines


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# Patch application against target TinyASR core
# ---------------------------------------------------------------------------

def try_apply_patches_plain(tiny_repo: Path, patches: dict[str, bytes]) -> tuple[bool, str]:
    run(["git", "reset", "--hard", "HEAD", "-q"], cwd=tiny_repo)
    run(["git", "clean", "-fdq"], cwd=tiny_repo)
    if not patches:
        return True, "inga patchar"
    with tempfile.TemporaryDirectory(prefix="patches-") as td:
        pdir = Path(td)
        for name, content in patches.items():
            (pdir / name).write_bytes(content)
        for name in sorted(patches):
            proc = run(
                ["git", "apply", "--whitespace=nowarn", str(pdir / name)],
                cwd=tiny_repo,
                check=False,
            )
            if proc.returncode != 0:
                return False, f"{name}: {(proc.stderr or '').strip()[-800:]}"
    diff = run(["git", "diff", "HEAD", "--stat"], cwd=tiny_repo).stdout.strip()
    if not diff:
        return True, "patcharna gav ingen diff (ändringen finns redan i upstream)"
    return True, "applicerar rent med vanlig git apply"


def prepare_patches(
    tiny_repo: Path,
    target_tinyasr: str,
    merged_patches: dict[str, bytes],
) -> tuple[dict[str, bytes], str]:
    """Return (final_patch_map, status_text) verified to apply cleanly on target_tinyasr."""
    run(["git", "checkout", "-q", "--detach", target_tinyasr], cwd=tiny_repo)
    ok, note = try_apply_patches_plain(tiny_repo, merged_patches)
    if ok and note != "patcharna gav ingen diff (ändringen finns redan i upstream)":
        return merged_patches, note
    if ok:
        return {}, "patches behövdes ej längre (tinyasr har motsvarande ändring i koden nu)"

    # Plain apply failed -> try 3-way merge against git history
    print("[sync] Vanlig git apply misslyckades, testar git apply --3way ...", flush=True)
    run(["git", "reset", "--hard", target_tinyasr, "-q"], cwd=tiny_repo)
    run(["git", "clean", "-fdq"], cwd=tiny_repo)

    with tempfile.TemporaryDirectory(prefix="patches3-") as td:
        pdir = Path(td)
        for name, content in merged_patches.items():
            (pdir / name).write_bytes(content)
        last_err = ""
        for name in sorted(merged_patches):
            proc = run(
                ["git", "apply", "--3way", "--whitespace=nowarn", str(pdir / name)],
                cwd=tiny_repo,
                check=False,
            )
            if proc.returncode != 0:
                last_err = proc.stderr.strip()
                break
            unmerged = run(
                ["git", "diff", "--name-only", "--diff-filter=U"], cwd=tiny_repo
            ).stdout.strip()
            if unmerged:
                raise SyncConflict(
                    f"patches/{name} ger konflikter mot ny TinyASR ({target_tinyasr[:12]}) i filerna: "
                    f"{unmerged.replace(chr(10), ', ')}.\n"
                    "TinyASR:s SIMD-kod (src/kernels.rs) har ändrats på samma rader som sse.patch. "
                    "Uppdatera tinyasr/patches/sse.patch manuellt (eller kontrollera om TinyASR nu har "
                    "inbyggt SSE-stöd så att patchen kan tas bort)."
                )

        if last_err:
            raise SyncConflict(
                f"patches/sse.patch kan varken appliceras rent eller 3-vägs-mergas på TinyASR "
                f"{target_tinyasr[:12]}. Git svarade:\n{last_err[-1200:]}"
            )

        diff = run(["git", "diff", "HEAD", "--binary"], cwd=tiny_repo).stdout.encode("utf-8")
        if not diff.strip():
            return {}, "3-vägs-sammanslagning visade att patchen är införlivad i upstream"

        # Consolidate verified final diff into the single/first patch filename
        names = sorted(merged_patches)
        out_name = names[0] if names else "sse.patch"
        final_patches = {out_name: diff}

        # Strict verification: must apply with plain `git apply` in a NON-git copy (like Docker build!)
        run(["git", "reset", "--hard", target_tinyasr, "-q"], cwd=tiny_repo)
        run(["git", "clean", "-fdq"], cwd=tiny_repo)
        with tempfile.TemporaryDirectory(prefix="nonrepo-check-") as nd:
            ndp = Path(nd)
            for item in Path(tiny_repo).iterdir():
                if item.name != ".git":
                    dest = ndp / item.name
                    if item.is_dir():
                        shutil.copytree(item, dest)
                    else:
                        shutil.copy2(item, dest)
            (ndp / out_name).write_bytes(diff)
            chk = run(
                ["git", "apply", "--check", "--whitespace=nowarn", str(ndp / out_name)],
                cwd=ndp,
                check=False,
            )
            if chk.returncode != 0:
                raise RuntimeError(f"Regenererad patch klarade inte vanlig git apply i icke-git katalog: {chk.stderr}")

        return final_patches, "sse.patch har uppdaterats automatiskt via 3-vägs-sammanslagning mot ny TinyASR"


# ---------------------------------------------------------------------------
# Verification build + real-model smoke test
# ---------------------------------------------------------------------------

def verify_candidate(
    repo_root: Path,
    work: Path,
    tiny_repo: Path,
    target_tinyasr: str,
    wrapper_files: dict[Path, bytes | None],
    final_patches: dict[str, bytes],
    model: str,
) -> tuple[Path, dict]:
    build_dir = work / "verify-build"
    if build_dir.exists():
        shutil.rmtree(build_dir)
    build_dir.mkdir(parents=True)

    # Copy tracked wrapper files + our non-upstream files in tinyasr/src (if any)
    local_src = repo_root / "tinyasr/src"
    if local_src.exists():
        for f in local_src.rglob("*"):
            if f.is_file():
                rel = f.relative_to(repo_root)
                if rel not in wrapper_files:
                    dest = build_dir / rel.relative_to("tinyasr")
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dest)

    for rel, content in wrapper_files.items():
        dest_rel = rel.relative_to("tinyasr")
        dest = build_dir / dest_rel
        if content is None:
            dest.unlink(missing_ok=True)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)

    # Patches directory (mirror Docker COPY patches ./patches)
    patches_dir = build_dir / "patches"
    patches_dir.mkdir(parents=True, exist_ok=True)
    for name, content in final_patches.items():
        (patches_dir / name).write_bytes(content)

    # Clean vendor/tinyasr at target commit + plain git apply without .git (exact Docker steps)
    vendor = build_dir / "vendor/tinyasr"
    vendor.mkdir(parents=True, exist_ok=True)
    run(["git", "init", "-q"], cwd=vendor)
    origin_url = run(["git", "remote", "get-url", "origin"], cwd=tiny_repo).stdout.strip()
    run(["git", "remote", "add", "origin", origin_url], cwd=vendor)
    run(["git", "sparse-checkout", "set", "--no-cone", "/Cargo.toml", "/README.md", "/LICENSE*", "/src/"], cwd=vendor)
    run(["git", "fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", target_tinyasr], cwd=vendor, timeout=600)
    run(["git", "checkout", "-q", "FETCH_HEAD"], cwd=vendor)
    shutil.rmtree(vendor / ".git")
    for p in sorted(patches_dir.glob("*.patch")):
        proc = run(
            ["git", "apply", "--verbose", "--whitespace=nowarn", str(p)],
            cwd=vendor,
            check=False,
        )
        if proc.returncode != 0:
            raise SyncVerifyError(
                f"Verifierad patch {p.name} kunde inte appliceras utan .git i ren klon av TinyASR: {proc.stderr[-1500:]}"
            )

    # Refresh Cargo.lock against new dependencies
    proc = run(["cargo", "generate-lockfile"], cwd=build_dir, check=False, timeout=600)
    if proc.returncode != 0:
        raise SyncVerifyError(f"cargo generate-lockfile misslyckades:\n{proc.stderr[-3000:]}")

    # Model + VAD at target commit
    models_dir = work / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    model_gz = git_show(tiny_repo, target_tinyasr, f"models/{model}.tzf.gz")
    vad_gz = git_show(tiny_repo, target_tinyasr, "models/silero_vad.onnx.gz")
    if model_gz is None or vad_gz is None:
        raise SyncVerifyError(f"Modellen {model}.tzf.gz eller silero_vad.onnx.gz saknas i TinyASR {target_tinyasr}")
    model_bytes = gzip.decompress(model_gz)
    vad_bytes = gzip.decompress(vad_gz)
    model_path = models_dir / "model.tzf"
    vad_path = models_dir / "silero_vad.onnx"
    model_path.write_bytes(model_bytes)
    vad_path.write_bytes(vad_bytes)

    # cargo test + build
    for subcmd in (["cargo", "test", "--release", "--locked"], ["cargo", "build", "--release", "--locked"]):
        proc = run(subcmd, cwd=build_dir, check=False, timeout=2400)
        if proc.returncode != 0:
            raise SyncVerifyError(
                f"`{' '.join(subcmd)}` misslyckades på kandidatversionen:\n"
                f"{(proc.stdout or '')[-3000:]}\n{(proc.stderr or '')[-3000:]}"
            )

    # Real-model Wyoming smoke test with default phrases from config.yaml
    cfg_text = (repo_root / "tinyasr/config.yaml").read_text(encoding="utf-8")
    phrases, score = read_options_defaults(cfg_text)
    phrases_file = work / "phrases.txt"
    phrases_file.write_text("\n".join(phrases) + "\n", encoding="utf-8")

    binary = build_dir / "target/release/wyoming-tinyasr"
    smoke_cmd = [
        sys.executable,
        str(repo_root / "scripts/wyoming_smoke_test.py"),
        "--binary", str(binary),
        "--model", str(model_path),
        "--vad", str(vad_path),
        "--phrases-file", str(phrases_file),
        "--phrases-score", score,
        "--threads", "2",
    ]
    proc = run(smoke_cmd, cwd=repo_root, check=False, timeout=600)
    smoke_output = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode != 0:
        raise SyncVerifyError(f"Ljud-röktestet (Wyoming + riktig modell) misslyckades:\n{smoke_output[-4000:]}")

    info = {
        "model_sha256": sha256_bytes(model_bytes),
        "lockfile": (build_dir / "Cargo.lock").read_bytes(),
        "smoke_tail": "\n".join(smoke_output.splitlines()[-18:]),
    }
    return build_dir, info


# ---------------------------------------------------------------------------
# Main sync flow
# ---------------------------------------------------------------------------

def wrapper_relevant(path: str) -> bool:
    return (
        path == "Cargo.toml"
        or (path.startswith("src/") and path.endswith(".rs"))
        or (path.startswith("patches/") and path.endswith(".patch"))
    )


def sync(args: argparse.Namespace) -> dict:
    repo_root = Path(args.repo_root).resolve()
    upstream_path = repo_root / "upstream.json"
    meta = json.loads(upstream_path.read_text(encoding="utf-8"))

    model = args.model or meta["model"]
    tiny_url = meta["tinyasr_repo"]
    wrap_url = meta["wrapper_repo"]
    old_tiny = meta["tinyasr_rev"]
    old_wrap = meta["wrapper_rev"]

    work = Path(args.work_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    tiny_repo = work / "tinyasr-git"
    wrap_repo = work / "wrapper-git"
    ensure_git_repo(tiny_repo, tiny_url)
    ensure_git_repo(wrap_repo, wrap_url)

    new_tiny = resolve_commit(tiny_repo, args.tinyasr_rev or resolve_remote_branch(tiny_url, meta["tinyasr_branch"]))
    new_wrap = resolve_commit(wrap_repo, args.wrapper_rev or resolve_remote_branch(wrap_url, meta["wrapper_branch"]))

    tiny_changed = new_tiny != old_tiny
    wrap_changed = new_wrap != old_wrap
    summary: dict = {
        "changed": False,
        "tiny_changed": tiny_changed,
        "wrap_changed": wrap_changed,
        "old_tinyasr_rev": old_tiny,
        "new_tinyasr_rev": new_tiny,
        "old_wrapper_rev": old_wrap,
        "new_wrapper_rev": new_wrap,
        "model": model,
        "model_changed": False,
        "new_version": None,
        "old_version": None,
        "tiny_compare_url": f"https://github.com/dkaraush/tinyasr/compare/{old_tiny}...{new_tiny}",
        "wrap_compare_url": f"https://github.com/jarekmor/TinyASR_HomeAssistant/compare/{old_wrap}...{new_wrap}",
        "tiny_commits": git_commits(tiny_repo, old_tiny, new_tiny) if tiny_changed else [],
        "wrap_commits": git_commits(wrap_repo, old_wrap, new_wrap) if wrap_changed else [],
        "extra_watch": [],
    }

    if not tiny_changed and not wrap_changed and not args.force:
        print(f"[sync] Redan uppdaterat. TinyASR={new_tiny[:12]}, wrapper={new_wrap[:12]}.", flush=True)
        return summary

    # 1) Merge wrapper files (Cargo.toml, src/*.rs, patches/*.patch)
    candidate_wrap_paths = set(git_ls(wrap_repo, old_wrap, "src")) | set(git_ls(wrap_repo, new_wrap, "src"))
    candidate_wrap_paths |= set(git_ls(wrap_repo, old_wrap, "patches")) | set(git_ls(wrap_repo, new_wrap, "patches"))
    candidate_wrap_paths |= {"Cargo.toml"}
    rel_paths = sorted(p for p in candidate_wrap_paths if wrapper_relevant(p))

    wrapper_files: dict[Path, bytes | None] = {}
    merged_list: list[str] = []
    for upath in rel_paths:
        lrel = Path("tinyasr") / upath
        base_b = git_show(wrap_repo, old_wrap, upath)
        theirs_b = git_show(wrap_repo, new_wrap, upath)
        lpath = repo_root / lrel
        ours_b = lpath.read_bytes() if lpath.is_file() else None
        merged_b = three_way_merge_bytes(ours_b, base_b, theirs_b, f"jarekmor/{upath}")
        wrapper_files[lrel] = merged_b
        if theirs_b != base_b and ours_b != theirs_b and merged_b != ours_b:
            merged_list.append(str(lrel))
    summary["merged_files"] = merged_list

    # Wrapper patches merged -> pull into patch dict for core patch step
    merged_patches = {
        rel.name: content
        for rel, content in wrapper_files.items()
        if rel.parent == Path("tinyasr/patches") and content is not None
    }

    # Non-vendored wrapper files changed? Surface them in report (not auto-merged)
    extra_watch = []
    for p in WRAPPER_EXTRA_WATCH:
        if git_object_sha(wrap_repo, old_wrap, p) != git_object_sha(wrap_repo, new_wrap, p):
            extra_watch.append(p)
    summary["extra_watch"] = extra_watch

    # TinyASR-licens vid målcommiten (kan ändras uppströms, t.ex. GPL-3.0 -> Apache-2.0).
    tiny_spdx_new = detect_tinyasr_license(
        git_show(tiny_repo, new_tiny, "Cargo.toml"),
        git_show(tiny_repo, new_tiny, "LICENSE"),
    )
    tiny_has_exc_new = git_show(tiny_repo, new_tiny, "LICENSE-EXCEPTION.md") is not None
    tiny_spdx_old = tiny_spdx_new
    if tiny_changed:
        tiny_spdx_old = detect_tinyasr_license(
            git_show(tiny_repo, old_tiny, "Cargo.toml"),
            git_show(tiny_repo, old_tiny, "LICENSE"),
        )
    summary["tinyasr_license"] = tiny_spdx_new
    summary["old_tinyasr_license"] = tiny_spdx_old

    # 2) Patch TinyASR core check / 3-way refresh
    run(["git", "checkout", "-q", "--detach", new_tiny], cwd=tiny_repo)
    final_patches, patch_note = prepare_patches(tiny_repo, new_tiny, merged_patches)
    summary["patch_note"] = patch_note

    # Check whether model weights changed vs previous pin
    old_model_sha = None
    if tiny_changed:
        old_model_gz = git_show(tiny_repo, old_tiny, f"models/{model}.tzf.gz")
        if old_model_gz:
            old_model_sha = sha256_bytes(gzip.decompress(old_model_gz))

    # 3) Full verification (cargo tests, release build, Wyoming real-model smoke test) - always mandatory
    build_dir, vinfo = verify_candidate(
        repo_root, work, tiny_repo, new_tiny, wrapper_files, final_patches, model
    )
    summary["model_changed"] = bool(old_model_sha and old_model_sha != vinfo["model_sha256"])
    summary["smoke_tail"] = vinfo["smoke_tail"]

    # 4) Prepare version bump + metadata updates (in memory first)
    cfg_path = repo_root / "tinyasr/config.yaml"
    old_version = re.search(r'(?m)^version:\s*["\']?([^"\'\n]+)["\']?', cfg_path.read_text(encoding="utf-8")).group(1)
    new_version = bump_version(old_version, args.bump)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    body_lines: list[str] = []
    if tiny_changed:
        body_lines.append(
            f"- **TinyASR (dkaraush):** uppdaterad från `{old_tiny[:12]}` till `{new_tiny[:12]}` "
            f"([jämför ändringar](https://github.com/dkaraush/tinyasr/compare/{old_tiny}...{new_tiny}))."
        )
        for line in summary["tiny_commits"][:15]:
            body_lines.append(f"  - `{line}`")
    else:
        body_lines.append(f"- **TinyASR (dkaraush):** oförändrad (`{new_tiny[:12]}`).")

    if tiny_spdx_new != tiny_spdx_old:
        body_lines.append(
            f"- **Licensändring i TinyASR:** licensen för TinyASR (bibliotek och modellvikter) har ändrats "
            f"uppströms från `{tiny_spdx_old}` till `{tiny_spdx_new}`. Tillägget och Wyoming-wrappern "
            "distribueras fortfarande under `GPL-3.0-or-later`."
        )

    if wrap_changed:
        body_lines.append(
            f"- **Wyoming-wrapper (jarekmor):** bas uppdaterad från `{old_wrap[:12]}` till `{new_wrap[:12]}` "
            f"([jämför ändringar](https://github.com/jarekmor/TinyASR_HomeAssistant/compare/{old_wrap}...{new_wrap}))."
        )
        for line in summary["wrap_commits"][:15]:
            body_lines.append(f"  - `{line}`")
    else:
        body_lines.append(f"- **Wyoming-wrapper (jarekmor):** oförändrad bas (`{new_wrap[:12]}`).")

    body_lines.append(
        f"- **Modellvikter (`{model}`):** "
        + ("**nya vikter i denna version!**" if summary["model_changed"] else "oförändrade.")
    )
    body_lines.append(f"- **Patchar:** {patch_note}.")
    if merged_list:
        body_lines.append(f"- **Sammanslagna wrapper-filer:** {', '.join(f'`{m}`' for m in merged_list)}.")
    body_lines.append(
        "- **Verifiering:** `cargo test --release --locked` och röktest över Wyoming med riktig modell "
        "(info, ping/pong, svenskt tal, `sv-SE`, VAD-tystnad och språkspärr) passerade före denna commit."
    )
    changelog_body = "\n".join(body_lines)

    # Collect all repo modifications atomically
    file_updates: dict[Path, bytes | None] = {}
    for rel, content in wrapper_files.items():
        file_updates[rel] = content
    # Remove stale patch files that were consolidated away
    existing_local_patches = {p.name for p in (repo_root / "tinyasr/patches").glob("*.patch")}
    for name in existing_local_patches:
        if name not in final_patches:
            file_updates[Path(f"tinyasr/patches/{name}")] = None
    for name, content in final_patches.items():
        file_updates[Path(f"tinyasr/patches/{name}")] = content

    file_updates[Path("tinyasr/Cargo.lock")] = vinfo["lockfile"]
    new_meta = dict(meta)
    new_meta["tinyasr_rev"] = new_tiny
    new_meta["wrapper_rev"] = new_wrap
    new_meta["model"] = model
    file_updates[Path("upstream.json")] = (json.dumps(new_meta, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    file_updates[Path("tinyasr/Dockerfile")] = render_dockerfile_args(
        (repo_root / "tinyasr/Dockerfile").read_text(encoding="utf-8"), new_tiny, model
    ).encode("utf-8")
    file_updates[Path("tinyasr/config.yaml")] = update_config_version(
        cfg_path.read_text(encoding="utf-8"), new_version
    ).encode("utf-8")
    notice_text = update_notice_license(
        update_notice_shas(
            (repo_root / "NOTICE.md").read_text(encoding="utf-8"), new_tiny, new_wrap
        ),
        tiny_spdx_new,
        model,
        tiny_has_exc_new,
    )
    notice_bytes = notice_text.encode("utf-8")
    file_updates[Path("NOTICE.md")] = notice_bytes
    # tinyasr/NOTICE.md är filen som faktiskt kopieras in i Docker-imagen (kontext = tinyasr/).
    # Den måste vara en vanlig fil (inte symlink ut ur kontexten) med identiskt innehåll.
    file_updates[Path("tinyasr/NOTICE.md")] = notice_bytes
    for doc_rel in (Path("README.md"), Path("DOCS.md"), Path("tinyasr/README.md")):
        doc_path = repo_root / doc_rel
        if doc_path.is_file():
            updated_doc = update_tinyasr_license_in_text(
                doc_path.read_text(encoding="utf-8"), tiny_spdx_new
            )
            file_updates[doc_rel] = updated_doc.encode("utf-8")
    file_updates[Path("CHANGELOG.md")] = update_changelog(
        (repo_root / "CHANGELOG.md").read_text(encoding="utf-8"), new_version, today, changelog_body
    ).encode("utf-8")

    # Apply to repo
    for rel, content in sorted(file_updates.items(), key=lambda kv: str(kv[0])):
        target = repo_root / rel
        if content is None:
            if target.exists():
                target.unlink()
                print(f"[sync] Tog bort {rel}")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            print(f"[sync] Skrev {rel}")

    summary.update(
        {
            "changed": True,
            "old_version": old_version,
            "new_version": new_version,
            "changelog_body": changelog_body,
        }
    )
    return summary


def render_report_md(s: dict) -> str:
    if not s.get("changed"):
        return (
            "### Upstream-synk: redan uppdaterat\n\n"
            f"- TinyASR: `{s['new_tinyasr_rev'][:12]}`\n"
            f"- Wrapper (jarekmor): `{s['new_wrapper_rev'][:12]}`\n"
        )
    lines = [
        f"## Automatisk synk mot originalprojekten – v{s['new_version']}",
        "",
        "Denna synk-kandidat har tagits fram av `Sync upstream`-workflowet efter att all kod har mergats, "
        "kompilerats och **testats med riktig svensk röst över Wyoming** mot exakt de nya commit-hasharna.",
        "",
        "### Ändringar i denna version",
        "",
        s.get("changelog_body", ""),
    ]
    if s.get("extra_watch"):
        lines += [
            "",
            "### Att känna till (mergas ej automatiskt)",
            "",
            "Följande filer har ändrats hos `jarekmor` men hanteras inte av vår automatiska filsynk "
            "(vi har egen Home Assistant-anpassad `Dockerfile`): "
            + ", ".join(f"`{p}`" for p in s["extra_watch"])
            + ". Kika gärna i compare-länken ovan om något där är intressant.",
        ]
    lines += [
        "",
        "### Kontroller köra före PR:en",
        "",
        "- Tre-vägs-sammanslagning (`git merge-file`) av wrapper-filer",
        "- `sse.patch` verifierad med vanlig `git apply` i katalog utan `.git` (samma som Docker-bygget)",
        "- `cargo test --release --locked` och `cargo build --release --locked`",
        "- Riktigt ljud-röktest mot modellen över Wyoming-protokollet:",
        "",
        "```text",
        s.get("smoke_tail", "(se jobbloggen)"),
        "```",
        "",
        "Nästa steg: CI (`Build add-on image`, inklusive riktig Docker-build) körs på `upstream/sync`. "
        "Om CI blir grön och auto-merge är aktiverat slås synken ihop med `main` (via PR eller direkt "
        f"squash-merge), versionen taggas (`v{s['new_version']}`) och GHCR-imagen byggs automatiskt.",
        "",
        "Om du hellre vill granska först: kör workflowet med `auto_merge=false`.",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Synka TinyASR SV mot dkaraush/tinyasr och jarekmor/TinyASR_HomeAssistant")
    parser.add_argument("--repo-root", default=str(REPO_ROOT))
    parser.add_argument("--work-dir", default="/tmp/tinyasr-upstream-sync")
    parser.add_argument("--tinyasr-rev", default=None, help="Specifik TinyASR commit/SHA att testa (default: upstream branch HEAD)")
    parser.add_argument("--wrapper-rev", default=None, help="Specifik jarekmor-wrapper commit/SHA (default: upstream branch HEAD)")
    parser.add_argument("--model", default=None, help="Överstyr modellnamn (default från upstream.json)")
    parser.add_argument("--bump", choices=["patch", "minor", "major"], default="patch", help="Hur versionen i config.yaml höjs")
    parser.add_argument("--force", action="store_true", help="Kör även om commit-hasharna är oförändrade")
    parser.add_argument("--summary-json", default=None)
    parser.add_argument("--report-md", default=None)
    args = parser.parse_args()

    summary_json = Path(args.summary_json) if args.summary_json else None
    report_md = Path(args.report_md) if args.report_md else None

    try:
        s = sync(args)
        code = 0
        md = render_report_md(s)
    except SyncConflict as exc:
        code = 2
        md = (
            "## Upstream-synk blockerad av kodkonflikt (manuell hantering behövs)\n\n"
            "Roboten rörde **inte** `main` och skapade ingen PR. Inget trasigt har mergats.\n\n"
            f"### Orsak\n\n```text\n{exc}\n```\n\n"
            "### Så löser du det manuellt\n\n"
            "1. Kör lokalt (eller på en arbetsgren) `python3 scripts/sync_upstream.py --bump patch`.\n"
            "2. Om `patches/sse.patch` konfliktar mot `src/kernels.rs`: patcha TinyASR manuellt eller kontrollera "
            "om upstream lagt in eget SSE-stöd så att patchen kan tas bort.\n"
            "3. Om en wrapper-fil i `tinyasr/src/` konfliktar: slå samman våra ändringar (`--phrases-score`, "
            "svenska språkalias, `TinyASR SV`-namn) med upstreams nya kod och kör sedan skriptet med `--force`.\n"
        )
        s = {"changed": False, "blocked": "conflict", "error": str(exc)}
        print(f"[sync] KONFLIKT: {exc}", file=sys.stderr, flush=True)
    except SyncVerifyError as exc:
        code = 2
        md = (
            "## Upstream-synk stoppad: tester eller ljud-röktest misslyckades\n\n"
            "Den nya upstream-koden kompilerades/mergades men klarade **inte** våra tester. "
            "`main` är helt orörd och ingen PR har skapats.\n\n"
            f"```text\n{str(exc)[-6000:]}\n```\n"
        )
        s = {"changed": False, "blocked": "test_failure", "error": str(exc)[-2000:]}
        print(f"[sync] VERIFIERING MISSLYCKADES: {exc}", file=sys.stderr, flush=True)

    if summary_json:
        summary_json.write_text(json.dumps(s, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if report_md:
        report_md.write_text(md + "\n", encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
