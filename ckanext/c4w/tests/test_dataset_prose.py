from lxml import html

from ckanext.c4w.logic.helpers import c4w_dataset_prose


def test_report_urls_show_distinct_filenames_and_keep_the_original_destinations():
    urls = [f'https://example.org/archive/Water%2Breport_Site_{site}.pdf'
            for site in ('B5', 'B7')]
    prose = html.fragment_fromstring(str(c4w_dataset_prose(' and '.join(urls))),
                                     create_parent=True)
    assert prose.xpath('//a/@href') == urls
    assert prose.xpath('//a/text()') == ['Water report Site B5.pdf', 'Water report Site B7.pdf']


def test_keep_authored_link_text_and_paragraphs():
    prose = c4w_dataset_prose('<p>See <a href="https://example.org/report.pdf">'
                              '<em>field notes</em></a>.</p>')
    parsed = html.fragment_fromstring(str(prose))
    assert parsed.tag == 'p'
    assert parsed.xpath('a/em/text()') == ['field notes']
    assert parsed.xpath('a/@href') == ['https://example.org/report.pdf']
