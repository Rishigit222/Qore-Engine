"""Application-level errors, independent of the HTTP framework."""


class ServiceNotReady(RuntimeError):
    """The process has not started or its required database probe failed."""
