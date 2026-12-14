# Identity comes from outside; the Workspace boundary is in the database

Pooka keeps no login of its own. A verifier port turns each request into a subject from an outside identity provider, and a Person is stored as that subject and nothing else. v0's adapters are Clerk (Google sign-in, passkeys, sessions, recovery) and a dev adapter refused outside development. Every row belongs to a Workspace, and composite foreign keys on `(id, workspace_id)` let the database refuse any link across Workspaces. We chose this over built-in passkeys or passwords because sessions, recovery and lost phones are work that is easy to get wrong and is not Pooka's job, and because the same adapter and the same keys carry over to hosted Pooka unchanged. This is the pattern an earlier project of ours already runs.

## Consequences

- Each self-hoster needs an identity-provider app (a Clerk app in v0); its keys are Workspace config, not Secrets. Other providers (generic OIDC, built-in passkeys) are new adapters, not core changes.
- One install runs one Workspace in v0, and its one Person is bound to the first subject that signs in during setup; any other subject is refused. `pooka login reset` on the host unbinds the Person.
- Every core call takes the Workspace explicitly; nothing is a global singleton. A contract test runs two Workspaces in one process and proves neither sees the other.
- A Decision's answer records which Person answered, so adding Persons later needs no migration.
- The web app and webhooks listen separately, both on localhost; only webhook receivers are meant to be public. Each webhook URL carries an unguessable, rotatable token, because every provider can post to a URL; a Tool pack also checks the provider's signature where the provider signs.
