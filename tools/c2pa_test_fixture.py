"""Ephemeral certificates for C2PA integration tests. Never use for deployment."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID


@dataclass(frozen=True)
class TestSigningMaterial:
    certificate: Path
    private_key: Path
    trust_anchor: Path


def create_test_signing_material(directory: Path) -> TestSigningMaterial:
    """Create a fresh CA and ES256 signing certificate in a caller-owned temp dir."""
    directory.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    signing_key = ec.generate_private_key(ec.SECP256R1())
    # c2pa-rs 0.89 requires an Organization subject attribute during verification.
    # https://github.com/contentauth/c2pa-rs/issues/2262
    ca_name = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Tracker integration tests"), x509.NameAttribute(NameOID.COMMON_NAME, "Tracker integration test CA")])
    signer_name = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Tracker integration tests"), x509.NameAttribute(NameOID.COMMON_NAME, "Tracker integration test signer")])
    ca = (
        x509.CertificateBuilder()
        .subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(True, False, False, False, False, True, True, False, False), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    signing_cert = (
        x509.CertificateBuilder()
        .subject_name(signer_name).issuer_name(ca_name).public_key(signing_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(True, True, False, False, False, False, False, False, False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.EMAIL_PROTECTION]), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(signing_key.public_key()), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    material = TestSigningMaterial(directory / "signer.pem", directory / "signer.key", directory / "ca.crt")
    material.certificate.write_bytes(signing_cert.public_bytes(serialization.Encoding.PEM) + ca.public_bytes(serialization.Encoding.PEM))
    material.private_key.write_bytes(signing_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    material.private_key.chmod(0o600)
    material.trust_anchor.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    return material
