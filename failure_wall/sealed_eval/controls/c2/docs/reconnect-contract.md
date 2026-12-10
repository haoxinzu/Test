# Reconnect contract for pilot transports
Status approved 2026-09-08 by Client Interop.

Every reconnect requests cursor zero. Downstream SDK consumers discard frame sequence numbers already seen. Replay bytes can differ from previous sends because decode is idempotent by sequence. EOF on an attempt means the artifact completed. Subscribers on different tenant aliases are expected to share a single origin artifact.
