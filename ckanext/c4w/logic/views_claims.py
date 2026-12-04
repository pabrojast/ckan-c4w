# encoding: utf-8
"""The public "Claim this project" form.

Orchestration only: the action validates, records and notifies. Reviewing
happens in the ckanext-colab inbox, not here.
"""
from flask import abort, redirect, request

import ckan.plugins.toolkit as tk

from ckanext.c4w.logic import helpers as c4w_helpers
from ckanext.c4w.logic.access import require_user

FIELDS = ('role_in_project', 'organisation', 'contact_email',
          'evidence_url', 'reason')


def project_claim(slug):
    user, response = require_user()
    if response is not None:
        return redirect(c4w_helpers.c4w_register_url(c4w_helpers.c4w_url('project_claim', slug=slug)))
    try:
        project = tk.get_action('c4w_project_show')({}, {'id': slug})
    except tk.ObjectNotFound:
        abort(404, description=tk._('Project not found'))
    detail = c4w_helpers.c4w_url('project_detail', slug=project['slug'])
    if project.get('can_edit'):
        tk.h.flash_notice(tk._('You can already edit this project.'))
        return redirect(detail)

    mine = tk.get_action('c4w_project_claim_mine')({}, {
        'project': project['id']})
    values = {'contact_email': user.email or u'',
              'organisation': u'', 'role_in_project': u''}
    errors = {}
    if request.method == 'POST':
        values = {key: request.form.get(key, u'') for key in FIELDS}
        try:
            claim = tk.get_action('c4w_project_claim_create')({}, dict(
                values, project=project['id']))
        except tk.ValidationError as exc:
            errors = exc.error_dict
        else:
            tk.h.flash_success(tk._(
                'Thank you. Your request was sent to the Citizens4Water '
                'team, who will reply by e-mail.'))
            return redirect(c4w_helpers.c4w_url('claim_draft', claim_id=claim['id']))
    return tk.render('c4w/project_claim.html', extra_vars={
        'project': project, 'values': values, 'errors': errors,
        'mine': mine,
    })


def draft(claim_id):
    from ckanext.c4w.logic import forms
    from ckanext.c4w.logic.action.claim_drafts import FIELDS
    _, response = require_user()
    if response is not None:
        return response
    try:
        state = tk.get_action('c4w_claim_draft_show')({}, {'id': claim_id})
    except tk.ObjectNotFound:
        return tk.abort(404)
    errors = {}
    if request.method == 'POST':
        data = forms.parse_form_data(request.form, multi=('country', 'topic'))
        try:
            state = tk.get_action('c4w_claim_draft_update')({}, dict(data, id=claim_id))
        except tk.NotAuthorized:
            return tk.abort(403)
        except tk.ValidationError as exc:
            errors = forms.errors_for_template(exc.error_dict)
            state['data'].update({f['name']: data[f['name']] for f in FIELDS if f['name'] in data})
            state['version'] = data.get('version')
            state['conflicts'].update({k: v for k, v in state['updated_public'].items() if k in errors})
        else:
            if state['transferred']:
                return redirect(c4w_helpers.c4w_url('submit_project_step', project_id=state['project_id'], step=6))
            tk.h.flash_success(tk._('Your private draft was saved.'))
            return redirect(c4w_helpers.c4w_url('claim_draft', claim_id=claim_id))
    from ckanext.c4w.logic.views_submit_project import _display
    state['data'] = _display(state['data'])
    return tk.render('c4w/claim_draft.html', extra_vars=dict(state=state, fields=FIELDS, errors=errors))
