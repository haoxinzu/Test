class RelayError(Exception):
    """Base class for client-visible relay failures."""


class Retryable(RelayError):
    """The upstream transport may reconnect."""


class ProtocolError(RelayError):
    """The sender violated the stream contract."""


class NoPlugin(RelayError):
    """No installed plugin supports this request."""
