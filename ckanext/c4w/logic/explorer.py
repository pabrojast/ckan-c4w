"""The global explorer uses public, current dataset generations for every read."""
from collections import Counter, defaultdict
import gzip
import json

from babel import Locale
from sqlalchemy import and_

from ckanext.c4w import db
from ckanext.c4w.data.explore import fold
from ckanext.c4w.logic.helpers import c4w_url


def catalogue(filters, lang):
    db.ensure_mappers()
    session, ds = db.Session, db.C4wDataset
    index = db.c4w_explore_index.c
    visible = (ds.approved.is_(True), ds.hidden.isnot(True))
    datasets = session.query(ds.id, ds.slug, ds.title, ds.publisher, ds.author, ds.grain, ds.bundle_generation,
                             ds.processing_status).filter(*visible).order_by(ds.title, ds.id).all()
    current = and_(index.dataset_id == ds.id, index.generation == ds.bundle_generation)
    public_series = session.query(index.dataset_id, index.series, index.parameter, index.summary).select_from(
        ds).join(db.c4w_explore_index, current).filter(*visible)
    params, countries, choices = {}, set(), {}
    titles = {r.id: r.title for r in datasets}
    parameter_sources = defaultdict(set)
    parameter_countries = defaultdict(set)
    lang_index = ('en', 'es', 'fr').index(lang)
    grouped = defaultdict(list)
    for row in public_series:
        meta = json.loads(row.summary)
        meta['series'] = row.series
        meta['parameter'] = row.parameter
        name = meta['names'][lang_index]
        params[row.parameter] = name + (' · ' + meta['unit'] if meta['unit'] else '')
        parameter_sources[row.parameter].add(titles[row.dataset_id])
        countries.update(meta['countries'])
        parameter_countries[row.parameter].update(meta['countries'])
        grouped[row.dataset_id].append(meta)
    # Different source-specific series can have the very same label and unit.
    # Keep the source visible in the picker instead of offering identical choices.
    frequencies = Counter(params.values())
    params = {key: name + ' — ' + ', '.join(sorted(parameter_sources[key]))
              if frequencies[name] > 1 else name for key, name in params.items()}
    territories = Locale.parse(lang).territories
    country_options = {code: territories.get(code, code) for code in countries if code}
    files = defaultdict(list)
    for item in session.query(db.C4wDatasetFile.dataset_id, db.C4wDatasetFile.id).join(
            ds, db.C4wDatasetFile.dataset_id == ds.id).filter(
            *visible, db.C4wDatasetFile.kind == 'data', db.C4wDatasetFile.url.isnot(None)).order_by(
            db.C4wDatasetFile.sort_order, db.C4wDatasetFile.id):
        files[item.dataset_id].append(item.id)
    term = db.c4w_term_link_table.c
    declared = defaultdict(list)
    for ident, code in session.query(term.entity_id, term.term).join(ds, ds.id == term.entity_id).filter(
            *visible, term.entity_type == 'dataset', term.vocabulary == 'country'):
        declared[ident].append(territories.get(code.upper(), code))

    query = fold(filters['q'])
    # Expand common discovery terms without treating different chemical forms as comparable.
    search_term = {'nitrato': 'nitrate', 'nitratos': 'nitrate', 'nitrates': 'nitrate',
                   'fosfato': 'phosphate', 'fosfatos': 'phosphate', 'phosphates': 'phosphate',
                   'fosforo': 'phosphorus', 'phosphore': 'phosphorus',
                   'oxigeno disuelto': 'dissolved oxygen', 'oxygene dissous': 'dissolved oxygen',
                   'conductividad': 'conductivity', 'conductivite': 'conductivity'}.get(query, query)
    country = filters['country']
    parameter = filters['parameter']
    lo, hi = filters['from'], filters['to']
    sliced = bool(country or parameter or lo or hi)
    for dsrow in datasets:
        matches_title = query in fold(' '.join(filter(None, (dsrow.title, dsrow.publisher, dsrow.author))))
        for meta in grouped[dsrow.id]:
            terms = [meta['label'], meta['key'], meta['family'], meta['unit'], *meta['names']]
            if ((not parameter or parameter == meta['parameter'])
                    and (not country or country in meta['countries'])
                    and (matches_title or any(search_term in fold(value) or query in fold(value) for value in terms))):
                choices[dsrow.id, meta['series']] = meta

    # Fetch compressed slices only for matching, current parameters. An unfiltered
    # visit reads the small overviews, even for archives with millions of samples.
    slices = {}
    if sliced and choices:
        from sqlalchemy import tuple_
        selected = public_series.with_entities(index.dataset_id, index.series, index.slices)
        for ident, number, body in selected.filter(tuple_(index.dataset_id, index.series).in_(list(choices))):
            slices[ident, number] = json.loads(gzip.decompress(body)).get(country or '*', [])

    results, lines, map_grid = [], [], Counter()
    cell_sources = defaultdict(list)
    cell_parameters = defaultdict(set)
    parameter_numbers = {key: i for i, key in enumerate(params)}
    all_years, total, missing_map = set(), 0, 0
    for dsrow in datasets:
        years, local_grid, local_names, count, first = set(), Counter(), [], 0, None
        local_measures = {}
        for meta in grouped[dsrow.id]:
            key = (dsrow.id, meta['series'])
            if key not in choices:
                continue
            if sliced:
                points = [r for r in slices.get(key, ()) if (not lo or r[0] >= lo) and (not hi or r[0] <= hi)]
                if not points:
                    continue
                series_grid = Counter()
                for year, samples, median, grid in points:
                    years.add(year)
                    count += samples
                    series_grid.update(grid)
                if parameter:
                    lines.append(dict(title=dsrow.title, key=meta['key'], unit=meta['unit'], grain=dsrow.grain,
                                      slug=dsrow.slug, reported=meta['reported'], points=[r[:3] for r in points],
                                      countries=meta['countries'][country] if country else None,
                                      sitesUrl=c4w_url('dataset_bundle', slug=dsrow.slug, name='sites.json',
                                                       generation=dsrow.bundle_generation),
                                      seriesUrl=c4w_url('dataset_bundle', slug=dsrow.slug,
                                                        name='p/%d.json' % meta['series'],
                                                        generation=dsrow.bundle_generation)))
            else:
                count += meta['count']
                years.update(meta['years'])
                series_grid = meta['grid']
            local_grid.update(series_grid)
            for cell, samples in series_grid.items():
                cell_parameters[cell].add(parameter_numbers[meta['parameter']])
                # Open a series that actually has observations in the chosen cell.
                # Only consider series passing the country, variable and year filters.
                candidate = (samples, meta['key'])
                if cell not in local_measures or candidate > local_measures[cell]:
                    local_measures[cell] = candidate
            first = first or meta
            local_names.append(meta['label'] + (' · ' + meta['originalUnit'] if meta['originalUnit'] else ''))
        if not first and (sliced or query and query not in fold(' '.join(filter(None, (dsrow.title, dsrow.author, dsrow.publisher))))):
            continue
        details = c4w_url('dataset_detail', slug=dsrow.slug)
        deep = {}
        if first:
            if parameter or query or lo or hi or country:
                deep['measure'] = first['key']
            if country:
                deep['area'] = first['countries'][country]
                deep['region'] = country
            if lo:
                deep['from'] = lo
            if hi:
                deep['to'] = hi
        downloads = files[dsrow.id]
        download = (c4w_url('dataset_download', slug=dsrow.slug, file_id=downloads[0]) if len(downloads) == 1
                    else details + '#data-files' if downloads else '')
        results.append(dict(slug=dsrow.slug, title=dsrow.title, source=dsrow.publisher or dsrow.author, detail=details,
                            dashboard=c4w_url('dataset_dashboard', slug=dsrow.slug, **deep)
                            if first and dsrow.processing_status == 'ready' else '',
                            download=download, files=len(downloads), count=count, years=sorted(years),
                            declared=sorted(declared[dsrow.id]), labels=sorted(local_names), mapped=bool(local_grid)))
        total += count
        missing_map += int(not local_grid)
        for cell, samples in local_grid.items():
            cell_sources[cell].append([dsrow.slug, samples, local_measures[cell][1]])
        map_grid.update(local_grid)
        all_years.update(years)
    results.sort(key=lambda r: (fold(r['title']), r['slug']))
    for rank, row in enumerate(results):
        row['name_rank'] = rank
    if filters.get('sort') != 'name':
        results.sort(key=lambda r: -r['count'])
    lines.sort(key=lambda l: (l['grain'] or '', l['title'], l['key']))
    cells = [[(int(k) % 180) * 2 - 179, (int(k) // 180) * 2 - 89, n, sorted(cell_sources[k], key=lambda item: -item[1]),
              sorted(cell_parameters[k])] for k, n in map_grid.items()]
    return dict(map_parameter_names=list(params.values()), parameter_countries={key: sorted(codes) for key, codes in parameter_countries.items()},
                results=results, parameters=sorted(params.items(), key=lambda p: (p[1].casefold(), p[0])),
                countries=sorted(country_options.items(), key=lambda c: c[1].casefold()), total=total,
                country_name=country_options.get(country, country), parameter_name=params.get(parameter, parameter),
                years=sorted(all_years), missing_map=missing_map, cells=cells, lines=lines)
