# Automated checks

Continuous Integration runs the release scanner, syntax/static checks,
Python demo tests on 3.11/3.12/3.13, edge and evidence-server tests on
3.11/3.12, an edge mock smoke test, and Android unit tests, lint and a debug
build with JDK 17. The demo HTTP smoke test starts a temporary loopback server.

Security Audit separately runs pip-audit for each Python requirements file
and Bandit for high-severity, high-confidence Python findings. Dependency
audit results describe the dependency versions resolved on that run date.

The supplied CodeQL workflow enables analysis for public repositories where
GitHub code scanning is available.
A skipped job does not constitute a completed code scan.

Signing tests generate fresh test-only CA/signing credentials and synthetic
JPEGs in temporary directories, then remove them during cleanup. No deployment
certificate or external signing service is needed. The edge test verifies the
signature against its isolated test CA. Server tests check trusted storage,
duplicate uploads, verification and hash-chain integrity, plus rejection of
altered assertions and signatures outside the selected trust anchor.

The evidence-server CI installs `requirements-test.txt`, which includes its
runtime dependencies and the test-only cryptography/Pillow packages. The
security audit checks this same dependency set. Hardware, real signing
credentials, a physical Android device and a live Access deployment require
separate validation.
