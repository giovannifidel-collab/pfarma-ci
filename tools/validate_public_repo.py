#!/usr/bin/env python3
"""Fail closed if private product source or sensitive runtime evidence enters pfarma-ci."""

from __future__ import annotations

import json
import hashlib
import re
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
IGNORED_ROOTS = {".git"}

# Explicitly audited historical public transport files (not private source).
# Mutable commit pointers must contain only a SHA; reviewed static assets are
# pinned by Git blob identity. New or changed static files require review.
AUDITED_REF_FILES = (
    "gio-os-source-ref.txt",
    "giochem-source-ref.txt",
    "giochem-v2-pose-source-ref.txt",
    "giochem-v3-benchmark-ref.txt",
    "giochem-v3-blind-ref.txt",
    "giochem-v3-component-inventory-ref.txt",
    "giochem-v3-native-receptors-ref.txt",
    "giochem-v3-receptor-diagnostic-ref.txt",
    "giochem-v3-receptors-ref.txt",
    "giochem-v3-source-ref.txt",
    "giochem-v3-template-ref.txt",
    "giochem-v31-debias-ref.txt",
    "giochem-v31-gnina-reanalysis-ref.txt",
    "giochem-v31-gnina-ref.txt",
    "giochem-v31-gnina-static-ref.txt",
    "giochem-v32-cnnscore-ref.txt",
    "giochem-v32-cnnscore-reuse-ref.txt",
    "giochem-v32-final-source-ref.txt",
    "giochem-v32-gnina-receptors-ref.txt",
    "giochem-v32-pose-ref.txt",
    "giochem-v33-final-source-ref.txt",
    "giochem-v33-glcm-disulfide-ref.txt",
    "giochem-v33-pose-floor3-ref-fixed.txt",
    "giochem-v33-pose-floor3-ref-receptorfix-v6.txt",
    "giochem-v33-pose-floor3-ref.txt",
    "giochem-v34-final-source-ref.txt",
    "giochem-v34-inventory-source-ref.txt",
    "hive-field-source-ref.txt",
    "hive-source-ref.txt",
    "project-giovanni-cloudflare-source-ref.txt",
)
AUDITED_STATIC_BLOBS = {
    # Historical F7 qualification: exact five-field, 189-byte non-secret receipt; mutations denied.
    PurePosixPath("f7-source-qualification.json"): "45206d421cf935895b9fc5bacab8daf1daa12319",
    PurePosixPath("gio-build-fabric/capsule-v1.schema.json"): "722882bb77e7eb374705647554b3aebd4438cf4c",
    PurePosixPath("gio-build-fabric/fabric-v1.json"): "eba75466455a3074061658b9e5ce259dfd71dda8",
    PurePosixPath("gio-build-fabric/validate-safety-gate-v1.py"): "74d0577b6ae8976406b1659428c2d054574180d2",
    PurePosixPath("gio-build-fabric/wave-0001-results.json"): "2f89656a8fd25a987f52c06c616e9e286c4eb64c",
    PurePosixPath("gio-build-fabric/wave-0002.json"): "bfe98745dd3fd2511f3dd2161426f23316db5d97",
    PurePosixPath("giochem-v31-gnina-runtime-lock.json"): "e1d48acde4cb2dc829f09f2b16f9ef55deb89605",
    PurePosixPath("giochem-v33-final-upstream-lock.json"): "3c30eb77c623952730bf846727236f788887f214",
    PurePosixPath("giochem-v34-development-lock.json"): "6c198adca3b4f38ac58660c734748501f4cf6510",
    PurePosixPath("giochem-v34-final-upstream-lock.json"): "4a6280ecc0ac1be9dcaa63b74bdc7c261dc05f03",
    PurePosixPath("hive-field/.gitkeep"): "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
    PurePosixPath("hive-field/.probe"): "24ae15ce9741d53115a9fc71c2b761790ca47995",
    PurePosixPath("hive-field/.probe2"): "3b0664a852b95e568f95739ab1e925073bf7f962",
    PurePosixPath("hive-field/.probe3"): "997aac4f816203644904898f7b6b36cc22aa24e1",
    PurePosixPath("hive-field/.repo-marker"): "9b387b08e669310e8db459b941b1d2d8a03ee346",
    PurePosixPath("hive-field/.repo-marker2"): "9b387b08e669310e8db459b941b1d2d8a03ee346",
    PurePosixPath("hive-field/.repo-marker3"): "9b387b08e669310e8db459b941b1d2d8a03ee346",
    PurePosixPath("hive-field/.repo-marker4"): "9b387b08e669310e8db459b941b1d2d8a03ee346",
    PurePosixPath("hive-field/.repo-marker5"): "9b387b08e669310e8db459b941b1d2d8a03ee346",
    PurePosixPath("hive-field/.repo-marker6"): "9b387b08e669310e8db459b941b1d2d8a03ee346",
    PurePosixPath("hive-field/README.tmp2"): "b521bf67a6cf584392e30d848212482a7395bbdf",
    PurePosixPath("hive-field/README.tmp3"): "cae01f116d39cff5e6e8bdd0cb9248222f469a8f",
    PurePosixPath("ops/queen-public-runner/README.md"): "e93dfba1fcc6bf5e50eea32c6fa5f2c16754bb95",
    PurePosixPath("ops/queen/s10/tests/relay-cycle.test.mjs"): "8173fe317371afb392a64223a604f42c59e296e2",
    PurePosixPath("ops/queen/s10/tests/world-observation-publication.test.mjs"): "74f9674154117476794b9b1dada1e3babe43a762",
    PurePosixPath("ops/queen/s10/world-clock/README.md"): "a8519a24ac110b6e838595a9785747a466704145",
    PurePosixPath("ops/queen/s10/world-clock/tests/worker.test.mjs"): "6efe71dc243c359dba12ec17d5e30957bbae4943",
    PurePosixPath("ops/queen/s10/world-clock/worker.mjs"): "526e2a646f7625e541c3336c7c52af012618788d",
    PurePosixPath("ops/queen/s10/world-clock/wrangler.disabled.jsonc"): "6efd8185aa8e7fb3eba57036d9213d6ae00f720c",
    PurePosixPath("ops/queen/s10/world-clock/wrangler.jsonc"): "35bcb735bd7ad7b2d8e52522267c136bbac1a025",
    PurePosixPath("ops/queen/s10/world-observation-publication.mjs"): "93721fb086fedfce74926d1a03f5826a3530dc03",
    PurePosixPath("ops/queen/s9/relay-standing-safe-ci.mjs"): "eab2ce2d92327d4049bf817708f4503c25de79f1",
    PurePosixPath("ops/queen/s9/relay-standing-safe-observer.mjs"): "04e1b485b96069580d033ebab1e909a4fb182bb9",
    PurePosixPath("ops/queen/s9/tests/relay-standing-safe-ci.test.mjs"): "a1dd6e5540be6efa2fcbaca50b76e4f39339fed7",
    PurePosixPath("ops/queen/s9/tests/relay-standing-safe-observer.test.mjs"): "56543d886eb842a3d6a2fc4073b26297ac3ff499",
    PurePosixPath("ops/queen/s9/relay-verified-receipt-bridge.mjs"): "d830657ff135745603bf6301b5cc9f4ebe672b6c",
    PurePosixPath("ops/queen/s9/relay-verified-receipt-bridge.test.mjs"): "07ea87474a680d7e266c55c0edfece74adc72fbb",
    PurePosixPath("razzo/gio_os_build/source_pack_worker_v2.sh"): "997e4e09c0d1e25483946bff15438108b6cbdaa2",
}
AUDITED_STATE_FILES = {PurePosixPath("hive-world-state.json"), PurePosixPath("gio-os-state.json")}


