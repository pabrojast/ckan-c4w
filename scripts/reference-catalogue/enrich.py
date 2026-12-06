"""Attach the two reviewed reference snapshots to their public projects."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

from babel import Locale
from babel.core import get_global
from ckan.cli import CKANConfigLoader
from ckan.config.middleware import make_app
from ckan.model.meta import Session
import ckan.plugins.toolkit as tk
from werkzeug.datastructures import FileStorage

from ckanext.c4w import constants, db
from ckanext.c4w.logic import project_score, uploads
from ckanext.c4w.logic.action.datasets import _current_labels, _write_search_text
from ckanext.c4w.text import dump_extras, load_extras, normalise_term

ROOT = Path(__file__).resolve().parent


def countries(meta):
    """Rank represented territories by the number of sites in the published bundle."""
    names = {name.replace('&', 'and'): code for code, name in Locale('en').territories.items()
             if len(code) == 2}
    names.update({'England': 'GB', 'Northern Ireland': 'GB', 'Scotland': 'GB', 'Wales': 'GB',
                  'Congo DRC': 'CD', 'Turkiye': 'TR'})
    aliases = get_global('territory_aliases')
    counts = Counter()
    for item in meta['countries']:
        label = item['id']
        code = names.get(label)
        if not code and len(label) == 3 and len(aliases.get(label, [])) == 1:
            code = aliases[label][0]
        if not code:
            raise ValueError('Unknown country in source: ' + label)
        counts[code] += item['count']
    return [code for code, _ in counts.most_common()]


def add_terms(kind, row, terms):
    existing = db.terms_for(kind, [row.id]).get(row.id, {})
    changed = False
    for vocabulary, labels in terms.items():
        known = set(existing.get(vocabulary, []))
        for order, label in enumerate(labels, start=len(known)):
            term = normalise_term(label) if vocabulary == 'keyword' else label
            if term not in known:
                display = constants.label_for(vocabulary, term) if vocabulary != 'keyword' else label
                Session.add(db.C4wTermLink(entity_type=kind, entity_id=row.id, vocabulary=vocabulary,
                                           term=term, label=display, sort_order=order))
                known.add(term)
                changed = True
    return changed


def get_project(spec, owner):
    fields = spec.get('project')
    slug = spec['project_slug']
    project = Session.query(db.C4wProject).filter_by(slug=slug).with_for_update().one_or_none()
    if project is None and fields:
        if Session.query(db.C4wProject.id).filter_by(url=fields['url']).first():
            raise ValueError('Programme already exists with a different slug')
        project = db.C4wProject(slug=slug, approved=True, moderated=True, created_by=owner, **fields)
        project.search_text = ' '.join(fields[key] for key in ('name', 'description', 'aim'))
        project.extras = dump_extras(spec['project_extras'])
        Session.add(project)
        Session.flush()
        add_terms('project', project, spec['project_terms'])
    if not project or project.hidden or not project.approved:
        raise ValueError('Unexpected project for ' + slug)
    expected = fields['url'] if fields else 'https://www.freshwaterwatch.org/'
    old_watch_url = (slug == 'freshwater-watch-fww' and
                     project.url == 'https://freshwaterwatch.thewaterhub.org/')
    if old_watch_url:
        project.url = expected
        project.modified = db._utcnow()
    if project.url != expected:
        raise ValueError('Unexpected project for ' + slug)
    return project, old_watch_url


def apply_image(project, slug, spec, apply, cleanups):
    if project.image1_url or project.image3_url:
        if not (project.image1_url and project.image3_url and
                project.image1_credit == project.image3_credit == spec['credit']):
            raise ValueError('Image already curated for ' + project.slug)
        return False
    if apply:
        image = ROOT / (slug + '.jpg')
        with image.open('rb') as stream:
            upload = FileStorage(stream, filename=image.name, content_type='image/jpeg')
            url, _, cleanup = uploads._store(upload, image.name, 'image/jpeg', 2, upload_to='c4w')
        cleanups.append(cleanup)
        project.image1_url = project.image3_url = url
        project.image1_credit = project.image3_credit = spec['credit']
        project.modified = db._utcnow()
        project_score.refresh(project)
    return True


def enrich(slug, spec, apply, cleanups):
    row = Session.query(db.C4wDataset).filter_by(slug=slug).with_for_update().one()
    extras = load_extras(row.extras)
    if not (extras.get('reference_fingerprint') == spec['fingerprint'] and row.approved
            and not row.hidden and row.processing_status == 'ready'):
        raise ValueError('Expected the reviewed public snapshot for ' + slug)
    project, url_changed = get_project(spec, row.created_by)
    if row.project_id and row.project_id != project.id:
        raise ValueError('Another project already owns ' + slug)
    changed = row.project_id != project.id
    row.project_id = project.id
    image_changed = apply_image(project, slug, spec, apply, cleanups)

    blob = Session.query(db.C4wDashboardBundle).filter_by(
        dataset_id=row.id, generation=row.bundle_generation, name='meta.json').one()
    meta = json.loads(gzip.decompress(blob.body))
    covered = countries(meta)
    if add_terms('dataset', row, dict(spec['terms'], country=covered)):
        changed = True
    for field, value in spec['fields'].items():
        old = getattr(row, field)
        if old == value:
            continue
        if old and (field != 'license_id' or old != 'notspecified'):
            raise ValueError('Conflicting ' + slug + '.' + field)
        setattr(row, field, value)
        changed = True
    for field, value in spec['extras'].items():
        if field == 'related_urls':
            value = list(dict.fromkeys((extras.get(field) or []) + value))
        if extras.get(field) != value:
            if extras.get(field) and field != 'related_urls':
                raise ValueError('Conflicting metadata for ' + field)
            extras[field] = value
            changed = True
    if meta['dataset']['license'] != row.license_id:
        if meta['dataset']['license'] != 'notspecified':
            raise ValueError('Conflicting licence in ' + slug + ' dashboard')
        meta['dataset']['license'] = row.license_id
        raw = json.dumps(meta, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        blob.body = gzip.compress(raw, mtime=0)
        blob.raw_size, blob.gz_size = len(raw), len(blob.body)
        blob.etag = hashlib.sha256(raw).hexdigest()
        changed = True
    if changed:
        row.extras = dump_extras(extras)
        row.modified = db._utcnow()
        _write_search_text(row, _current_labels(row))
    return dict(slug=slug, project=project.slug, countries=len(covered),
                metadata_changed=changed, image_changed=image_changed, project_url_changed=url_changed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--expected-site-url', required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    app = make_app(CKANConfigLoader(args.config).get_config())
    if tk.config['ckan.site_url'].rstrip('/') != args.expected_site_url.rstrip('/'):
        raise ValueError('Unexpected CKAN site URL')
    while not hasattr(app, 'test_request_context'):
        app = app.app
    specs = json.loads((ROOT / 'catalogue.json').read_text())
    cleanups = []
    with app.test_request_context('/'):
        db.ensure_mappers()
        try:
            results = [enrich(slug, spec, args.apply, cleanups) for slug, spec in specs.items()]
            if args.apply:
                Session.commit()
            else:
                Session.rollback()
        except Exception:
            Session.rollback()
            for cleanup in cleanups:
                cleanup()
            raise
    print(json.dumps(dict(applied=args.apply, results=results)))


if __name__ == '__main__':
    main()
