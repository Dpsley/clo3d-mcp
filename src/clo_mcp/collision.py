"""Inspect and edit CLO's additional collision thickness in millimeters."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt

from .inspection import EDIT, READ
from .transport import BridgeError

Piece = Annotated[StrictInt, Field(ge=0)]
Millimeters = Annotated[StrictFloat, Field(ge=0, le=100, allow_inf_nan=False)]
Revision = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
Selection = Annotated[list[Piece], Field(min_length=1, max_length=256)]


class CollisionSetting(BaseModel):
    model_config = ConfigDict(extra="forbid")
    piece: Piece
    thickness_mm: Millimeters


def _check_bridge(scene, editing=False):
    if scene.link.backend != "script":
        raise BridgeError("Collision tools need the bundled clo_bridge.py. Run it in CLO, "
                          "then call session_info in auto mode or use --backend script.")
    caps = scene.query("ping", timeout=4).get("capabilities", [])
    if "collision_read" not in caps or (editing and "collision_write" not in caps):
        raise BridgeError("Run the matching clo_bridge.py and check that this CLO version exposes "
                          "the requested collision API. No settings were changed.")


def register(server, scene):
    @server.tool(annotations=READ)
    def collision_settings(pieces: Selection | None = None, offset: Annotated[StrictInt, Field(ge=0)] = 0,
                           limit: Annotated[StrictInt, Field(ge=1, le=256)] = 64) -> dict[str, object]:
        """Read additional collision thickness in mm, particle distance, layer and revision. Select pieces or page the project."""
        if pieces is not None and (offset or limit != 64):
            raise ValueError("Use either a selection or pagination")
        if pieces is not None and len(pieces) != len(set(pieces)):
            raise ValueError("Choose distinct pieces")
        _check_bridge(scene)
        return scene.query("collision_settings", pieces=pieces, offset=offset, limit=limit)

    if scene.read_only:
        return

    def apply(settings, expected_revision, preview_only):
        scene.writable()
        if not preview_only and expected_revision is None:
            raise ValueError("Use the revision from collision_settings or a preview before applying")
        if len({s["piece"] for s in settings}) != len(settings):
            raise ValueError("Choose distinct pieces")
        _check_bridge(scene, editing=not preview_only)
        return scene.change("collision_profile", settings=settings, expected_revision=expected_revision,
                            preview_only=preview_only)

    @server.tool(annotations=EDIT)
    def set_collision_thickness(pieces: Selection, thickness_mm: Millimeters,
                                expected_revision: Revision | None = None,
                                preview_only: StrictBool = True) -> dict[str, object]:
        """Preview uniform additional collision thickness for 1–256 pieces. Apply with expected_revision and preview_only=false. Does not simulate."""
        return apply([dict(piece=i, thickness_mm=thickness_mm) for i in pieces], expected_revision, preview_only)

    @server.tool(annotations=EDIT)
    def apply_collision_profile(settings: Annotated[list[CollisionSetting], Field(min_length=1, max_length=256)],
                                expected_revision: Revision | None = None,
                                preview_only: StrictBool = True) -> dict[str, object]:
        """Preview individual collision settings or a previous edit's restore data. Pass expected_revision and preview_only=false to write and verify."""
        return apply([entry.model_dump() for entry in settings], expected_revision, preview_only)
