# GEMStat and FreshWater Watch catalogue records

This content migration links the two reference dashboards to their programmes. It reads the country counts from each published dashboard and normalises them to the catalogue’s ISO country and territory codes. It adds project photographs or maps to CKAN storage and reuses each image on the dataset and project pages.

Run from a copy of this directory in the configured CKAN container. The following commands target DEV. The first prints a preview. After applying, repeat the preview to check that both change flags are false.

```sh
python enrich.py --config /app/production.ini --expected-site-url https://data.dev-wins.com
python enrich.py --config /app/production.ini --expected-site-url https://data.dev-wins.com --apply
```

## Sources and credits

- **GEMStat** belongs to the [UNEP GEMS/Water Programme](https://gemstat.org/about/). The 39 file identifiers in the C4W snapshot match the resources in the [IHP-WINS copy](https://ihp-wins.unesco.org/dataset/unep-gems-water-global-freshwater-quality-archive). The [open 1906–2023 archive](https://zenodo.org/records/14230628) credits Moritz Heinle, Dmytro Lisniak and Philipp Saile and specifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Other catalogue releases and provider submissions may have different terms.
- **GEMStat image** is a Citizens4Water map of the 13,417 stations in this dashboard. The dots use the coordinates from its published sites file. The background uses [Natural Earth 1:110m land](https://github.com/nvkelso/natural-earth-vector/blob/master/geojson/ne_110m_land.geojson), in the [public domain](https://www.naturalearthdata.com/about/terms-of-use/). Map adaptation under CC BY 4.0.
- **FreshWater Watch** is the [global Earthwatch Europe programme](https://www.freshwaterwatch.org/). The [published data explorer](https://www.freshwaterwatch.org/pages/explore-our-data) offers survey results for download. The [source layer](https://www.arcgis.com/sharing/rest/content/items/17c2f5f1a4ef42848739e3d2ef66775e?f=pjson) supplies no reuse licence. The [methods paper](https://doi.org/10.5334/cstp.754) documents the monitoring protocol.
- **FreshWater Watch image** shows the project's sampling equipment. Photograph by Anna MacLaughlin, published on the [MICS project page](https://mics.tools/projects/freshwaterwatch) under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The [original JPEG](https://mics.tools/storage/26/61fbfc219d5b1_Colour-cards-and-collector_credit-Anna-MacLaughlin.JPG) is included unchanged.

The fingerprints in `catalogue.json` identify the reviewed source snapshots. If a new reference release is imported, review its attribution, licence and image coverage before applying this content to it.
