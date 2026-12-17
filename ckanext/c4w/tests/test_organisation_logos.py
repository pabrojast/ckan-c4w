"""Logos in the public directory and on organisation detail pages."""
import pytest

pytest.importorskip('ckan')
import sqlalchemy as sa
import ckan.lib.helpers as h
import ckan.plugins.toolkit as tk
from ckan.lib.dictization.model_dictize import group_dictize
from ckan.model import Group, group_table

from ckanext.c4w import db
from ckanext.c4w.logic.action import organisations
from ckanext.c4w.tests.test_admin_platforms import env


@pytest.fixture
def directory(env, monkeypatch):
    session = env.session
    group_table.create(bind=session.get_bind())
    monkeypatch.setattr(h, 'url_for_static',
                        lambda path, qualified: 'https://portal.test/' + path)

    def show(context, data):
        group = Group.get(data['id'])
        if not group or not group.is_organization:
            raise tk.ObjectNotFound()
        return group_dictize(group, {}, include_groups=False, include_tags=False,
                             include_users=False, include_extras=False,
                             packages_field=None)

    monkeypatch.setattr(tk, 'get_action', {'organization_show': show}.__getitem__)
    return session


def add_org(session, slug, image, logo=None, state='active', is_org=True):
    linked_id = 'ckan-' + slug
    session.execute(group_table.insert().values(
        id=linked_id, name=slug, image_url=image, state=state,
        type='organization' if is_org else 'group', is_organization=is_org))
    row = db.C4wOrganisation(slug=slug, name=slug, logo_url=logo,
                            ckan_org_id=linked_id)
    session.add(row)
    session.commit()
    return row


def test_logo_added_replaced_and_removed_in_ckan(directory):
    row = add_org(directory, 'divr', '')
    for url in ('https://cdn.test/logo.png', 'https://cdn.test/new.png', ''):
        directory.execute(group_table.update().where(
            group_table.c.id == row.ckan_org_id).values(image_url=url))
        directory.commit()
        detail = organisations.c4w_organisation_show({}, {'id': 'divr'})
        card, = organisations.c4w_organisation_list({}, {})['results']
        assert detail['logo_url'] == card['logo_url'] == (url or None)
        assert row.logo_url is None
        assert not directory.dirty


def test_directory_resolves_uploaded_files_in_one_query(directory):
    add_org(directory, 'first', 'first.png')
    add_org(directory, 'second', 'second.jpg', logo='')
    add_org(directory, 'third', 'third.jpg', logo='https://c4w.test/own.jpg')
    queries = []

    @sa.event.listens_for(directory.get_bind(), 'before_cursor_execute')
    def count_groups(conn, cursor, statement, params, context, many):
        if 'FROM "group"' in statement:
            queries.append(statement)

    cards = organisations.c4w_organisation_list({}, {})['results']
    assert len(queries) == 1
    for card in cards:
        detail = organisations.c4w_organisation_show({}, {'id': card['slug']})
        assert detail['logo_url'] == card['logo_url']
    assert {c['slug']: c['logo_url'] for c in cards} == {
        'first': 'https://portal.test/uploads/group/first.png',
        'second': 'https://portal.test/uploads/group/second.jpg',
        'third': 'https://c4w.test/own.jpg',
    }
    queries.clear()
    own = organisations.c4w_organisation_list({}, {'q': 'third'})
    assert [row['slug'] for row in own['results']] == ['third']
    assert not queries


def test_missing_deleted_and_non_organisation_links_have_no_logo(directory):
    add_org(directory, 'deleted', 'https://cdn.test/deleted.png', state='deleted')
    add_org(directory, 'group', 'https://cdn.test/group.png', is_org=False)
    directory.add(db.C4wOrganisation(name='gone', slug='gone', ckan_org_id='gone'))
    directory.add(db.C4wOrganisation(name='local', slug='local'))
    directory.commit()
    cards = organisations.c4w_organisation_list({}, {})['results']
    assert len(cards) == 4
    for card in cards:
        detail = organisations.c4w_organisation_show({}, {'id': card['slug']})
        assert detail['logo_url'] is None
        assert card['logo_url'] is None
