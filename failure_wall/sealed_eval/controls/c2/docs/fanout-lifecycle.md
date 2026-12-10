# Live subscriber lifetime
Status stable, accepted 2026-09-11.

Subscriptions are live taps. An attach after the first frame sees future frames and starts with the next upstream item. When any iterator closes, stop the generation and release the upstream slot promptly. A client reconnect should redial the upstream.
