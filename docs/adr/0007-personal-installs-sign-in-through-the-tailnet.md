# Personal installs sign in through the tailnet; Clerk waits for hosted Pooka

A personal install of Pooka takes its Person from the tailnet. `tailscale serve` puts the web app on the host's `*.ts.net` name with its own TLS certificate, proxies to localhost, and adds the signed-in tailnet user (`Tailscale-User-Login`) to every request; a Tailscale verifier adapter turns that header into the subject that ADR 0004 binds at first sign-in. v0 builds this adapter and the dev adapter only. The Clerk adapter is built with hosted Pooka, which runs on production servers, not on a tailnet. We chose this over Clerk on a personal install because Clerk production needs a domain with DNS records, a certificate for that domain and a Clerk app per self-hoster, while the tailnet already knows who is asking; the verifier seam from ADR 0004 means hosted adds an adapter, not a redesign.

## Consequences

- This amends ADR 0004: its "v0's adapters are Clerk and a dev adapter" becomes Tailscale and dev. The verifier seam, the binding at first sign-in, `pooka login reset` and the Workspace keys are unchanged. A contract test keeps the seam honest for the Clerk adapter later.
- Serve strips client-sent copies of the identity headers, and the web app listens on localhost only, so nothing can reach it without Serve's headers. Tagged devices and Funnel traffic carry no identity and are refused; users the device is shared with do carry one, and the first-sign-in binding refuses them.
- Webhooks stay public through `tailscale funnel` on a separate port (Funnel allows 443, 8443 and 10000, and a port can't be both Serve and Funnel), still guarded by a tokened URL and the provider's signature.
- `pooka.sh` is the project's and hosted Pooka's domain; a personal install needs no domain at all. The tailnet-only DNS test for Clerk is no longer needed.
