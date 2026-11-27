# Test files for ingestion

Extra files to try on the **Ingest Circulars** screen, beyond the 4 samples in [`../circulars/`](../circulars/).
Every circular here is a **fictional sample** (marked "SAMPLE" on each page), not an official regulatory document.

## Circulars that should ingest and analyse

| File | Regulator | What it tests | Expected result (mock AI) |
|------|-----------|---------------|---------------------------|
| `05_irdai_cyber_security.pdf` | IRDAI | Log retention 180 days in India, VAPT twice a year, 6-hour incident reporting, CISO quarterly update | 4 obligations: 1 critical gap (reporting to IRDAI/CERT-In), 2 high gaps, 1 partial |
| `06_sebi_third_party_vendors.pdf` | SEBI | Vendor due diligence, 6-hour incident notification in contracts, audit rights, half-yearly register to SEBI | 5 obligations: 1 critical gap (register submission), 2 high gaps, 2 partial |
| `07_rbi_record_retention.pdf` | RBI | 10-year record retention, secure disposal, 48-hour retrieval for regulators | 4 obligations: 1 critical gap, 2 partial, 1 covered (retention already matches DR-POL-05) |

## Files that should be refused

| File | Why it's refused | Expected message |
|------|------------------|------------------|
| `08_scanned_image_only.pdf` | The page is a picture, with no text layer | *Could not parse PDF - no text layer found (scanned image detected). OCR is not supported.* |
| `09_duplicate_of_01.pdf` | The same file as `../circulars/01_rbi_kyc_amendment.pdf` | *This circular was already ingested as DOC-001* (only after 01 was uploaded) |
| `10_not_really_a_pdf.pdf` | A text file with a `.pdf` name | *File is not a PDF* |

With real AI (`LLM_MODE=claude`), the obligation counts and severities may differ slightly from those above.

## Changing these files

Edit the text in [`source/`](source/), then run `python scripts/make_sample_data.py` from the repo root.
That script also rebuilds the files in `data/circulars/`. Their content stays the same, but git will show them as modified because the PDF timestamps change. Run `git checkout -- data/circulars data/control_register.xlsx` if you didn't mean to change them.