ALLOWED_TOP_LEVEL = {
    PurePosixPath("README.md"),
    PurePosixPath("SECURITY.md"),
    PurePosixPath("source-ref.txt"),
    PurePosixPath("project-giovanni-source-ref.txt"),
    PurePosixPath("family-cloud-ref.txt"),
}

# Exact evidence paths stay explicit. Do not widen this to all of razzo/: the
# public-boundary job must continue to reject arbitrary files by default.
ALLOWED_EXACT = {
    PurePosixPath("bundle/README.md"),
    PurePosixPath("bundle/pfarma-ci.bundle.json"),
    PurePosixPath("bundle/pfarma-social.bundle.json"),
    PurePosixPath("razzo/__init__.py"),
    PurePosixPath("razzo/super-factory.json"),
    PurePosixPath("razzo/projects.json"),
    PurePosixPath("razzo/project-state.json"),
    PurePosixPath("razzo/protocol.json"),
    PurePosixPath("razzo/UNIVERSAL_COMMAND.md"),
    PurePosixPath("razzo/PRODUCT_COMPLETION_POLICY.md"),
    PurePosixPath("razzo/product-completion-policy.json"),
    PurePosixPath("razzo/macrocycle-policy.json"),
    PurePosixPath("razzo/macrocycles.json"),
    PurePosixPath("razzo/macrocycle-state.json"),
    PurePosixPath("razzo/robot-qa-policy.json"),
    PurePosixPath("razzo/robot-missions/pfarma-mc04.json"),
    PurePosixPath("razzo/terminal-certified-heads.json"),
    PurePosixPath("razzo/verifications/real-mc11-mc06-mc07-20260810.txt"),
    PurePosixPath("razzo/state/validate_macrocycles.py"),
    PurePosixPath("razzo/state/test_validate_macrocycles.py"),
    PurePosixPath("razzo/state/validate_robot_qa.py"),
    PurePosixPath("razzo/pfarma-accounting-ref.txt"),
    PurePosixPath("razzo/pfarma-migration-ref.txt"),
    PurePosixPath("razzo/pfarma-ref.txt"),
    PurePosixPath("razzo/pfarma-supplier-ref.txt"),
    PurePosixPath("razzo/project-giovanni-ref.txt"),
    PurePosixPath("razzo/project-history-ref.txt"),
    PurePosixPath("razzo/project-offline-ref.txt"),
    PurePosixPath("razzo/state/README.md"),
    PurePosixPath("razzo/runtime_v6/bin/git"),
    PurePosixPath("tests/test_razzo_runtime_v6.py"),
}

