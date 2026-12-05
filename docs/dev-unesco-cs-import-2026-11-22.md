# UNESCO citizen-science project list and project claims — DEV, 2026-11-22

On 2026-11-21 Koen Verbist sent a list of 300 water citizen-science projects
(`Global CS water resource management_69.0.xlsx`) to add to the portal. Most
rows are only partly filled in. He also asked that project managers be able to
request access to these entries, so they can edit them and add data sets.

## Import

```
# On a workstation: convert the sheet and look up the project websites.
uvx --with openpyxl --with Pillow --with babel \
    python scripts/enrich-cs-sheet.py SHEET.xlsx OUT/

# In the ckan pod: try it first, then run it.
ckan -c /srv/app/production.ini c4w import-sheet OUT/rows.json \
    --enriched OUT/enriched.json --media-root OUT/media --dry-run --report r.csv
ckan -c /srv/app/production.ini c4w import-sheet OUT/rows.json \
    --enriched OUT/enriched.json --media-root OUT/media --report r.csv
```

How the importer behaves:

- **Running it again is safe.** Each project carries `extras.import_key`, so a
  second run updates the same row. The slug is set on the first import and
  never changes after that.
- **People's changes are kept.** A project that someone has claimed, or edited
  after the import, is skipped.
- **Duplicates are not created.** A row whose name or website matches a project
  already on the portal is skipped. Rows repeated inside the sheet (for example
  "Water Action Volunteers (WAV)" and "Water Action Volunteers") are merged.
  Rows that differ only by place are kept apart, for example
  "Water Quality Monitoring (The Gambia)" and "(Zimbabwe)".
- **Papers are not treated as websites.** Links to publishers (ScienceDirect,
  MDPI, …) and to PDFs are stored as `reference_url` and shown on the page as
  "Publication about this project". They are never used as the project website.
- **Unknown status is flagged.** An empty or "Unknown" status is stored as
  active, with `status_unverified` set so it can be reviewed.
- **Website lookups only fill empty fields.** They never replace what is in the
  sheet. Images are fitted into 600×400. Logos are placed on white rather than
  cropped.
- **Seven images were dropped by hand** after review (stock images, favicons, a
  merchandise photo). They are listed in `OUT/reviewed-image-drops.txt`.

## Claiming a project

- Imported projects show an **Unclaimed** badge and a **Claim this project**
  button. The button opens `/citizens4water/project/<slug>/claim`, which asks
  for a role, organisation, contact e-mail, optional evidence, and a reason of
  at least 20 characters.
- Requests are stored in `c4w_project_claim`. The table is created when the
  plugin starts, so no migration is needed. The actions are
  `c4w_project_claim_create`, `_list`, `_pending_count`, `_mine` and
  `_decide`.
- **Who can decide:** CKAN sysadmins and C4W content administrators. They
  review requests in the ckanext-colab inbox, on the **Citizens4Water project
  claims** tab (`/colab/admin?tab=claims`). Colab only displays the requests;
  the permission checks and the grant happen in C4W.
- **What approval does:**
  - adds an `editor` relation, the same one the project form's "Editors" field
    writes;
  - sets `claimable=false` and records `claimed_by`;
  - if the project's lead organisation is linked to a CKAN organisation, also
    makes the person admin of that organisation.
- **Rejecting** requires a reason of at least 10 characters. The reason is sent
  to the person by e-mail.
- **E-mail:** reviewers are notified of each new request, and the person who
  asked is told the decision.

## DEV deployment, 2026-11-22

- Backup before any change: `output/backups/c4w-dev-20261122-033202-pre-cs-import`
  (18 C4W tables, 209 media objects).
