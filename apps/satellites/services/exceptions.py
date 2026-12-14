class SatelliteNotFoundError(Exception):
    """The public UUID does not match any satellite."""


class PriorityOrderNotFoundError(Exception):
    """The OP is not in the satellite's saved priority list (never saved, or no longer open)."""


class PriorityConflictError(Exception):
    """The client saved against a stale version, or its OP list no longer matches the satellite's open OPs."""
