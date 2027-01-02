import json
import os
import unittest

from osm2geojson import json2geojson, overpass_call, xml2geojson
from tests.utils import read_data_file


LIVE_TESTS = os.environ.get("OSM2GEOJSON_LIVE_TESTS", "").lower() not in ("", "0", "false")


def get_osm_and_geojson_data(name):
    xml_data = read_data_file(name + ".osm")
    geojson_data = read_data_file(name + ".geojson")
    data = xml2geojson(xml_data)
    saved_geojson = json.loads(geojson_data)
    return (data, saved_geojson)


def get_json_and_geojson_data(name):
    json_data = read_data_file(name + ".json")
    geojson_data = read_data_file(name + ".geojson")
    data = json.loads(json_data)
    saved_geojson = json.loads(geojson_data)
    return (data, saved_geojson)


class TestOsm2GeoJsonMethods(unittest.TestCase):
    def test_files_convertation(self):
        """
        Test how xml2geojson converts saved files
        """
        for name in ["empty", "node", "way", "relation", "map"]:
            (data, saved_geojson) = get_osm_and_geojson_data(name)
            self.assertDictEqual(saved_geojson, data)

    @unittest.skipUnless(LIVE_TESTS, "live Overpass API test; set OSM2GEOJSON_LIVE_TESTS=1 to run")
    def test_parsing_from_overpass(self):
        """
        Test city border convertation to MultiPolygon
        """
        xml = overpass_call("rel(448930); out geom;")
        data = xml2geojson(xml)
        relations = [f for f in data["features"] if f["properties"]["type"] == "relation"]
        self.assertEqual(len(relations), 1)
        self.assertEqual(relations[0]["geometry"]["type"], "MultiPolygon")

    def test_issue_4(self):
        (data, saved_geojson) = get_osm_and_geojson_data("issue-4")
        self.assertDictEqual(saved_geojson, data)

    def test_issue_6(self):
        (data, saved_geojson) = get_json_and_geojson_data("issue-6")
        self.assertDictEqual(saved_geojson, json2geojson(data))

    def test_issue_7(self):
        (data, saved_geojson) = get_json_and_geojson_data("issue-7")
        self.assertDictEqual(saved_geojson, json2geojson(data))

    def test_barrier_wall(self):
        # https://wiki.openstreetmap.org/wiki/Tag:barrier%3Dwall
        (data, saved_geojson) = get_osm_and_geojson_data("barrier-wall")
        self.assertEqual(data["features"][0]["geometry"]["type"], "LineString")
        self.assertDictEqual(saved_geojson, data)

    def test_issue_9(self):
        (data, saved_geojson) = get_json_and_geojson_data("issue-9")
        all_geojson = json.loads(read_data_file("issue-9-all.geojson"))
        self.assertDictEqual(saved_geojson, json2geojson(data))
        self.assertDictEqual(all_geojson, json2geojson(data, filter_used_refs=False))

    def test_center_feature(self):
        (data, saved_geojson) = get_json_and_geojson_data("center-feature")
        self.assertDictEqual(saved_geojson, json2geojson(data))

    def test_issue_16(self):
        (data, saved_geojson) = get_json_and_geojson_data("issue-16")
        self.assertDictEqual(saved_geojson, json2geojson(data))

    def test_meta_tags(self):
        (data, saved_geojson) = get_json_and_geojson_data("meta")
        self.assertDictEqual(saved_geojson, json2geojson(data))

    def test_issue_35(self):
        (data, saved_geojson) = get_json_and_geojson_data("issue-35")
        self.assertDictEqual(saved_geojson, json2geojson(data))

    def test_raise_on_failure(self):
        xml_data = read_data_file("map.osm")
        saved_geojson = json.loads(read_data_file("map.geojson"))

        with self.assertRaises(Exception):
            xml2geojson(xml_data, raise_on_failure=True)

        self.assertDictEqual(saved_geojson, xml2geojson(xml_data))

    def test_issue_52_highway_service_closed(self):
        """
        Test that closed highway=service way is converted to LineString, not Polygon.
        This is a regression test for the blacklist rule bug where highway tags
        with blacklist rules were incorrectly treating all non-blacklisted values
        as polygons, even when there was also a whitelist rule.

        Way 60611389 is a closed service road (Moraine Lake Road parking aisle)
        that should be rendered as a LineString, not a Polygon.
        """
        (data, saved_geojson) = get_json_and_geojson_data("issue-52-highway-service-closed")
        result = json2geojson(data)

        # Verify it's a LineString, not a Polygon
        self.assertEqual(result["features"][0]["geometry"]["type"], "LineString")
        self.assertDictEqual(saved_geojson, result)

    def test_relation_member_ways_filtered(self):
        """
        Queries like "rel(ID); way(r); out geom;" return the relation and its member
        ways as separate elements, each with inline geometry. Member ways without
        interesting tags of their own must not appear as extra features, while tagged
        members (islands inside the river, nature reserves) are features in their own
        right and must survive the filter — same behaviour as osmtogeojson.

        Regression test for relation 1685222 (Rheinfall area of the Rhein river):
        41 member ways, of which 11 carry their own tags.
        """
        (data, saved_geojson) = get_json_and_geojson_data("issue-relation-member-ways-filtered")
        result = json2geojson(data)

        self.assertEqual(len(result["features"]), 12)
        relations = [f for f in result["features"] if f["properties"]["type"] == "relation"]
        ways = [f for f in result["features"] if f["properties"]["type"] == "way"]
        self.assertEqual(len(relations), 1)
        self.assertEqual(len(ways), 11)
        names = {f["properties"]["tags"]["name"] for f in ways if "name" in f["properties"]["tags"]}
        self.assertIn("Insel Rheinau", names)
        self.assertDictEqual(saved_geojson, result)

    def test_filter_used_refs_id_spaces(self):
        """
        Node, way and relation ids live in separate id-spaces. A node consumed by a
        way must not cause an unrelated way/relation with the same numeric id to be
        filtered out.
        """
        data = {
            "elements": [
                {"type": "node", "id": 1, "lat": 1.0, "lon": 0.0},
                {"type": "node", "id": 2, "lat": 2.0, "lon": 0.0},
                {"type": "way", "id": 1, "tags": {"highway": "road"}, "nodes": [1, 2]},
            ]
        }
        result = json2geojson(data)

        self.assertEqual(len(result["features"]), 1)
        props = result["features"][0]["properties"]
        self.assertEqual(props["type"], "way")
        self.assertEqual(props["id"], 1)

    def test_relation_member_with_gaps(self):
        """
        A member relation whose ways do not touch (e.g. a route with a gap inside a
        route_master) has several lines. All of them belong to the parent relation,
        which used to be dropped.
        """
        nodes = [{"type": "node", "id": i, "lat": 0.0, "lon": float(i)} for i in range(1, 5)]
        elements = [
            *nodes,
            {"type": "way", "id": 10, "nodes": [1, 2]},
            {"type": "way", "id": 11, "nodes": [3, 4]},
            {"type": "way", "id": 12, "nodes": [2, 3]},
            {
                "type": "relation",
                "id": 20,
                "tags": {"type": "route"},
                "members": [
                    {"type": "way", "ref": 10, "role": ""},
                    {"type": "way", "ref": 11, "role": ""},
                ],
            },
        ]
        route = {"type": "relation", "ref": 20, "role": ""}
        link = {"type": "way", "ref": 12, "role": ""}
        two_lines = [[[1.0, 0.0], [2.0, 0.0]], [[3.0, 0.0], [4.0, 0.0]]]
        one_line = [[1.0, 0.0], [2.0, 0.0], [3.0, 0.0], [4.0, 0.0]]

        for members, geometry in (
            ([route], {"type": "MultiLineString", "coordinates": two_lines}),
            # the gap is closed by another member of the parent
            ([route, link], {"type": "LineString", "coordinates": one_line}),
        ):
            with self.subTest(members=members):
                parent = {
                    "type": "relation",
                    "id": 21,
                    "tags": {"type": "route_master"},
                    "members": members,
                }
                result = json2geojson({"elements": [*elements, parent]}, raise_on_failure=True)
                geometries = {
                    f["properties"]["id"]: f["geometry"]
                    for f in result["features"]
                    if f["properties"]["type"] == "relation"
                }
                self.assertEqual(geometries[21], geometry)

    def test_relations_containing_each_other(self):
        """Every way is used once when two relations are members of each other."""
        nodes = [{"type": "node", "id": i, "lat": 0.0, "lon": float(i)} for i in range(1, 5)]
        ways = [
            {"type": "way", "id": 10, "nodes": [1, 2]},
            {"type": "way", "id": 11, "nodes": [3, 4]},
        ]
        relations = [
            {
                "type": "relation",
                "id": rel_id,
                "tags": {"type": "superroute"},
                "members": [
                    {"type": "way", "ref": way_id, "role": ""},
                    {"type": "relation", "ref": other_id, "role": ""},
                ],
            }
            for rel_id, way_id, other_id in ((20, 10, 21), (21, 11, 20))
        ]
        result = json2geojson({"elements": [*nodes, *ways, *relations]})

        lines = [[[1.0, 0.0], [2.0, 0.0]], [[3.0, 0.0], [4.0, 0.0]]]
        geometries = [
            f["geometry"] for f in result["features"] if f["properties"]["type"] == "relation"
        ]
        self.assertEqual(len(geometries), 2)
        for geometry in geometries:
            self.assertEqual(geometry["type"], "MultiLineString")
            self.assertEqual(sorted(geometry["coordinates"]), lines)


if __name__ == "__main__":
    unittest.main()