ALLOWED_CODE_PREFIXES = (
    PurePosixPath("tools"),
    PurePosixPath("scripts"),
    PurePosixPath("razzo/super_factory"),
    PurePosixPath("razzo/v6"),
    PurePosixPath("razzo/v7"),
    PurePosixPath("razzo/runtime_v6"),
    PurePosixPath("razzo/public_fabric"),
    PurePosixPath("razzo/kernel"),
    PurePosixPath("razzo/audits"),
)

RUNTIME_JSON_PREFIXES = (
    PurePosixPath("receipts"),
    PurePosixPath("razzo/receipts"),
    PurePosixPath("razzo/runtime-receipts"),
    PurePosixPath("razzo/runtime-diagnostics"),
    PurePosixPath("razzo/runtime-preflight"),
    PurePosixPath("razzo/state"),
)

BUNDLE_REQUIRED_FIELDS = {
    "format", "algorithm", "source_ref", "file_count", "plaintext_sha256", "nonce_b64", "ciphertext_b64",
}
REF_FILES = (
    "source-ref.txt", "project-giovanni-source-ref.txt", "family-cloud-ref.txt",
    "razzo/pfarma-accounting-ref.txt", "razzo/pfarma-migration-ref.txt", "razzo/pfarma-ref.txt",
    "razzo/pfarma-supplier-ref.txt", "razzo/project-giovanni-ref.txt", "razzo/project-history-ref.txt",
    "razzo/project-offline-ref.txt",
)
FORBIDDEN_KEYS = {
    "token", "secret", "password", "credential", "authorization", "cookie", "private_key", "api_key",
    "access_token", "refresh_token", "client_secret",
}


def _under(rel: PurePosixPath, prefix: PurePosixPath) -> bool:
    return rel == prefix or prefix in rel.parents


def _validate_ref_file(filename: str) -> None:
    path = ROOT / filename
    if not path.exists():
        return
    value = path.read_text(encoding="ascii").strip()
    if len(value) != 40 or any(ch not in "0123456789abcdef" for ch in value):
        raise SystemExit(f"{filename} must contain exactly one lowercase 40-character commit SHA.")


def _contains_forbidden_key(value: Any) -> bool:
    if isinstance(value, dict):
        return any(
            str(key).strip().lower() in FORBIDDEN_KEYS or _contains_forbidden_key(child)
            for key, child in value.items()
        )
    if isinstance(value, list):
        return any(_contains_forbidden_key(child) for child in value)
    return False


def _valid_sanitized_json(rel: PurePosixPath) -> bool:
    if rel.suffix != ".json" or not any(_under(rel, prefix) for prefix in RUNTIME_JSON_PREFIXES):
        return False
    try:
        payload = json.loads((ROOT / rel).read_text(encoding="utf-8"))
    except Exception as exc:
        raise SystemExit(f"Public runtime evidence must be valid JSON: {rel}") from exc
    if not isinstance(payload, dict):
        raise SystemExit(f"Public runtime evidence must be a JSON object: {rel}")
    if _contains_forbidden_key(payload):
        raise SystemExit(f"Public runtime evidence contains a forbidden sensitive key: {rel}")
    return True


