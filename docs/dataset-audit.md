# Dataset Audit

> Fill with evidence from the primary source. Unknown values must remain unknown until verified.

Audit of candidate **GSE301720**, checked 2026-10-21 (two passes). Every value comes from one of these sources:
- the GEO SOFT records (series, samples, platform) and the GEO supplementary file list;
- PubMed/PMC metadata and the PMC article page;
- the NCBI policies page;
- the authors' public code repository;
- the downloaded small files listed in the appendix.

"Not verified" means the value was not found in any of these sources.

## Source
- Dataset name/accession: GSE301720, "Integrated single-cell and spatial analysis identifies context-dependent myeloid-T cell interactions in head and neck cancer immune checkpoint blockade response". BioProject PRJNA1285460.
- Primary URL: https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE301720 (public since Feb 16 2026; last updated May 19 2026).
- Related paper/DOI: Clin Cancer Res 2026 Jun 15, PMID 41837744, PMC13093465, doi:10.1158/1078-0432.CCR-25-2300.
- License/terms: **partly verified.** GEO has no per-series licence field. The NCBI policies page (Molecular Data Usage, https://www.ncbi.nlm.nih.gov/home/about/policies/) states "NCBI itself places no restrictions on the use or distribution of the data contained therein". It also says submitters "may claim patent, copyright, or other intellectual property rights in all or a portion of the data", and that NCBI "is not in a position to assess the validity of such claims". No submitter claim is visible in the GEO record, but that is not verified beyond the record itself. The GEO-specific disclaimer page blocks scripted access and was not read. Working policy: use the data for research, cite the paper and the accession, and keep raw files out of Git. The authors' analysis code is MIT-licensed; that licence covers the code, not the data.
- Date checked: 2026-10-21.
- Files and checksums: GEO publishes sizes but no checksums. Each sample has 9 files (matrix.mtx.gz, barcodes, features, tissue_positions_list, scalefactors_json, 2 tissue PNGs, 2 fiducial/detection JPGs). There is also an archive, `GSE301720_RAW.tar`, of 427,530,240 bytes. SHA-256 values for the 25 small files downloaded so far are in the appendix. The matrices (24–75 MB each) were not downloaded, so they have no checksums yet.

## Study and assay
- Species: Homo sapiens (taxid 9606).
- Assay/platform: 10X Visium on FFPE tissue, Human Transcriptome Probe Set v1, processed with SpaceRanger v1.3.1. Sequenced on Illumina NovaSeq X Plus (GPL34284).
- Spatial coordinates: **yes.** `tissue_positions_list.csv` has no header (SpaceRanger 1.x format) and 6 columns: barcode, in_tissue, array_row, array_col, pxl_row_in_fullres, pxl_col_in_fullres. Each sample has the full 4,992-position array. `scalefactors_json` gives the spot diameter, the fiducial diameter, and hires/lowres image scale factors.
- Expression format: filtered Matrix Market counts. Barcode count equals the in-tissue spot count in all 8 samples. `features.tsv` has 17,943 features, all "Gene Expression" with Ensembl IDs (checked on GSM9087747).
- Independent subjects: **8 patients.** The series summary says "spot-resolved spatial RNA-Seq from 8 patients", and the overall design says "8 head and neck cancer patient samples". GEO gives no separate patient identifier. `Sample_title` is a library name (e.g. `CK17-12-E6`) and the meaning of its suffixes is not verified.
- Samples: 8 (GSM9087747–GSM9087754), one per patient.
- Tissue sections: 8, one Visium capture area each. The extraction protocol says "four samples per Visium slide", which implies 2 slides. **Which samples share a slide is not verified.**
- Cells/spots: 19,047 in-tissue spots (spots, not single cells; a Visium spot can hold several cells).
- Metadata files: none beyond the GEO sample characteristics. The paper's Supplementary Table 1 (`NIHMS2158099-supplement-14.docx`) and Supplementary Methods (`…-16.pdf`) are listed on PMC, but scripted downloads returned a bot-check page, so they were **not read**.
- Storage implication: raw files are Matrix Market + TSV/CSV/JSON/PNG/JPG. They stay immutable under `data/raw/` and are checksummed in `dataset_files`. Processed per-section AnnData is written to `.h5ad` and registered as an `artifact`. Zarr is deferred: the data fits in memory, so chunked out-of-core access isn't needed (8 matrices of 24–75 MB compressed).

| GSM | Title | Tissue | Response status | In-tissue spots | matrix.mtx.gz bytes |
|---|---|---|---|---:|---:|
| GSM9087747 | CK17-5 | Oropharynx | Responder | 2,261 | 75,387,520 |
| GSM9087748 | CK17-7 | Oropharynx | Non-Responder | 2,948 | 59,676,490 |
| GSM9087749 | CK17-12-E6 | Oropharynx | Non-Responder | 2,606 | 43,218,756 |
| GSM9087750 | CK17-19 | Oropharynx | Non-Responder | 2,511 | 43,814,162 |
| GSM9087751 | CK17-25 | Nasal Cavity | Responder | 2,945 | 55,207,160 |
| GSM9087752 | CK17-129-4 | Oropharynx | Responder | 1,642 | 36,783,142 |
| GSM9087753 | CK17-159-2 | Oropharynx | Responder | 1,526 | 24,523,323 |
| GSM9087754 | CK17-208 | Oral Cavity | Non-Responder | 2,608 | 31,802,334 |

## Label audit
- Treatment-response/resistance outcome present?: **Yes.** The labels are Responder and Non-Responder for immune checkpoint blockade (ICB).
- Exact field/column: GEO `!Sample_characteristics_ch1 = response status: <value>`.
- Granularity: recorded on the GEO sample, but it is a **patient-level** clinical outcome. Spots inherit it and are **not** independent labelled observations.
- Definitions and provenance: **response criterion not verified.** Neither GEO nor the main PMC text defines how Responder or Non-Responder was assigned (no RECIST or time-window definition was found). The PMC Methods state that patients "had received at least 1 cycle of pembrolizumab-based therapy" between Jan 1 2017 and Jul 1 2022. Inclusion required "sufficient pre-ICB archival formalin-fixed paraffin embedded (FFPE) tissue". The Visium Methods say the 8 FFPE blocks came "from ICB-treated HNSCC patients" and were "selected". This is consistent with pre-treatment tissue, but per-sample timing, agent and selection criteria are not stated.
- Selection observation (authors' code, not interpreted): in `huydinhlab/Golfinos_Owens_HNSCC_ICI`, `Fig1_final.Rmd` and `Supplemental_Figs_final.Rmd` filter out Visium-style sample names `ck17_209`, `ck17_21` and `ck17_27`. None of these is in GEO. More Visium sections may therefore have been profiled than were deposited. Why they were excluded is unknown, which is a possible selection effect on the deposited 8.
- Class counts at independent-subject level: 4 Responder, 4 Non-Responder. At spot level: 8,374 Responder and 10,673 Non-Responder.
- Missingness/ambiguity: no missing labels. HPV status, treatment line, the exact agent and the response criterion are all unknown.
- Nested/repeated measurements: spots are nested in sections, sections in samples, samples in patients. Visium slides (2, assignment unknown) are a possible batch level crossing patients.
- Does study design support the proposed task?: **not for predictive claims.** See below.

## Evaluation eligibility
- Can independent subjects be separated across splits?: yes, mechanically, because there is one sample per patient. Leave-one-patient-out gives 8 folds, each with a single test patient.
- Independent subjects per class: 4 / 4.
- Confounders and leakage risks:
  - Anatomical site is unbalanced: 6 oropharynx, 1 nasal cavity (Responder), 1 oral cavity (Non-Responder). Site alone separates the 2 non-oropharynx patients.
  - Slide batch: 2 slides of 4 with unknown assignment. If they line up with response, batch and label cannot be told apart.
  - HPV status (strongly linked to oropharyngeal biology and ICB outcome) is not available.
  - Spot-level splitting would leak the patient label. Splits must be at patient level.
  - Possible selection effect: at least 3 further Visium-named samples appear in the authors' code but not in GEO (see Label audit).
- Metrics and justification: with 8 patient-level predictions, AUROC can only take a few discrete values, and any uncertainty interval would span most of [0, 1]. No metric from this cohort could support a generalisation claim.
- Decision: **`exploratory only`**. Predictive-claim eligibility is `more evidence required`.
- Evidence-based rationale: the response labels exist and are balanced, but there are only 8 independent patients. Those patients are confounded by site and possibly slide, and the label definition has not been verified. So SpatialRx should do exploratory spatial analysis: QC, spot clustering, spatial neighbourhood statistics and ligand–receptor co-localisation, with descriptive Responder vs Non-Responder summaries at patient level. Any expression-only vs expression + spatial comparison would be a leakage-safe methods demonstration (leave-one-patient-out) whose results are reported as non-generalisable. Whether to run that demonstration at all is an open decision for review.
- **Second-dataset candidate, audited 2026-10-27: CosMx on Dryad. Not eligible for supervised learning.**
  - Record: doi:10.5061/dryad.n2z34tn7x (Dinh, Golfinos-Owens; published 2026-03-09; 2.49 GB). Files: `CosMx_RNA_TMA_Data_Expr.zip` (1.53 GB, 1000-gene panel; transcript, cell and polygon coordinates in px, 0.168 µm/px, FOVs of 4480 × 4480 px), `CosMx_Protein_TMA_Data_Expr.zip` (958 MB, 64-plex), two TMA map files and the README.
  - Terms: Dryad's site licence ("licensed for reuse", linked to Dryad terms); no separate licence is named on the page.
  - Subjects: the README says "68 tumor microarray cores from 23 HNSCC patients", identified by letters only, with several cores per patient. Counts **disagree** across versions of the work: the published paper gives 23 patients (10 Responders / 13 Non-Responders), the preprint 24 (11 / 13).
  - **Labels: absent.** The deposited files have no response column; the only per-patient field is the core → patient-letter map. The response labels, and their definition, would come from the inaccessible supplement (item 1).
  - **Decision:** not ingested. Without labels, the CosMx data cannot move SpatialRx past exploratory analysis. Ingesting it would add a second assay (single-cell spatial, cores nested in patients) for a registry demonstration only, at the cost of a 2.5 GB download and a new parser. If supplement 15 provides per-patient labels, this decision should be revisited: 23–24 patients would support a patient-level evaluation with real uncertainty estimates, unlike 8.

## Open items: re-checked 2026-10-27
Every source that can be read programmatically has now been checked. The outcome per item:

1. **Response criterion: resolved 2026-10-28 from supplement 15.** The patient table header is "Clinical benefit = response or stable disease" (yes/no), and supplement 14 reports "Best documented response" as disease control vs progressive disease. The criterion is clinical benefit (response or stable disease) as the authors defined it, not RECIST and not a time window. The table's counts (10 yes, 13 no) match supplement 14 (10 disease control, 13 progressive disease).
   - **Verification of GSE301720 labels:** the 8 registered samples carry patient numbers in their names (`CK17-12-E6`, `CK17-129-4`, and so on). All 8 match the table's `Patient_ID` and `Clinical benefit` column (script check, 2026-10-28, 8/8). The GEO labels are therefore the paper's own clinical-benefit labels, 4 responders and 4 non-responders.
   - The source files are `data/raw/supplement/NIHMS2158099-supplement-14.docx` and `-15.xlsx` (not committed; they are the authors' supplement from PMC).

2. **Slide assignment: final status unknown (NULL).** It is not in GEO, the main text (which states only "four samples per Visium slide"), or the code. Slide therefore remains an uncontrollable possible batch factor, and it is reported as a limitation.
3. **The excluded samples `ck17_209`, `ck17_21`, `ck17_27`: final status unexplained.** The published text does not mention them at all. It says only that the authors "looked at Visium spots from the eight patients' data". They appear only as a filter in the authors' code. The possible selection effect stays a stated limitation.
4. **GEO disclaimer page: not readable by script** (browser check, re-tried 2026-10-27). The NCBI policies page quoted under "License/terms" governs GEO data and was read. The working policy is unchanged.

## Second dataset: CosMx cohort, label source (2026-10-28)
- **Patient table (supplement 15, 23 rows, 23 distinct `Patient_ID`s):** clinical benefit yes 10 / no 13. Regimen: pembrolizumab alone 19 (8 yes, 11 no), combination 4 (2 yes, 2 no). Tissue: primary 11, local recurrence 8, lymph node 1, recurrence plus lymph node 1 (one patient), liver metastasis 2. Specimen: resection 14, biopsy 9. K17 positive: 8 (1 yes, 7 no).
- **Caveats, recorded rather than adjusted for:**
  - The label is binary and folds stable disease into "benefit". Stable disease is not separable in the table.
  - Pembrolizumab alone dominates (19 of 23). Four combination-therapy patients cannot be analysed separately.
  - Tissue origin is mixed (primary, recurrence, metastasis) and specimen type is mixed (resection, biopsy). Both are confounders for any patient-level comparison. A patient is one row in the table; I had earlier assumed several patients span sites, but only one patient is recorded with two sites.
  - Clinical benefit and K17 status are unbalanced (K17 positive: 1 benefit vs 7 non-benefit). This is an observation, not a finding.
- **Mapping attempt (2026-10-28):** the Dryad files are listed through its public API (version 428875: two zip archives, two 1 KB TMA map files, README). Downloading the map files returned "Unauthorized, must have current bearer token", so the mapping could not be read and was not worked around.
- **Still open for CosMx ingestion:** the Dryad README says patients are "identified by letters A–Z" across 68 TMA cores from 23 patients. The supplement uses numeric `Patient_ID`s. The mapping between the two keys is not in any file this audit has read; it would be in Dryad's TMA map files (`CosMX_TMA_RNA_TMA.txt`, `CosMX_TMA_Protein_TMA.txt`, about 1 KB each). Ingestion does not proceed until that mapping is verified.

## Implications for OmniEvidence
- Real-data volume is small: 1 source, 1 dataset, 1 version, 8 subjects, samples and sections, 1 label definition, and 73 files (8 × 9 per-sample files + the archive). Real data proves correctness and lineage. DBMS scale benchmarks must use clearly labelled synthetic metadata.
- The ~19k spots (coordinates and counts) stay in H5AD. SQL stores the file manifest, checksums and per-section summaries.

## Appendix: SHA-256 of downloaded small files (2026-10-21)
```text
235e8f7a062ba30bdefd227229aa293ce44905323d940d23f16caa3a08c6a6c6  GSM9087747_CK17-5_barcodes.tsv.gz
7698a2517652ca93ffd797166e67d739a8d415e44e1e62e5b0646c6216b6fc51  GSM9087747_CK17-5_features.tsv.gz
e5e454ffdb9b7258187cfa0c8f9f5a72c40b5ad8867c3830bb21a2881ed51ef7  GSM9087747_CK17-5_scalefactors_json.json.gz
8391e220301aea52f771e06e43ed15578aca6df0ff82e003af1a35786b0282c7  GSM9087747_CK17-5_tissue_positions_list.csv.gz
8d6659257a117575c4dae698f044485623c62b8d7f15bca64077b8c3a93205ef  GSM9087748_CK17-7_barcodes.tsv.gz
4b285167b443cbb7068cc9c88e3aa0b299e17ba095806a0b0e19ff27e65d30de  GSM9087748_CK17-7_scalefactors_json.json.gz
b6461e9904dcb88e63027f201a18826926615627853f0d8bb3ab64c6dbb52b89  GSM9087748_CK17-7_tissue_positions_list.csv.gz
a2a77ca12b8fb3713ffc37a7dce22ba2f79d713fa7e695d40e81c28d04c60781  GSM9087749_CK17-12-E6_barcodes.tsv.gz
4a421b1aad00d4c2b18a435e5728c158b712d69c647795a27c89cdea635b490a  GSM9087749_CK17-12-E6_scalefactors_json.json.gz
3fb6304984b12def4c6b5bb2f3a276c01da4ed4d889d12888363ba29eafa9b10  GSM9087749_CK17-12-E6_tissue_positions_list.csv.gz
9f0c162191331472e2188ec6457e7eb928ff0505b046bde30f727fa0f525e8be  GSM9087750_CK17-19_barcodes.tsv.gz
3d74e2857fcda33710189202d40c67664bcc140f9efa12809cd4a1665fdb36b7  GSM9087750_CK17-19_scalefactors_json.json.gz
4b4281972994c84976bfd958b6fd8a92f45185ab114765bc99d572a2d6f0a9b9  GSM9087750_CK17-19_tissue_positions_list.csv.gz
87d64b21dcb9eacfdae072fcaa26ae4c03987ddf3ad35068a3b9b1721e34422a  GSM9087751_CK17-25_barcodes.tsv.gz
123a9e2af1617b2fbf421ef60a1377f3b68bfd1bc8a3c9bac036e04a4c3e2891  GSM9087751_CK17-25_scalefactors_json.json.gz
5a88eb8aaf4813e151e2652e571bc08db5afaa5ac0add6117733b77891c5ac78  GSM9087751_CK17-25_tissue_positions_list.csv.gz
f3dd9cb943307b579939f1d40f416e0feb2d0c938c21a168ba730da89f81ce9e  GSM9087752_CK17-129-4_barcodes.tsv.gz
2076856367735f7c03617196a374f592110ccb3df713d61676b7e03939fd83f1  GSM9087752_CK17-129-4_scalefactors_json.json.gz
ebd226686c768430140f3fdcb5a91fd0996f048cfe149de7a68bea2f8ee98278  GSM9087752_CK17-129-4_tissue_positions_list.csv.gz
029d3f20ee26c87f3a86f08e2179eda2b52eb69e4d12ab8480c943adf54ad84e  GSM9087753_CK17-159-2_barcodes.tsv.gz
a5f68ddfba5900652d67aedf91b8030d3f9b6ffacdb4f852b7f9b4f4d863a0d5  GSM9087753_CK17-159-2_scalefactors_json.json.gz
cde2335c39cb2356f64d46d81612c42597f811eacb2aa1c635a10c36d9f46961  GSM9087753_CK17-159-2_tissue_positions_list.csv.gz
a1b3dc05e90007ad53c3cecdbd4ab00d1622827e4e5d15a98bd0870d2e4eb9b0  GSM9087754_CK17-208_barcodes.tsv.gz
e54d613013e00de05f9eac23fce7d2727c0bb556cee681a46e8ebdf72ec0caa9  GSM9087754_CK17-208_scalefactors_json.json.gz
98613d5457a68036120248b85265104c06ad5821e15969d39d81e68aa20ed206  GSM9087754_CK17-208_tissue_positions_list.csv.gz
```
