"""Crypto-agility for K-AIDF integrity records: self-describing digest envelopes.

Every integrity record kob writes (action-log entries, audit exports) carries an *envelope*
that names the algorithm of each digest it holds, so a verifier never has to guess:

    {
      "digest_alg": "sha256",          "digest": "<hex>",
      "secondary_digest_alg": "sha3_256", "secondary_digest": "<hex>",
      "signature_scheme": "none"
    }

Algorithms come from a registry of ``CryptoProvider`` objects. ``sha256`` and ``sha3_256`` are
always available through ``hashlib``. ``blake3`` is an optional plugin: it is used only when the
``blake3`` package is importable, and asking for it otherwise raises ``CryptoUnavailable``.

Backward compatibility. Records written before v0.7 hold a bare ``sha256:<hex>`` string (or a
bare 64-character hex digest). ``parse_envelope`` reads those as a single-digest, unsigned
envelope, so every legacy record still validates. Nothing is rewritten in place.

Signatures. ``ed25519`` and ``ml-dsa-65`` are named in the scheme vocabulary so that the hybrid
scheme can be declared and checked today. kob v1 does not produce or verify signatures: a
hybrid-pqc envelope declares its scheme, and the signature itself is a follow-up. The policy
check reports that gap instead of claiming a verified signature.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Protocol

SIGNATURE_SCHEME_NONE = "none"
SIGNATURE_SCHEME_ED25519 = "ed25519"
SIGNATURE_SCHEME_ML_DSA_65 = "ml-dsa-65"
SIGNATURE_SCHEME_HYBRID = "ed25519+ml-dsa-65"
KNOWN_SIGNATURE_SCHEMES = frozenset(
    {
        SIGNATURE_SCHEME_NONE,
        SIGNATURE_SCHEME_ED25519,
        SIGNATURE_SCHEME_ML_DSA_65,
        SIGNATURE_SCHEME_HYBRID,
    }
)

POLICY_STANDARD = "standard"
POLICY_HYBRID_PQC = "hybrid-pqc"
CRYPTO_POLICIES = (POLICY_STANDARD, POLICY_HYBRID_PQC)

PRIMARY_ALG = "sha256"
SECONDARY_ALG = "sha3_256"
LEGACY_PREFIX = "sha256:"
_HEX_DIGEST = re.compile(r"[0-9a-f]{64}")


class CryptoUnavailable(RuntimeError):
    """The requested algorithm is not provided by this installation."""


class EnvelopeError(ValueError):
    """A record's integrity envelope is malformed."""


class CryptoProvider(Protocol):
    name: str

    def digest(self, data: bytes) -> str:  # lowercase hex
        ...


@dataclass(frozen=True)
class HashlibProvider:
    name: str

    def digest(self, data: bytes) -> str:
        return hashlib.new(self.name, data).hexdigest()


def _blake3_provider() -> CryptoProvider:
    try:
        import blake3  # type: ignore[import-not-found]
    except ImportError as exc:
        raise CryptoUnavailable("blake3 needs the optional 'blake3' package") from exc

    class Blake3Provider:
        name = "blake3"

        def digest(self, data: bytes) -> str:
            return blake3.blake3(data).hexdigest()

    return Blake3Provider()


_FACTORIES: dict[str, Callable[[], CryptoProvider]] = {
    PRIMARY_ALG: lambda: HashlibProvider(PRIMARY_ALG),
    SECONDARY_ALG: lambda: HashlibProvider(SECONDARY_ALG),
    "blake3": _blake3_provider,
}


def provider(name: str) -> CryptoProvider:
    """The provider for ``name``. Raises ``CryptoUnavailable`` for unknown or missing algorithms."""
    factory = _FACTORIES.get(name)
    if factory is None:
        raise CryptoUnavailable(f"unknown digest algorithm: {name!r}")
    return factory()


def available_algorithms() -> tuple[str, ...]:
    """The algorithms this installation can compute, in registry order."""
    names = []
    for name in _FACTORIES:
        try:
            provider(name)
        except CryptoUnavailable:
            continue
        names.append(name)
    return tuple(names)