def _validate_audited_state(rel: PurePosixPath) -> bool:
    raw = (ROOT / rel).read_bytes()
    if len(raw) > 128 * 1024:
        raise SystemExit(f"Public state exceeds bounded size: {rel}")
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise SystemExit(f"Invalid public state JSON: {rel}") from exc
    if not isinstance(payload, dict) or _contains_forbidden_key(payload):
        raise SystemExit(f"Sensitive or invalid public state: {rel}")
    # Reject common credential formats even if hidden in allowed string values.
    if re.search(rb"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|postgres(?:ql)?://[^\s]+:[^\s]+@|Bearer [A-Za-z0-9._-]{30,}", raw):
        raise SystemExit(f"Credential-like value in public state: {rel}")
    if rel.name == "hive-world-state.json":
        top = {"schema_version", "generated_at", "state_fingerprint", "policy", "privacy", "cadence_minutes", "coverage", "projects"}
        names = {"hive", "giochem", "pfarma", "gio-os", "family-cloud", "project-giovanni-training", "save-the-world", "razzo", "fondi-engine", "hive-field"}
        projects = payload.get("projects")
        if set(payload) != top or payload.get("schema_version") != 1 or payload.get("policy") != "authoritative-source-first" or not re.fullmatch(r"[0-9a-f]{64}", str(payload.get("state_fingerprint", ""))) or not isinstance(projects, dict) or set(projects) not in (names, names - {"hive-field"}):
            raise SystemExit("Invalid exact World public envelope")
        allowed_source = {"kind", "repo", "ref", "available", "sha", "observed_at", "version", "progress", "provenance"}
        allowed_runtime = {"url", "role", "reachable", "http_status", "latency_ms", "summary", "observed_at", "kind", "status", "target", "error"}
        repo_refs = {
            "hive": ("hive-alveare", "main"), "giochem": ("giochem", "main"),
            "pfarma": ("pfarma-cloud", "main"), "gio-os": ("gio-OS", "main"),
            "family-cloud": ("family-cloud", "agent/bootstrap-family-cloud"),
            "project-giovanni-training": ("project-giovanni", "main"),
            "razzo": ("pfarma-ci", "main"), "hive-field": ("hive-field", "main"),
        }
        runtime_urls = {
            "hive": {"https://hive-alveare.pages.dev"},
            "giochem": {"https://giochem-cloud.project-giovanni.workers.dev/api/health"},
            "pfarma": {"https://pfarma-cloud.vercel.app"},
            "family-cloud": {"https://family-cloud-seven.vercel.app"},
            "project-giovanni-training": {"https://project-giovanni.vercel.app", "https://project-giovanni.project-giovanni.workers.dev"},
            "hive-field": {"https://hive-field-v8.vercel.app/"},
        }
        coverage = payload.get("coverage")
        if not isinstance(coverage, dict) or set(coverage) != {"source_backed_projects", "source_available", "runtime_checks", "runtimes_reachable"} or any(type(v) is not int or not 0 <= v <= 100 for v in coverage.values()):
            raise SystemExit("Unexpected World coverage")
        if payload.get("privacy") != "sanitized allowlist; gio-OS private source never materialized in global HIVE sync; no credentials or user data published":
            raise SystemExit("Unexpected World privacy declaration")
        for slug, p in projects.items():
            if not isinstance(p, dict) or set(p) != {"source", "runtime", "sync_depth"} or not isinstance(p["source"], dict) or not set(p["source"]) <= allowed_source or not isinstance(p["runtime"], list):
                raise SystemExit("Unexpected World project state fields")
            expected = repo_refs.get(slug)
            if expected:
                if p["source"].get("repo") != "giovannifidel-collab/" + expected[0] or p["source"].get("ref") != expected[1]:
                    raise SystemExit("Unexpected World source identity")
            elif "repo" in p["source"] or "ref" in p["source"]:
                raise SystemExit("Unexpected strategic source identity")
            progress = p["source"].get("progress")
            if progress is not None and (not isinstance(progress, dict) or not set(progress) <= {"phase", "overall_percent", "software_implementation_percent", "release_eligible"}):
                raise SystemExit("Unexpected World progress fields")
            if p["source"].get("sha") is not None and not re.fullmatch(r"[0-9a-f]{40}", str(p["source"]["sha"])):
                raise SystemExit("Invalid World source SHA")
            for r in p["runtime"]:
                if not isinstance(r, dict) or not set(r) <= allowed_runtime:
                    raise SystemExit("Unexpected World runtime fields")
                if r.get("summary") is not None and (not isinstance(r["summary"], dict) or not set(r["summary"]) <= {"status", "version"}):
                    raise SystemExit("Unexpected World runtime summary")
                if "url" in r and (not isinstance(r["url"], str) or r["url"] not in runtime_urls.get(slug, set())):
                    raise SystemExit("Unexpected World runtime URL")
    else:
        top = {"schema_version", "project_slug", "authoritative_repo", "source_sha", "source_commit_message", "target", "phase", "overall_percent", "software_implementation_percent", "release_eligible", "remaining_to_stable", "physical_certification", "provenance"}
        if set(payload) != top or payload.get("schema_version") != 1 or payload.get("authoritative_repo") != "giovannifidel-collab/gio-OS" or payload.get("project_slug") != "gio-os" or not re.fullmatch(r"[0-9a-f]{40}", str(payload.get("source_sha", ""))):
            raise SystemExit("Invalid exact gio-OS public envelope")
        physical = payload.get("physical_certification")
        if not isinstance(physical, dict) or set(physical) != {"id", "weight", "completed", "state", "evidence"} or physical.get("evidence") != []:
            raise SystemExit("Unexpected physical certification fields")
    return True