- Image `pabrojast/ckan-base210@sha256:9da598d59762c5f6d4a0e05cd842cd1198ef499f4f2908a4340eca7c52cba2ab`
  (`c4w-cs-import-dev-20261122-r2`). Built on the dev digest
  `sha256:97758f8b…e777e` (`toolbox-paridad-dev-20261120-121ff70`). It replaces
  only ckanext-c4w (b52dcf4) and the `ckanext/` tree of ckanext-colab
  (cee4585, branch `feat/c4w-project-claims-20261122`). Before the build, the
  deployed C4W and Colab sources matched `origin/master` and
  `origin/production` 76885c7 file for file. Deployed with
  `deploy-stories-dev.py --web-only`.
- Import: 281 projects created and 8 skipped as already on the portal
  (HydroCrowd, Florida LAKEWATCH, WAV ×2, FLOW, CrowdWater, Titicaca Aqua
  Watch, Plastic Pirates). The portal now lists 315 projects. 82 of them have
  an image.
- End-to-end check through the full WSGI stack, with throwaway accounts and
  mail captured in-process:
  - the form validates;
  - the claim appears in the Colab inbox for a C4W content administrator;
  - approving gives the person editing rights and removes the badge;
  - rejecting requires a reason, which reaches the person;
  - a user without the role gets 403 on both the inbox and the API.

  The accounts, claims and role were removed afterwards, and the test project
  is back to `claimable=true`.
- **Pinned for the next DEV build.** `ckan-unesco-docker` `miserver-2.10`
  commit 76787a9 builds ckanext-colab at cee4585 and ckan-c4w at d64e3b6
  (`ARG C4W_REF`; it was unpinned from `master` before). Pushing it did not
  trigger a build: the DEV workflow only runs by hand. The production
  branch is unchanged.

## Web search for missing websites (same day)

The first import left 93 projects without a website. A web search covered
91 of them. The other two were URLs the parser had dropped and now reads:
FreshWater Watch, wrapped onto two lines in the cell, and the GDV mapping
row, with two URLs in one cell.

- **20 matches with high confidence.** They were reviewed by hand and
  applied with `enrich-cs-sheet.py --found`.
  - Bellingen Riverwatch keeps only its NSW open-data link. The site found
    was a Squarespace staging domain.
  - The search's data link takes precedence over one guessed from the site's
    navigation. Agency-wide catalogues (USGS "data access tools") are
    ignored.
  - Six new images were dropped because they were the host institution's
    logo (CT.GOV, European Commission, EPA Victoria, UNL, Metropolitan
    Council, Alliance banner).
- **14 matches with medium confidence.** They were not applied. They are
  listed for review in the report's `web_search` column.
- **The rest had no official site.** Most are one-off studies.
- **Re-import:** 281 projects updated, 8 skipped as already on the portal,
  2 new images. Image `ckan-base210@sha256:5059f1a4…1dd238` (r3) is on the
  same dev base.
- **Totals now:** 208 projects with a website (73 without), 84 with an
  image, 67 with a contact e-mail, 30 with a data link, and 137 whose status
  still needs confirming.
- **Adding data, checked on dev:**
  - a person whose claim was approved used "Add data" on the project and
    created a draft data set linked to it;
  - the draft stays private (404, not listed on the project) until it is
    moderated;
  - the test accounts and the data set were removed afterwards.

## Missing information screen (same day)

`/citizens4water/admin/missing` is open to sysadmins and C4W content
administrators. It is linked from the content administration page.

- **What it lists.** Each imported project, with what it still lacks:
  - website, contact e-mail, data link, image;
  - a status nobody has confirmed;
  - description, objectives, country.

  For each gap there is an input. Countries and the project area are set in
  the full editor.
- **How saving works.**
  - Only fields that were typed in are saved. An empty input never clears a
    field.
  - Saving uses `c4w_admin_entity_update`, so the full editor's checks apply,
    and so does its guard against a page that changed in another window. A
    project with an open draft or contribution is not editable here.
  - Choosing a status confirms it and clears `status_unverified`.
- **Not available.** A gap can be marked "not available", for example a
  one-off study with no website. It leaves the list but can be restored.
