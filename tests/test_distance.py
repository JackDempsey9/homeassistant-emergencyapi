"""Distance from home to an incident, worked out by the integration: DataQuoll's /incidents/nearby sends no
properties.distance, so before v1.0.5 every distance read as unknown. Run: python3 -m unittest discover -s tests
(no Home Assistant needed)."""
import importlib.util
import math
import pathlib
import unittest

_PATH = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "emergencyapi" / "distance.py"
_SPEC = importlib.util.spec_from_file_location("distance", _PATH)
distance = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(distance)

ADELAIDE = (-34.9285, 138.6007)
SYDNEY = (-33.8688, 151.2093)
MELBOURNE = (-37.8136, 144.9631)


def point(lng, lat, location=None):
    return {"id": "p", "geometry": {"type": "Point", "coordinates": [lng, lat]}, "properties": {"location": location or {}}}


def square(lng0, lat0, size, location=None):
    ring = [[lng0, lat0], [lng0 + size, lat0], [lng0 + size, lat0 + size], [lng0, lat0 + size], [lng0, lat0]]
    return {"id": "a", "geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": {"location": location or {}}}


class Haversine(unittest.TestCase):
    def test_zero(self):
        self.assertEqual(distance.haversine_km(*ADELAIDE, *ADELAIDE), 0.0)

    def test_one_degree_of_latitude(self):
        # 2 * pi * R / 360
        self.assertAlmostEqual(distance.haversine_km(-34.0, 138.0, -35.0, 138.0), 2 * math.pi * distance.EARTH_RADIUS_KM / 360, places=6)

    def test_known_city_pairs(self):
        # Great-circle distances on a sphere of mean radius; published figures are about 714 km and 1,163 km.
        self.assertAlmostEqual(distance.haversine_km(*SYDNEY, *MELBOURNE), 713.8, delta=1.0)
        self.assertAlmostEqual(distance.haversine_km(*ADELAIDE, *SYDNEY), 1163.0, delta=2.0)

    def test_symmetric(self):
        self.assertAlmostEqual(distance.haversine_km(*SYDNEY, *ADELAIDE), distance.haversine_km(*ADELAIDE, *SYDNEY), places=9)


class FeaturePoint(unittest.TestCase):
    def test_point_is_its_own_point_not_the_location(self):
        f = point(138.605, -34.9297, {"latitude": -30.0, "longitude": 140.0, "precision": "grid_square"})
        self.assertEqual(distance.feature_point(f), (-34.9297, 138.605))

    def test_area_uses_the_published_location(self):
        f = square(150.0, -34.0, 1.0, {"latitude": -34.1125, "longitude": 150.8333, "precision": "exact"})
        self.assertEqual(distance.feature_point(f), (-34.1125, 150.8333))

    def test_area_without_a_location_uses_the_centroid(self):
        lat, lng = distance.feature_point(square(150.0, -34.0, 1.0))
        # The outer ring's five points (closing point included), as v1.0.4's map pin averaged them.
        self.assertAlmostEqual(lat, -33.6)
        self.assertAlmostEqual(lng, 150.4)

    def test_multipolygon_and_collection_centroids(self):
        mp = {"type": "MultiPolygon", "coordinates": [[[[150, -34], [151, -34], [151, -33], [150, -34]]], [[[152, -35], [153, -35], [152, -35]]]]}
        lat, lng = distance.extract_centroid(mp)
        self.assertAlmostEqual(lat, (-34 - 34 - 33 - 34 - 35 - 35 - 35) / 7)
        self.assertAlmostEqual(lng, (150 + 151 + 151 + 150 + 152 + 153 + 152) / 7)
        gc = {"type": "GeometryCollection", "geometries": [{"type": "LineString", "coordinates": [[1, 2], [3, 4]]}, {"type": "Point", "coordinates": [151.0, -33.0]}]}
        self.assertEqual(distance.extract_centroid(gc), (-33.0, 151.0))

    def test_null_geometry_uses_the_published_location(self):
        f = {"id": "n", "geometry": None, "properties": {"location": {"latitude": -34.1125, "longitude": 150.8333, "precision": "exact"}}}
        self.assertEqual(distance.feature_point(f), (-34.1125, 150.8333))

    def test_null_geometry_and_no_location_has_no_point(self):
        self.assertIsNone(distance.feature_point({"id": "n", "geometry": None, "properties": {}}))
        self.assertIsNone(distance.feature_point({"id": "n", "geometry": None, "properties": None}))
        self.assertIsNone(distance.feature_point({"id": "n"}))

    def test_state_precision_has_no_point(self):
        f = point(138.6, -34.9, {"latitude": -34.9, "longitude": 138.6, "precision": "state"})
        self.assertIsNone(distance.feature_point(f))

    def test_lga_and_postcode_keep_their_pin_but_have_no_distance(self):
        for precision in ("lga", "postcode"):
            with self.subTest(precision=precision):
                f = point(138.6, -34.9, {"latitude": -34.9, "longitude": 138.6, "precision": precision})
                self.assertEqual(distance.feature_point(f), (-34.9, 138.6))
                self.assertIsNone(distance.feature_distance_km(f, *ADELAIDE))
                self.assertEqual(distance.location_precision(f), precision)

    def test_state_has_no_distance(self):
        f = point(138.6, -34.9, {"latitude": -34.9, "longitude": 138.6, "precision": "state"})
        self.assertIsNone(distance.feature_distance_km(f, *ADELAIDE))

    def test_other_precisions_keep_their_distance(self):
        for precision in ("exact", "address", "interpolated", "street", "grid_square", "locality", "unstated", "area_centre", None):
            with self.subTest(precision=precision):
                f = point(138.61, -34.93, {"precision": precision} if precision else {})
                self.assertIsNotNone(distance.feature_distance_km(f, *ADELAIDE))

    def test_a_line_has_no_point(self):
        # DataQuoll publishes no location point for a line, and the integration makes none up.
        f = {"id": "l", "geometry": {"type": "LineString", "coordinates": [[150, -34], [151, -34]]}, "properties": {"location": {"precision": "exact"}}}
        self.assertIsNone(distance.feature_point(f))

    def test_bad_coordinates_are_no_point(self):
        self.assertIsNone(distance.feature_point(point(None, -34.0)))
        self.assertIsNone(distance.feature_point(point(200.0, -34.0)))
        self.assertIsNone(distance.feature_point({"id": "x", "geometry": {"type": "Point", "coordinates": []}, "properties": {}}))
        self.assertIsNone(distance.feature_point({"id": "x", "geometry": {"type": "Point", "coordinates": [True, False]}, "properties": {}}))


