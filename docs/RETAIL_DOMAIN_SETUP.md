# Retail custom domain setup

Checked on 2026-12-14 (Asia/Saigon).

Status: `PUBLIC_HTTPS_VERIFIED` — Cloudflare zone is activated; both Cloudflare and Google public resolvers return Cloudflare edge A records. HTTPS `/login` returned 200 with normal certificate validation and the actual login page was opened in the Codex browser at `https://retail.ducnamdev.site/login`. Unauthenticated `/dashboard` redirected to `/login` on the same hostname. Authenticated application verification remains pending valid current credentials.

## Target and verified deployment

- Requested hostname: `https://retail.ducnamdev.site`.
- Deployment host: SSH alias `server-pc`; application already runs in Docker.
- Containers `retail_ai_web`, `retail_ai_api`, `retail_ai_postgres` reported healthy.
- Current tunnel container `retail_ai_cloudflared` uses a temporary Quick Tunnel to `http://web:3000` on Docker network `infra_retail_net`.
- Compose file: `C:\Deploy\retail-decision-ai\infra\compose.deploy.yml` on the server.
- Server loopback web `:13100/login` and API `:18100/health` both returned HTTP 200. These are existing Docker host mappings, not changes to the canonical laptop development ports.
- Unauthenticated `/api/v1/auth/me` and `/api/v1/products` returned HTTP 401. `/api/v1/analytics/summary` returned 404; it is not evidence of a valid business endpoint.
- Web `APP_ORIGIN` and API `CORS_ORIGINS` now include `https://retail.ducnamdev.site`, preserving the current/previous temporary hostname and existing loopback origins for rollback.
- Only the project's web/API containers were recreated with existing images (`--no-deps --no-build --pull never`). Both returned healthy afterward; the database and existing Quick Tunnel were retained.
- The 9router health check returned HTTP 200 after the update. 9router and unrelated applications were not restarted or reconfigured.

## DNS comparison and preparation

TENTEN remains authoritative through `ns-a1.tenten.vn`, `ns-a2.tenten.vn`, `ns-a3.tenten.vn`.

| Existing record | Type | Target |
| --- | --- | --- |
| `ducnamdev.site` | A | `216.198.79.1` |
| `www.ducnamdev.site` | CNAME | `9fe8a1ff81322571.vercel-dns-017.com` |
| `api.ducnamdev.site` | CNAME | `blog-api-ducnam.onrender.com` |
| `profile.ducnamdev.site` | CNAME | `cname.vercel-dns.com` |
| `ducnamdev.site` | TXT | Existing Google site verification value preserved |

- Cloudflare zone was added on the Free plan. The user explicitly confirmed DNS delegation, a dedicated tunnel, and publication of the requested hostname before application.
- Automatic scan found four records; the missing `profile` CNAME was added after comparing with the authenticated TENTEN DNS page.
- All five existing records are present in Cloudflare with unchanged targets and `DNS only` status, preserving direct hosting routes. A sixth record for `retail.ducnamdev.site` is present, type Tunnel/CNAME, `Proxied`.
- Assigned Cloudflare nameservers: `dana.ns.cloudflare.com`, `mack.ns.cloudflare.com`.
- TENTEN initially displayed a generic error after submission. After closing the error, reloading, and reopening the NS form, it showed the two Cloudflare nameservers. A subsequent public RDAP query independently confirmed both assigned nameservers at the registry with domain status `active`; no duplicate NS submission was made.
- Dedicated named tunnel `retail` was created, ID `16ac785d-098e-4734-8a0f-cd45891a8c54`. Cloudflare showed Healthy, one active replica, and successful route creation for `retail.ducnamdev.site` to `http://web:3000`.
- Dedicated server container: `retail_ai_named_cloudflared`, Docker network `infra_retail_net`, HTTP/2, restart policy `unless-stopped`. Four registered edge connections were observed.
- Standalone runtime Compose file: `C:\ProgramData\RetailDecisionAI\cloudflared\retail-tunnel.compose.yml` on the server. It uses the existing official `cloudflare/cloudflared:latest` image, observed version `2026.11.2`.
- The connection token is in a restricted directory outside the repository, bind-mounted read-only via `--token-file`. No token value was printed, written to this report, or committed. The temporary OS clipboard copy was cleared after transfer.
- Deployment environment backup: `C:\ProgramData\RetailDecisionAI\cloudflared\env-before-retail-20261214-200941.backup`. The directory restricts access to the deployment account, SYSTEM, and Administrators.
- Direct query to `dana.ns.cloudflare.com` returned the configured `retail` CNAME. A later `1.1.1.1` NS lookup returned both Cloudflare nameservers (TTL 86400); Cloudflare DoH returned the tunnel CNAME. Google `8.8.8.8` still returned NXDOMAIN for the hostname, showing propagation/cache differences. HTTPS on the custom hostname has not passed yet.
- Cloudflare displayed `Waiting for your registrar to propagate your new nameservers`; the nameserver recheck was requested. No DS record was returned by the parent DNS query; no DNSSEC setting was changed.

