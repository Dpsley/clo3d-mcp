import json
import unittest
from pathlib import Path
from unittest.mock import Mock

from pydantic import ValidationError

from clo_mcp.plan import Plan, _live_checks, apply_plan, preview, split_lines, transform


def sample():
    return Plan.model_validate_json((Path(__file__).parents[1] / "examples/pouch.json").read_bytes())


class PlanTests(unittest.TestCase):
    def test_pouch(self):
        plan = sample()
        report = preview(plan)
        self.assertTrue(report["ready"])
        self.assertEqual(len(report["checks"]), 5)
        self.assertEqual(report["panels"][0]["area_cm2"], 255.96)
        self.assertEqual(Plan.model_validate(json.loads(json.dumps(plan.portable()))), plan)

    def test_refuse_ambiguous_routes(self):
        plan = sample()
        plan.seams.append(plan.seams[0].model_copy(update=dict(a=plan.seams[0].b, b=plan.seams[0].a)))
        with self.assertRaisesRegex(ValueError, "duplicates"):
            preview(plan)
        plan = sample()
        plan.panels[0].key = "back"
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            preview(plan)
        plan = sample()
        plan.seams[3].a.inner = 1
        with self.assertRaisesRegex(ValueError, "missing edge"):
            preview(plan)

    def test_invalid_last_seam_never_writes(self):
        plan = sample()
        plan.seams[-1].b.edge = 0
        scene = Mock()
        result = apply_plan(scene, plan)
        self.assertFalse(result["applied"])
        self.assertEqual(result["preview"]["mismatches"], [4])
        scene.change.assert_not_called()
        scene.checkpoint.assert_not_called()

    def test_guides_follow_resize(self):
        plan = sample()
        copy = transform(plan, 1.5, 1, True, ["front"])
        self.assertEqual(copy.panels[0].internal[0].points[0], [175.5, 157])
        self.assertEqual(plan.panels[0].internal[0].points[0], [3, 157])
        self.assertEqual(preview(copy)["mismatches"], [1, 2, 3])
        self.assertTrue(preview(transform(plan, 1.5, 1, True, None))["ready"])

    def test_curve_controls_are_not_lines(self):
        plan = sample()
        plan.panels[0].points.insert(2, [156, 100, 2])
        self.assertEqual(len(split_lines(plan.panels[0].points)), 6)
        self.assertEqual(preview(plan)["check_in_clo"], [0])

    def test_extra_fields_and_infinite_coordinates(self):
        with self.assertRaises(ValidationError):
            Plan.model_validate({**sample().portable(), "unexpected": True})
        data = sample().portable()
        data["panels"][0]["points"][0][0] = float("nan")
        with self.assertRaises(ValidationError):
            Plan.model_validate(data)

    def test_repeated_live_seams_not_silently_duplicated(self):
        data = {"pairs": [dict(a=dict(piece=1, inner=None, spans=[dict(edge=1)]),
                               b=dict(piece=0, inner=None, spans=[dict(edge=5)]))]}
        with self.assertRaisesRegex(ValueError, "already connects"):
            _live_checks(Mock(seams=[data]), [sample().seams[-1]], {"front": 0, "back": 1})
