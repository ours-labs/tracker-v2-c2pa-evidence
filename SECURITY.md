# Security

This project is experimental. Configure separate upload/view credentials,
restricted network access and protected signing keys before deployment.
Read the [trust model](docs/05_ARCHITECTURE_AND_TRUST.md) and component setup
guides before using hardware or storing images.

## Reporting

Use private vulnerability reporting through the repository's Security tab
when available. If it is unavailable, open an issue requesting a security
contact and withhold vulnerability details and sensitive data until a private
channel is arranged.

Keep tokens, private keys, certificates, real images, databases, access logs,
device identifiers and deployment host details out of issues and patches.
Use synthetic reproductions with reserved example domains.

## Exposed credentials

Revoke or rotate exposed credentials at their issuer. Deleting a source file
does not revoke credentials or remove copies already downloaded. Assess the
affected devices, data and access records before restoring service.
