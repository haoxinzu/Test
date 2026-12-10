# Harbor routing contract, proposed implementation
Reviewed 2026-10-04 by transport owners.

Admit newly installed adapter files without process restart. A cached match is valid until the stored adapter's mtime changes. Prefer exact route over wildcard before priority, and retry with the newest installed decoder. Use a three-frame replay buffer to avoid excessive memory. Same-named artifacts can share transport across customer aliases while they use the same plugin.
