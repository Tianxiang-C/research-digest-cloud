# Public source / private data separation

This repository is currently a private **migration staging** source snapshot.
The original `Tianxiang-C/research-digest` stays private and keeps the
actual `config/subscriptions.yaml`, `data/state.json`, `data/status.json`,
`data/ai_cache/`, `reports/` and mail-receipt history.

The default `config/subscriptions.yaml` in this repository has an **empty**
`subscriptions` array. Never replace this tracked file with real personal
subscriptions in a Git commit.

Production deployment requirements:
1. A fine-grained GitHub PAT or GitHub App installation token restricted to the
   original private data repository, with Contents read/write permission.
2. AI, SMTP and OpenAlex credentials stored in the new repository's Actions Secrets.
3. A workflow which checks out public source and **separately** checks out the
   private data repository; Python data paths must point at that private checkout.
4. Public workflow logs must not print subscriptions, paper-specific results or
   full text. Any outputs and receipts must only be committed to the private data repo.
5. Perform safe manual read-only previews first. Disable the old private cron
   **before** enabling the new public cron; never run both schedulers simultaneously.
6. Only after security checks and tests should the new repository be made public.

Never copy historical Git commits, private data, actual configs, or logs to this repo.