def canonical_json(value: Any) -> bytes:
    """The bytes a record's digest covers: sorted keys, UTF-8, no insignificant whitespace."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )


@dataclass(frozen=True)
class Envelope:
    digest_alg: str
    digest: str
    secondary_digest_alg: str | None = None
    secondary_digest: str | None = None
    signature_scheme: str = SIGNATURE_SCHEME_NONE

    def to_dict(self) -> dict[str, Any]:
        return {
            "digest_alg": self.digest_alg,
            "digest": self.digest,
            "secondary_digest_alg": self.secondary_digest_alg,
            "secondary_digest": self.secondary_digest,
            "signature_scheme": self.signature_scheme,
        }

    def verify(self, data: bytes) -> bool:
        """True when every digest the envelope holds matches ``data``."""
        try:
            if provider(self.digest_alg).digest(data) != self.digest:
                return False
            if self.secondary_digest_alg is not None:
                secondary = provider(self.secondary_digest_alg).digest(data)
                return secondary == self.secondary_digest
        except CryptoUnavailable:
            return False
        return True

    @property
    def is_dual_digest(self) -> bool:
        return (
            self.digest_alg == PRIMARY_ALG
            and self.secondary_digest_alg == SECONDARY_ALG
            and self.secondary_digest is not None
        )


def seal(
    data: bytes,
    *,
    secondary: bool = True,
    signature_scheme: str = SIGNATURE_SCHEME_NONE,
) -> Envelope:
    """Digest ``data`` with sha256, and with sha3_256 as a second, independent digest."""
    if signature_scheme not in KNOWN_SIGNATURE_SCHEMES:
        raise EnvelopeError(f"unknown signature scheme: {signature_scheme!r}")
    primary = provider(PRIMARY_ALG).digest(data)
    if not secondary:
        return Envelope(PRIMARY_ALG, primary, signature_scheme=signature_scheme)
    return Envelope(
        PRIMARY_ALG,
        primary,
        SECONDARY_ALG,
        provider(SECONDARY_ALG).digest(data),
        signature_scheme,
    )


def seal_record(record: dict[str, Any], *, secondary: bool = True) -> dict[str, Any]:
    """Return ``record`` with an ``integrity`` envelope over its canonical JSON.

    The envelope covers every field except ``integrity`` itself, so a verifier strips that key
    and recomputes. The input dict is not modified.
    """
    body = {key: value for key, value in record.items() if key != "integrity"}
    envelope = seal(canonical_json(body), secondary=secondary)
    return {**body, "integrity": envelope.to_dict()}


def verify_record(record: dict[str, Any]) -> bool | None:
    """True/False when the record carries an envelope; None for a legacy record without one."""
    if "integrity" not in record:
        return None
    body = {key: value for key, value in record.items() if key != "integrity"}
    try:
        envelope = parse_envelope(record["integrity"])
    except EnvelopeError:
        return False
    return envelope.verify(canonical_json(body))


def parse_envelope(value: Any) -> Envelope:
    """Read an envelope from either the v0.7 dict form or a legacy digest string.

    Legacy forms: ``"sha256:<hex>"`` and a bare 64-character lowercase hex digest. Both become a
    single-digest, unsigned envelope.
    """
    if isinstance(value, str):
        hex_part = value[len(LEGACY_PREFIX) :] if value.startswith(LEGACY_PREFIX) else value
        if not _HEX_DIGEST.fullmatch(hex_part):
            raise EnvelopeError(f"not a sha256 digest: {value!r}")
        return Envelope(PRIMARY_ALG, hex_part)
    if not isinstance(value, dict):
        raise EnvelopeError("integrity must be a digest string or an envelope object")
    digest_alg = value.get("digest_alg")
    digest = value.get("digest")
    if not isinstance(digest_alg, str) or not isinstance(digest, str) or not digest:
        raise EnvelopeError("envelope needs digest_alg and digest")
    secondary_alg = value.get("secondary_digest_alg")
    secondary = value.get("secondary_digest")
    if (secondary_alg is None) != (secondary is None):
        raise EnvelopeError("secondary_digest_alg and secondary_digest must be given together")
    scheme = value.get("signature_scheme", SIGNATURE_SCHEME_NONE)
    if scheme not in KNOWN_SIGNATURE_SCHEMES:
        raise EnvelopeError(f"unknown signature scheme: {scheme!r}")
    return Envelope(digest_alg, digest, secondary_alg, secondary, scheme)


# ---- sidecar envelopes for byte-oriented artifacts --------------------------------------------
#
# A JSONL dataset is read line by line by trainers, so an envelope cannot be embedded in it
# without changing the data. The envelope goes in a sidecar next to the file instead:
# ``<name>.integrity.json`` holds the envelope over the file's exact bytes. Legacy readers never
# open the sidecar, so they are unaffected.

SIDECAR_SUFFIX = ".integrity.json"


def sidecar_path(path: str | Path) -> Path:
    target = Path(path)
    return target.with_name(target.name + SIDECAR_SUFFIX)


def write_sidecar(path: str | Path, data: bytes) -> Envelope:
    """Seal ``data`` (the exact bytes already written to ``path``) in ``path``'s sidecar."""
    target = Path(path)
    envelope = seal(data)
    payload = {"file": target.name, "integrity": envelope.to_dict()}
    sidecar_path(target).write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return envelope


