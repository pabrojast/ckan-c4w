# encoding: utf-8
"""Database model for ckanext-c4w (Citizens4Water).

Classic SQLAlchemy ``Table`` + ``mapper`` style bound to CKAN's shared
metadata, mirroring ckanext-csunesco and ckanext-pages, so the tables live in
the same database as core CKAN.

Two design decisions carry most of the weight here.

**Native columns are earned, not default.** A field gets a column when the
public site filters, orders or indexes by it -- everything else lives in a
per-row ``extras`` Text column holding JSON, flattened back to the top level
when the row is dictized. That keeps the schema small enough to reason about
while leaving room to add fields without a migration.

**Two generic link tables replace ~25 many-to-many tables.** The Django
original has a join table per vocabulary; ckanext-csunesco went the other way
and put its facets in the ``extras`` JSON, which forced it to filter in Python
over a capped scan of 1000 rows and made per-facet counts impractical
(see its logic/action/projects.py, "Promote to columns if that ever changes").
Citizens4Water has eleven faceted vocabularies WITH counts plus ~100
countries, so neither extreme works. ``c4w_term_link`` and ``c4w_relation``
give indexed filtering and a single GROUP BY for the counts, at the cost of
two tables instead of twenty-five.
"""
import datetime
import decimal
import logging
import re
import uuid

import sqlalchemy as sa
from sqlalchemy import (
    Table,
    Column,
    types,
    Index,
    UniqueConstraint,
)

from ckan.model.meta import metadata, mapper, Session  # noqa: F401
from ckan.model.domain_object import DomainObject

from ckanext.c4w.text import (  # noqa: F401  (re-exported for callers)
    slugify, normalise_term, load_extras, dump_extras,
)

log = logging.getLogger(__name__)


def make_uuid():
    return str(uuid.uuid4())


def _utcnow():
    return datetime.datetime.utcnow()


# --------------------------------------------------------------------------- #
# Link tables
# --------------------------------------------------------------------------- #

# Entity <-> vocabulary term. One row per (entity, vocabulary, term).
#
# ``term`` is the normalised slug and is what every filter compares against;
# ``label`` is a display cache filled at import time so a value that predates
# a vocabulary edit still renders as the words the author typed.
c4w_term_link_table = Table(
    'c4w_term_link', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('entity_type', types.UnicodeText, nullable=False),
    Column('entity_id', types.UnicodeText, nullable=False),
    Column('vocabulary', types.UnicodeText, nullable=False),
    Column('term', types.UnicodeText, nullable=False),
    Column('label', types.UnicodeText),
    Column('sort_order', types.Integer, default=0),
    # The facet filter: WHERE vocabulary=? AND term=? AND entity_type=?
    Index('ix_c4w_term_link_facet', 'vocabulary', 'term', 'entity_type'),
    # Dictizing one row, or a page of rows via entity_id IN (...).
    Index('ix_c4w_term_link_entity', 'entity_type', 'entity_id'),
    # The facet counts: GROUP BY term over the filtered id set.
    Index('ix_c4w_term_link_count', 'entity_type', 'vocabulary', 'entity_id'),
    # Re-running the importer must not duplicate links. This constraint is
    # what makes "delete the entity's links, insert them again" safe, and it
    # is cheaper than checking in Python.
    UniqueConstraint('entity_type', 'entity_id', 'vocabulary', 'term',
                     name='uq_c4w_term_link'),
)

# Entity <-> entity, and entity <-> CKAN user.
#
# ``predicate`` names the relationship: 'organisation' (a project's partner
# organisations), 'project' (a resource's projects), 'editor' (a CKAN user
# allowed to edit), 'author'. With ``object_type='user'`` the ``object_id`` is
# a CKAN ``user.id``.
#
# Single-valued foreign keys (a project's main organisation, an event's
# project, a resource's category) are NOT here -- they are indexed native
# columns, because a join table for a scalar buys nothing.
c4w_relation_table = Table(
    'c4w_relation', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('subject_type', types.UnicodeText, nullable=False),
    Column('subject_id', types.UnicodeText, nullable=False),
    Column('predicate', types.UnicodeText, nullable=False),
    Column('object_type', types.UnicodeText, nullable=False),
    Column('object_id', types.UnicodeText, nullable=False),
    Column('sort_order', types.Integer, default=0),
    Index('ix_c4w_relation_subject', 'subject_type', 'subject_id', 'predicate'),
    # The reverse read: "which projects belong to this organisation?", and
    # "which projects may this user edit?".
    Index('ix_c4w_relation_object', 'object_type', 'object_id', 'predicate'),
    UniqueConstraint('subject_type', 'subject_id', 'predicate',
                     'object_type', 'object_id', name='uq_c4w_relation'),
)


# --------------------------------------------------------------------------- #
# Domain tables
# --------------------------------------------------------------------------- #

