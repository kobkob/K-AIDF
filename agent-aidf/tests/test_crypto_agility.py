"""Crypto-agility v1: dual digests, legacy compatibility, and the --crypto-policy gate."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from agent_aidf import crypto_agility as ca
from agent_aidf.audit import crypto_policy_report
from agent_aidf.cli.main import main
from agent_aidf.tools import record_action_event

PAYLOAD = b'{"event":"review_edit"}'


def _log(scaffold: Path, *records: dict) -> Path:
    scaffold.mkdir(parents=True, exist_ok=True)
    log = scaffold / "action-log.jsonl"
    log.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in records), encoding="utf-8")
    return log


def _hybrid(data: bytes) -> dict:
    """A record sealed under the hybrid scheme, the way a hybrid-pqc producer would write it."""
    body = json.loads(data)
    envelope = ca.seal(
        ca.canonical_json(body), signature_scheme=ca.SIGNATURE_SCHEME_HYBRID
    ).to_dict()
    return {**body, "integrity": envelope}


def test_seal_computes_sha256_and_sha3_256_independently() -> None:
    envelope = ca.seal(PAYLOAD)

    assert envelope.digest_alg == "sha256"
    assert envelope.digest == hashlib.sha256(PAYLOAD).hexdigest()
    assert envelope.secondary_digest_alg == "sha3_256"
    assert envelope.secondary_digest == hashlib.sha3_256(PAYLOAD).hexdigest()
    assert envelope.signature_scheme == ca.SIGNATURE_SCHEME_NONE
    assert envelope.verify(PAYLOAD)
    assert not envelope.verify(PAYLOAD + b" ")


def test_single_digest_seal_has_no_secondary_fields() -> None:
    envelope = ca.seal(PAYLOAD, secondary=False)
    assert envelope.to_dict()["secondary_digest_alg"] is None
    assert envelope.to_dict()["secondary_digest"] is None
    assert not envelope.is_dual_digest


def test_blake3_is_optional_and_reports_itself_unavailable_when_missing() -> None:
    try:
        import blake3  # noqa: F401
    except ImportError:
        with pytest.raises(ca.CryptoUnavailable):
            ca.provider("blake3")
        assert "blake3" not in ca.available_algorithms()
    else:  # pragma: no cover - only when the optional package is installed
        assert ca.provider("blake3").digest(PAYLOAD)
    assert {"sha256", "sha3_256"} <= set(ca.available_algorithms())


def test_unknown_algorithm_and_scheme_are_refused() -> None:
    with pytest.raises(ca.CryptoUnavailable):
        ca.provider("md5")
    with pytest.raises(ca.EnvelopeError):
        ca.seal(PAYLOAD, signature_scheme="rsa")


@pytest.mark.parametrize(
    "legacy",
    ["sha256:" + hashlib.sha256(PAYLOAD).hexdigest(), hashlib.sha256(PAYLOAD).hexdigest()],
)
def test_legacy_digest_strings_still_parse_and_verify(legacy: str) -> None:
    envelope = ca.parse_envelope(legacy)

    assert envelope.digest_alg == "sha256"
    assert envelope.secondary_digest is None
    assert envelope.signature_scheme == ca.SIGNATURE_SCHEME_NONE
    assert envelope.verify(PAYLOAD)


@pytest.mark.parametrize(
    "value",
    ["sha256:xyz", "md5:" + "a" * 32, "sha256:" + "A" * 64, 42, None, {"digest": "x"}],
)
def test_malformed_envelopes_are_refused(value) -> None:
    with pytest.raises(ca.EnvelopeError):
        ca.parse_envelope(value)


def test_dict_envelope_round_trips_through_parse() -> None:
    envelope = ca.seal(PAYLOAD, signature_scheme=ca.SIGNATURE_SCHEME_HYBRID)
    assert ca.parse_envelope(envelope.to_dict()) == envelope


def test_record_envelope_detects_tampering_and_is_absent_on_legacy_records() -> None:
    sealed = ca.seal_record({"event": "review_edit", "path": "a.md"})

    assert ca.verify_record(sealed) is True
    tampered = {**sealed, "path": "b.md"}
    assert ca.verify_record(tampered) is False
    assert ca.verify_record({"event": "old"}) is None


def test_record_action_event_writes_a_verifiable_envelope(tmp_path: Path) -> None:
    record_action_event(tmp_path, {"event": "review_edit", "path": "x.md"})

    line = (tmp_path / "action-log.jsonl").read_text(encoding="utf-8").strip()
    record = json.loads(line)
    assert record["integrity"]["digest_alg"] == "sha256"
    assert record["integrity"]["secondary_digest_alg"] == "sha3_256"
    assert ca.verify_record(record) is True


def test_standard_policy_accepts_legacy_and_sealed_records() -> None:
    legacy = {"event": "old", "sha256_before": "x"}
    sealed = ca.seal_record({"event": "new"})

    report = ca.check_records([("a:1", legacy), ("a:2", sealed)], ca.POLICY_STANDARD)

    assert report.passed
    assert report.records == 2
    assert report.legacy == 1


def test_standard_policy_rejects_a_record_whose_digest_does_not_match() -> None:
    sealed = ca.seal_record({"event": "new"})
    report = ca.check_records([("a:1", {**sealed, "event": "edited"})], ca.POLICY_STANDARD)

    assert not report.passed
    assert report.findings[0].problem == "digest does not match the record"


def test_hybrid_policy_rejects_legacy_and_single_digest_records() -> None:
    legacy = {"event": "old"}
    single_envelope = ca.seal(ca.canonical_json({"event": "one"}), secondary=False)
    single = {"event": "one", "integrity": single_envelope.to_dict()}

    report = ca.check_records([("a:1", legacy), ("a:2", single)], ca.POLICY_HYBRID_PQC)

    assert not report.passed
    problems = [f.problem for f in report.findings]
    assert "no integrity envelope (legacy record)" in problems
    assert "envelope lacks sha256 + sha3_256 digests" in problems
    assert any("signature scheme" in p for p in problems)


def test_hybrid_policy_approves_dual_digest_hybrid_records() -> None:
    report = ca.check_records([("a:1", _hybrid(b'{"event":"ok"}'))], ca.POLICY_HYBRID_PQC)

    assert report.passed
    assert report.findings == ()


def test_hybrid_policy_rejects_a_signed_with_wrong_scheme() -> None:
    body = {"event": "ok"}
    envelope = ca.seal(ca.canonical_json(body), signature_scheme="ed25519").to_dict()
    report = ca.check_records([("a:1", {**body, "integrity": envelope})], ca.POLICY_HYBRID_PQC)

    assert not report.passed
    assert "expected 'ed25519+ml-dsa-65'" in report.findings[0].problem


def test_unknown_policy_is_a_value_error() -> None:
    with pytest.raises(ValueError):
        ca.check_records([], "fips-only")


def test_audit_policy_report_reads_the_scaffold_log(tmp_path: Path) -> None:
    (tmp_path / ".kaidf").mkdir()
    _log(tmp_path / ".kaidf", ca.seal_record({"event": "new"}), {"event": "legacy"})

    standard = crypto_policy_report(tmp_path, "standard")
    hybrid = crypto_policy_report(tmp_path, "hybrid-pqc")

    assert standard.passed and standard.records == 2 and standard.legacy == 1
    assert not hybrid.passed


def test_audit_policy_report_with_no_log_has_nothing_to_fail(tmp_path: Path) -> None:
    report = crypto_policy_report(tmp_path, "standard")
    assert report.passed
    assert report.records == 0


def test_malformed_log_line_is_a_finding_not_a_crash(tmp_path: Path) -> None:
    (tmp_path / ".kaidf").mkdir()
    (tmp_path / ".kaidf" / "action-log.jsonl").write_text("not json\n[1]\n", encoding="utf-8")

    report = crypto_policy_report(tmp_path, "standard")

    assert not report.passed
    assert [f.problem for f in report.findings] == [
        "line is not valid JSON",
        "line is not a JSON object",
    ]


def test_cli_crypto_policy_sets_the_exit_code(tmp_path: Path, capsys, monkeypatch) -> None:
    (tmp_path / ".kaidf").mkdir()
    _log(tmp_path / ".kaidf", {"event": "legacy"})

    monkeypatch.setattr(sys, "argv", ["kob", "audit", str(tmp_path), "--crypto-policy", "standard"])
    assert main() == 0
    assert "Crypto policy standard: passed" in capsys.readouterr().out
    monkeypatch.setattr(
        sys, "argv", ["kob", "audit", str(tmp_path), "--crypto-policy", "hybrid-pqc"]
    )
    assert main() == 1
    assert "Crypto policy hybrid-pqc: FAILED" in capsys.readouterr().out


def test_cli_json_output_includes_the_crypto_report(tmp_path: Path, capsys, monkeypatch) -> None:
    (tmp_path / ".kaidf").mkdir()
    monkeypatch.setattr(
        sys, "argv", ["kob", "audit", str(tmp_path), "--json", "--crypto-policy", "standard"]
    )
    main()
    payload = json.loads(capsys.readouterr().out)

    assert payload["crypto_policy"]["policy"] == "standard"
    assert payload["crypto_policy"]["passed"] is True


# --- v0.7 GA: envelopes on manifests, datasets and audit reports --------------------------------


def test_sidecar_round_trip_detects_tampering(tmp_path: Path) -> None:
    artifact = tmp_path / "corpus.jsonl"
    artifact.write_bytes(b'{"row":1}\n')

    ca.write_sidecar(artifact, b'{"row":1}\n')

    assert ca.sidecar_path(artifact).name == "corpus.jsonl.integrity.json"
    assert ca.verify_sidecar(artifact) is True
    artifact.write_bytes(b'{"row":2}\n')
    assert ca.verify_sidecar(artifact) is False


def test_legacy_file_without_sidecar_is_not_a_failure(tmp_path: Path) -> None:
    artifact = tmp_path / "old.jsonl"
    artifact.write_bytes(b"{}\n")

    assert ca.verify_sidecar(artifact) is None


def test_damaged_sidecar_fails_closed(tmp_path: Path) -> None:
    artifact = tmp_path / "corpus.jsonl"
    artifact.write_bytes(b"{}\n")
    ca.sidecar_path(artifact).write_text("not json", encoding="utf-8")

    assert ca.verify_sidecar(artifact) is False


def test_cli_audit_json_report_is_sealed_and_keeps_legacy_keys(
    tmp_path: Path, capsys, monkeypatch
) -> None:
    (tmp_path / ".kaidf").mkdir()
    monkeypatch.setattr(sys, "argv", ["kob", "audit", str(tmp_path), "--json"])
    main()
    payload = json.loads(capsys.readouterr().out)

    # Legacy readers still find every key they read before the envelope existed.
    assert "score" in payload and "max_score" in payload
    assert payload["integrity"]["digest_alg"] == "sha256"
    assert ca.verify_record(payload) is True

    payload["score"] = payload["score"] + 1
    assert ca.verify_record(payload) is False