def verify_sidecar(path: str | Path) -> bool | None:
    """True/False when a sidecar exists and does/does not match the file; None when absent."""
    target = Path(path)
    sidecar = sidecar_path(target)
    if not sidecar.is_file():
        return None
    try:
        payload = json.loads(sidecar.read_text(encoding="utf-8"))
        envelope = parse_envelope(payload.get("integrity"))
        data = target.read_bytes()
    except (OSError, ValueError, AttributeError):
        return False
    return envelope.verify(data)


# ---- crypto-policy conformance -------------------------------------------------------------


@dataclass(frozen=True)
class PolicyFinding:
    record: str
    problem: str


@dataclass(frozen=True)
class PolicyReport:
    policy: str
    records: int
    legacy: int
    findings: tuple[PolicyFinding, ...]

    @property
    def passed(self) -> bool:
        return not self.findings

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy": self.policy,
            "passed": self.passed,
            "records": self.records,
            "legacy": self.legacy,
            "findings": [{"record": f.record, "problem": f.problem} for f in self.findings],
        }


def check_records(
    records: Iterable[tuple[str, dict[str, Any]]], policy: str = POLICY_STANDARD
) -> PolicyReport:
    """Check ``(label, record)`` pairs against a crypto policy.

    standard:    every envelope present must verify against its record; legacy records pass.
    hybrid-pqc:  every record must carry a dual-digest envelope (sha256 + sha3_256) that
                 verifies, declaring the hybrid scheme ``ed25519+ml-dsa-65``. Legacy records
                 fail. Signature bytes are not checked in v1, see the module docstring.
    """
    if policy not in CRYPTO_POLICIES:
        raise ValueError(f"unknown crypto policy: {policy!r}")
    total = 0
    legacy = 0
    findings: list[PolicyFinding] = []
    for label, record in records:
        total += 1
        verdict = verify_record(record)
        if verdict is None:
            legacy += 1
            if policy == POLICY_HYBRID_PQC:
                findings.append(PolicyFinding(label, "no integrity envelope (legacy record)"))
            continue
        if verdict is False:
            findings.append(PolicyFinding(label, "digest does not match the record"))
            continue
        if policy == POLICY_HYBRID_PQC:
            envelope = parse_envelope(record["integrity"])
            if not envelope.is_dual_digest:
                findings.append(PolicyFinding(label, "envelope lacks sha256 + sha3_256 digests"))
            if envelope.signature_scheme != SIGNATURE_SCHEME_HYBRID:
                findings.append(
                    PolicyFinding(
                        label,
                        f"signature scheme is {envelope.signature_scheme!r}, "
                        f"expected {SIGNATURE_SCHEME_HYBRID!r}",
                    )
                )
    return PolicyReport(policy, total, legacy, tuple(findings))