c4w_project_table = Table(
    'c4w_project', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    # The Django primary key. Carries the 301 from /project/<int> and gives
    # the importer its idempotency key.
    Column('legacy_id', types.Integer),
    Column('slug', types.UnicodeText, nullable=False),
    Column('name', types.UnicodeText, nullable=False),
    Column('url', types.UnicodeText),
    Column('description', types.UnicodeText),
    Column('aim', types.UnicodeText),
    Column('cs_aspects', types.UnicodeText),
    Column('status', types.UnicodeText),
    Column('difficulty_level', types.UnicodeText),
    Column('data_url', types.UnicodeText),
    Column('locality', types.UnicodeText),
    Column('start_date', types.Date),
    Column('end_date', types.Date),
    Column('author', types.UnicodeText),
    Column('author_email', types.UnicodeText),
    Column('main_organisation_id', types.UnicodeText),
    Column('funding_programme', types.UnicodeText),
    Column('image1_url', types.UnicodeText),
    Column('image1_credit', types.UnicodeText),
    Column('image2_url', types.UnicodeText),
    Column('image2_credit', types.UnicodeText),
    Column('image3_url', types.UnicodeText),
    Column('image3_credit', types.UnicodeText),
    Column('approved', types.Boolean, default=False),
    Column('moderated', types.Boolean, default=False),
    Column('hidden', types.Boolean, default=False),
    Column('featured', types.Boolean, default=False),
    Column('completeness_score', types.Integer, nullable=False, default=0, server_default='0'),
    Column('total_accesses', types.Integer, default=0),
    # Imported for fidelity and ordering parity, but frozen: the like button
    # is out of scope, so nothing increments these after the migration.
    Column('total_likes', types.Integer, default=0),
    Column('total_followers', types.Integer, default=0),
    Column('created_by', types.UnicodeText),
    # A MultiPolygon as GeoJSON. Native so it survives a round trip, but
    # deferred in every listing query -- it is served by /project/<slug>/geojson
    # and never embedded in a list page.
    Column('geom_geojson', types.UnicodeText),
    # Plain-text haystack: the long-form fields with their markup and
    # entities resolved, plus every vocabulary label. See logic/query.py.
    Column('search_text', types.UnicodeText),
    Column('extras', types.UnicodeText, default=u'{}'),
    Column('created', types.DateTime, default=_utcnow),
    Column('modified', types.DateTime, default=_utcnow),
    Index('ix_c4w_project_legacy', 'legacy_id', unique=True),
    Index('ix_c4w_project_slug', 'slug', unique=True),
    Index('ix_c4w_project_status', 'status'),
    Index('ix_c4w_project_difficulty', 'difficulty_level'),
    Index('ix_c4w_project_main_org', 'main_organisation_id'),
    Index('ix_c4w_project_created_by', 'created_by'),
    Index('ix_c4w_project_featured', 'featured'),
    Index('ix_c4w_project_accesses', 'total_accesses'),
    Index('ix_c4w_project_created', 'created'),
    # The hot path: the public listing, newest first.
    Index('ix_c4w_project_public_modified', 'approved', 'hidden', 'modified'),
)

c4w_organisation_table = Table(
    'c4w_organisation', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('legacy_id', types.Integer),
    Column('slug', types.UnicodeText, nullable=False),
    Column('name', types.UnicodeText, nullable=False),
    Column('url', types.UnicodeText),
    Column('description', types.UnicodeText),
    Column('org_type', types.UnicodeText),
    Column('logo_url', types.UnicodeText),
    Column('logo_credit', types.UnicodeText),
    Column('contact_point', types.UnicodeText),
    Column('contact_point_email', types.UnicodeText),
    Column('latitude', types.Numeric(9, 6)),
    Column('longitude', types.Numeric(9, 6)),
    Column('country', types.UnicodeText),
    # Organisations were never moderated in Django; keep that default.
    Column('approved', types.Boolean, default=True),
    Column('hidden', types.Boolean, default=False, server_default=sa.false(),
           nullable=False),
    Column('ecsa_member', types.Boolean, default=False),
    # Optional link to a CKAN organization. Deliberately NOT a real foreign
    # key: a hard FK would make deleting a CKAN organization fail or cascade
    # into this row. The action re-checks it with organization_show and
    # degrades to None when the target is gone.
    Column('ckan_org_id', types.UnicodeText),
    # Plain-text haystack: the long-form fields with their markup and
    # entities resolved, plus every vocabulary label. See logic/query.py.
    Column('search_text', types.UnicodeText),
    Column('created_by', types.UnicodeText),
    Column('extras', types.UnicodeText, default=u'{}'),
    Column('created', types.DateTime, default=_utcnow),
    Column('modified', types.DateTime, default=_utcnow),
    Index('ix_c4w_organisation_legacy', 'legacy_id', unique=True),
    Index('ix_c4w_organisation_slug', 'slug', unique=True),
    Index('ix_c4w_organisation_type', 'org_type'),
    Index('ix_c4w_organisation_country', 'country'),
    Index('ix_c4w_organisation_ckan_org', 'ckan_org_id'),
    Index('ix_c4w_organisation_public', 'approved', 'modified'),
)

# The DCMI category tree used by the resource library.
#
# A table rather than a term_link vocabulary because the filter is a
# two-level dependent select, and because ``path`` ("Text : Report") turns
# "everything under Text" into one indexed LIKE instead of a recursive walk.
c4w_category_table = Table(
    'c4w_category', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('legacy_id', types.Integer),
    Column('text', types.UnicodeText, nullable=False),
    Column('parent_id', types.UnicodeText),
    Column('path', types.UnicodeText),
    Column('depth', types.Integer, default=0),
    Column('sort_order', types.Integer, default=0),
    Index('ix_c4w_category_legacy', 'legacy_id', unique=True),
    Index('ix_c4w_category_parent', 'parent_id'),
    Index('ix_c4w_category_path', 'path'),
)

c4w_resource_table = Table(
    'c4w_resource', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('legacy_id', types.Integer),
    Column('slug', types.UnicodeText, nullable=False),
    Column('name', types.UnicodeText, nullable=False),
    Column('url', types.UnicodeText),
    Column('abstract', types.UnicodeText),
    Column('cs_aspects', types.UnicodeText),
    Column('category_id', types.UnicodeText),
    Column('publisher', types.UnicodeText),
    # Django stores the publication year as an integer, not a date.
    Column('date_published', types.Integer),
    Column('doi', types.UnicodeText),
    Column('license', types.UnicodeText),
    Column('in_language', types.UnicodeText),
    # Training resources share this table but get their own public surface at
    # /training_resources, so this flag is a route selector, not just a facet.
    Column('is_training_resource', types.Boolean, default=False),
    Column('time_required', types.Float),
    Column('conditions_of_access', types.UnicodeText),
    # Plain-text haystack: the long-form fields with their markup and
    # entities resolved, plus every vocabulary label. See logic/query.py.
    Column('search_text', types.UnicodeText),
    Column('image1_url', types.UnicodeText),
    Column('image1_credit', types.UnicodeText),
    Column('image2_url', types.UnicodeText),
    Column('image2_credit', types.UnicodeText),
    Column('approved', types.Boolean, default=False),
    Column('moderated', types.Boolean, default=False),
    Column('hidden', types.Boolean, default=False),
    Column('featured', types.Boolean, default=False),
    Column('created_by', types.UnicodeText),
    Column('extras', types.UnicodeText, default=u'{}'),
    Column('created', types.DateTime, default=_utcnow),
    Column('modified', types.DateTime, default=_utcnow),
    Index('ix_c4w_resource_legacy', 'legacy_id', unique=True),
    Index('ix_c4w_resource_slug', 'slug', unique=True),
    Index('ix_c4w_resource_category', 'category_id'),
    Index('ix_c4w_resource_language', 'in_language'),
    Index('ix_c4w_resource_training', 'is_training_resource'),
    Index('ix_c4w_resource_featured', 'featured'),
    Index('ix_c4w_resource_created', 'created'),
    # The hot path splits by surface, so the flag leads the index.
    Index('ix_c4w_resource_public_modified',
          'is_training_resource', 'approved', 'hidden', 'modified'),
)

