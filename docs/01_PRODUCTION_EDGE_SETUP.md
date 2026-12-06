# Raspberry Pi edge setup

Use a 64-bit Raspberry Pi OS installation, a compatible CSI camera, a PCA9685
controller and a pan-tilt rig with a separate, stable servo supply. Python
3.11/3.12 are exercised by Linux CI. Hardware support depends on your OS,
camera stack and I2C setup.

## Install and check in mock mode

In a source checkout, run the following with servo power disconnected.

```sh
cd production/edge
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python tests/mock_smoke.py
cp .env.example .env
chmod 600 .env
python run.py --mode mock
```

`run.py` loads `.env` from this directory without overwriting existing process
environment variables. Stop it with `Ctrl+C` before changing configuration.

## Configure before enabling motion

Review `config.json`. The camera settings, servo channels, angles, pulse widths
and direction flags are examples. Measure safe limits for your own mechanism.
Check I2C wiring, power supply and common ground with the servo/controller
documentation. Keep hands, cables and obstacles clear of moving parts.

Generate a long random API token, for example with `openssl rand -hex 32`,
and set `TRACKER_V2_API_TOKEN` in `.env`. Keep the file outside version control.
Hardware mode rejects an unset API token unless its explicit unauthenticated
override is supplied. Use the authenticated mode on a controlled LAN.

The example HTTP server binds to `0.0.0.0:8088`. Set firewall restrictions
before starting it. An API token over plain HTTP does not encrypt LAN traffic.

```sh
python run.py --mode hardware
```

With servo power still disconnected, check the camera and authenticated API
from a controlled client. Then stop the server, verify the measured limits,
and arrange an immediate means of cutting servo power before an ARM test.

## Signed evidence uploads

Remote uploads and the browser evidence proxy are disabled in the example
configuration. Set up the [evidence server](02_EVIDENCE_SERVER_SETUP.md) first.
Configure `remote_evidence` with the server URL, signing certificate and key
paths, a device identifier and dedicated upload credentials. Create signing
keys for the deployment and protect them with filesystem permissions.

Configure the separate `evidence_viewer_proxy` section only if browser viewing
is required. Its read-only token and Access service credentials must be
different from the uploader's credentials. See the
[Access guide](04_CLOUDFLARE_ACCESS_SETUP.md).

Mock tests do not validate servo waveforms, mechanical travel, camera quality,
latency or a deployment's certificate trust configuration.
