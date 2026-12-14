"""Compact public coverage summaries built from the same observations as each dashboard."""
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import json
import math
import re
import statistics
import unicodedata

from babel import Locale
from babel.core import get_global

from ckanext.c4w.data.units import canonical


def fold(value):
    normalized = unicodedata.normalize('NFKD', value or '').casefold()
    return ' '.join(re.findall(r'[^\W_]+', ''.join(c for c in normalized if not unicodedata.combining(c))))


@lru_cache(maxsize=1)
def country_names():
    names = {}
    for lang in ('en', 'es', 'fr'):
        for code, label in Locale.parse(lang).territories.items():
            if len(code) == 2:
                names[fold(label)] = code
                names[fold(code)] = code
    for alias, codes in get_global('territory_aliases').items():
        if len(codes) == 1 and len(alias) == 3 and alias.isalpha():
            names[fold(alias)] = codes[0]
    for name in ('England', 'Wales', 'Scotland', 'Northern Ireland', 'UK', 'Great Britain'):
        names[fold(name)] = 'GB'
    return names


def country_code(value):
    # Keep unrecognised source labels selectable and distinct from a missing country.
    return country_names().get(fold(value), (value or '').strip()) if fold(value) else ''


# Group only documented equivalent quantities. All other series retain their
# source identity even when their display names look similar.
COMMON = {
    'water-temperature': (('Water temperature', 'Temperatura del agua', 'Température de l’eau'),
                          {'water temperature', 'temperature water', 'water temperature deg c',
                           'water temperature in degrees celsius'}, '°C'),
    'air-temperature': (('Air temperature', 'Temperatura del aire', 'Température de l’air'),
                        {'air temperature', 'temperature air'}, '°C'),
    'ph': (('pH', 'pH', 'pH'), {'ph', 'ph water', 'water ph'}, 'pH'),
    'turbidity-ntu': (('Turbidity', 'Turbidez', 'Turbidité'), {'turbidity', 'turbidity ntu'}, 'NTU'),
}


def identity(slug, param):
    label = param['label']
    unit = param.get('unit') or ''
    tidy, _, _ = canonical(unit)
    for key, (names, terms, expected) in COMMON.items():
        if (fold(label) in terms and (tidy == expected or (key == 'ph' and not unit))
                and param.get('resultType') != 'reported'):
            return key, names, expected
    return slug + '/' + param['key'], (label,) * 3, unit


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def grid_cell(lat, lon):
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    # Integer key of a 2-degree bin. The map labels these as areas, not stations.
    return min(89, math.floor((lat + 90) / 2)) * 180 + min(179, math.floor((lon + 180) / 2))


def index_rows(dataset_id, slug, generation, read):
    meta, sites = read('meta.json'), read('sites.json')
    raw_names = defaultdict(set)
    countries = [country_code(raw) for raw in sites['country']]
    for raw, country in zip(sites['country'], countries):
        if raw:
            raw_names[country].add(raw)
    cells = [grid_cell(a, b) for a, b in zip(sites['lat'], sites['lon'])]
    divisor = {'year': 1, 'month': 100, 'day': 10000}[meta['dataset']['grain']]
    for i, param in enumerate(meta['parameters']):
        series = read('p/%d.json' % i)
        values = series.get('value')
        counts, grids, annual = Counter(), defaultdict(Counter), defaultdict(list)
        for j, (site, period, count) in enumerate(zip(series['site'], series['period'], series['samples'])):
            year = period // divisor
            # Both the full source and country rows are precomputed; never average country medians.
            for group in (('*', year), (countries[site], year)):
                counts[group] += count
                if cells[site] is not None:
                    grids[group][cells[site]] += count
                if values is not None:
                    annual[group].append(values[j])
        facts = defaultdict(list)
        overview_grid = Counter()
        for (country, year), count in sorted(counts.items()):
            grid = grids[country, year]
            median = statistics.median(annual[country, year]) if values is not None else None
            facts[country].append([year, count, median, grid])
            if country == '*':
                overview_grid.update(grid)
        years = [entry[0] for entry in facts['*']]
        parameter, names, unit = identity(slug, param)
        summary = dict(key=param['key'], label=param['label'], names=names, unit=unit,
                       originalUnit=param.get('unit') or '', reported=values is None,
                       family=param.get('family') or '', countries={
                           k: sorted(raw_names[k]) for k in facts if k != '*'},
                       years=years, count=sum(entry[1] for entry in facts['*']),
                       grid=overview_grid)
        yield dict(dataset_id=dataset_id, generation=generation, series=i, parameter=parameter,
                   summary=compact(summary), slices=gzip.compress(compact(facts).encode(), compresslevel=5))


def store_index(session, row, generation, read):
    from ckanext.c4w import db
    table = db.c4w_explore_index
    session.execute(table.delete().where(table.c.dataset_id == row.id))
    for record in index_rows(row.id, row.slug, generation, read):
        session.execute(table.insert().values(**record))


def backfill():
    from ckanext.c4w import db
    session, dataset, blob = db.Session, db.C4wDataset, db.C4wDashboardBundle
    index = db.c4w_explore_index
    ids = session.query(dataset.id).filter(dataset.bundle_generation > 0).order_by(dataset.id).all()
    for (dataset_id,) in ids:
        row = session.query(dataset).filter_by(id=dataset_id).with_for_update().first()
        if row and row.bundle_generation and not session.query(index.c.series).filter_by(
                dataset_id=row.id, generation=row.bundle_generation).first():
            def read(name):
                data = session.query(blob.body).filter_by(dataset_id=row.id, generation=row.bundle_generation,
                                                          name=name).one()[0]
                return json.loads(gzip.decompress(data))
            store_index(session, row, row.bundle_generation, read)
            session.commit()
            yield row.slug
        else:
            session.commit()
