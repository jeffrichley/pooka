# Clerk on a tailnet or self-hosted origin

Research for [#30](https://github.com/jeffrichley/pooka/issues/30). Researched 2026-12-13 from first-party docs only (Clerk docs/changelog/pricing, Tailscale docs). Paraphrased; "docs silent" marks gaps. Clerk docs change often, so recheck before building.

## Short answer

- A Clerk **production** instance cannot be set up on a `*.ts.net` name. Production requires a domain the owner owns and can add DNS records to. Nothing in the docs says a shared or third-party domain works.
- Cheapest working option: a **development instance** served from the tailnet origin. Meant for non-production use, so it is a stopgap, not a home.
- Clean option: **buy a domain** (a few dollars a year), use it for Clerk's production instance, and point a hostname at the tailnet (or a tunnel). Clerk needs DNS control of the domain; the app itself can stay private.
- Satellite domains and Frontend API proxying do not remove the owned-domain requirement.

## Findings

### 1. Production instance: domain requirement

- Prerequisites say you need a domain you own and must be able to add DNS records. Clerk uses those records for session management and for email verified from the domain. <https://clerk.com/docs/guides/development/deployment/production>
- Docs are silent on `ts.net`, `vercel.app`-style shared domains, or public-suffix domains for production, and give no rationale for the ownership rule. Same page.
- Related: Clerk's dev-environment page says previews on a host's default domain (e.g. `*.vercel.app`) must use development keys; production keys cannot be used there. <https://clerk.com/docs/guides/development/managing-environments>
- Inference (not stated): a name under `ts.net` is owned by Tailscale, not the user, so the DNS step cannot be done. Treat production on `ts.net` as unsupported.

### 2. Development instance

- Default limit of 100 users. <https://clerk.com/docs/guides/development/managing-environments>
- Dashboard shows a Development banner; email/SMS templates are prefixed with the environment type. Same page.
- Described as relaxed security posture and "not suitable for production workloads". Same page. So it is not meant for this use.
- Sessions: no cookies; a "dev browser" token passes in the URL query string (`__clerk_db_jwt`) because the app origin and the Clerk Frontend API (on accounts.dev) are cross-site. Production uses a same-site `__client` cookie instead. Same page.
- Account Portal and OAuth consent screens show an accounts.dev domain. Same page.
- Shared OAuth credentials allowed for most social providers; no extra scopes or provider access tokens without custom credentials. Same page.
- Backend API rate limit: 100 req/10s dev vs 1000 prod. <https://clerk.com/docs/guides/how-clerk-works/system-limits> (via search summary; not re-read in full)
- Docs silent on: dev session lifetime; whether a dev instance explicitly supports a non-localhost origin like `*.ts.net` (the previews-on-default-domain note implies non-localhost hosts work with dev keys, but it is not stated for tailnet names).
- Cost: free; all features work in development. <https://clerk.com/pricing>

### 3. Owned domain pointed at the tailnet or a tunnel

- Production works on any domain you own with DNS control; Clerk uses a CNAME for the Frontend API and checks it by DNS. The app host can be anything reachable by the user's browser. <https://clerk.com/docs/guides/development/deployment/production>
- The DNS records only need to be public DNS entries for Clerk; docs do not require the app hostname itself to be publicly reachable. Docs are silent on a hostname that resolves only inside a tailnet, but Clerk's checks are against Clerk's own CNAME/mail records, not the app host.
- If a Cloudflare-style proxy fronts the CNAME, set it to "DNS only". Same page.
- Root domain setting makes auth work across all subdomains and shares sessions; FAPI accepts cross-origin requests from any subdomain by default, and Clerk recommends restricting that and setting `authorizedParties`. Same page.
- Tailscale side: Serve is reachable only by devices on the tailnet; Funnel is public. URL form is `https://<device>.<tailnet>.ts.net`, and DNS names are restricted to the tailnet domain. <https://tailscale.com/docs/features/tailscale-serve> Docs for HTTPS certs say machine names are published on the public Certificate Transparency ledger. <https://tailscale.com/docs/how-to/set-up-https-certificates>
- Custom domain on Tailscale Serve: Tailscale's HTTPS page does not address it (docs silent there). Practical options are a tunnel or a reverse proxy with its own cert for the owned name; not verified here.

### 4. Satellite and proxy setups

- Satellite domains: one Clerk app shared across different domains, with a primary domain holding auth state. Production satellites need a CNAME on the satellite domain's DNS (dev can skip it); paid plan for production. Framework support limited to Next.js, TanStack Start, Nuxt, plus other React frameworks without SSR. Docs silent on a satellite on a domain you do not control; the CNAME requirement implies you need DNS control. Passkeys not recommended across domains. <https://clerk.com/docs/guides/dashboard/dns-domains/satellite-domains>
- Frontend API proxy: the fallback when you cannot add the CNAME. The proxy must be on the same domain as your application, forwarding `/__clerk/*` to `https://frontend-api.clerk.dev/*` with `Clerk-Proxy-Url`, `Clerk-Secret-Key` and `X-Forwarded-For` headers. <https://clerk.com/docs/guides/dashboard/dns-domains/proxy-fapi> Proxy does not appear to waive the production domain requirement; docs silent on proxying with an unowned domain.

### 5. Google sign-in

- Development: shared Google credentials, nothing to configure.
- Production: must use your own Google OAuth client (client ID and secret from Google Cloud), with Clerk's redirect URI and your domain as authorized JavaScript origin. <https://clerk.com/docs/guides/configure/auth-strategies/social-connections/google>
- Docs silent on `ts.net` or private-network origins for Google. Google's OAuth app defaults to "Testing" (100 test users); publishing needs Google verification (stated on same Clerk page). For one user, Testing status may suffice (inference).
- Does not work in in-app browsers or WebViews. Same page.

### 6. Passkeys

- Passkeys are tied to the domain they were created on; a development passkey does not carry to production. Clerk advises avoiding satellites with passkeys. A passkey on a root domain works on its subdomains. <https://clerk.com/docs/guides/configure/auth-strategies/sign-up-sign-in-options> (via search summary)
- Free in development; a paid plan is needed for production use of passkeys (same page, via search summary; pricing page is internally inconsistent, see below).
- Per option: dev instance on the tailnet origin: passkey would bind to the dev setup's domain (docs do not state the RP ID for dev; docs silent). Owned domain: works when the app and Account Portal share the root domain. Satellite: not recommended.
- Production guide also says passkeys work only in the shared-root-domain subdomain setup. <https://clerk.com/docs/guides/development/deployment/production>

### 7. Sign-up restriction to one user

- Invite-only (API value `restricted`): users join only by invitation, enterprise connection, or manual creation. Allowlist works only in Open mode and blocks all sign-ups if enabled empty. Docs give no single-user cap; closest is Invite-only with one created account, or an allowlist entry (examples are domains; exact-address entries not confirmed). <https://clerk.com/docs/guides/secure/restricting-access>
- That page says allowlist needs a paid plan for production. The pricing page lists a free Hobby plan (50,000 MRUs) but its own notes conflict on whether social connections and custom domains are Pro-only. <https://clerk.com/pricing> Verify in the dashboard before committing.

### 8. Backend JWKS verification

- Without a pinned key, the backend SDK fetches the JWKS from the Clerk Backend API using the secret key, caching it; with `jwtKey` (PEM) or `CLERK_JWT_KEY` verification is networkless. <https://clerk.com/docs/reference/backend/verify-token>
- Manual verification options: Backend API `https://api.clerk.com/v1/jwks`, the instance's Frontend API `/.well-known/jwks.json`, or the PEM from the dashboard; JWKS URL preferred over a copied key. <https://clerk.com/docs/guides/sessions/manual-jwt-verification>
- Pinned PEM keys need `@clerk/backend` 3.36.0+ (or 2.35.0+) for new 3072-bit keys; stale pinned keys cause `token-invalid-signature`. <https://clerk.com/changelog/2026-12-04-rsa-3072-signing-keys>
- So: outbound HTTPS only, nothing inbound. Set `authorizedParties` to the real app origin (checks `azp`). Same manual-verification page.
- Webhooks are separate: they need a public listener (per #11); production webhook URLs and signing secret differ from dev. <https://clerk.com/docs/guides/development/deployment/production>

## Options compared

| Option | Cost | Fit |
|---|---|---|
| Production on `*.ts.net` | n/a | Not supported by docs (needs owned domain) |
| Dev instance on tailnet origin | Free | Works for a single user, 100-user cap, banner, URL-token sessions, shared Google creds; Clerk says not for production. Passkeys bind to dev setup. |
| Owned domain pointed at tailnet/tunnel, production instance | Domain fee, plus possible Clerk paid-plan items (verify) | Intended path; Google needs own OAuth client; passkeys and Account Portal on the shared root domain |
| Satellite domain | Paid plan for production | Does not avoid owning a domain; framework limits; poor passkey fit |
| FAPI proxy | Needs own proxy | Fallback only when CNAME is impossible; still same-domain as the app |

## Recommendation

Pick an owned domain for Clerk production, keep the UI private on the tailnet, and keep webhooks on their own public listener. Use a dev instance only while prototyping. Whether a hostname that resolves only inside the tailnet passes Clerk's checks is not documented; test it in a throwaway instance before locking the design.

## Open gaps

- Dev instance session lifetime, and explicit support for non-localhost tailnet origins.
- Production on shared or unowned domains (docs say only "domain you own").
- Passkey RP ID value in dev.
- Exact-address allowlist entries and which plan covers production allowlist/passkeys.