c4w_platform_table = Table(
    'c4w_platform', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('legacy_id', types.Integer),
    Column('slug', types.UnicodeText, nullable=False),
    Column('name', types.UnicodeText, nullable=False),
    Column('url', types.UnicodeText),
    Column('description', types.UnicodeText),
    Column('geographic_extent', types.UnicodeText),
    Column('locality', types.UnicodeText),
    Column('contact_point', types.UnicodeText),
    Column('contact_point_email', types.UnicodeText),
    Column('logo_url', types.UnicodeText),
    Column('logo_credit', types.UnicodeText),
    Column('profile_image_url', types.UnicodeText),
    Column('profile_image_credit', types.UnicodeText),
    # Plain-text haystack: the long-form fields with their markup and
    # entities resolved, plus every vocabulary label. See logic/query.py.
    Column('search_text', types.UnicodeText),
    Column('approved', types.Boolean, default=True),
    Column('hidden', types.Boolean, default=False, server_default=sa.false(),
           nullable=False),
    Column('created_by', types.UnicodeText),
    Column('extras', types.UnicodeText, default=u'{}'),
    Column('created', types.DateTime, default=_utcnow),
    Column('modified', types.DateTime, default=_utcnow),
    Index('ix_c4w_platform_legacy', 'legacy_id', unique=True),
    Index('ix_c4w_platform_slug', 'slug', unique=True),
    Index('ix_c4w_platform_extent', 'geographic_extent'),
    Index('ix_c4w_platform_public', 'approved', 'modified'),
)

c4w_event_table = Table(
    'c4w_event', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('legacy_id', types.Integer),
    Column('slug', types.UnicodeText, nullable=False),
    Column('hidden', types.Boolean, default=False, server_default=sa.false(),
           nullable=False),
    Column('title', types.UnicodeText, nullable=False),
    Column('description', types.UnicodeText),
    Column('place', types.UnicodeText),
    # Free text in Django, not an ISO code. Preserved as typed; the ISO code
    # for faceting, when derivable, goes to c4w_term_link.
    Column('country', types.UnicodeText),
    Column('start_date', types.DateTime),
    Column('end_date', types.DateTime),
    Column('hour', types.Time),
    Column('timezone', types.UnicodeText),
    Column('language', types.UnicodeText),
    Column('url', types.UnicodeText),
    Column('featured', types.Boolean, default=False),
    Column('event_type', types.UnicodeText),
    Column('latitude', types.Numeric(9, 6)),
    Column('longitude', types.Numeric(9, 6)),
    Column('project_id', types.UnicodeText),
    Column('main_organisation_id', types.UnicodeText),
    # Plain-text haystack: the long-form fields with their markup and
    # entities resolved, plus every vocabulary label. See logic/query.py.
    Column('search_text', types.UnicodeText),
    Column('approved', types.Boolean, default=False),
    Column('created_by', types.UnicodeText),
    Column('extras', types.UnicodeText, default=u'{}'),
    Column('created', types.DateTime, default=_utcnow),
    Column('modified', types.DateTime, default=_utcnow),
    Index('ix_c4w_event_legacy', 'legacy_id', unique=True),
    Index('ix_c4w_event_slug', 'slug', unique=True),
    Index('ix_c4w_event_project', 'project_id'),
    Index('ix_c4w_event_main_org', 'main_organisation_id'),
    Index('ix_c4w_event_type', 'event_type'),
    # Events list chronologically, upcoming first, so date leads.
    Index('ix_c4w_event_public_start', 'approved', 'start_date'),
)

c4w_post_table = Table(
    'c4w_post', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('legacy_id', types.Integer),
    Column('slug', types.UnicodeText, nullable=False),
    Column('hidden', types.Boolean, default=False, server_default=sa.false(),
           nullable=False),
    Column('title', types.UnicodeText, nullable=False),
    Column('content', types.UnicodeText),
    Column('excerpt', types.UnicodeText),
    Column('image_url', types.UnicodeText),
    Column('author_id', types.UnicodeText),
    Column('created_on', types.DateTime),
    Column('updated_on', types.DateTime),
    Column('sticky', types.Boolean, default=False),
    # Plain-text haystack: the long-form fields with their markup and
    # entities resolved, plus every vocabulary label. See logic/query.py.
    Column('search_text', types.UnicodeText),
    # Django stores 0/1; a readable string keeps ad-hoc SQL honest.
    Column('status', types.UnicodeText, default=u'draft'),
    Column('extras', types.UnicodeText, default=u'{}'),
    Column('created', types.DateTime, default=_utcnow),
    Column('modified', types.DateTime, default=_utcnow),
    Index('ix_c4w_post_legacy', 'legacy_id', unique=True),
    Index('ix_c4w_post_slug', 'slug', unique=True),
    Index('ix_c4w_post_author', 'author_id'),
    Index('ix_c4w_post_public', 'status', 'sticky', 'created_on'),
)

# Legacy media path -> uploaded URL.
#
# Two jobs: it makes the image importer idempotent (a re-run finds the row and
# skips the upload), and it backs the /citizens4water/media/<path> redirect so
# every external link to an old image keeps resolving after the cutover.
c4w_media_map_table = Table(
    'c4w_media_map', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('legacy_path', types.UnicodeText, nullable=False),
    Column('new_url', types.UnicodeText),
    Column('sha256', types.UnicodeText),
    Column('imported_at', types.DateTime, default=_utcnow),
    Index('ix_c4w_media_map_path', 'legacy_path', unique=True),
)


# --------------------------------------------------------------------------- #
# Uploaded datasets and their dashboards
# --------------------------------------------------------------------------- #

