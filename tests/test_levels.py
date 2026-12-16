"""max_warning_level over what DataQuoll publishes: a feature whose level DataQuoll cannot confirm carries no
warningLevel at all (API v1.105.0), and warningLevelStated says why a record has its level (stated, not_stated,
not_confirmed). From Stage C (11 January 2027) a not-stated record has no warningLevel, where it had `none`.
Features without warningLevelStated are read as v1.0.4 read them. Run: python3 -m unittest discover -s tests
(no Home Assistant needed)."""
import importlib.util
import pathlib
import unittest

_PATH = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "emergencyapi" / "levels.py"
_SPEC = importlib.util.spec_from_file_location("levels", _PATH)
levels = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(levels)


def feature(fid, level=None, stated=None):
    props = {} if level is None else {"warningLevel": level}
    if stated is not None:
        props["warningLevelStated"] = stated
    return {"id": fid, "properties": props}


def over(*features):
    return levels.warning_over(list(features))


class MaxWarningLevel(unittest.TestCase):
    def test_present_levels_take_the_highest(self):
        self.assertEqual(levels.max_warning_level([feature("a", "advice"), feature("b", "watch_and_act")]), "watch_and_act")

    def test_all_none_is_none(self):
        self.assertEqual(levels.max_warning_level([feature("a", "none"), feature("b", "none")]), "none")

    def test_a_missing_level_is_unknown_never_none(self):
        # A QLD EMQ or TasALERT warning DataQuoll cannot confirm: the API leaves the level out.
        self.assertIsNone(levels.max_warning_level([feature("qld-emq-1")]))
        self.assertIsNone(levels.max_warning_level([feature("a", "none"), feature("qld-emq-1")]))
        self.assertIsNone(levels.max_warning_level([feature("a", "watch_and_act"), feature("qld-emq-1")]))

    def test_a_confirmed_emergency_warning_cannot_be_exceeded(self):
        self.assertEqual(levels.max_warning_level([feature("a", "emergency_warning"), feature("qld-emq-1")]), "emergency_warning")

    def test_a_twin_that_states_the_level_settles_it(self):
        # NSW RFS GeoJSON and its CAP twin are one incident: the GeoJSON row states the level.
        self.assertEqual(levels.max_warning_level([feature("nsw-rfs-681567", "none"), feature("nsw-rfs-cap-681567")]), "none")
        self.assertEqual(levels.max_warning_level([feature("nsw-rfs-681567", "advice"), feature("nsw-rfs-cap-681567")]), "advice")
        self.assertIsNone(levels.max_warning_level([feature("nsw-rfs-cap-681567")]))

    def test_no_incidents_is_unknown(self):
        self.assertIsNone(levels.max_warning_level([]))


class MissingWarningLevelStatedIsV104(unittest.TestCase):
    """An older API, or an API rollback: no record carries warningLevelStated. Every answer is v1.0.4's, and the
    status is None (the API gave none)."""

    CASES = [
        [feature("a", "advice"), feature("b", "watch_and_act")],
        [feature("a", "none"), feature("b", "none")],
        [feature("qld-emq-1")],
        [feature("a", "none"), feature("qld-emq-1")],
        [feature("a", "watch_and_act"), feature("qld-emq-1")],
        [feature("a", "emergency_warning"), feature("qld-emq-1")],
        [feature("nsw-rfs-681567", "none"), feature("nsw-rfs-cap-681567")],
        [feature("nsw-rfs-cap-681567")],
        [feature("a", "some_new_word")],
    ]

    @staticmethod
    def v104(features):
        # v1.0.4's max_warning_level, verbatim, as the reference.
        if not features:
            return None
        incidents = {}
        for i, f in enumerate(features):
            key = levels.incident_key(str(f.get("id") or f"#{i}"))
            level = (f.get("properties") or {}).get("warningLevel")
            cur = incidents.setdefault(key, {"best": None, "missing": False})
            if level in levels.WARNING_PRIORITY:
                if cur["best"] is None or levels.WARNING_PRIORITY[level] > levels.WARNING_PRIORITY[cur["best"]]:
                    cur["best"] = level
            else:
                cur["missing"] = True
        stated = [c["best"] for c in incidents.values() if c["best"] is not None]
        unknown = any(c["best"] is None and c["missing"] for c in incidents.values())
        best = max(stated, key=lambda w: levels.WARNING_PRIORITY[w]) if stated else None
        if unknown and best != levels.TOP:
            return None
        return best

    def test_same_level_as_v104_and_no_status(self):
        for case in self.CASES:
            with self.subTest(case=case):
                self.assertEqual(levels.warning_over(case), (self.v104(case), None))

    def test_an_unknown_status_word_reads_as_missing(self):
        self.assertEqual(over(feature("a", "advice", "some_future_value")), ("advice", None))
        self.assertEqual(over(feature("a", None, "some_future_value")), (None, None))


