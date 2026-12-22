"""Color, construction data and physical properties are separate operations."""

import json
from typing import Annotated, Literal

from pydantic import Field

from .edit import number, text
from .inspection import EDIT, READ
from .plan import Index, Model
from .session import ensure_file, local_file
from .transport import BridgeError

Percent = Annotated[float, Field(ge=0, le=100)]
Unit = Annotated[float, Field(ge=0, le=1)]
Stiffness = Annotated[float, Field(ge=0, le=100_000_000)]
Color = Annotated[str, Field(pattern="^#?[A-Fa-f0-9]{6}$")]
Face = Literal["front", "back", "edge"]
Channel = Literal["base", "normal", "roughness", "metalness", "opacity", "displacement"]


class Physical(Model):
    name: str
    gsm: float = Field(ge=1, le=5000)
    thickness_mm: float = Field(ge=.01, le=20)
    stretch_weft: Stiffness
    stretch_warp: Stiffness
    shear: Stiffness
    bend_weft: Stiffness
    bend_warp: Stiffness
    bend_bias: Stiffness
    buckle_ratio: Unit
    buckle_stiffness: Unit
    friction: Unit
    damping: Unit

    def jfab(self, name):
        label = text(self.name)
        physical = {
            "qsPhysicalPropertyName": label, "qsPhysicalPropertyNameUTF8": label, "enFabricType": 0,
            "fDensity": self.gsm*1e-6, "fThickness": self.thickness_mm,
            "fSuK": self.stretch_weft, "fSvK": self.stretch_warp, "fHK": self.shear,
            "fBuK": self.bend_weft, "fBvK": self.bend_warp, "fBhK": self.bend_bias,
            "fFriction": self.friction, "fIDS": self.damping,
        }
        for axis in "HUV":
            physical["fB"+axis.lower()+"LR"] = self.buckle_ratio
            physical["fBucklingStiffness"+axis] = self.buckle_stiffness
        for direction in ("H", "Su", "Sv"):
            physical["listNonlinear"+direction+"K"] = []
        return {"uiFabricVersion": 100, "uiVersion": 100, "qsFabricName": name,
                "qsFabricNameUTF8": name, "mapPhysical": physical}


class Swatch(Model):
    fabric: Index
    color: Color
    side: Face = "front"


def describe(row):
    raw = row.get("fabric_info_json", {})
    data = json.loads(raw) if isinstance(raw, str) and raw.strip() else raw or {}
    chips = data.get("styleChipList", [])
    result = {"name": row["name"], "information": row.get("information", {}), "chips": []}
    if "rollWidth" in data:
        result["width_mm"] = round(data["rollWidth"] * 25.4, 3)
    for chip in chips:
        faces = {"separate_back": chip.get("bIsBackFaceMaterial"),
                 "separate_edge": chip.get("bIsSideFaceMaterial")}
        for side, field in (("front", "Front"), ("back", "Back"), ("edge", "Side")):
            material = chip.get("material"+field, {})
            info = {k: material[k] for k in ("type", "metalness", "roughness", "opacity",
                                             "reflectionIntensity") if k in material}
            rgb = material.get("baseColor")
            if rgb and len(rgb) >= 3:
                info["color"] = "#"+"".join(f"{round(255*max(0,min(1,x))):02X}" for x in rgb[:3])
            faces[side] = info
        result["chips"].append(faces)
    return result


def require(scene, feature):
    if feature not in scene.status()["capabilities"]:
        raise BridgeError("This operation needs a compatible script bridge and CLO API: "+feature)


def texture(scene, fabric, path, channel):
    if channel != "base":
        require(scene, "fabric_maps")
    op = "set_fabric_texture" if channel == "base" else "fabric_map"
    return scene.change(op, fabric_index=fabric, file_path=path.as_posix(),
                        channel=channel if op == "fabric_map" else None)