# One uploaded table of measurements. The raw file(s) live in the object
# store (c4w_dataset_file); the dashboard reads a precomputed bundle
# (c4w_dashboard_bundle). The metadata columns follow the same rule as every
# other table here -- native when filtered, ordered or written back by the
# pipeline, extras otherwise -- and are named so they map onto the fields of
# schemingdcat's unesco/dataset.yaml without a translation table.
c4w_dataset_table = Table(
    'c4w_dataset', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    # Never populated: kept so _common.get_by_reference works unchanged.
    Column('legacy_id', types.Integer),
    Column('slug', types.UnicodeText, nullable=False),
    Column('title', types.UnicodeText, nullable=False),
    Column('description', types.UnicodeText),
    Column('layout', types.UnicodeText),
    Column('grain', types.UnicodeText),
    Column('language', types.UnicodeText),
    Column('license_id', types.UnicodeText),
    Column('frequency', types.UnicodeText),
    Column('temporal_start', types.Date),
    Column('temporal_end', types.Date),
    Column('bbox_west', types.Numeric(9, 6)),
    Column('bbox_south', types.Numeric(9, 6)),
    Column('bbox_east', types.Numeric(9, 6)),
    Column('bbox_north', types.Numeric(9, 6)),
    Column('contact_name', types.UnicodeText),
    Column('contact_email', types.UnicodeText),
    Column('author', types.UnicodeText),
    Column('author_email', types.UnicodeText),
    Column('publisher', types.UnicodeText),
    Column('organisation_id', types.UnicodeText),
    Column('project_id', types.UnicodeText),
    Column('source_url', types.UnicodeText),
    Column('doi', types.UnicodeText),
    Column('citation', types.UnicodeText),
    Column('provenance', types.UnicodeText),
    # Pipeline state. See constants.PROCESSING_STATUSES.
    Column('processing_status', types.UnicodeText, default=u'draft'),
    Column('processing_error', types.UnicodeText),
    Column('processed_at', types.DateTime),
    # The bundle generation the dashboard serves. Bumped only when a run
    # succeeds, so a failed re-run leaves the previous dashboard in place.
    Column('bundle_generation', types.Integer, default=0),
    Column('record_count', types.Integer),
    Column('measurement_count', types.BigInteger),
    Column('mapped_site_count', types.Integer),
    Column('site_count', types.Integer),
    Column('parameter_count', types.Integer),
    # The column-mapping spec, JSON. Owner-only in the dictized row.
    Column('mapping_json', types.UnicodeText),
    Column('wizard_step', types.Integer, default=1),
    Column('submitted_at', types.DateTime),
    Column('approved', types.Boolean, default=False),
    Column('moderated', types.Boolean, default=False),
    Column('hidden', types.Boolean, default=False),
    Column('featured', types.Boolean, default=False),
    Column('total_accesses', types.Integer, default=0),
    Column('total_downloads', types.Integer, default=0),
    Column('created_by', types.UnicodeText),
    Column('search_text', types.UnicodeText),
    Column('extras', types.UnicodeText, default=u'{}'),
    Column('created', types.DateTime, default=_utcnow),
    Column('modified', types.DateTime, default=_utcnow),
    Index('ix_c4w_dataset_legacy', 'legacy_id', unique=True),
    Index('ix_c4w_dataset_slug', 'slug', unique=True),
    Index('ix_c4w_dataset_created_by', 'created_by'),
    Index('ix_c4w_dataset_organisation', 'organisation_id'),
    Index('ix_c4w_dataset_project', 'project_id'),
    Index('ix_c4w_dataset_status', 'processing_status'),
    Index('ix_c4w_dataset_grain', 'grain'),
    Index('ix_c4w_dataset_featured', 'featured'),
    Index('ix_c4w_dataset_created', 'created'),
    Index('ix_c4w_dataset_public_modified', 'approved', 'hidden', 'modified'),
)

# Additional projects that contributed observations to a shared dataset.
c4w_dataset_project_link = Table(
    'c4w_dataset_project_link', metadata,
    Column('project_id', types.UnicodeText, sa.ForeignKey('c4w_project.id', ondelete='CASCADE'), primary_key=True),
    Column('dataset_id', types.UnicodeText, sa.ForeignKey('c4w_dataset.id', ondelete='CASCADE'), primary_key=True),
)


# A file in the object store belonging to a dataset: the measurement table(s)
# the pipeline reads (kind='data') or a protocol / field sheet
# (kind='attachment'). ``sniff_json`` caches what the sniffer learned from
# the first 256 KB so the mapping page never re-reads the blob.
c4w_dataset_file_table = Table(
    'c4w_dataset_file', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('dataset_id', types.UnicodeText, nullable=False),
    Column('kind', types.UnicodeText, nullable=False, default=u'data'),
    Column('original_name', types.UnicodeText),
    Column('stored_name', types.UnicodeText),
    Column('url', types.UnicodeText),
    Column('content_type', types.UnicodeText),
    Column('size_bytes', types.BigInteger),
    Column('sha256', types.UnicodeText),
    Column('format', types.UnicodeText),
    Column('encoding', types.UnicodeText),
    Column('delimiter', types.UnicodeText),
    Column('quotechar', types.UnicodeText),
    Column('has_header', types.Boolean),
    Column('row_estimate', types.Integer),
    Column('sniff_json', types.UnicodeText),
    Column('sort_order', types.Integer, default=0),
    Column('uploaded_by', types.UnicodeText),
    Column('created', types.DateTime, default=_utcnow),
    Index('ix_c4w_dataset_file_dataset', 'dataset_id', 'kind', 'created'),
    Index('ix_c4w_dataset_file_sha', 'sha256'),
)

