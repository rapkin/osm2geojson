"""Tests for multipolygon relations whose members come in an arbitrary order.

The order of members has no meaning in OSM, so every permutation of the same
members has to produce the same area.
"""

import itertools

from shapely.geometry import Polygon, shape

from osm2geojson import json2geojson


def square(start, end):
    return [(start, start), (start, end), (end, end), (end, start), (start, start)]


def convert(members):
    """Convert a relation built from (role, coordinates) pairs, return its geometry."""
    relation = {
        "type": "relation",
        "id": 1,
        "tags": {"type": "multipolygon", "natural": "wood"},
        "members": [
            {
                "type": "way",
                "ref": ref,
                "role": role,
                "geometry": [{"lon": lon, "lat": lat} for lon, lat in coords],
            }
            for ref, (role, coords) in enumerate(members, start=1)
        ],
    }
    features = json2geojson({"elements": [relation]})["features"]
    assert len(features) == 1, "Relation should not be dropped"
    return shape(features[0]["geometry"])


def assert_same_area_in_any_order(members, expected):
    for permutation in itertools.permutations(members):
        geometry = convert(permutation)
        roles = [role for role, _ in permutation]
        assert geometry.is_valid, f"Invalid geometry for order {roles}"
        assert geometry.equals(expected), f"Wrong area for order {roles}"


def test_split_outer_ring_next_to_another_outer_ring():
    """An inner way between the parts of an outer ring must not break that ring.

    Relation 12206399 (Umphang Wildlife Sanctuary) has two outer rings and an
    inner way listed as the second member. The open part of the ring crosses
    itself when it is closed on its own, so the whole relation was dropped.
    """
    ring = [(0, 0), (2, 2), (4, -2), (6, 0), (6, -6), (0, -6), (0, 0)]
    hole = [(1, -4), (2, -4), (2, -3), (1, -3), (1, -4)]
    other = [(10, 0), (12, 0), (12, 2), (10, 2), (10, 0)]
    members = [("outer", ring[:4]), ("outer", ring[3:]), ("inner", hole), ("outer", other)]

    assert_same_area_in_any_order(members, Polygon(ring, [hole]).union(Polygon(other)))


def test_island_inside_a_hole():
    """An outer ring inside a hole must survive (example from issue #35)."""
    members = [("outer", square(0, 5)), ("inner", square(1, 4)), ("outer", square(2, 3))]
    expected = Polygon(square(0, 5), [square(1, 4)]).union(Polygon(square(2, 3)))

    assert_same_area_in_any_order(members, expected)


def test_hole_inside_an_island():
    """Nesting deeper than an island inside a hole has to work as well."""
    members = [
        ("outer", square(0, 9)),
        ("inner", square(1, 8)),
        ("outer", square(2, 7)),
        ("inner", square(3, 6)),
        ("outer", square(4, 5)),
    ]
    expected = (
        Polygon(square(0, 9), [square(1, 8)])
        .union(Polygon(square(2, 7), [square(3, 6)]))
        .union(Polygon(square(4, 5)))
    )

    assert_same_area_in_any_order(members, expected)


def test_stray_open_way_does_not_drop_the_relation():
    """Rings can not be ordered with an unclosed member, the rest still has to convert."""
    members = [("outer", square(0, 10)), ("inner", square(4, 6)), ("outer", [(20, 0), (21, 0)])]

    assert convert(members).equals(Polygon(square(0, 10), [square(4, 6)]))


def test_hole_in_outer_rings_sharing_an_edge():
    """Outer ways that do not merge into rings are still joined before cutting holes."""
    hole = [(14, 4), (16, 4), (16, 6), (14, 6), (14, 4)]
    members = [
        ("outer", [(10, 0), (0, 0), (0, 10), (10, 10)]),
        ("outer", [(10, 10), (10, 0)]),
        ("inner", hole),
        ("outer", [(10, 10), (20, 10), (20, 0), (10, 0)]),
    ]
    expected = Polygon([(0, 0), (20, 0), (20, 10), (0, 10)], [hole])

    assert convert(members).equals(expected)


def test_hole_across_the_shared_edge_of_outer_rings():
    """A hole lying in two adjacent outer rings has to be cut out of both."""
    hole = [(9, 2), (9, 4), (11, 4), (11, 2), (9, 2)]
    members = [
        ("outer", square(0, 10)),
        ("inner", hole),
        ("outer", [(10, 0), (10, 10), (20, 10), (20, 0), (10, 0)]),
    ]
    expected = Polygon([(0, 0), (20, 0), (20, 10), (0, 10)], [hole])

    assert_same_area_in_any_order(members, expected)


def test_island_with_a_hole_across_the_shared_edge_of_outer_rings():
    """Such a hole is not inside either outer ring, but still has to be cut after both."""
    left = square(0, 10)
    right = [(10, 0), (10, 10), (20, 10), (20, 0), (10, 0)]
    outline = [(0, 0), (20, 0), (20, 10), (0, 10)]

    # The island lies in the hole across the edge
    hole = [(8, 2), (8, 8), (12, 8), (12, 2), (8, 2)]
    island = [(9, 4), (9, 6), (11, 6), (11, 4), (9, 4)]
    members = [("outer", left), ("inner", hole), ("outer", right), ("outer", island)]
    assert_same_area_in_any_order(members, Polygon(outline, [hole]).union(Polygon(island)))

    # The island lies in another hole
    hole = [(9, 2), (9, 4), (11, 4), (11, 2), (9, 2)]
    members = [
        ("outer", left),
        ("inner", hole),
        ("outer", right),
        ("inner", square(2, 6)),
        ("outer", square(3, 5)),
    ]
    expected = Polygon(outline, [hole, square(2, 6)]).union(Polygon(square(3, 5)))
    assert_same_area_in_any_order(members, expected)
