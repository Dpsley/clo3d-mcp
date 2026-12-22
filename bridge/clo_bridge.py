"""CLO Script Editor entry point. Run once per session on Windows.

All CLO calls run on the script's original UI thread. Requests are data, never
Python source. The bridge needs only the Python runtime included with CLO.
"""

import builtins
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time
import uuid

STATE_KEY = "_dpsley_pattern_bridge"
LOCAL = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "state")
HOME = Path(os.environ.get("CLO_MCP_HOME") or LOCAL / "clo-pattern-mcp").expanduser().resolve()
WORK = Path(os.environ.get("CLO_MCP_WORKSPACE") or Path.home() / "Documents" / "CLO-MCP").expanduser().resolve()


def _write(path, value):
    body = json.dumps(value, allow_nan=False, ensure_ascii=True)
    part = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
    try:
        part.write_text(body, encoding="utf-8")
        os.replace(str(part), str(path))
    finally:
        if part.exists():
            part.unlink()


def _path(params, suffixes, new=False):
    path = Path(params["file_path"]).resolve()
    try:
        path.relative_to(WORK)
    except ValueError:
        raise ValueError("File must be inside the CLO workspace")
    if path.suffix.lower() not in suffixes or ":" in path.name:
        raise ValueError("Invalid file extension")
    if new:
        if path.exists() or not path.parent.is_dir():
            raise ValueError("Expected an unused file name in an existing folder")
    elif not path.is_file():
        raise ValueError("File does not exist")
    return path.as_posix()


def _index(i, count):
    if type(i) is not int or not 0 <= i < count:
        raise ValueError("Index outside the current scene")
    return i


def _number(value, low, high):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError("Value outside the supported range")
    return value


def _points(raw, minimum=3):
    if not minimum <= len(raw) <= 512:
        raise ValueError("Invalid number of points")
    out = []
    for row in raw:
        if len(row) not in (2, 3) or (len(row) == 3 and row[2] not in (0, 2, 3)):
            raise ValueError("Expected [x, y] or [x, y, point type]")
        out.append((_number(row[0], -100000, 100000), _number(row[1], -100000, 100000),
                    int(row[2]) if len(row) == 3 else 0))
    return out


