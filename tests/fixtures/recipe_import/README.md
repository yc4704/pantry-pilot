# Parser source fixtures

Unmodified source HTML copied from this import's downloaded MedlinePlus files, so parser regression tests do not require network or the full raw corpus.

- https://medlineplus.gov/recipes/rice-with-chicken-and-vegetables/
- https://medlineplus.gov/recipes/mango-shake/

Source: MedlinePlus, National Library of Medicine. Original contributor credits are retained in HTML. Source terms: https://medlineplus.gov/about/using/usingcontent/ (Healthy recipes listed as public-domain content). Download hashes and dates are in data_import/download_manifest.json.

Mango Shake contains a source protein label of 5mg. The parser deliberately does not silently change it to 5g. The fixture is not an endorsement of that label's accuracy.
