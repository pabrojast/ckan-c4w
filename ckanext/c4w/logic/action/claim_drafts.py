"""A claimant's private proposed edits, isolated from the shared project revision."""
import hashlib
import json

import ckan.plugins.toolkit as tk

from ckanext.c4w import db
from ckanext.c4w.logic import legacy, project_fields
from ckanext.c4w.logic.action import _common, project_write

# Only published descriptive metadata is available before access is granted.
NAMES = ('description', 'aim', 'url', 'status', 'country', 'topic', 'how_to_participate',
         'data_url', 'project_license', 'project_license_scope', 'project_license_source',
         'project_license_checked', 'data_license', 'data_license_scope', 'data_license_source',
         'data_license_checked')
FIELDS = [project_fields.FIELDS[key] for key in NAMES]


def public_values(project):
    public = db.entity_dictize('project', project)
    values = {key: public.get(key) or '' for key in NAMES}
    for key in ('country', 'topic'):
        values[key] = public['terms'].get(key, [])
    values['country'] = [code.upper() for code in values['country']]
    if public.get('status_unverified'):
        values['status'] = ''
    return values


def initial(project):
    return {'baseline': public_values(project), 'changes': {}}


def _load(context, data, lock=False):
    user = context.get('auth_user_obj')
    if not user:
        raise tk.NotAuthorized()
    q = db.Session.query(db.C4wProjectClaim).filter_by(id=data.get('id'), user_id=user.id)
    claim = (q.populate_existing().with_for_update() if lock else q).first()
    if claim is None:
        raise tk.ObjectNotFound()
    q = db.Session.query(db.C4wProject).filter_by(id=claim.project_id, approved=True).filter(db.C4wProject.hidden.isnot(True))
    project = (q.populate_existing().with_for_update() if lock else q).first()
    if project is None:
        raise tk.ObjectNotFound()
    return claim, project


def _describe(claim, project, copy):
    current = public_values(project)
    updated = {k: v for k, v in current.items() if not legacy.same(v, copy['baseline'].get(k))}
    conflicts = {k: updated[k] for k, v in copy['changes'].items()
                 if k in updated and not legacy.same(v, updated[k])}
    token = hashlib.sha256(json.dumps(current, sort_keys=True).encode()).hexdigest()
    return dict(id=claim.id, project_id=project.id, slug=project.slug, name=project.name,
                status=claim.status, reason=claim.rejection_reason, version=claim.draft_version or 0,
                data=dict(copy['baseline'], **copy['changes']), conflicts=conflicts, updated_public=updated, token=token,
                transferred=bool(copy.get('transferred')))


@tk.side_effect_free
def c4w_claim_draft_show(context, data_dict):
    tk.check_access('c4w_claim_draft_show', context, data_dict)
    claim, project = _load(context, data_dict)
    return _describe(claim, project, db.load_extras(claim.working_copy) or initial(project))


def c4w_claim_draft_update(context, data_dict):
    tk.check_access('c4w_claim_draft_update', context, data_dict)
    claim, project = _load(context, data_dict, lock=True)
    copy = db.load_extras(claim.working_copy) or initial(project)
    if claim.status not in ('pending', 'approved') or copy.get('transferred'):
        raise tk.ValidationError({'message': [tk._('This draft is closed.')]})
    if str(claim.draft_version or 0) != str(data_dict.get('version')):
        raise tk.ValidationError({'message': [tk._('This draft changed. Reload to see the latest version.')]})
    data = dict(copy['baseline'], **copy['changes'])
    data.update({k: data_dict[k] for k in NAMES if k in data_dict})
    clean, errors = project_fields.validate(data, context=context, baseline=copy['baseline'], field_specs=FIELDS)
    if errors:
        raise tk.ValidationError(errors)
    copy['changes'] = {k: v for k, v in clean.items() if not legacy.same(v, copy['baseline'].get(k))}
    transferring = data_dict.get('action') == 'transfer'
    if transferring:
        if claim.status != 'approved' or not _common.can_edit('project', project, context):
            raise tk.NotAuthorized()
        view = _describe(claim, project, copy)
        for key in view['conflicts']:
            choice = data_dict.get('resolve_' + key)
            if data_dict.get('token') != view['token'] or choice not in ('published', 'mine'):
                raise tk.ValidationError({k: [tk._('Choose the published value or your change.')] for k in view['conflicts']})
            if choice == 'published':
                copy['changes'].pop(key, None)
        rev = project_write._revision(project, lock=True)
        if rev and rev.status not in ('approved', 'rejected'):
            raise tk.ValidationError({'message': [tk._('An editorial revision is open. Keep your private draft and return when that review is finished.')]})
        revision = project_write._editable_revision(project, context, {'version': rev.version if rev else 0})
        payload = project_write._snapshot(project)
        payload.update(copy['changes'])
        revision.payload = db.dump_extras(payload)
        revision.created_by = revision.modified_by = context['auth_user_obj'].id
        revision.wizard_step = 6
        project_write._touch(revision)
        copy['transferred'] = True
    claim.working_copy = db.dump_extras(copy)
    claim.draft_version = (claim.draft_version or 0) + 1
    db.Session.commit()
    return _describe(claim, project, copy)