class Garment:
    def __init__(self, pattern, utility, fabric, export, importer):
        self.p, self.u, self.f, self.e, self.imp = pattern, utility, fabric, export, importer

    def project(self):
        u = self.u
        return dict(project_name=u.GetProjectName(), project_path=u.GetProjectFilePath(),
                    clo_version=".".join(map(str, (u.GetMajorVersion(), u.GetMinorVersion(), u.GetPatchVersion()))),
                    pattern_count=self.p.GetPatternCount(), fabric_count=self.f.GetFabricCount(True),
                    colorway_count=u.GetColorwayCount())

    def piece(self, q):
        return _index(q["pattern_index"], self.p.GetPatternCount())

    def fabric(self, q):
        return _index(q["fabric_index"], self.f.GetFabricCount(True))

    def capture(self):
        p = self.p
        with tempfile.TemporaryDirectory(dir=str(HOME)) as folder:
            dest = Path(folder) / "panels.json"
            if not p.ExportPatternJSON(dest.as_posix()):
                raise RuntimeError("CLO could not export the pattern geometry")
            doc = json.loads(dest.read_text(encoding="utf-8-sig"))
        rows = doc["PatternList"]
        if len(rows) != p.GetPatternCount():
            raise ValueError("Pattern count changed during inspection")
        lengths = []
        for i, row in enumerate(rows):
            outer = [p.GetLineLength(i, j) for j in range(len(row["ShapeInfo"]["LineList"]))]
            inner = []
            for k, shape in enumerate(row.get("InternalLineList", [])):
                inner.append([p.GetLineLength(i, k, j) for j in range(len(shape["LineList"]))])
            lengths.append(dict(outline=outer, internal_shapes=inner))
        return {"export": doc, "line_lengths": lengths,
                "seam_names": [p.GetSeamlinePairGroupName(i) for i in range(p.GetSeamlinePairGroupCount())]}

    def dispatch(self, op, q):
        p, u, f, e = self.p, self.u, self.f, self.e
        if op == "ping":
            caps = [key for key, api, fn in [
                ("seam_geometry", p, "ExportPatternJSON"), ("sew", p, "AddSeamlinePairGroup"),
                ("simulate", u, "Simulate"), ("mesh", e, "ExportOBJ"),
                ("button_pairs", u, "GetButtonPairInfoAsJson"), ("fasten_buttons", u, "FastenButtons"),
                ("buttonholes", u, "CreateButtonholesForButtonHeads"),
                ("unfasten", u, "UnfastenAllButtons"), ("trim_buttons", u, "ConvertTrimsToButtons"),
                ("partial_seams", p, "AddSeamlinePairGroupPartial"),
                ("fabric_maps", f, "SetNormalMapImageGivenFilePath"),
                ("fabric_finish", f, "SetRoughnessValueIntensity"),
                ("colorway_copy", u, "CopyColorway"), ("colorway_name", u, "SetColorwayName"),
                ("fabric_physics", f, "ChangeFabricWithJson"),
                ("dxf_in", self.imp, "ImportDXF"), ("dxf_out", e, "ExportDXF"),
                ("tech_pack", e, "ExportTechPack"), ("turntable", e, "ExportTurntableImages"),
            ] if callable(getattr(api, fn, None))]
            return dict(in_clo3d=True, pong=True, implementation="clo-script", capabilities=caps,
                        button_api="button_pairs" in caps)
        if op == "get_project_info":
            return self.project()
        if op == "get_pattern_list":
            rows = [{"index": i, "name": p.GetPatternPieceName(i)} for i in range(p.GetPatternCount())]
            return {"patterns": rows, "count": len(rows)}
        if op == "get_pattern_geometry":
            return self.capture()
        if op == "get_pattern_state":
            i = self.piece(q)
            return dict(pattern_index=i, position_2d=p.GetPatternPiecePos(i), layer=p.GetPatternLayer(i),
                        solidified=p.IsPatternPieceSolidify(i), grain_degrees=p.GetPatternPieceGrainDirection(i),
                        shrinkage_percent=p.GetShrinkagePercentage(i), arrangement=p.GetArrangementOfPattern(i),
                        particle_distance_mm=p.GetParticleDistanceOfPattern(i))
        if op == "get_bounding_box":
            i = self.piece(q)
            return dict(index=i, bounding_box=p.GetBoundingBoxOfPattern(i))
        if op == "get_mesh_counts":
            return {"patterns": [p.GetMeshCountByType(i) for i in range(p.GetPatternCount())]}
        if op == "get_avatars":
            names = e.GetAvatarNameList()
            return {"avatars": [dict(index=i, name=v) for i, v in enumerate(names)], "count": len(names)}
        if op == "get_arrangement_list":
            return {"arrangements": p.GetArrangementList()}
        if op == "get_colorways":
            current = u.GetCurrentColorwayIndex()
            rows = [dict(index=i, name=u.GetColorwayName(i), current=i == current)
                    for i in range(u.GetColorwayCount())]
            return dict(colorways=rows, count=len(rows), current_index=current)
        if op == "get_fabric_list":
            rows = [dict(index=i, name=f.GetFabricName(i)) for i in range(f.GetFabricCount(True))]
            return {"fabrics": rows, "count": len(rows)}
        if op == "get_fabric_info":
            i = self.fabric(q)
            return dict(fabric_index=i, name=f.GetFabricName(i), information=f.GetFabricInformation(i),
                        fabric_info_json=f.GetFabricInfo(i))
        if op == "get_fabric_for_pattern":
            i = self.piece(q)
            return dict(pattern_index=i, fabric_index=p.GetPatternPieceFabricIndex(i))
        if op == "get_cloth_bounds":
            values = []
            returned = u.GetClothPositions(values)
            if returned and not values:
                values = list(returned)
            if not values:
                return dict(vertex_count=0)
            if len(values) % 3:
                raise RuntimeError("Unexpected cloth vertex format")
            return {"vertex_count": len(values) // 3,
                    "min": [min(values[k::3]) for k in range(3)],
                    "max": [max(values[k::3]) for k in range(3)]}
        if op == "list_topstitch_styles":
            return {"styles": p.GetTopstitchStyleList()}
        if op == "get_pattern_annotations":
            return {"annotations": p.GetPatternAnnotation(self.piece(q))}
        if op == "button_pairs":
            raw = u.GetButtonPairInfoAsJson(_number(q["distance"], 0.1, 200),
                                            _number(q["tolerance"], 0, 100))
            return {"report": json.loads(raw)}
        if op == "fasten_buttons":
            return {"count": u.FastenButtons(_number(q["distance"], 0.1, 200))}
        if op == "make_buttonholes":
            return {"created": u.CreateButtonholesForButtonHeads()}
        if op == "unfasten":
            return {"removed": u.UnfastenAllButtons()}
        if op == "trim_buttons":
            style = _index(q["style"], u.GetTrimStyleCount(False))
            return {"converted": u.ConvertTrimsToButtons(style, bool(q["head"]))}
        if op == "sew_partial":
            table = self.capture()["line_lengths"]
            sides = []
            for side in (q["a"], q["b"]):
                i = _index(side["piece"], len(table))
                edge = _index(side["edge"], len(table[i]["outline"]))
                lo, hi = side["span"]
                if not 0 <= lo < hi <= 1:
                    raise ValueError("Invalid seam interval")
                sides.extend([i, edge, lo, hi, bool(side["forward"])])
            before = p.GetSeamlinePairGroupCount()
            status = p.AddSeamlinePairGroupPartial(*sides)
            if status != 0 or p.GetSeamlinePairGroupCount() != before + 1:
                raise RuntimeError("CLO could not confirm the partial seam (code %s)" % status)
            return {"sewn": True, "seam_index": before}
        if op == "get_garment_info":
            info = e.ExportGarmentInformationToStream()
            return {"garment_info": json.loads(info) if info else {}}
        if op == "new_project":
            u.NewProject()
            return {"created": not p.GetPatternCount()}
        if op == "export_thumbnail":
            return {"path": e.ExportThumbnail3D(_path(q, (".png",), new=True))}
        if op == "export_turntable":
            path = _path(q, (".png",), new=True)
            count = _number(q.get("count", 12), 4, 36)
            size = _number(q.get("size", 768), 256, 2048)
            return {"files": e.ExportTurntableImages(path, count, size, size, 0)}
        if op == "export_tech_pack":
            path = _path(q, (".json",), new=True)
            opts = self.option_type("ExportTechpackOption")
            opts.m_bSaveZpac = True
            opts.m_bSaveZprj = False
            opts.m_bCaptureSceneThumbnailWithoutAvatar = True
            opts.m_bCaptureSceneThumbnailWithAvatar = True
            e.ExportTechPack(path, opts)
            return {"exported": Path(path).is_file()}
        if op == "export_dxf":
            path = _path(q, (".dxf",), new=True)
            opts = self.option_type("ExportDxfOption")
            opts.m_ExportDXFFormatType = _index(q["format"], 3)
            opts.m_ExportBBType = _index(q["bounding_box"], 3)
            opts.m_bCheckedConvertCtoS = bool(q["curves_to_straight"])
            opts.m_bOptimizeCurvePoints = bool(q["optimize_curve_points"])
            opts.m_bMetric = bool(q["metric"])
            opts.m_bExportWithoutGrading = bool(q["without_grading"])
            opts.m_bExportWithoutBaselines = bool(q["without_baselines"])
            opts.m_bDuplicateNotch = bool(q["remove_duplicate_notches"])
            opts.m_bExportSelectedPatterns = False
            opts.m_RotateAngle = _number(q["rotate"], -360, 360)
            opts.m_fScale = _number(q["scale"], .01, 100)
            return {"path": e.ExportDXF(path, opts)}
        if op == "import_dxf":
            path = _path(q, (".dxf",))
            opts = self.option_type("ImportDxfOption")
            opts.m_bAppend = True
            opts.m_bAutoScale = False
            opts.m_Scale = _number(q["scale"], .01, 100)
            opts.m_Angle = _number(q["rotate"], -360, 360)
            opts.m_bIncludeNotchs = True
            opts.m_bImportPatternAnnotation = True
            opts.m_bAutoDistribute = bool(q["distribute"])
            return {"imported": self.imp.ImportDXF(path, opts)}
        if op == "save_project":
            path = _path(q, (".zprj",), new=True)
            result = e.ExportZPrjW(path, False) if hasattr(e, "ExportZPrjW") else e.ExportZPrj(path)
            return {"saved": bool(result)}
        if op == "open_file":
            path = _path(q, (".zprj", ".zpac"))
            return {"opened": getattr(self.imp, "ImportFileW", self.imp.ImportFile)(path)}
        if op == "export_garment":
            return {"path": e.ExportZPac(_path(q, (".zpac",), new=True))}
        if op == "export_fabric":
            return {"path": f.ExportZFab(_path(q, (".zfab",), new=True), self.fabric(q))}
        if op == "export_snapshot":
            return {"paths": e.ExportSnapshot3D(_path(q, (".png",), new=True))}
        if op in ("export_obj", "export_glb", "export_gltf", "export_fbx"):
            ext = "." + op[7:]
            path = _path(q, (ext,), new=True)
            cfg = self.options(q.get("options", {}))
            if ext == ".gltf":
                paths = e.ExportGLTF(path, cfg, False)
            else:
                paths = {".obj": e.ExportOBJ, ".glb": e.ExportGLB, ".fbx": e.ExportFBX}[ext](path, cfg)
            return {"paths": paths}
        return self.edit(op, q)

    def option_type(self, name):
        for module in (self.e, self.imp):
            constructor = getattr(module, name, None) or getattr(module, "New"+name, None)
            if callable(constructor):
                return constructor()
        import ApiTypes
        return getattr(ApiTypes, name)()

    def options(self, values):
        opts = self.option_type("ImportExportOption")
        opts.bExportGarment = True
        opts.bExportAvatar = bool(values.get("bExportAvatar", False))
        opts.bThin = bool(values.get("bThin", True))
        opts.scale = _number(values.get("scale", 1.0), 0.0001, 1000)
        if hasattr(opts, "bWeld"):
            opts.bWeld = bool(values.get("bWeld", True))
        elif hasattr(opts, "weldType"):
            mode = type(opts.weldType)
            names = ("WELD", "WELD_ALL") if values.get("bWeld", True) else ("UNWELD", "UNWELDED")
            selected = next((getattr(mode, key) for key in names if hasattr(mode, key)), None)
            if selected is not None:
                opts.weldType = selected
        return opts

    def edit(self, op, q):
        p, u, f = self.p, self.u, self.f
        if op == "simulate":
            steps = _number(q["steps"], 1, 2000)
            return {"simulated": bool(u.Simulate(int(steps))), "steps": steps}
        if op == "set_fit_map":
            mode = q["mode"]
            if mode not in ("strain", "stress", "off"):
                raise ValueError("Invalid fit map")
            u.SetStressMapStatus(mode == "stress")
            u.SetStrainMapStatus(mode == "strain")
            return {"mode": mode}
        if op == "reset_arrangement":
            u.ResetClothArrangement()
            return {"reset": True}
        if op == "remove_all_pins":
            count = p.GetPinListSize()
            p.RemoveAllPins()
            return dict(pins_before=count, pins_after=p.GetPinListSize())
        if op == "show_hide_avatar":
            u.SetShowHideAvatar(bool(q["show"]))
            return {"visible": bool(q["show"])}
        if op == "set_current_colorway":
            u.SetCurrentColorwayIndex(_index(q["colorway_index"], u.GetColorwayCount()))
            return {"current_index": u.GetCurrentColorwayIndex()}
        if op == "add_fabric":
            return {"fabric_index": f.AddFabric(_path(q, (".zfab", ".jfab")))}
        if op == "colorway_name":
            cw = _index(q["index"], u.GetColorwayCount())
            u.SetColorwayName(cw, str(q["name"])[:160])
            return {"index": cw, "name": u.GetColorwayName(cw)}
        if op == "colorway_copy":
            before = u.GetColorwayCount()
            new = u.CopyColorway(_index(q["index"], before), _index(q["link"], 3))
            if not new or u.GetColorwayCount() != before+1:
                raise RuntimeError("CLO did not confirm a new colorway")
            u.SetColorwayName(new, str(q["name"])[:160])
            return {"index": new, "name": u.GetColorwayName(new)}
        if op == "set_fabric_information":
            i = self.fabric(q)
            if "name" in q:
                f.SetFabricName(i, q["name"])
            if "information" in q:
                f.SetFabricInformation(i, q["information"])
            return dict(name=f.GetFabricName(i), information=f.GetFabricInformation(i))
        if op == "set_fabric_faces":
            i = self.fabric(q)
            side = _index(q["face"], 3)
            if side == 0:
                raise ValueError("Choose back or side")
            linked = not bool(q["separate_material"])
            f.SetUseSameMaterialAsFront(i, side, linked)
            f.SetUseSameColorAsFront(i, side, linked)
            return dict(face=side, same_material_as_front=f.GetUseSameMaterialAsFront(i, side),
                        same_color_as_front=f.GetUseSameColorAsFront(i, side))
        if op == "set_fabric_width":
            i = self.fabric(q)
            f.SetFabricWidth(i, _number(q["width_mm"], 40, 12000))
            return {"width_mm": f.GetFabricWidth(i)}
        if op == "change_fabric_with_json":
            i = self.fabric(q)
            path = _path(q, (".jfab",))
            return {"changed": f.ChangeFabricWithJson(i, path)}
        if op in ("set_fabric_texture", "fabric_map"):
            i = self.fabric(q)
            path = _path(q, (".png", ".jpg", ".jpeg", ".tif", ".tiff"))
            channel = q.get("channel", "base")
            functions = {"base": "BaseTexture", "normal": "Normal", "roughness": "Roughness",
                         "metalness": "Metalness", "opacity": "Opacity", "displacement": "Displacement"}
            name = functions[channel]
            getattr(f, "Set"+name+"MapImageGivenFilePath")(path, i)
            result = getattr(f, "Get"+name+"MapImageFilePath")(i)
            return {"fabric_index": i, "channel": channel, "assigned": bool(result),
                    "texture": Path(result).name if result else None}
        if op == "fabric_finish":
            i, face = self.fabric(q), _index(q.get("face", 0), 3)
            if "roughness" in q:
                f.SetRoughnessValueIntensity(i, face, int(_number(q["roughness"], 0, 100)))
            if "metalness" in q:
                f.SetMetalness(i, face, _number(q["metalness"], 0, 100))
            return {"roughness": f.GetRoughnessValueIntensity(i, face),
                    "metalness": f.GetMetalness(i, face)}
        if op == "set_fabric_color":
            i = self.fabric(q)
            rgb = [_number(q[k], 0, 255) / 255.0 for k in ("r", "g", "b")]
            ok = f.SetFabricPBRMaterialBaseColor(i, _index(q.get("material_face", 0), 3), *rgb, 1.)
            return {"changed": bool(ok), "fabric_index": i}
        if op == "create_pattern":
            points = _points(q["points"])
            before = p.GetPatternCount()
            p.CreatePatternWithPoints(points)
            if p.GetPatternCount() != before + 1:
                raise RuntimeError("CLO did not append one new piece. Inspect the pattern list.")
            return {"pattern_index": before}
        if op == "sew_lines":
            table = self.capture()["line_lengths"]
            first, second = self.seam_side(q, "a", table), self.seam_side(q, "b", table)
            if first == second:
                raise ValueError("Cannot sew an edge to itself")
            left, right = bool(q["direction_a"]), bool(q["direction_b"])
            if len(first) == 3 and len(second) == 2:
                first, second, left, right = second, first, right, left
            before = p.GetSeamlinePairGroupCount()
            p.AddSeamlinePairGroup(*first, *second, left, right)
            if p.GetSeamlinePairGroupCount() != before + 1:
                raise RuntimeError("Seam count did not increase by one. Inspect seams before retrying.")
            return dict(sewn=True, seam_index=before)
        if op == "import_avatar":
            path = _path(q, (".avt", ".avac"))
            return {"imported": self.imp.ImportFile(path)}
        if op == "import_obj":
            path = _path(q, (".obj",))
            opts = self.options(q)
            opts.ImportObjectType = 0
            opts.bAutoTranslate = bool(q.get("align_to_ground", False))
            result = self.imp.ImportOBJ(path, opts)
            return {"imported": result, "avatar_count": self.e.GetAvatarCount()}
        if op == "load_pose":
            path = _path(q, (".pos", ".zpose", ".pose"))
            return {"loaded": self.imp.ImportPose(path, bool(q.get("pose_and_translation")),
                                                   bool(q.get("bottom_to_ground")))}
        if op == "save_pose":
            return {"path": self.e.ExportPose(_path(q, (".pos",), new=True))}
        if op == "set_simulation_quality":
            u.SetSimulationQuality(_index(q["quality"], 4), _index(q["simulation_mode"], 2))
            return {"quality": list(u.GetSimulationQuality())}
        i = self.piece(q)
        if op == "set_pattern_name":
            p.SetPatternPieceName(i, q["name"])
            return {"name": p.GetPatternPieceName(i)}
        if op == "move_pattern_2d":
            p.SetPatternPieceMove(i, _number(q["dx"], -10000, 10000), _number(q["dy"], -10000, 10000))
            return {"position": p.GetPatternPiecePos(i)}
        if op == "copy_pattern":
            new = p.CopyPatternPiecePos(i, _number(q["x"], -100000, 100000), _number(q["y"], -100000, 100000))
            return {"pattern_index": new}
        if op == "flip_pattern":
            p.FlipPatternPiece(i, bool(q["horizontal"]), True)
            return {"pattern_index": i}
        if op == "set_pattern_state":
            options = {
                "particle_distance": (p.SetParticleDistanceOfPattern, 2, 100),
                "layer": (p.SetPatternLayer, -10, 10),
                "grain_degrees": (p.SetPatternPieceGrainDirection, -360, 360),
            }
            flags = {"frozen": p.SetPatternFreeze, "strengthened": p.SetPatternStrengthen,
                     "hidden_3d": p.SetPatternHide3D, "solidified": p.SetPatternPieceSolidify}
            for key, (fn, low, high) in options.items():
                if key in q:
                    fn(i, _number(q[key], low, high))
            for key, fn in flags.items():
                if key in q:
                    fn(i, bool(q[key]))
            return self.dispatch("get_pattern_state", q)
        if op == "set_shrinkage":
            if "width_percent" in q:
                p.SetWidthShrinkagePercentage(i, _number(q["width_percent"], 50, 150))
            if "height_percent" in q:
                p.SetHeightShrinkagePercentage(i, _number(q["height_percent"], 50, 150))
            return {"shrinkage": p.GetShrinkagePercentage(i)}
        if op == "assign_fabric":
            p.SetPatternPieceFabricIndex(i, self.fabric(q))
            return self.dispatch("get_fabric_for_pattern", q)
        if op == "add_pattern_annotation":
            p.AddPatternAnnotation(i, q["x"], q["y"], str(q["text"])[:256])
            return self.dispatch("get_pattern_annotations", q)
        if op == "offset_internal_line":
            edges = self.capture()["line_lengths"][i]["outline"]
            edge = _index(q["line_index"], len(edges))
            p.OffsetAsInternalLine(i, edge, int(_number(q["count"], 1, 32)),
                                   _number(q["distance"], .1, 2000), bool(q["reverse"]), bool(q["extend"]))
            return {"requested": q["count"]}
        if op == "add_internal_shape":
            idx = p.CreateInternalShapeWithPoints(i, _points(q["points"], 3 if q["closed"] else 2), bool(q["closed"]))
            return {"internal_shape": idx}
        if op == "place_pattern":
            p.SetArrangement(i, _index(q["arrangement_index"], len(p.GetArrangementList())))
            if "shape_style" in q:
                p.SetArrangementShapeStyle(i, q["shape_style"])
            if "position_x" in q:
                p.SetArrangementPosition(i, *[_number(q[k], 0, 100) for k in ("position_x", "position_y", "offset")])
            if "orientation" in q:
                p.SetArrangementOrientation(i, _number(q["orientation"], 0, 360))
            return {"arrangement": p.GetArrangementOfPattern(i)}
        if op in ("add_topstitch", "set_seam_taping", "set_elastic"):
            edges = self.capture()["line_lengths"][i]["outline"]
            k = _index(q["line_index"], len(edges))
            if op == "add_topstitch":
                style = _index(q["style_index"], len(p.GetTopstitchStyleList()))
                return {"added": p.AddSegmentTopstitch(i, k, style)}
            if op == "set_seam_taping":
                p.SetPatternPieceSeamtaping(i, k, bool(q["enabled"]))
            if op == "set_elastic":
                p.SetPatternPieceElastic(i, k, bool(q["enabled"]))
                if q["enabled"]:
                    p.SetPatternPieceElasticStrengthRatio(i, k, int(_number(q["ratio"], 1, 200)))
                    p.SetPatternPieceElasticStrength(i, k, _number(q["strength"], 0, 100))
            return {"piece": i, "edge": k, "enabled": q["enabled"]}
        raise ValueError("Unsupported CLO operation")

    def seam_side(self, params, suffix, table):
        i = _index(params["pattern_" + suffix], self.p.GetPatternCount())
        child = params.get("internal_shape_" + suffix)
        k = params["line_" + suffix]
        row = table[i]
        if child is None:
            return (i, _index(k, len(row["outline"])))
        _index(child, len(row["internal_shapes"]))
        return (i, child, _index(k, len(row["internal_shapes"][child])))


