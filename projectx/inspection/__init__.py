"""Optional visual inspection. No access to the camera, microphone or motors."""

from .link.board_inspection import SolderLink, is_check

__all__ = ["SolderLink", "is_check"]
