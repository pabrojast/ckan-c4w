"""The sheet's contact column: only the name becomes the contact person.

Pure tests: no CKAN, no database. The column mixes a name with phone
numbers, postal addresses, office hours and links. Before 2026-12-05 the
importer kept all of that as the contact person (a bare phone number
showed as the contact on 29 imported projects). The example values follow
the shapes found in the sheet, with made-up names and numbers.
"""
import pytest

from ckanext.c4w.migrate import sheet


@pytest.mark.parametrize('text, name', [
    # A name followed by a phone number, a postal address or office hours.
    ('Lake Friends Association 4404 Guess Rd. Durham, NC 27712 (919) 555-0199',
     'Lake Friends Association'),
    ('River Trust, Inc. 144 Mill Street, Springfield, New York 14424(585) 555-0123',
     'River Trust, Inc.'),
    ('Example Scientists® PO Box 1834, Bozeman, MT 59771 406.555.0100',
     'Example Scientists'),
    ('State Agency, 2520 W Iles Avenue P.O. Box 19276 Springfield, IL 62794-9276',
     'State Agency'),
    ('Jane Doe, Streams Coordinator 1000 Technology Drive Suite 3220 Fairmont, WV 26554',
     'Jane Doe, Streams Coordinator'),
    ('Watershed Network (WN) (406) 555-0187 PO Box 9201 Missoula, MT 59807',
     'Watershed Network (WN)'),
    ('Jane Doe or 443-555-0170', 'Jane Doe'),
    ('Fundación Mar Azul +56 9 1234 5678', 'Fundación Mar Azul'),
    # Links, labels, notes and commentary around the name.
    ('Dr. Jane Doe http://www.example.org/jane/', 'Dr. Jane Doe'),
    ('https://www.example.org/contact-us Mountains to Sea Trust', 'Mountains to Sea Trust'),
    ('River Group（formerly Lake Watch） https://example.org/contact',
     'River Group (formerly Lake Watch)'),
    ('Example Office (new address) PO Box 14, Caledonia, MN 55921', 'Example Office'),
    ('Developed by the Zoological Society (ZS) in 2016', 'Zoological Society (ZS)'),
    ('Example College 1986', 'Example College'),
    ('Contact: Jane Doe', 'Jane Doe'),
    # Plain names are left alone.
    ('Telmo Ruiz', 'Telmo Ruiz'),
    ('“Friends of Lakes” city association', '“Friends of Lakes” city association'),
    # Only a phone number, an address or office hours: no name.
    ('56-51-5550199', None),
    ('Phone: 870-555-0197 | Email: team@example.org', None),
    ('team@example.org 781-555-0154 Mon - Fri: 8:30AM - 5PM', None),
    ('contact 740-555-0155 or team@example.org', None),
    ('Address: 202 Woodcleft Ave, Freeport, NY 11520 Phone: 516-555-0170', None),
    ('Phone: 0800 496 734Email: info@example.govt.nz', None),
    ('10233 100 Ave Fort St John, BC V1J 1Y8 Phone: (250) 555-0112', None),
    ('0800 RING LAB (0800 746 464) enquiries@example.co.nz', None),
])
def test_contact_keeps_only_the_name(text, name):
    found, _email, raw = sheet.contact(text)
    assert found == name
    assert raw == text


def test_contact_still_takes_the_email_and_never_a_name_from_it():
    assert sheet.contact('team@example.org') == (None, 'team@example.org', 'team@example.org')
    assert sheet.contact('Jane Doe jane@example.org') == (
        'Jane Doe', 'jane@example.org', 'Jane Doe jane@example.org')
    assert sheet.contact('https://example.org/contact') == (
        None, None, 'https://example.org/contact')
    assert sheet.contact('  ') == (None, None, None)


def test_the_whole_text_stays_as_contact_raw_when_it_holds_more_than_the_name():
    mapped = sheet.map_row({
        '_row': 2, 'name': 'Example River Watch', 'website': 'example.org',
        'contact': 'Example River Association 4404 Guess Rd. Durham, NC 27712 (919) 555-0199',
    })
    assert mapped['columns']['author'] == 'Example River Association'
    assert mapped['extras']['contact_raw'] == (
        'Example River Association 4404 Guess Rd. Durham, NC 27712 (919) 555-0199')