class Stated(unittest.TestCase):
    def test_stated_levels_take_the_highest(self):
        self.assertEqual(over(feature("a", "advice", "stated"), feature("b", "watch_and_act", "stated")), ("watch_and_act", "stated"))

    def test_a_stated_none_is_none(self):
        self.assertEqual(over(feature("a", "none", "stated")), ("none", "stated"))

    def test_stated_with_no_readable_level_is_unknown(self):
        self.assertEqual(over(feature("a", None, "stated")), (None, "not_confirmed"))
        self.assertEqual(over(feature("a", "some_new_word", "stated")), (None, "not_confirmed"))


class NotStated(unittest.TestCase):
    """not_stated: the agency gives no level. It must never make the maximum unknown."""

    def test_stage_c_absent_level_alone_is_absent_not_unknown(self):
        # What v1.0.4 got wrong: warningLevel absent plus not_stated read as unknown.
        self.assertEqual(over(feature("tfnsw-1", None, "not_stated")), (None, "not_stated"))
        self.assertEqual(over(*[feature(f"sa-saas-{i}", None, "not_stated") for i in range(100)]), (None, "not_stated"))

    def test_before_stage_c_a_published_none_is_none(self):
        self.assertEqual(over(feature("tfnsw-1", "none", "not_stated"), feature("tfnsw-2", "none", "not_stated")), ("none", "not_stated"))

    def test_does_not_hide_a_stated_level(self):
        for nl in (None, "none"):
            with self.subTest(not_stated_level=nl):
                self.assertEqual(over(feature("a", "advice", "stated"), feature("tfnsw-1", nl, "not_stated")), ("advice", "stated"))
                self.assertEqual(over(feature("a", "none", "stated"), feature("tfnsw-1", nl, "not_stated")), ("none", "stated"))

    def test_does_not_settle_a_withheld_twin(self):
        # A not_stated record says nothing about its incident's level, so the twin's withheld level stays unknown.
        self.assertEqual(over(feature("nsw-rfs-1", "none", "not_stated"), feature("nsw-rfs-cap-1", None, "not_confirmed")), (None, "not_confirmed"))
        self.assertEqual(over(feature("nsw-rfs-1", None, "not_stated"), feature("nsw-rfs-cap-1", None, "not_confirmed")), (None, "not_confirmed"))

    def test_a_level_on_a_not_stated_record_is_ignored(self):
        # The API never sends one; if it did, the record still states nothing.
        self.assertEqual(over(feature("a", "advice", "not_stated")), (None, "not_stated"))


class NotConfirmed(unittest.TestCase):
    def test_keeps_the_maximum_unknown(self):
        self.assertEqual(over(feature("qld-emq-1", None, "not_confirmed")), (None, "not_confirmed"))
        self.assertEqual(over(feature("a", "watch_and_act", "stated"), feature("qld-emq-1", None, "not_confirmed")), (None, "not_confirmed"))
        self.assertEqual(over(feature("a", "none", "stated"), feature("qld-emq-1", None, "not_confirmed")), (None, "not_confirmed"))
        self.assertEqual(over(feature("tfnsw-1", None, "not_stated"), feature("qld-emq-1", None, "not_confirmed")), (None, "not_confirmed"))

    def test_unless_a_stated_emergency_warning_is_present(self):
        self.assertEqual(over(feature("a", "emergency_warning", "stated"), feature("qld-emq-1", None, "not_confirmed")), ("emergency_warning", "stated"))

    def test_a_stated_twin_settles_its_incident(self):
        self.assertEqual(over(feature("nsw-rfs-7", "advice", "stated"), feature("nsw-rfs-cap-7", None, "not_confirmed")), ("advice", "stated"))
        self.assertEqual(over(feature("act-current-9", "none", "stated"), feature("act-all-9", None, "not_confirmed")), ("none", "stated"))


class AbsentLevels(unittest.TestCase):
    def test_all_levels_absent_by_status(self):
        self.assertEqual(over(feature("a", None, "not_stated"), feature("b", None, "not_stated")), (None, "not_stated"))
        self.assertEqual(over(feature("a", None, "not_confirmed"), feature("b", None, "not_stated")), (None, "not_confirmed"))
        self.assertEqual(over(feature("a"), feature("b")), (None, None))

    def test_null_properties_and_no_features(self):
        self.assertEqual(levels.warning_over([{"id": "a", "properties": None}]), (None, None))
        self.assertEqual(levels.warning_over([]), (None, None))

    def test_max_warning_level_is_the_level(self):
        self.assertIsNone(levels.max_warning_level([feature("a", None, "not_stated")]))
        self.assertEqual(levels.max_warning_level([feature("a", "advice", "stated")]), "advice")


if __name__ == "__main__":
    unittest.main()