class FeatureDistance(unittest.TestCase):
    def test_km_from_home_rounded(self):
        f = point(138.605, -34.9297)
        self.assertEqual(distance.feature_distance_km(f, *ADELAIDE), round(distance.haversine_km(*ADELAIDE, -34.9297, 138.605), 1))
        self.assertEqual(distance.feature_distance_km(f, *ADELAIDE), 0.4)

    def test_area_distance_uses_the_published_point(self):
        f = square(150.0, -34.0, 1.0, {"latitude": -34.1125, "longitude": 150.8333})
        self.assertEqual(distance.feature_distance_km(f, *SYDNEY), round(distance.haversine_km(*SYDNEY, -34.1125, 150.8333), 1))

    def test_no_point_or_no_home_is_none(self):
        self.assertIsNone(distance.feature_distance_km({"id": "n", "geometry": None, "properties": {}}, *ADELAIDE))
        self.assertIsNone(distance.feature_distance_km(point(138.6, -34.9), None, None))


class Nearest(unittest.TestCase):
    def test_picks_the_nearest_and_skips_features_without_a_point(self):
        far = point(139.0, -35.0)
        near = point(138.61, -34.93)
        nowhere = {"id": "n", "geometry": None, "properties": {}}
        km, f = distance.nearest_feature([far, nowhere, near], *ADELAIDE)
        self.assertIs(f, near)
        self.assertEqual(km, distance.feature_distance_km(near, *ADELAIDE))

    def test_compares_before_rounding(self):
        a = point(138.6007, -34.9285 - 0.00045)  # about 0.050 km
        b = point(138.6007, -34.9285 - 0.00040)  # about 0.044 km: nearer, though both round to 0.0
        km, f = distance.nearest_feature([a, b], *ADELAIDE)
        self.assertIs(f, b)
        self.assertEqual(km, 0.0)

    def test_an_lga_or_postcode_centre_is_never_the_nearest(self):
        lga = point(138.6007, -34.9285, {"precision": "lga"})       # at home, but only the council area's centre
        postcode = point(138.6008, -34.9286, {"precision": "postcode"})
        far = point(139.0, -35.0, {"precision": "locality"})
        km, f = distance.nearest_feature([lga, postcode, far], *ADELAIDE)
        self.assertIs(f, far)
        self.assertIsNone(distance.nearest_feature([lga, postcode], *ADELAIDE))

    def test_none_when_nothing_has_a_point(self):
        self.assertIsNone(distance.nearest_feature([], *ADELAIDE))
        self.assertIsNone(distance.nearest_feature([{"id": "n", "geometry": None, "properties": {}}], *ADELAIDE))


if __name__ == "__main__":
    unittest.main()