- **Web-search suggestions.** The 14 medium-confidence matches are stored as
  `suggested_website` / `suggested_data_url`
  (`enrich-cs-sheet.py OUT --suggest result*.json`, then a re-import). They
  are shown with a **Use it** button and are never published on their own.
- **Audit trail.** Every save is logged in `extras.gap_fills` (who, when,
  which fields) and marks the row as edited, so later sheet imports skip it.
- **CSV export.** The same list can be downloaded as CSV, with the current
  filters.
- **Project editors.** Someone who has claimed a project sees what is still
  missing on its page, with a link to the project form.

Deployed to DEV as `ckan-base210@sha256:a2b17f17…2844` (r5, ckan-c4w
f133291), on the same dev base.

- **Re-import.** 281 projects updated; 14 now carry a suggestion.
- **Open gaps among the 281 imported projects:**

  | Gap | Projects |
  |---|---|
  | Website | 73 |
  | Contact e-mail | 214 |
  | Data link | 251 |
  | Image | 197 |
  | Status to confirm | 137 |
  | Country | 4 |

  5 projects are complete.
- **End-to-end check** with throwaway accounts and a throwaway project:
  - a user without the role gets 403 on both the page and the save;
  - **Use it**, a fill with an image upload, an invalid e-mail, a stale page,
    "not available" and restore all work;
  - the image file was removed together with the project afterwards.

## Second search round and the project page's data block (2026-12-05)

The first lookup read only each project's home page. This round looked
further.

- **The projects' own sites.** Up to eight inner pages per site (contact,
  about, data, map, results), robots.txt honoured, for 198 projects. A
  contact address counts only on the site's own domain. Personal staff
  addresses were left out where the site offers a general one.
- **Web search** for a data link and for evidence of the activity status,
  over 241 projects. For projects known only from a paper, the search
  read the paper's data availability statement. About 29 projects got no
  real search because the search budget ran out.
- **Images** were reviewed by eye. Host-institution logos (state agencies,
  universities), placeholders and unrelated pictures were dropped.

Everything was written through `c4w_project_gap_fill`, the save behind the
missing-information screen. Each audit entry is noted
`web-enrichment-2026-12-05` and carries the evidence. Rows were backed up
first, in `output/backups/c4w-dev-20261205-web-enrichment/` on the
workstation, which also holds the search results.

| | Before | After |
|---|---|---|
| Without a data link | 226 | 185 (41 written) |
| Without a contact e-mail | 212 | 187 |
| Without an image | 197 | 179 |
| Status to confirm | 137 | 111 |
| Data link suggested, to confirm | 4 | 25 |

A status was written only where it was still unconfirmed and the evidence
was explicit: an end date or an "ended" listing, or activity in 2025 or
2026. Links that could not be tied to the exact project are suggestions,
with a **Use it** button on the missing-information screen.

FreshWater Watch's address (`freshwaterwatch.thewaterhub.org`) now serves
an unrelated site, so it needs a new website.

**Project page.** A project's data used to be split across the page: one
line at the end of the body, an "Access dataset" button in the side rail,
and the data licence among the facts. The page now opens with a **Data**
block:

- each dataset hosted on the portal, with records, sites, years and
  licence, and **Open dashboard** / **View dataset** buttons;
- the project's own data link, titled with the dataset it covers and
  showing the DOI or site, the licence and when the licence was checked;
- **Add data**, and a short note when there is no data yet.

A **Data available** chip in the header jumps to the block. The side rail
offers **Open dashboard** when there is exactly one dashboard. Deployed to
DEV as `ckan-base210:project-data-dev-20261205-d8045bb@sha256:38e56df4…`,
an overlay of ckan-c4w d8045bb on the image DEV was running
(`sha256:5e6422cd…`).

### Review of that round (same day)