# The precomputed dashboard bundle, one row per file, gzip-compressed.
#
# Stored in the database rather than the object store so the route that
# serves it is same-origin (no CORS configuration on the bucket), is
# visibility-checked like every other read, and is deleted with the dataset.
# ``generation`` lets a re-run write a complete new bundle before the
# dataset row is flipped to it, so a reader never sees a half-written one.
c4w_dashboard_bundle_table = Table(
    'c4w_dashboard_bundle', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('dataset_id', types.UnicodeText, nullable=False),
    Column('generation', types.Integer, nullable=False, default=1),
    Column('name', types.UnicodeText, nullable=False),
    Column('content_type', types.UnicodeText, default=u'application/json'),
    Column('etag', types.UnicodeText),
    Column('raw_size', types.Integer),
    Column('gz_size', types.Integer),
    Column('body', types.LargeBinary),
    Column('created', types.DateTime, default=_utcnow),
    Index('ix_c4w_dashboard_bundle_dataset', 'dataset_id', 'generation'),
    UniqueConstraint('dataset_id', 'generation', 'name',
                     name='uq_c4w_dashboard_bundle'),
)

# One compact coverage index per parameter of a completed dataset generation.
# Distinct metadata and compressed year/country slices keep catalogue reads small.
c4w_explore_index = Table(
    'c4w_explore_index', metadata,
    Column('dataset_id', types.UnicodeText, sa.ForeignKey('c4w_dataset.id', ondelete='CASCADE'), primary_key=True),
    Column('generation', types.Integer, primary_key=True),
    Column('series', types.Integer, primary_key=True),
    Column('parameter', types.UnicodeText, nullable=False),
    Column('summary', types.UnicodeText, nullable=False),
    Column('slices', types.LargeBinary, nullable=False),
)


# The portal-side profile of a CKAN user who registered through the C4W
# forms. The CKAN ``user`` row holds the credentials; this holds what the
# registration form asked beyond them, the e-mail verification state and,
# for a project manager, the pending organisation request and its decision.
#
# ``verification_token_hash`` is the sha256 of the token that was e-mailed,
# never the token itself: a database read must not be enough to activate an
# account.
c4w_user_profile_table = Table(
    'c4w_user_profile', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('user_id', types.UnicodeText, nullable=False),
    Column('profile_type', types.UnicodeText, nullable=False,
           default=u'citizen'),
    Column('country', types.UnicodeText),
    Column('organisation_text', types.UnicodeText),
    Column('given_name', types.UnicodeText),
    Column('surname', types.UnicodeText),
    Column('profile_visible', types.Boolean, default=False),
    Column('registration_details', types.UnicodeText),
    Column('registration_next', types.UnicodeText),
    Column('terms_accepted_at', types.DateTime),
    Column('email_verified', types.Boolean, default=False),
    Column('verification_token_hash', types.UnicodeText),
    Column('token_created', types.DateTime),
    Column('verified_at', types.DateTime),
    Column('verification_attempted_at', types.DateTime),
    Column('verification_delivery', types.UnicodeText),
    Column('verified_by', types.UnicodeText),
    Column('verification_reason', types.UnicodeText),
    Column('verification_evidence', types.UnicodeText),
    Column('org_choice', types.UnicodeText),
    Column('ckan_org_id', types.UnicodeText),
    Column('org_name_requested', types.UnicodeText),
    Column('org_type', types.UnicodeText),
    Column('org_url', types.UnicodeText),
    Column('job_title', types.UnicodeText),
    Column('c4w_organisation_id', types.UnicodeText),
    Column('manager_decision', types.UnicodeText),
    Column('manager_reviewed_by', types.UnicodeText),
    Column('manager_reviewed_at', types.DateTime),
    Column('manager_note', types.UnicodeText),
    Column('created', types.DateTime, default=_utcnow),
    Column('modified', types.DateTime, default=_utcnow),
    Index('ix_c4w_user_profile_user', 'user_id', unique=True),
    Index('ix_c4w_user_profile_token', 'verification_token_hash'),
    Index('ix_c4w_user_profile_queue', 'profile_type', 'email_verified',
          'manager_decision'),
)


c4w_project_revision_table = Table(
    'c4w_project_revision', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('project_id', types.UnicodeText, nullable=False, unique=True),
    Column('payload', types.UnicodeText, nullable=False, default=u'{}'),
    Column('status', types.UnicodeText, nullable=False, default=u'draft'),
    Column('wizard_step', types.Integer, default=1),
    Column('version', types.Integer, nullable=False, default=1),
    Column('created_by', types.UnicodeText, nullable=False),
    Column('submitted_at', types.DateTime),
    Column('submitted_by', types.UnicodeText),
    Column('modified_by', types.UnicodeText),
    Column('notification_status', types.UnicodeText),
    Column('reviewed_at', types.DateTime),
    Column('reviewed_by', types.UnicodeText),
    Column('review_note', types.UnicodeText),
    Column('modified', types.DateTime, default=_utcnow),
    Index('ix_c4w_project_revision_queue', 'status', 'submitted_at'),
)


c4w_content_revision_table = Table(
    'c4w_content_revision', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('entity_type', types.UnicodeText, nullable=False),
    Column('entity_id', types.UnicodeText, nullable=False),
    Column('payload', types.UnicodeText, nullable=False, default=u'{}'),
    Column('status', types.UnicodeText, nullable=False, default=u'draft'),
    Column('version', types.Integer, nullable=False, default=1),
    Column('created_by', types.UnicodeText, nullable=False),
    Column('submitted_at', types.DateTime),
    Column('submitted_by', types.UnicodeText),
    Column('modified_by', types.UnicodeText),
    Column('notification_status', types.UnicodeText),
    Column('reviewed_at', types.DateTime),
    Column('reviewed_by', types.UnicodeText),
    Column('review_note', types.UnicodeText),
    Column('modified', types.DateTime, default=_utcnow),
    UniqueConstraint('entity_type', 'entity_id', name='uq_c4w_content_revision'),
    Index('ix_c4w_content_revision_queue', 'status', 'submitted_at'),
)


