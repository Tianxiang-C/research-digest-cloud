# Research Digest Console (source only)

The console remains hosted on Cloudflare. The existing production Worker and
GitHub App should continue pointing at the **private** data repository
(`Tianxiang-C/research-digest`), not this future public source repository.

This directory contains only source and safe example settings. Cloudflare
Client Secret, the session encryption key and allowed user ID must stay in
Worker Secrets, not in the codebase or public CI logs.

No Cloudflare deployment or OAuth changes are performed during this migration.

Editorial and citation settings are explicit opt-ins. The authenticated console exposes only two editorial priority flags, not quartile data or author IDs. The new console source does not deploy the existing Worker or change OAuth configuration.

## Existing production Worker: Git build configuration

Use the public source repository, root `console`, production branch `main`, build command `npm test`, deploy command `npx wrangler deploy --config wrangler.build.jsonc --keep-vars`, and watch only `console/**`. The committed `wrangler.build.jsonc` names the existing Worker, retains dashboard variables and has no private configuration. Keep runtime OAuth secrets and REPO_OWNER/REPO_NAME on the existing Worker; do not create a new Worker or move private data. Cloudflare's Git integration must be authorized for the public source repository. Initial deployment and authenticated config read-back must be verified separately.
