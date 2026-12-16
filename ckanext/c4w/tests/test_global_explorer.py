"""Intersection, privacy, historical bundles and comparison semantics of the global explorer."""
import gzip
import json

from ckanext.c4w.data.explore import country_code, index_rows


def files():
    return {
        'meta.json': {'dataset': {'grain': 'day'}, 'parameters': [
            {'key': 'temp', 'label': 'temperature, water', 'unit': 'deg C'},
            {'key': 'limit', 'label': 'Nitrate', 'unit': 'mg/L', 'resultType': 'reported'}]},
        'sites.json': {'country': ['CAN', 'England', 'Canada'], 'lat': [44, 52, None], 'lon': [-79, 0, None]},
        'p/0.json': {'site': [0, 1, 2], 'period': [20200103, 20210101, 20200108],
                     'value': [1, 50, 7], 'samples': [2, 1, 10]},
        'p/1.json': {'site': [1], 'period': [20190101], 'result': ['<1'], 'samples': [3]},
    }


def test_index_preserves_actual_intersections_and_reported_values():
    temp, limit = index_rows('id', 'sample', 1, files().__getitem__)
    assert temp['parameter'] == 'water-temperature'
    assert country_code('MEX') == 'MX' and country_code('Wales') == 'GB'
    facts = json.loads(gzip.decompress(temp['slices']))
    assert [r[:3] for r in facts['CA']] == [[2020, 12, 4.0]]
    assert sum(facts['CA'][0][3].values()) == 2
    assert json.loads(temp['summary'])['countries']['CA'] == ['CAN', 'Canada']
    assert json.loads(gzip.decompress(limit['slices']))['GB'][0][:3] == [2019, 3, None]


def test_current_public_generations_and_feature_filters(monkeypatch):
    import pytest
    pytest.importorskip('ckan')
    from sqlalchemy import create_engine
    from ckanext.c4w import db
    from ckanext.c4w.logic import explorer
    from ckanext.c4w.data.explore import store_index
    db.ensure_mappers()
    engine = create_engine('sqlite://')
    db.metadata.create_all(bind=engine, tables=list(db._ALL_TABLES))
    db.Session.remove()
    db.Session.configure(bind=engine)
    monkeypatch.setattr(explorer, 'c4w_url', lambda endpoint, **kw: endpoint + str(kw))
    def query(**filters):
        return explorer.catalogue(dict({'q': '', 'from': '', 'to': '', 'country': '', 'parameter': ''},
                                       **filters), 'en')
    try:
        for slug, approved, hidden in [('public', True, False), ('hidden', True, True), ('draft', False, False)]:
            row = db.C4wDataset(slug=slug, title=slug.title(), approved=approved, hidden=hidden,
                                grain='day', bundle_generation=1, processing_status='ready')
            db.Session.add(row)
            db.Session.flush()
            store_index(db.Session, row, 1, files().__getitem__)
        db.Session.add(db.C4wDataset(slug='metadata', title='Metadata only', approved=True))
        db.Session.commit()
        assert db.unique_slug(db.C4wDataset, 'Explore') == 'explore-2'
        assert [r['slug'] for r in query()['results']] == ['public', 'metadata']
        assert [(r['slug'], r['name_rank']) for r in query(sort='name')['results']] == [('metadata', 0), ('public', 1)]
        result = query(parameter='water-temperature', country='CA', **{'from': 2020, 'to': 2021})
        cell, = result['cells']
        assert cell[:4] == [-79, 45, 2, [['public', 2, 'temp']]]
        assert query(country='GB')['cells'][0][3] == [['public', 4, 'limit']]
        assert query(country='GB', **{'from': 2021})['cells'][0][3] == [['public', 1, 'temp']]
        assert result['parameter_countries']['water-temperature'] == ['CA', 'GB']
        assert result['parameter_countries']['public/limit'] == ['GB']
        assert result['map_parameter_names'][cell[4][0]] == 'Water temperature · °C'
        assert result['total'] == 12
        assert result['lines'][0]['points'] == [[2020, 12, 4.0]]
        assert result['lines'][0]['countries'] == ['CAN', 'Canada']
        assert "'generation': 1" in result['lines'][0]['seriesUrl']
        assert len(result['results']) == 1 and 'Canada' in result['results'][0]['dashboard']
        assert not query(parameter='water-temperature', country='CA', **{'from': 2021})['results']
        assert query(q='temperatura del agua')['total'] == 13
        row = db.Session.query(db.C4wDataset).filter_by(slug='public').one()
        row.bundle_generation += 1
        db.Session.flush()
        assert not query()['countries']
        store_index(db.Session, row, 2, files().__getitem__)
        assert query()['total'] == 16
        second = db.C4wDataset(slug='other', title='Other study', approved=True, grain='day',
                               bundle_generation=1, processing_status='ready')
        db.Session.add(second)
        db.Session.flush()
        store_index(db.Session, second, 1, files().__getitem__)
        combined = query(country='CA', parameter='water-temperature')
        assert combined['cells'][0][2] == 4
        assert sorted(combined['cells'][0][3]) == [['other', 2, 'temp'], ['public', 2, 'temp']]
        assert len(combined['cells'][0][4]) == 1
        options = dict(query()['parameters'])
        assert options['public/limit'].endswith(' — Public')
        assert options['other/limit'].endswith(' — Other study')
        assert options['water-temperature'] == 'Water temperature · °C'
        second.hidden = True
        row.hidden = True
        db.Session.flush()
        assert not query()['parameters'] and not query()['cells']
    finally:
        db.Session.remove()
        engine.dispose()
