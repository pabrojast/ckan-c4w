"""Links of a listing that lead to more filter combinations carry nofollow.

Pure template tests: no CKAN, no database. The facet links have carried
rel="nofollow" since 2026-08-28; these cover the remaining ways out of a
filtered listing (active-filter chips, "clear all", and paging).
"""
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from jinja2 import Environment, FileSystemLoader

TEMPLATES = Path(__file__).resolve().parents[1] / 'templates'


def anchors(source, needle):
    return [tag for tag in re.findall(r'<a\b[^>]*>', source) if needle in tag]


def test_chips_and_clear_links_ask_crawlers_not_to_follow():
    source = (TEMPLATES / 'c4w/listing_base.html').read_text(encoding='utf-8')
    links = (anchors(source, 'filter.url') + anchors(source, 'c4w_clear_filters_url')
             + anchors(source, 'h.c4w_url(endpoint)'))
    assert len(links) == 3
    assert all('rel="nofollow"' in link for link in links)


def test_facet_links_still_ask_crawlers_not_to_follow():
    source = (TEMPLATES / 'c4w/snippets/facet_group.html').read_text(encoding='utf-8')
    link = re.search(r'<a\s+href="{{ h\.c4w_facet_toggle_url\(.*?>', source, re.S).group(0)
    assert 'rel="nofollow"' in link


@pytest.mark.parametrize('query,nofollow', [
    ({}, False),
    ({'page': '2'}, False),
    ({'country': 'AT'}, True),
    ({'country': 'AT', 'page': '2'}, True),
    ({'q': 'water'}, True),
    ({'order': 'title', 'page': '3'}, True),
])
def test_paging_is_followed_only_on_the_unfiltered_listing(query, nofollow):
    env = Environment(loader=FileSystemLoader(str(TEMPLATES)), autoescape=True)
    html = env.get_template('c4w/snippets/pagination.html').render(
        page=2, pages=3, _=lambda text: text,
        h=SimpleNamespace(c4w_page_url=lambda page: '/citizens4water/projects?page=%d' % page),
        request=SimpleNamespace(args=query))
    rels = re.findall(r'<a href="[^"]*" rel="([^"]*)"', html)
    assert rels == (['prev nofollow', 'next nofollow'] if nofollow else ['prev', 'next'])
