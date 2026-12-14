class SatelliteNotFoundError(Exception):
    """The public UUID does not match any satellite."""


class PriorityConflictError(Exception):
    """The client saved against a stale version, or its OP list no longer matches the satellite's open OPs."""