# A person asking to manage a project they did not create -- typically one
# imported from the UNESCO list with no owner. Approval adds an ``editor``
# relation; the request row stays as the audit trail. ``history`` is a JSON
# list of {at, by, action, note}.
c4w_project_claim_table = Table(
    'c4w_project_claim', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('project_id', types.UnicodeText, nullable=False),
    Column('user_id', types.UnicodeText, nullable=False),
    Column('working_copy', types.UnicodeText),
    Column('draft_version', types.Integer, default=0),
    Column('role_in_project', types.UnicodeText),
    Column('organisation', types.UnicodeText),
    Column('contact_email', types.UnicodeText),
    Column('reason', types.UnicodeText, nullable=False),
    Column('evidence_url', types.UnicodeText),
    Column('status', types.UnicodeText, nullable=False, default=u'pending'),
    Column('rejection_reason', types.UnicodeText),
    Column('reviewed_by', types.UnicodeText),
    Column('reviewed_at', types.DateTime),
    Column('history', types.UnicodeText, nullable=False, default=u'[]'),
    Column('created', types.DateTime, nullable=False, default=_utcnow),
    Index('ix_c4w_project_claim_queue', 'status', 'created'),
    Index('ix_c4w_project_claim_project', 'project_id', 'user_id'),
)


c4w_review_mail_table = Table(
    'c4w_review_mail', metadata,
    Column('event_key', types.UnicodeText, primary_key=True),
    Column('subject', types.UnicodeText, nullable=False),
    Column('body', types.UnicodeText, nullable=False),
    Column('deliveries', types.UnicodeText, nullable=False, default='{}'),
    Column('complete', types.Boolean, nullable=False, default=False),
)

c4w_account_reviewer_table = Table(
    'c4w_account_reviewer', metadata,
    Column('user_id', types.UnicodeText, primary_key=True),
    Column('created', types.DateTime, nullable=False, default=_utcnow),
)


c4w_portal_admin_table = Table(
    'c4w_portal_admin', metadata,
    Column('user_id', types.UnicodeText, primary_key=True),
    Column('granted_by', types.UnicodeText, nullable=False),
    Column('created', types.DateTime, nullable=False, default=_utcnow),
)

# Durable audit and cleanup outbox. It contains no deleted content or passwords.
c4w_deletion_table = Table(
    'c4w_deletion', metadata,
    Column('id', types.UnicodeText, primary_key=True, default=make_uuid),
    Column('entity_type', types.UnicodeText, nullable=False),
    Column('entity_id', types.UnicodeText, nullable=False),
    Column('legacy_id', types.Integer),
    Column('slug', types.UnicodeText, nullable=False),
    Column('deleted_by', types.UnicodeText, nullable=False),
    Column('created', types.DateTime, nullable=False, default=_utcnow),
    Column('pending_files', types.UnicodeText, nullable=False, default='[]'),
    UniqueConstraint('entity_type', 'entity_id', name='uq_c4w_deletion_entity'),
)

_ALL_TABLES = [
    c4w_review_mail_table,
    c4w_portal_admin_table,
    c4w_account_reviewer_table,
    c4w_project_claim_table,
    c4w_deletion_table,
    c4w_content_revision_table,
    c4w_project_revision_table,
    c4w_term_link_table,
    c4w_relation_table,
    c4w_category_table,
    c4w_organisation_table,
    c4w_project_table,
    c4w_resource_table,
    c4w_platform_table,
    c4w_event_table,
    c4w_post_table,
    c4w_media_map_table,
    c4w_dataset_table,
    c4w_dataset_project_link,
    c4w_dataset_file_table,
    c4w_dashboard_bundle_table,
    c4w_explore_index,
    c4w_user_profile_table,
]


# --------------------------------------------------------------------------- #
# Domain objects
# --------------------------------------------------------------------------- #

class C4wTermLink(DomainObject):
    pass


class C4wRelation(DomainObject):
    pass


class C4wCategory(DomainObject):
    pass


class C4wOrganisation(DomainObject):
    pass


class C4wProject(DomainObject):
    pass


class C4wResource(DomainObject):
    pass


class C4wPlatform(DomainObject):
    pass


class C4wEvent(DomainObject):
    pass


class C4wPost(DomainObject):
    pass


class C4wMediaMap(DomainObject):
    pass


class C4wDataset(DomainObject):
    pass


class C4wDatasetFile(DomainObject):
    pass


class C4wDashboardBundle(DomainObject):
    pass


class C4wUserProfile(DomainObject):
    pass


class C4wProjectRevision(DomainObject):
    pass


class C4wContentRevision(DomainObject):
    pass


class C4wReviewMail(DomainObject):
    pass


class C4wAccountReviewer(DomainObject):
    pass


class C4wPortalAdmin(DomainObject):
    pass


class C4wProjectClaim(DomainObject):
    pass


class C4wDeletion(DomainObject):
    pass


# Entity type name -> mapped class. The single place that resolves the
# ``<entity>`` path segment of the moderation routes to a table, so no other
# module needs its own if-chain.
ENTITY_CLASSES = {
    'project': C4wProject,
    'organisation': C4wOrganisation,
    'resource': C4wResource,
    'platform': C4wPlatform,
    'event': C4wEvent,
    'post': C4wPost,
    'dataset': C4wDataset,
}


_mapped = False


def _ensure_mappers():
    """Wire the classic mappers exactly once."""
    global _mapped
    if _mapped:
        return
    mapper(C4wTermLink, c4w_term_link_table)
    mapper(C4wRelation, c4w_relation_table)
    mapper(C4wCategory, c4w_category_table)
    mapper(C4wOrganisation, c4w_organisation_table)
    mapper(C4wProject, c4w_project_table)
    mapper(C4wResource, c4w_resource_table)
    mapper(C4wPlatform, c4w_platform_table)
    mapper(C4wEvent, c4w_event_table)
    mapper(C4wPost, c4w_post_table)
    mapper(C4wMediaMap, c4w_media_map_table)
    mapper(C4wDataset, c4w_dataset_table)
    mapper(C4wDatasetFile, c4w_dataset_file_table)
    mapper(C4wDashboardBundle, c4w_dashboard_bundle_table)
    mapper(C4wUserProfile, c4w_user_profile_table)
    mapper(C4wProjectRevision, c4w_project_revision_table)
    mapper(C4wContentRevision, c4w_content_revision_table)
    mapper(C4wReviewMail, c4w_review_mail_table)
    mapper(C4wAccountReviewer, c4w_account_reviewer_table)
    mapper(C4wPortalAdmin, c4w_portal_admin_table)
    mapper(C4wProjectClaim, c4w_project_claim_table)
    mapper(C4wDeletion, c4w_deletion_table)
    _mapped = True
    from ckanext.c4w.logic.integrity import install
    install()


