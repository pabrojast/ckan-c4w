"""The data block at the top of a project page.

Pure template tests: no CKAN, no database. A project's datasets on the
portal, their dashboard and the data the project publishes elsewhere are
shown together, each with a link that leads to the data.
"""
import re
from pathlib import Path
from types import SimpleNamespace

from jinja2 import Environment, FileSystemLoader

TEMPLATES = Path(__file__).resolve().parents[1] / 'templates'


def render(**project):
    env = Environment(loader=FileSystemLoader(str(TEMPLATES)), autoescape=True,
                      extensions=['jinja2.ext.do'])
    base = dict(id='p1', datasets=[], data_url=None, data_license=None,
                data_license_scope=None, data_license_source=None,
                data_license_checked=None)
    base.update(project)
    helpers = SimpleNamespace(
        c4w_url=lambda endpoint, **kw: '/%s/%s' % (endpoint, '/'.join(
            '%s=%s' % item for item in sorted(kw.items()))),
        c4w_number=lambda n: '{:,}'.format(n))
    html = env.get_template('c4w/snippets/project_data.html').render(
        project=base, h=helpers, _=lambda text: text,
        ungettext=lambda one, many, n: one if n == 1 else many)
    return re.sub(r'\s+', ' ', html)


def dataset(**values):
    out = dict(slug='bottles', title='Bottles and caps', approved=True,
               processing_status='ready', record_count=1200, site_count=3,
               temporal_start='2018-01-01', temporal_end='2020-12-31',
               license_id='CC-BY-4.0')
    out.update(values)
    return out


def test_a_ready_dataset_links_to_its_dashboard_and_its_page():
    html = render(datasets=[dataset()])
    assert 'href="/dataset_dashboard/slug=bottles"' in html
    assert 'href="/dataset_detail/slug=bottles"' in html
    assert '1,200 records' in html and '3 sites' in html and '2018–2020' in html
    assert 'Licence: CC-BY-4.0' in html


def test_a_dataset_still_in_processing_has_no_dashboard_link():
    html = render(datasets=[dataset(processing_status='queued')])
    assert 'dataset_dashboard' not in html
    assert 'Dashboard in preparation' in html
    html = render(datasets=[dataset(approved=False)])
    assert 'dataset_dashboard' not in html and 'Not yet published' in html


def test_the_external_data_link_carries_its_licence():
    html = render(data_url='https://www.zenodo.org/records/1', data_license='CC-BY-4.0',
                  data_license_scope='Plastic bottles on Pacific beaches',
                  data_license_source='https://zenodo.org/records/1#licence',
                  data_license_checked='2026-12-04')
    link = re.search(r'<a href="https://www.zenodo.org/records/1"[^>]*>([^<]*)</a>', html)
    assert link and link.group(1) == 'Plastic bottles on Pacific beaches'
    assert 'On zenodo.org' in html and 'Licence: CC-BY-4.0' in html
    assert 'Checked 2026-12-04' in html
    assert 'rel="noopener noreferrer nofollow" target="_blank"' in link.group(0)


def test_a_doi_link_shows_the_doi():
    html = render(data_url='https://doi.org/10.5281/zenodo.15127648')
    assert 'DOI 10.5281/zenodo.15127648' in html and 'On doi.org' not in html


def test_no_data_says_so_and_offers_to_add_some():
    html = render()
    assert 'No data has been linked to this project yet.' in html
    assert 'href="/submit_data_start/project_id=p1"' in html


def test_the_project_page_puts_the_data_first_and_drops_the_old_buttons():
    source = (TEMPLATES / 'c4w/project_detail.html').read_text(encoding='utf-8')
    body = source.split('{% block detail_body %}', 1)[1].split('{% endblock %}', 1)[0]
    assert body.index("snippets/project_data.html") < body.index("_('About')")
    assert "_('Access dataset')" not in source and "_('Project data')" not in source
    assert 'href="#project-data"' in source
