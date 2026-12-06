# Evidence server setup

Use a separate Linux environment. Python 3.11/3.12 are exercised by CI.
Install from a source checkout without copying production images or keys.

```sh
cd production/evidence-server
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
chmod 600 .env
```

Generate separate long random values for `TRACKER_V2_EVIDENCE_TOKEN` and
`TRACKER_V2_VIEWER_TOKEN`. Use `openssl rand -hex 32` separately for each value.
Set `TRACKER_V2_EVIDENCE_ROOT` to a protected storage directory and
`TRACKER_V2_EVIDENCE_CA` to the deployment's trusted CA certificate file.
The signing private key belongs on the edge node, outside this source checkout.

## Test and start locally

```sh
python -m pip install -r requirements-test.txt
```

The test requirements include the runtime dependencies and the packages used
to generate temporary signing credentials and images. Then run the tests and
start the server with the deployment environment loaded:

```sh
set -a
. ./.env
set +a
python -m unittest discover -s tests -v
python app.py
```

From the same host, inspect <http://127.0.0.1:50011/health>.
The `api_token_configured`, `viewer_token_configured` and
`trust_anchor_configured` fields report configuration availability.
Use a TLS reverse proxy or [Cloudflare Access](04_CLOUDFLARE_ACCESS_SETUP.md)
for remote access. Keep port 50011 closed to unsolicited external traffic.

Stop the development server before starting a WSGI server. With the same
environment loaded, a loopback-bound Gunicorn invocation is

```sh
gunicorn --bind 127.0.0.1:50011 --workers 2 app:app
```

Configure process supervision, storage permissions, backups and retention for
your environment. These commands do not create a managed service.

## Verify stored data

The upload token can request the integrity endpoint.

```sh
curl -H "Authorization: Bearer <UPLOAD_TOKEN>" http://127.0.0.1:50011/api/v1/integrity
```

An `ok` response concerns stored bytes and the database hash chain. Viewer
responses recheck the stored original image's C2PA data. The configured trust
anchor determines trust. Neither result establishes the truth of a photographed
scene. Test-certificate acceptance tests are distinct from a production trust
deployment. See [architecture and trust](05_ARCHITECTURE_AND_TRUST.md).