class Listener:
    def __init__(self, garment, home=HOME):
        self.home = home
        self.garment = garment
        self.session = uuid.uuid4().hex
        self.busy = False
        self.heartbeat = 0
        self.close = lambda: None

    def advertise(self):
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.heartbeat = time.time()
        _write(self.home / "session.json",
               dict(protocol=1, session=self.session, heartbeat=self.heartbeat, pid=os.getpid()))

    def process(self, queued):
        try:
            key = str(uuid.UUID(queued.stem))
        except ValueError:
            return
        if key != queued.stem or queued.is_symlink():
            return
        active = queued.with_suffix(".working")
        response = queued.with_suffix(".reply")
        if active.exists() or response.exists():
            return
        try:
            queued.rename(active)
        except FileNotFoundError:
            return
        try:
            if active.stat().st_size > 1024 * 1024:
                raise ValueError("Request exceeds 1 MiB")
            cmd = json.loads(active.read_text(encoding="utf-8"))
            if cmd["session"] != self.session or cmd["id"] != key or cmd["protocol"] != 1:
                raise ValueError("Stale request or wrong CLO session")
            if not time.time() < float(cmd["expires"]) < time.time() + 601:
                raise ValueError("Request expired before CLO could run it")
            result = self.garment.dispatch(cmd["type"], cmd["params"])
            _write(response, dict(id=key, status="success", result=result))
        except Exception as error:
            _write(response, dict(id=key, status="error", message=str(error)[:1600]))
        finally:
            active.unlink()

    def tick(self):
        if self.busy:
            return
        self.busy = True
        try:
            if time.time() - self.heartbeat >= 2:
                state = self.home / "session.json"
                if state.exists() and json.loads(state.read_text())["session"] != self.session:
                    self.close()
                    return
                self.advertise()
            for item in self.home.glob("*.request"):
                self.process(item)
                break
        except Exception as exc:
            print("CLO bridge:", exc)
        finally:
            self.busy = False


