"""Apply reviewed evidence to blank public project metadata in one transaction."""
from ckanext.c4w import db
from ckanext.c4w.logic import project_fields
from ckanext.c4w.logic.action import editorial


def enrich(catalogue, apply=False):
    results = []
    db.ensure_mappers()
    try:
        for record in catalogue['projects']:
            project = db.Session.query(db.C4wProject).filter_by(
                id=record['id'], slug=record['slug'], approved=True).with_for_update().first()
            result = dict(slug=record['slug'], fields=[], status='unchanged')
            results.append(result)
            if project is None or project.hidden:
                result['status'] = 'unavailable'
                continue
            baseline = editorial.snapshot('project', project)
            revision = editorial.revision('project', project, lock=True)
            extras = db.load_extras(project.extras)
            changes, sources = {}, {}
            for evidence in record['evidence']:
                fields = evidence['fields']
                if any(baseline.get(k) and baseline[k] != v for k, v in fields.items()):
                    continue
                for key, val in fields.items():
                    if not baseline.get(key):
                        changes[key] = val
                        sources[key] = dict(url=evidence['source'], checked=catalogue['checked'])
            if not changes:
                continue
            if (revision and revision.status != 'approved') or extras.get('claimed_by'):
                result['status'] = 'protected'
                continue
            if project.modified.isoformat() != record['modified']:
                result['status'] = 'modified since audit'
                continue
            specs = [project_fields.FIELDS[key] for key in changes]
            values, errors = project_fields.validate(changes, field_specs=specs)
            if errors:
                raise ValueError('%s: %s' % (record['slug'], errors))
            editorial._apply('project', project, dict(baseline, **values), changed=set(values))
            extras = db.load_extras(project.extras)
            extras.setdefault('catalogue_sources', {}).update(sources)
            project.extras = db.dump_extras(extras)
            if revision:
                revision.payload = db.dump_extras(dict(db.load_extras(revision.payload), **values))
                revision.version += 1
                revision.modified = db._utcnow()
            result.update(fields=sorted(values), status='applied' if apply else 'preview')
        if apply:
            db.Session.commit()
        else:
            db.Session.rollback()
        return results
    except Exception:
        db.Session.rollback()
        raise
