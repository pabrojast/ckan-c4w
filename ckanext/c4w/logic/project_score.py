"""Public project-profile completeness. Each documented criterion is worth ten."""
from ckanext.c4w.text import html_to_text

EMPTY = {'', '-', 'n/a', 'none', 'unknown', 'not specified', 'undefined', 'not available'}


def meaningful(value):
    text = ' '.join((html_to_text(value) or '').split()).casefold()
    return '' if text in EMPTY else text


def criteria(data):
    terms = data.get('terms') or {}
    description = meaningful(data.get('description'))
    objectives = meaningful(data.get('aim'))
    return {
        'Description': bool(description),
        'Distinct project objectives': bool(objectives and objectives != description),
        'Country or project area': bool(terms.get('country') or terms.get('geographic_extent') or meaningful(data.get('locality')) or data.get('geom_geojson')),
        'Confirmed activity status': bool(meaningful(data.get('status')) and not data.get('status_unverified')),
        'Specific topic or water classification': any(
            meaningful(term) and meaningful(term) not in ('water', 'citizen science', 'other')
            for vocab in ('topic', 'water_type', 'water_data_type') for term in terms.get(vocab, [])),
        'How to participate': bool(meaningful(data.get('how_to_participate')) or data.get('citizen_involvement_url')),
        'Project website': bool(data.get('url')),
        'Project image': any(data.get(key) for key in ('image1_url', 'image2_url', 'image3_url')),
        'Data access link': bool(data.get('data_url')),
        'Documented licence': any(meaningful(data.get(scope + '_license')) and data.get(scope + '_license_source')
                                  for scope in ('project', 'data')),
    }


def refresh(project):
    from ckanext.c4w import db
    data = db.entity_dictize('project', project)
    project.completeness_score = sum(criteria(data).values()) * 10
    return project.completeness_score