def start():
    import export_api
    import fabric_api
    import import_api
    import pattern_api
    import utility_api

    old = getattr(builtins, STATE_KEY, None)
    if old:
        old.close()
    session = Listener(Garment(pattern_api, utility_api, fabric_api, export_api, import_api))
    if sys.platform == "win32":
        # SetTimer with a null window posts callbacks on the calling thread.
        import ctypes as c
        from ctypes import wintypes as w
        ticks = c.c_size_t
        event_type = c.WINFUNCTYPE(None, w.HWND, w.UINT, ticks, w.DWORD)
        api = c.WinDLL("user32", use_last_error=True)
        api.SetTimer.argtypes = [w.HWND, ticks, w.UINT, event_type]
        api.SetTimer.restype = ticks
        api.KillTimer.argtypes = [w.HWND, ticks]
        api.KillTimer.restype = w.BOOL
        session.callback = event_type(lambda *_: session.tick())
        handle = api.SetTimer(None, 0, 90, session.callback)
        if not handle:
            raise OSError("Could not start CLO's main-thread timer")
        session.close = lambda: api.KillTimer(None, handle)
    else:
        qt = sys.modules.get("PySide6.QtCore") or sys.modules.get("PySide2.QtCore")
        if qt is None or qt.QCoreApplication.instance() is None:
            raise RuntimeError("This host has no supported CLO event loop")
        session.timer = qt.QTimer()
        session.timer.timeout.connect(session.tick)
        session.timer.start(90)
        session.close = session.timer.stop
    setattr(builtins, STATE_KEY, session)
    session.advertise()
    print("CLO pattern bridge ready. Workspace:", WORK)


if __name__ == "__main__":
    start()
