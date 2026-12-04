import pytest
from flask import Flask

import ckan.plugins.toolkit as tk

from ckanext.c4w.blueprint import get_blueprints
from ckanext.c4w.logic import views_claims, views_submit_project


@pytest.mark.parametrize('path', [
    '/project/missing',
    '/project/123',
    '/project/missing/geojson',
    '/project/missing/claim',
    '/submit/project/missing/1',
    '/submit/project/missing/review',
])
def test_project_not_found_stays_in_the_404_response(monkeypatch, path):
    def missing(context, data):
        raise tk.ObjectNotFound()

    monkeypatch.setattr(tk, 'get_action', lambda name: missing)
    monkeypatch.setattr(tk, '_', lambda text: text)
    monkeypatch.setattr(views_claims, 'require_user', lambda: (object(), None))
    monkeypatch.setattr(views_submit_project, 'require_user', lambda: (object(), None))

    app = Flask(__name__)
    app.secret_key = 'test'
    app.register_blueprint(get_blueprints()[0])
    client = app.test_client()
    with client.session_transaction() as session:
        session['_flashes'] = [('success', 'Draft saved')]

    response = client.get('/citizens4water' + path)
    assert response.status_code == 404
    assert 'Project not found' in response.get_data(as_text=True)
    with client.session_transaction() as session:
        assert session['_flashes'] == [('success', 'Draft saved')]
