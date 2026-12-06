# Tracker V2 — C2PA Evidence Workflow

[日本語](README.ja.md)

An experimental pan-tilt camera tracker with a separate C2PA evidence server
and an Android viewer. A standalone local demo lets you explore the workflow
using synthetic images without a Raspberry Pi or signing credentials.

| Component | Purpose | Requirements |
|---|---|---|
| `demo/` | Synthetic tracking and evidence UI | Python 3.11+ |
| `production/edge/` | Camera tracking, servo control and signed uploads | Raspberry Pi, camera, PCA9685, calibrated rig |
| `production/evidence-server/` | Verify, store and serve evidence | Linux, C2PA trust anchor, separate upload/view tokens |
| `production/android/` | Tracking controls and evidence viewer | Android 9+, Android SDK and JDK 17 for builds |

## Try the local demo

From the repository root, create and activate a virtual environment.

```sh
python -m venv .venv
```

Windows PowerShell activation is `.\.venv\Scripts\Activate.ps1`.
On Linux or macOS use `source .venv/bin/activate`.

```sh
python -m pip install -r demo/requirements.txt
python demo/demo_app.py
```

Open <http://127.0.0.1:8088>. The demo runs on loopback and stores its records
in memory. Installation downloads packages. After installation, the demo runs
without an external network connection. See [demo instructions](demo/README.md).

## Hardware and server setup

Follow the [edge setup](docs/01_PRODUCTION_EDGE_SETUP.md),
[evidence server setup](docs/02_EVIDENCE_SERVER_SETUP.md),
[Android guide](docs/03_ANDROID_SETUP.md) and optional
[Cloudflare Access guide](docs/04_CLOUDFLARE_ACCESS_SETUP.md).
Japanese installation guidance is in [GETTING_STARTED.ja.md](GETTING_STARTED.ja.md).

The hardware configuration contains example servo limits. Measure the safe
range of your own rig before enabling motion. Keep servo power disconnected
during the initial API and camera checks. Hardware mode listens on the LAN
and requires an API token by default. Configure firewall rules before use.

## Scope and trust

This is experimental source code for learning and evaluation. Automated tests
exercise mocked hardware and API behavior. The signing tests generate a short-lived test CA, signing credential and
synthetic JPEG in temporary directories. They check trusted ingestion, duplicate
uploads, revalidation and rejection of altered or untrusted records.
They do not establish that a particular rig, Android device or deployment is safe.

The demo marks records as `SIMULATED — NOT C2PA VERIFIED`. Its SHA-256 values
describe synthetic JPEG bytes. C2PA validation of signed records depends on
the configured trust anchor. It does not establish the truth of the depicted
scene. See [architecture and trust](docs/05_ARCHITECTURE_AND_TRUST.md).

## Tests

```sh
cd demo
python -m unittest -v test_demo.py
```

The [CI guide](docs/08_GITHUB_ACTIONS.md) lists the separate Linux, Android,
dependency-audit and signing-fixture checks. Hardware validation is a separate step.
See [SECURITY.md](SECURITY.md) before sharing reports or deployment data.

## License and optional credit

Copyright (c) 2026 kazuki1729. Original project code is licensed under the
[MIT License](LICENSE). [Third-party notices](THIRD_PARTY_NOTICES.md) cover the
bundled Gradle Wrapper and the boundary for downloaded dependencies.

Maintained by [kazuki1729](https://github.com/kazuki1729) / [OursLab](https://github.com/ours-labs).
A credit in your product or documentation would be appreciated, for example
`Tracker V2 — kazuki1729 / OursLab — https://github.com/ours-labs/tracker-v2-c2pa-evidence`.
This credit is optional and adds no conditions to the MIT License.