def _allowed(rel: PurePosixPath) -> bool:
    if str(rel) in AUDITED_REF_FILES:
        _validate_ref_file(str(rel))
        return True
    if rel in AUDITED_STATIC_BLOBS:
        raw = (ROOT / rel).read_bytes()
        return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest() == AUDITED_STATIC_BLOBS[rel]
    if rel in AUDITED_STATE_FILES:
        return _validate_audited_state(rel)
    if rel in ALLOWED_TOP_LEVEL or rel in ALLOWED_EXACT:
        return True
    if rel.parts[:2] == (".github", "workflows") and rel.suffix in {".yml", ".yaml"}:
        return True
    if rel.parts[:2] == (".github", "photo-ai") and rel.suffix in {".md", ".json"}:
        return True
    if any(_under(rel, prefix) for prefix in ALLOWED_CODE_PREFIXES):
        return rel.suffix in {".py", ".ps1", ".mjs", ".md", ".json", ".yml", ".yaml"}
    return _valid_sanitized_json(rel)


def _validate_bundle() -> None:
    bundle = ROOT / "bundle" / "pfarma-ci.bundle.json"
    if not bundle.exists():
        return
    try:
        payload = json.loads(bundle.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SystemExit("Encrypted bundle must be valid JSON.") from exc
    if not isinstance(payload, dict) or set(payload) != BUNDLE_REQUIRED_FIELDS:
        raise SystemExit("Encrypted bundle schema mismatch.")
    if payload.get("format") != "PFARMA_CI_BUNDLE_V2" or payload.get("algorithm") != "AES-256-GCM":
        raise SystemExit("Encrypted bundle must use the approved authenticated format.")
    if not isinstance(payload.get("ciphertext_b64"), str) or not payload["ciphertext_b64"]:
        raise SystemExit("Encrypted bundle has no ciphertext.")


def main() -> None:
    files: list[PurePosixPath] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = PurePosixPath(path.relative_to(ROOT).as_posix())
        if rel.parts and rel.parts[0] in IGNORED_ROOTS:
            continue
        files.append(rel)
    unexpected = sorted(str(path) for path in files if not _allowed(path))
    if unexpected:
        raise SystemExit("Unexpected public-repository files rejected: " + ", ".join(unexpected))
    _validate_bundle()
    # PFarma Social must use the SAME authenticated ciphertext format, never plaintext.
    social_bundle = ROOT / "bundle" / "pfarma-social.bundle.json"
    if social_bundle.exists():
        try:
            b = json.loads(social_bundle.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SystemExit("PFarma Social encrypted bundle is invalid JSON") from exc
        if not isinstance(b, dict) or set(b) != BUNDLE_REQUIRED_FIELDS:
            raise SystemExit("PFarma Social bundle has invalid schema")
        if b.get("format") != "PFARMA_CI_BUNDLE_V2" or b.get("algorithm") != "AES-256-GCM":
            raise SystemExit("PFarma Social bundle must use authenticated AES-256-GCM")
        if not isinstance(b.get("ciphertext_b64"), str) or len(b["ciphertext_b64"]) < 24:
            raise SystemExit("PFarma Social ciphertext is missing")
        ref = b.get("source_ref")
        if not isinstance(ref, str) or len(ref) != 40 or any(c not in "0123456789abcdef" for c in ref):
            raise SystemExit("PFarma Social source_ref must be a full lowercase commit SHA")
    for filename in REF_FILES:
        _validate_ref_file(filename)
    print(f"PASS: public repository policy contains {len(files)} approved files; runtime JSON is sanitized.")


if __name__ == "__main__":
    main()
