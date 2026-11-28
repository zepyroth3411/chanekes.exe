import pytest
from app.services.superintelligence import RoadEngine, UnknownSegment, suggest


def engine():
    return RoadEngine({'nodes': [{'id': n} for n in 'abc'], 'edges': [
        {'u': 'a', 'v': 'b', 'segment_id': 'x', 'length_m': 10},
        {'u': 'a', 'v': 'c', 'segment_id': 'y', 'length_m': 8},
        {'u': 'c', 'v': 'b', 'segment_id': 'z', 'length_m': 8},
        {'u': 'b', 'v': 'a', 'segment_id': 'x', 'length_m': 10},
    ]})


def test_block():
    result = engine().simulate({'x': 'blocked'}, 2, {})
    forward, reverse = result['results']
    assert forward['before']['distance_m'] == 10
    assert forward['after']['segment_ids'] == ['y', 'z']
    assert forward['cost_change_pct'] == 60
    assert reverse['lost_connection']
    assert result['persisted'] is False
    assert suggest(result)['recommendations'][1]['action'] == 'review_access'


def test_congestion():
    result = engine().simulate({'x': 'congested'}, 2, {})
    assert result['results'][0]['after']['segment_ids'] == ['y', 'z']


def test_stored_status():
    result = engine().simulate({'x': 'normal'}, 2, {'x': {'status': 'blocked'}})
    assert result['results'][1]['before'] is None
    assert result['results'][1]['after']['distance_m'] == 10


def test_unknown():
    with pytest.raises(UnknownSegment):
        engine().simulate({'missing': 'blocked'}, 2, {})
