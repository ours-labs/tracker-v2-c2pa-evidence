# Architecture and trust

```text
Camera -> Raspberry Pi tracking -> Pan/tilt control
                   |
                   v
          Signed image -> Persistent upload spool
                                |
                        HTTPS / optional Access
                                |
                   Evidence server verification
                       Original bytes + database
                                |
                    Read-only viewer credentials
                                |
                    Android / browser proxy
```

The tracking API requires its own bearer in hardware mode. The uploader's
credentials authorize evidence upload. Separate viewer credentials authorize
read-only access. Access service credentials, when configured, add a gateway
authentication layer before the application validates its bearer.

The evidence server verifies stored bytes at ingestion and on viewer requests.
SHA-256 comparison concerns byte integrity. The database chain concerns the
stored sequence. C2PA signature validation and trust-anchor evaluation describe
provenance under the configured trust policy.

A valid signature does not establish that the depicted scene is true, that
the camera saw the intended subject or that a private trust anchor is broadly
trusted. Operators remain responsible for key protection, endpoint access,
clock configuration and hardware safety.

The standalone `demo/` uses synthetic images and simulated provenance. It
performs no C2PA signing. CI uses mocks for the production paths. The signing acceptance tests create ephemeral test credentials and synthetic
images to exercise the real SDK and evidence API. These checks do not
establish real-world capture integrity or legal evidentiary weight.
