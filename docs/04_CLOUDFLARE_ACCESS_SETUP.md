# Optional Cloudflare Access

The server can run behind a tunnel connected to `http://127.0.0.1:50011`.
Keep the origin port restricted. Configure an Access application for the
server's HTTPS hostname.

Create separate service tokens for the edge uploader and viewers. Use
Service Auth policies that accept the intended service tokens. Keep the
application's upload and viewer bearer values separate as well.

The edge uploader uses `TRACKER_V2_CF_ACCESS_CLIENT_ID` and
`TRACKER_V2_CF_ACCESS_CLIENT_SECRET`. The browser proxy uses
`TRACKER_V2_VIEWER_CF_ACCESS_CLIENT_ID` and
`TRACKER_V2_VIEWER_CF_ACCESS_CLIENT_SECRET`. Android receives only viewer
credentials. Set expiry dates and arrange rotation for the deployment.

Requests carry `CF-Access-Client-Id` and `CF-Access-Client-Secret` alongside
the application's `Authorization: Bearer <VIEWER_TOKEN>` header. A viewer
request can target `https://evidence.example.invalid/api/v1/viewer/evidence?limit=1`.
Replace the reserved example hostname with the deployment's hostname.

Service-token creation and the current dashboard instructions are documented
by [Cloudflare](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/).
Protect the displayed secret and keep it out of source control and reports.