def register(server, scene):
    tool = server.tool

    @tool(annotations=READ)
    def material_summary(fabric: int) -> dict[str, object]:
        """Read width in mm, face links, base colors, roughness, opacity and material types without thumbnails."""
        scene.index("fabric", fabric)
        return describe(scene.query("get_fabric_info", fabric_index=fabric))

    @tool(annotations=READ)
    def estimate_mass(cut_area_m2: float, gsm: float, plies: int = 1, allowance_pct: float = 0) -> dict[str, object]:
        """Estimate dry textile mass from cut_list area, grams per square meter and the number of plies."""
        mass = (number(cut_area_m2, .000001, 100000)*number(gsm, 1, 5000)*number(plies, 1, 100)
                * (1+number(allowance_pct, 0, 1000)/100))
        return {"grams": round(mass, 3), "kilograms": round(mass/1000, 5)}

    if scene.read_only:
        return

    @tool(annotations=EDIT)
    def fabric_details(fabric: int, name: str | None = None,
                       fields: dict[str, str] | None = None) -> dict[str, object]:
        """Rename or describe a textile. Supply CLO fields such as Content or SupplierName. Physics stays separate."""
        scene.index("fabric", fabric)
        if name is None and not fields:
            raise ValueError("Provide a name or information fields")
        if fields and len(fields) > 24:
            raise ValueError("Too many information fields")
        info = {text(k): text(v) for k, v in (fields or {}).items()}
        return scene.change("set_fabric_information", fabric_index=fabric, name=text(name) if name else None,
                            information=info or None)

    @tool(annotations=EDIT)
    def fabric_width(fabric: int, width_mm: float) -> dict[str, object]:
        """Set the print layout width in mm. Read back the width from the fabric data."""
        scene.index("fabric", fabric)
        scene.change("set_fabric_width", fabric_index=fabric, width_mm=number(width_mm, 40, 12000))
        actual = material_summary(fabric).get("width_mm")
        return {"requested_mm": width_mm, "observed_mm": actual,
                "verified": actual is not None and abs(actual-width_mm) <= .1}

    @tool(annotations=EDIT)
    def link_material(fabric: int, side: Literal["back", "edge"], use_front: bool) -> dict[str, object]:
        """Link the back or edge to the front, or separate it for an independent color and material."""
        scene.index("fabric", fabric)
        return scene.change("set_fabric_faces", fabric_index=fabric, face=1 if side == "back" else 2,
                            separate_material=not use_front)

    @tool(annotations=EDIT)
    def assign_map(fabric: int, file: str, channel: Channel = "base") -> dict[str, object]:
        """Apply a workspace image. The script bridge also supports normal, roughness, metalness and opacity maps."""
        scene.index("fabric", fabric)
        path = local_file(scene.root, file, (".png", ".jpg", ".jpeg", ".tif", ".tiff"))
        ensure_file(path)
        return texture(scene, fabric, path, channel)

    @tool(annotations=EDIT)
    def surface_finish(fabric: int, roughness_pct: int | None = None, metalness_pct: Percent | None = None,
                       face: Face = "front") -> dict[str, object]:
        """Change only specified surface intensities in percent. Requires the script bridge."""
        require(scene, "fabric_finish")
        scene.index("fabric", fabric)
        if roughness_pct is None and metalness_pct is None:
            raise ValueError("Specify a surface property to change")
        if roughness_pct is not None:
            number(roughness_pct, 0, 100)
        return scene.change("fabric_finish", fabric_index=fabric, face=["front", "back", "edge"].index(face),
                            roughness=roughness_pct, metalness=metalness_pct)

    @tool(annotations=EDIT)
    def apply_palette(colors: list[Swatch], apply: bool = False, checkpoint: bool = True) -> dict[str, object]:
        """Preview a coordinated palette on the current colorway. Check indices and face links before applying."""
        if not 1 <= len(colors) <= 128 or len({(v.fabric, v.side) for v in colors}) != len(colors):
            raise ValueError("Use one color per distinct fabric face")
        before = {i: material_summary(i) for i in sorted({v.fabric for v in colors})}
        changes = []
        for v in colors:
            current = before[v.fabric]["chips"]
            if v.side != "front" and (not current or not current[0].get("separate_"+v.side)):
                raise ValueError(f"Unlink {v.side} of fabric {v.fabric} first")
            changes.append(dict(fabric=v.fabric, side=v.side, old=current[0][v.side].get("color") if current else None,
                                new="#"+v.color.lstrip("#").upper()))
        result = dict(applied=False, changes=changes, completed=[])
        if not apply:
            return result
        if checkpoint:
            result.update(scene.checkpoint("Before-palette"))
        try:
            for i, change in enumerate(changes):
                r, g, b = bytes.fromhex(change["new"][1:])
                face = ["front", "back", "edge"].index(change["side"])
                response = scene.change("set_fabric_color", fabric_index=change["fabric"],
                                        r=r, g=g, b=b, material_face=face)
                if response.get("set", response.get("changed", True)) is False:
                    raise BridgeError(f"CLO refused color {i}")
                result["completed"].append(i)
                chip = material_summary(change["fabric"])["chips"][0]
                change["observed"] = chip[change["side"]].get("color")
                if change["observed"] != change["new"]:
                    raise BridgeError(f"Color {i} readback differs")
            result["applied"] = True
        except Exception as error:
            result["error"] = str(error)
        return result

    @tool(annotations=EDIT)
    def copy_colorway(index: int, name: str, link: Literal["none", "non_material", "all"] = "none") -> dict[str, object]:
        """Copy a colorway. Unlink all properties by default so experiments stay independent."""
        require(scene, "colorway_copy")
        scene.index("colorway", index)
        return scene.change("colorway_copy", index=index, name=text(name),
                            link=["none", "non_material", "all"].index(link))

    @tool(annotations=EDIT)
    def rename_colorway(index: int, name: str) -> dict[str, object]:
        """Set and read back a colorway name via the script bridge."""
        require(scene, "colorway_name")
        scene.index("colorway", index)
        return scene.change("colorway_name", index=index, name=text(name))

    @tool(annotations=EDIT)
    def fabric_physics(fabric: int, properties: Physical, apply: bool = False) -> dict[str, object]:
        """Preview a full JFAB physical record. Applying replaces the model and checkpoints the project first."""
        initial = material_summary(fabric)
        record = properties.jfab(initial["name"])
        if not apply:
            return {"applied": False, "record": record, "before": initial}
        if scene.link.backend == "script":
            require(scene, "fabric_physics")
        result = dict(applied=False, before=initial, **scene.checkpoint("Before-physics"))
        path = scene.output("fabrics", "Physical", ".jfab")
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        result["record"] = path.relative_to(scene.root).as_posix()
        try:
            update = scene.change("change_fabric_with_json", fabric_index=fabric, file_path=path.as_posix())
            result.update(applied=bool(update.get("changed")), after=material_summary(fabric),
                          note="CLO can confirm weight and thickness. Verify the drape before using this fabric.")
        except Exception as exc:
            result["error"] = str(exc)
        return result
