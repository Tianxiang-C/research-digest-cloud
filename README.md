# Research Digest Cloud

Cross-publisher OA academic literature monitoring and AI-assisted digests.

**Migration staging repository — production scheduling is not enabled.**

This repository contains only a sanitized snapshot of the Research Digest application.
The original `Tianxiang-C/research-digest` repository remains **private**
and is the sole source of truth for production subscriptions, delivery receipts,
historical reports, and AI checkpoints.

## Safety boundaries

- **No personal subscriptions, state, generated reports, or API keys** belong in this repository.
- The committed `config/subscriptions.yaml` is deliberately an **empty example**, never the actual production config.
- The `data/` and `reports/` paths are ignored and must not be published.
- Do not enable a production scheduler before a separately authorized, private-data checkout and write-back are verified and the original scheduler is disabled.
- Public pull requests must never have access to SMTP credentials, AI API keys, or private-repository credentials.
- Production GitHub Actions logs must not expose private subscription names, identifiers or generated papers.

This clean-history import is a staging step. It does **not** change the existing
Research Digest delivery service or Cloudflare console.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest -q
cd console && npm install && npm test
```

The source code is versioned separately from actual private user data.
