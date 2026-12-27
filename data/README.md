# Dataset and sample provenance

Both archives contain rows from the same CERN Open Data release, record 700.
They contain no synthetic events. The full original CSV is byte-preserved
when decompressed. Its uploaded bytes matched the independently downloaded
official file, including SHA-256 and advertised Adler-32, on 2026-12-27.

Source: https://opendata.cern/record/700
DOI: https://doi.org/10.7483/OPENDATA.CMS.CB8H.MFFA
License: CC0 1.0 Universal (https://creativecommons.org/publicdomain/zero/1.0/).

The sample selection ranks rows by SHA-256 of the literal source tokens
`Run,Event`, takes the lowest 10,000 hashes, then restores the original
file order. This is deterministic but not guaranteed to represent every run.
No timestamps, run dates or external measurement errors were fabricated.
See provenance.json for exact hashes and the live verification metadata.
