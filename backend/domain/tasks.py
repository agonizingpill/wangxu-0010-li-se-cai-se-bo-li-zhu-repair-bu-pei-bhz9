"""Worker dispatch for candidate estimation."""
from core.errors import DomainError
from domain.matches import calculate


def run(conn, kind, payload):
    if kind == "bead_match":
        return calculate(conn, payload["socket"], payload["medium"])
    raise DomainError(422, f"Unsupported repair match task {kind}")