## Remaining verification

1. Verify secure session cookies and authenticated application requests on the custom hostname using the user's current valid credentials. Login page rendering and unauthenticated dashboard redirect have passed.
2. Keep the temporary Quick Tunnel as a rollback path until the authenticated workflow is validated; it was not stopped during this task.

Final DNS/TLS checks: public resolvers returned `104.21.68.245` and `172.67.200.129`. Initially, the laptop resolver retained a negative result and TLS issuance was pending. A subsequent `curl.exe --resolve` to the public Cloudflare address returned HTTPS 200 without `--insecure` or disabling certificate validation; the Codex browser then loaded the hostname normally without an override or security warning. Cloudflare's UI was observed changing to an activated zone. Certificate status was briefly Pending Validation (TXT) during issuance; no manual certificate changes were required.

Additional checks performed: runtime origin settings matched the requested hostname; API CORS preflight for the new origin returned 200 with matching `Access-Control-Allow-Origin`; the retained Quick Tunnel login page returned 200 and was inspected in the browser. One login attempt using the previously supplied credentials was rejected with the application's invalid-credentials message; no additional attempts or account/password changes were made. The guessed web `/api/auth/me` URL returned 404 and is not an authentication assertion.

Rollback: restore the three recorded TENTEN nameservers if delegation rollback is required; the TENTEN DNS records have not been edited. Retain the configuration backup and original Quick Tunnel until the new route is verified. For application origin rollback, restore the environment backup and recreate only web/API using the same existing images. Do not alter other domains, production services, database volumes, account credentials, or 9router.

No application source code or image was changed. Commands used included `Resolve-DnsName`, a public RDAP lookup, read-only Docker inspection, Compose configuration validation, dedicated tunnel creation, targeted web/API recreation, and HTTP runtime checks over the existing SSH alias. No application unit/build suite was run because this task changed infrastructure settings only; authenticated end-to-end tests on the new hostname remain pending.

---

## Storefront custom subdomain (`shop.ducnamdev.site`, added 2026-12-15)

- **Added permanent Storefront hostname:** `https://shop.ducnamdev.site` (added as Published Application Route Order 2 on the existing named tunnel `retail`, ID `16ac785d-098e-4734-8a0f-cd45891a8c54`, routing `shop.ducnamdev.site` -> `http://storefront:3000` over `infra_retail_net`; Route Order 1 `retail.ducnamdev.site -> http://web:3000` remains intact).
- **No TENTEN changes needed:** Because authoritative DNS nameservers for `ducnamdev.site` already point to `dana.ns.cloudflare.com` and `mack.ns.cloudflare.com`, Cloudflare created the proxied `CNAME` (`shop.ducnamdev.site -> 16ac785d-098e-4734-8a0f-cd45891a8c54.cfargotunnel.com`) directly.
- **Origin & CORS update (`server-pc`):**
  - Backup saved before edit: `C:\ProgramData\RetailDecisionAI\cloudflared\env-before-shop-domain-20261215_215614.backup`.
  - Updated `DEPLOY_STOREFRONT_ORIGIN` and `DEPLOY_CORS_ORIGINS` in `C:\Deploy\retail-decision-ai\.env.deploy.local` to include `https://shop.ducnamdev.site` (retaining `https://lite-controls-hip-decisions.trycloudflare.com` and loopback origins as rollback).
  - Recreated ONLY `api` and `storefront` (`--no-deps --no-build --force-recreate`) with `compose.performance.override.yml` last (`retail_ai_api` `NanoCpus=1250000000`, `Init=True`, `/health/ready = READY`); preserved `retail_ai_web`, `retail_ai_postgres`, `retail_ai_named_cloudflared`, `retail_ai_storefront_cloudflared`, `tp-9router`, and TPONE containers.
- **Live checks verified (`2026-12-15`):** DNS (`104.21.68.245`, `172.67.200.129`), HTTPS TLS `200` on `https://shop.ducnamdev.site/` (`80` SKUs, `10` categories, hero WebP, SKU media WebP, MB QR SHA-256 `aff33a7ef76de1ee88b910b482bda65b514eeaa44bbbd9387ed6cdcaeb0c26cd`), CSRF origin rejection (`403` for `https://evil.example`, `200` for `https://shop.ducnamdev.site`), and `https://retail.ducnamdev.site` (`/health`, `/login`) `200`.