def ensure_mappers():
    """Public wrapper for modules that build ORM queries directly."""
    _ensure_mappers()


# --------------------------------------------------------------------------- #
# Schema bootstrap
# --------------------------------------------------------------------------- #
#
# SECURITY: every identifier below is a HARD-CODED constant. ALTER TABLE
# statements are NEVER built from user-supplied names, so there is no
# SQL-injection surface here.
#
# This list is EMPTY on purpose in the first release: every column is created
# by ``create_all``. It is the place to register any column added AFTER a
# table has shipped, so deployments that already have the old table self-heal
# on startup instead of needing a migration.
#
# Tuples are (table_name, column_name, column_sql_type).
_AUTO_HEAL_COLUMNS = [
    ('c4w_user_profile', 'verification_attempted_at', 'TIMESTAMP'),
    ('c4w_user_profile', 'verification_delivery', 'TEXT'),
    ('c4w_user_profile', 'verified_by', 'TEXT'),
    ('c4w_user_profile', 'verification_reason', 'TEXT'),
    ('c4w_user_profile', 'verification_evidence', 'TEXT'),
    ('c4w_dataset', 'measurement_count', 'BIGINT'),
    ('c4w_dataset', 'mapped_site_count', 'INTEGER'),
    ('c4w_project_claim', 'working_copy', 'TEXT'),
    ('c4w_project_claim', 'draft_version', 'INTEGER DEFAULT 0'),
    ('c4w_project', 'completeness_score', 'INTEGER NOT NULL DEFAULT 0'),
    *[(table, column, 'TEXT') for table in ('c4w_project_revision', 'c4w_content_revision')
      for column in ('submitted_by', 'modified_by', 'notification_status')],
    ('c4w_organisation', 'hidden', 'BOOLEAN NOT NULL DEFAULT FALSE'),
    ('c4w_event', 'hidden', 'BOOLEAN NOT NULL DEFAULT FALSE'),
    ('c4w_post', 'hidden', 'BOOLEAN NOT NULL DEFAULT FALSE'),
    ('c4w_platform', 'hidden', 'BOOLEAN NOT NULL DEFAULT FALSE'),
    ('c4w_user_profile', 'registration_details', 'TEXT'),
    ('c4w_user_profile', 'registration_next', 'TEXT'),
    ('c4w_user_profile', 'given_name', 'TEXT'),
    ('c4w_user_profile', 'surname', 'TEXT'),
    ('c4w_user_profile', 'profile_visible', 'BOOLEAN DEFAULT FALSE'),
]

# Columns never returned by a listing, however large they are. search_text is
# a haystack for the database, not content for a reader.
_NEVER_DICTIZED = frozenset(('search_text',))


def _ensure_columns(engine):
    """Add missing whitelisted columns via ALTER TABLE."""
    if not _AUTO_HEAL_COLUMNS:
        return
    inspector = sa.inspect(engine)
    existing_tables = set(inspector.get_table_names())
    for table_name, column_name, column_type in _AUTO_HEAL_COLUMNS:
        if table_name not in existing_tables:
            # create_all will build the whole table; nothing to alter.
            continue
        existing = {c['name'] for c in inspector.get_columns(table_name)}
        if column_name in existing:
            continue
        alter_sql = 'ALTER TABLE {t} ADD COLUMN {c} {ty}'.format(
            t=table_name, c=column_name, ty=column_type)
        try:
            with engine.begin() as conn:
                conn.execute(sa.text(alter_sql))
            log.info("ckanext-c4w: added missing column %s.%s",
                     table_name, column_name)
        except Exception:
            log.error("ckanext-c4w: could not auto-heal a table column")


def _ensure_indexes(engine):
    """Create any missing index on any of our tables.

    ``create_all`` only builds indexes when it first creates the owning table,
    so an index added after a table has shipped would never appear on an
    existing deployment. Walking every table means a new index heals wherever
    it is declared. Runs after ``_ensure_columns`` so the columns it spans
    already exist.
    """
    for table in _ALL_TABLES:
        for index in table.indexes:
            try:
                index.create(bind=engine, checkfirst=True)
            except Exception:
                log.error("ckanext-c4w: could not auto-heal a table index")


def ensure_tables():
    """Create the plugin tables if absent and wire the mappers. Idempotent."""
    from ckan.model import meta

    engine = meta.engine
    _ensure_mappers()
    metadata.create_all(bind=engine, tables=_ALL_TABLES, checkfirst=True)
    _ensure_columns(engine)
    _ensure_indexes(engine)


# --------------------------------------------------------------------------- #
# Slugs
# --------------------------------------------------------------------------- #
#
# slugify/normalise_term live in the CKAN-free text module so the importer's
# mapping layer can apply exactly the same rules without importing CKAN. They
# are re-exported here because callers reach for them alongside the models.

_IS_SLUG_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')


def unique_slug(model_cls, base, exclude_id=None):
    """Return ``base`` or the first free ``base-2``, ``base-3``, ... variant.

    A slug is assigned once and then persisted: renaming an entity does NOT
    move its URL, because a moved URL breaks every inbound link for what is
    usually a cosmetic edit.

    A value that is ALREADY a valid slug is taken as given, length and all.
    blog_post carries its own slug -- the address the site published -- and
    the longest is 146 characters; re-slugifying truncated it at 90, mid-word,
    and 404'd a URL that still returns 200 today.
    """
    _ensure_mappers()
    if not (base and _IS_SLUG_RE.match(u'%s' % base)):
        base = slugify(base)
    base = base or u'item'
    # The global explorer owns this static path beside the public dataset slugs.
    suffix = 2 if model_cls is C4wDataset and base == 'explore' else 1
    candidate = base if suffix == 1 else base + '-2'
    while True:
        query = Session.query(model_cls.id).filter(model_cls.slug == candidate)
        if exclude_id:
            query = query.filter(model_cls.id != exclude_id)
        if query.first() is None:
            return candidate
        suffix += 1
        candidate = u'%s-%d' % (base, suffix)


# --------------------------------------------------------------------------- #
# Dictization
# --------------------------------------------------------------------------- #

# Columns never exposed through a dictized row.
_PRIVATE_COLUMNS = frozenset()