Every value written or suggested in the round was checked again: each
link fetched, each e-mail found on the page it came from, each image
compared with the organisation behind the project, and every website and
data link of the 281 imported projects link-checked. Fourteen rows were
corrected through `c4w_admin_entity_update` (the editor's save), each
with an audit entry noted `web-enrichment-review-2026-12-05`. The
corrected rows were backed up first, and the scripts and fetch results
are in `output/backups/c4w-dev-20261205-web-enrichment/review/` on the
workstation.

- **Data links changed:** Waccamaw (the program's page had moved) and
  Deka River (the ETH record was withdrawn; its DOI now leads to the live
  record). FreshWater Watch from the first round now points to
  `freshwaterwatch.org`, where its data page is.
- **Data links removed:** Styx Living Laboratory Trust (the site was
  rebuilt and has no data page) and Illinois VLMP (Illinois EPA removed
  the program's pages in 2026).
- **Image removed:** Stream Team (Western Montana). The sheet's website,
  `streamteam.info`, belongs to the Thurston County (Washington) Stream
  Team, so the logo was another organisation's. The data link (the
  Watershed Education Network's Rattlesnake Creek data) is right.
- **Suggestions:** five dropped (dead pages, or a statewide CSLAP
  dashboard offered for three Canandaigua Lake programmes), two replaced
  by the programme's Water Quality Portal provider page (Illinois
  RiverWatch, River Watch of Colorado).

Pablo then approved changing values that came from Koen's sheet, for 32
more rows (audit note as above, evidence marked "approved", backup in
the same folder):

- **Status:** Met Office WOW (the site says WOW has closed) and Illinois
  VLMP (suspended since 2019) are now *completed*.
- **Website:** Stream Team (Western Montana) now points to the Watershed
  Education Network's page, mPING to `mping.ou.edu`, and FreshWater Watch
  to `freshwaterwatch.org`.
- **Contact person:** in 29 projects the importer had put a phone number,
  a postal address or a link in the contact person field (for example
  "56-51-2209939"). The field now keeps only the name the sheet gives,
  or is left empty when there is none. The sheet's full text is kept in
  `contact_raw`, which the missing-information screen shows as
  "Contact in the sheet".

**Dead links and the importer (same day).** Every website and data link
of the 281 projects was checked again; a link counts as dead when the
domain no longer resolves or the page is gone (404), not when a site is
slow or refuses scripts.

- **Replaced:** WaterLogged moved to `blogs.ubc.ca/waterlogged`; Rendu
  Ocean (CCMC) works at its home page (only `/index` was gone);
  BronxRiverWater.org is dead, and the Bronx River Alliance that runs the
  program is at `bronxriver.org`; the SciELO link of Amanzi Ethu Nobuntu
  is now the DOI of the same paper.
- **Removed, nothing to put instead:** Ilkley Clean River Group, Creek
  Watch and Illinois VLMP.
- **Left as they are:** miniSASS (its certificate expired on 2 December;
  the site is up), and a few sites that time out but answered in the web
  archive in July and August 2026.

The importer now keeps only the name from the contact column
(`sheet.contact_name`): the text before the first phone number, postal
address, PO box, ZIP code, office hours or link, with labels such as
"Phone:" and commentary such as "Developed by the … in 2016" removed.
When the text starts with a phone number or an address there is no name.
The whole text still goes to `contact_raw`. Over the 139 contact texts
of the imported rows, 107 come out as before. Of the other 32, 29 are
the rows corrected by hand above. Three rows whose text was over 120
characters now get a name, which was written on DEV as well. Where the
rule is more careful than the hand correction (for example "302 ABNR
University of Missouri …" gives no name), the hand-corrected row is not
re-imported, because rows edited after the import are skipped.

Still open: about 20 imported projects have a paper as their website,
from hosts the importer does not yet know as publishers (SciELO, PNAS,
IEEE, RSC, IGI Global, Water Alternatives, university repositories…).
