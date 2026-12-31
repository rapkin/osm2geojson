"""Tests for nodes returned alongside a way with its own geometry ("out geom", "out center")."""

from osm2geojson import json2geojson, xml2geojson


NODES = [
    {"type": "node", "id": 1, "lat": 50.0, "lon": 7.0},
    {"type": "node", "id": 2, "lat": 50.0, "lon": 7.1, "tags": {"highway": "crossing"}},
    {"type": "node", "id": 3, "lat": 50.1, "lon": 7.1, "tags": {"source": "survey"}},
]
GEOMETRY = [{"lat": node["lat"], "lon": node["lon"]} for node in NODES]
TAGS = {"highway": "residential"}

XML = """<osm version="0.6">
  <node id="1" lat="50.0" lon="7.0"/>
  <node id="2" lat="50.0" lon="7.1"><tag k="highway" v="crossing"/></node>
  <node id="3" lat="50.1" lon="7.1"><tag k="source" v="survey"/></node>
  <way id="10">
    <nd ref="1" lat="50.0" lon="7.0"/>
    <nd ref="2" lat="50.0" lon="7.1"/>
    <nd ref="3"%s/>
    <tag k="highway" v="residential"/>
  </way>
</osm>"""


def way(**fields):
    return {"type": "way", "id": 10, "nodes": [1, 2, 3], "tags": TAGS, **fields}


def feature_ids(geojson):
    return sorted((f["properties"]["type"], f["properties"]["id"]) for f in geojson["features"])


def test_nodes_of_a_way_without_geometry_are_filtered():
    """The reference: "out body; >; out skel;" keeps only the node with own tags."""
    result = json2geojson({"elements": [*NODES, way()]})
    assert feature_ids(result) == [("node", 2), ("way", 10)]


def test_nodes_of_a_way_with_geometry_are_filtered():
    """An "nwr(...); out geom;" response has the nodes and the way with its coordinates."""
    for elements in ([*NODES, way(geometry=GEOMETRY)], [way(geometry=GEOMETRY), *NODES]):
        result = json2geojson({"elements": elements})
        assert feature_ids(result) == [("node", 2), ("way", 10)], elements


def test_nodes_of_a_way_with_geometry_are_filtered_in_xml():
    result = xml2geojson(XML % ' lat="50.1" lon="7.1"')
    assert feature_ids(result) == [("node", 2), ("way", 10)]


def test_node_of_a_missing_vertex_is_filtered():
    """Vertices outside the bounding box of "out geom(bbox);" have no coordinates."""
    result = json2geojson({"elements": [*NODES, way(geometry=[*GEOMETRY[:2], None])]})
    assert feature_ids(result) == [("node", 2), ("way", 10)]
    assert feature_ids(xml2geojson(XML % "")) == [("node", 2), ("way", 10)]


def test_nodes_of_a_way_with_center_are_filtered():
    """An "nwr(...); out center;" response has the nodes and the center of the way."""
    center = {"lat": 50.05, "lon": 7.05}
    result = json2geojson({"elements": [*NODES, way(center=center)]})
    assert feature_ids(result) == [("node", 2), ("way", 10)]
    xml = XML.replace('<way id="10">', '<way id="10"><center lat="50.05" lon="7.05"/>')
    assert feature_ids(xml2geojson(xml % "")) == [("node", 2), ("way", 10)]


def test_nodes_of_a_relation_member_way_with_geometry_are_filtered():
    ring = [1, 2, 3, 1]
    geometry = [*GEOMETRY, GEOMETRY[0]]
    relation = {
        "type": "relation",
        "id": 20,
        "tags": {"type": "multipolygon", "landuse": "forest"},
        "members": [{"type": "way", "ref": 10, "role": "outer", "geometry": geometry}],
    }
    outer = {"type": "way", "id": 10, "nodes": ring, "geometry": geometry}
    result = json2geojson({"elements": [*NODES, outer, relation]})
    assert feature_ids(result) == [("node", 2), ("relation", 20)]


def test_relation_member_node_of_a_way_with_geometry_is_kept():
    relation = {
        "type": "relation",
        "id": 20,
        "tags": {"type": "route", "route": "bus"},
        "members": [
            {"type": "node", "ref": 1, "role": "stop", "lat": 50.0, "lon": 7.0},
            {"type": "way", "ref": 10, "role": "", "geometry": GEOMETRY},
        ],
    }
    result = json2geojson({"elements": [*NODES, way(geometry=GEOMETRY), relation]})
    assert feature_ids(result) == [("node", 1), ("node", 2), ("relation", 20), ("way", 10)]


def test_node_that_is_not_a_vertex_is_kept():
    lone = {"type": "node", "id": 4, "lat": 50.2, "lon": 7.2}
    result = json2geojson({"elements": [*NODES, lone, way(geometry=GEOMETRY)]})
    assert feature_ids(result) == [("node", 2), ("node", 4), ("way", 10)]


def test_all_nodes_are_kept_without_filter_used_refs():
    result = json2geojson({"elements": [*NODES, way(geometry=GEOMETRY)]}, filter_used_refs=False)
    assert feature_ids(result) == [("node", 1), ("node", 2), ("node", 3), ("way", 10)]