# Real people's inboxes. The detail TEMPLATE already hides these from a
# logged-out visitor, but the action behind it is reachable through CKAN's
# public API, where the template's judgement never runs -- so the decision has
# to live here, on the data, and callers opt in.
CONTACT_COLUMNS = frozenset(('author_email', 'contact_point_email',
                             'contact_email'))

# Columns only the row's owner (or a reviewer) may read. The mapping spec
# names the uploader's raw column headers and the processing error may quote
# a line of the file; neither belongs in a public listing or the public API.
OWNER_ONLY_COLUMNS = frozenset(('mapping_json', 'processing_error'))


def _row_columns(obj, include_contact=False, include_private=False):
    """Native column values of a mapped row, as a plain dict."""
    table = sa.inspect(type(obj)).local_table
    out = {}
    for column in table.columns:
        if column.name in _PRIVATE_COLUMNS or column.name in _NEVER_DICTIZED:
            continue
        if column.name in CONTACT_COLUMNS and not include_contact:
            continue
        if column.name in OWNER_ONLY_COLUMNS and not include_private:
            continue
        value = getattr(obj, column.name, None)
        if isinstance(value, (datetime.datetime, datetime.date,
                              datetime.time)):
            value = value.isoformat()
        elif isinstance(value, decimal.Decimal):
            value = float(value)
        out[column.name] = value
    return out


def terms_for(entity_type, entity_ids):
    """Vocabulary terms for one or many entities.

    Returns ``{entity_id: {vocabulary: [term, ...]}}`` from a SINGLE query, so
    dictizing a page of 18 rows costs one round trip rather than eighteen.
    Terms keep their stored order (``sort_order``), which is what preserves
    the sequence the author typed their keywords in.
    """
    _ensure_mappers()
    if isinstance(entity_ids, str):
        entity_ids = [entity_ids]
    ids = [i for i in (entity_ids or []) if i]
    out = {i: {} for i in ids}
    if not ids:
        return out
    rows = (
        Session.query(C4wTermLink)
        .filter(C4wTermLink.entity_type == entity_type)
        .filter(C4wTermLink.entity_id.in_(ids))
        .order_by(C4wTermLink.vocabulary, C4wTermLink.sort_order,
                  C4wTermLink.term)
        .all()
    )
    for row in rows:
        out.setdefault(row.entity_id, {}).setdefault(
            row.vocabulary, []).append(row.term)
    return out


def term_labels_for(entity_type, entity_ids):
    """As ``terms_for`` but carrying the display label alongside the term."""
    _ensure_mappers()
    if isinstance(entity_ids, str):
        entity_ids = [entity_ids]
    ids = [i for i in (entity_ids or []) if i]
    out = {i: {} for i in ids}
    if not ids:
        return out
    rows = (
        Session.query(C4wTermLink)
        .filter(C4wTermLink.entity_type == entity_type)
        .filter(C4wTermLink.entity_id.in_(ids))
        .order_by(C4wTermLink.vocabulary, C4wTermLink.sort_order,
                  C4wTermLink.term)
        .all()
    )
    for row in rows:
        out.setdefault(row.entity_id, {}).setdefault(
            row.vocabulary, []).append(
                {'term': row.term, 'label': row.label or row.term})
    return out


def relations_for(subject_type, subject_ids):
    """Outgoing relations, as ``{subject_id: {predicate: [object_id, ...]}}``."""
    _ensure_mappers()
    if isinstance(subject_ids, str):
        subject_ids = [subject_ids]
    ids = [i for i in (subject_ids or []) if i]
    out = {i: {} for i in ids}
    if not ids:
        return out
    rows = (
        Session.query(C4wRelation)
        .filter(C4wRelation.subject_type == subject_type)
        .filter(C4wRelation.subject_id.in_(ids))
        .order_by(C4wRelation.predicate, C4wRelation.sort_order)
        .all()
    )
    for row in rows:
        out.setdefault(row.subject_id, {}).setdefault(
            row.predicate, []).append(row.object_id)
    return out


def entity_dictize(entity_type, obj, terms=None, relations=None,
                   include_contact=False, include_private=False):
    """Dictize one row: native columns + flattened extras + terms + relations.

    ``extras`` is merged at the TOP level, not nested, so a template reads
    ``project.target_group`` without knowing whether that field earned a
    column. Native columns win a name collision -- the column is the schema,
    the extras blob is the overflow.

    Pass ``terms``/``relations`` when dictizing a list, so the caller can
    fetch them once for the whole page instead of per row.

    ``include_contact`` is off by default: a listing never needs an address,
    and defaulting it on is how a page of 18 cards quietly becomes a mailing
    list for anyone who calls the API. ``include_private`` likewise gates the
    owner-only columns (see OWNER_ONLY_COLUMNS).
    """
    if obj is None:
        return None
    out = _row_columns(obj, include_contact=include_contact,
                       include_private=include_private)
    extras = load_extras(out.pop('extras', None))
    for key, value in extras.items():
        out.setdefault(key, value)
    if terms is None:
        terms = term_labels_for(entity_type, obj.id).get(obj.id, {})
    if relations is None:
        relations = relations_for(entity_type, obj.id).get(obj.id, {})
    # ``terms`` maps vocabulary -> [term slug]; ``term_labels`` keeps the label
    # alongside. The label column would otherwise be write-only: for a CLOSED
    # vocabulary a template can resolve the slug through constants.py, but for
    # an open one (keyword, funding_body, author) the stored label is the only
    # record of what the author actually typed -- and without it a country
    # renders as 'ca' where the sidebar two columns away says 'Canada'.
    out['term_labels'] = terms
    out['terms'] = {vocabulary: [t['term'] for t in items]
                    for vocabulary, items in terms.items()}
    out['relations'] = relations
    out['entity_type'] = entity_type
    return out


def list_dictize(entity_type, rows):
    """Dictize a page of rows with one terms query and one relations query."""
    rows = list(rows or [])
    ids = [r.id for r in rows]
    terms = term_labels_for(entity_type, ids)
    relations = relations_for(entity_type, ids)
    return [
        entity_dictize(entity_type, row,
                       terms=terms.get(row.id, {}),
                       relations=relations.get(row.id, {}))
        for row in rows
    ]
