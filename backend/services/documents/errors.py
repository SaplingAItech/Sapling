"""
backend/services/documents/errors.py

Domain errors the documents package raises instead of ``HTTPException`` (no
``fastapi`` in a domain package, #118). ``routes/documents.py`` maps each to
the status code and detail the route answered with before the split.
"""
from __future__ import annotations


class DocumentError(Exception):
    """Base class: ``detail`` is the client-facing message, unchanged."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class ConceptScanFailed(DocumentError):
    """Writing the scanned concepts to the graph failed (500)."""


class OriginalBlocked(DocumentError):
    """The uploaded bytes are on the takedown blocklist (``document_blob_blocks``,
    #1087): nothing was stored or extracted. Answered 451 Unavailable For
    Legal Reasons (main.py), the status for content withheld after a legal
    demand such as a DMCA notice; the queued worker records ``blocked``."""

    DETAIL = (
        "This file can't be uploaded to Sapling. It was removed after a "
        "copyright or policy notice."
    )
    STATUS = 451
    CODE = "original_blocked"


class MoveUnavailable(DocumentError):
    """A course move could not take the document's chunks out of the course
    it is leaving; nothing was written, and trying again finishes it (503)."""
