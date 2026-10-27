// Editorial content, separate from presentation. Measured numbers are NOT written here: they come from
// src/data/*.json, which `uv run python -m omnievidence.export_site` regenerates from PostgreSQL.
import overview from '../data/overview.json';
import benchmarks from '../data/benchmarks.json';
import cohort from '../data/cohort.json';

export const site = {
  name: 'OmniEvidence',
  tagline: 'A research-data registry where every number can explain itself.',
  description:
    'OmniEvidence is a PostgreSQL registry for versioned research data, provenance and measured performance. ' +
    'SpatialRx supplies its workload: 19,047 spatial-transcriptomics spots from eight head-and-neck cancer patients.',
  source: { label: 'NCBI GEO · GSE301720', href: 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE301720' },
  paper: { label: 'Clin Cancer Res · doi 10.1158/1078-0432.CCR-25-2300', href: 'https://doi.org/10.1158/1078-0432.CCR-25-2300' },
};

export const nav = [
  { href: '/', label: 'Overview' },
  { href: '/registry', label: 'Registry' },
  { href: '/lineage', label: 'Lineage' },
  { href: '/benchmarks', label: 'Benchmarks' },
  { href: '/science', label: 'Science' },
  { href: '/console', label: 'Console' },
];

// ---- derived headline numbers (computed from exported data, never typed in) ----
const b1 = benchmarks.filter((r) => r.scenario === 'B1' && r.scale_profile === 'M/ordered');
const b1Base = b1.find((r) => r.variant === 'baseline')!;
const b1Var = b1.find((r) => r.variant !== 'baseline')!;
export const b1Gain = Math.round((1 - b1Var.median_ms / b1Base.median_ms) * 100);

export const stats = [
  { n: overview.spots, suffix: '', label: 'tissue spots', note: 'each one traceable to a SHA-256-checked source file' },
  { n: overview.tables, suffix: '', label: 'tables', note: 'lineage enforced by composite foreign keys, not conventions' },
  { n: overview.tests, suffix: '', label: 'automated tests', note: 'many of them deliberately try to break the rules and must be refused' },
  { n: b1Gain, suffix: '%', label: 'faster impact analysis', note: `${Math.round(b1Base.median_ms)} → ${Math.round(b1Var.median_ms)} ms at 10⁶ metrics, after a measured index` },
  { n: overview.benchmark_measurements, suffix: '', label: 'timed repetitions', note: 'stored with their query plans, so every speed-up is auditable' },
];

export const story = [
  { k: 'Files', title: 'Raw data is checksummed, never trusted.',
    body: `${overview.files} files, ${Math.round(overview.bytes / 1e6)} MB, each with a SHA-256. The manifest checksum is recomputed inside PostgreSQL to prove nothing drifted.` },
  { k: 'Versions', title: 'Data is versioned, never overwritten.',
    body: 'Registering identical content returns the existing version. Concurrent imports resolve to exactly one row, and that is tested with eight sessions racing.' },
  { k: 'Lineage', title: 'Every artifact knows where it came from.',
    body: 'Processing runs, artifacts, feature sets, splits and evaluation runs are joined by composite foreign keys. Mixing dataset versions is rejected by the database itself.' },
  { k: 'Evidence', title: 'Every metric states how many patients stand behind it.',
    body: '`n_subjects` is mandatory. A per-spot score cannot quietly pretend 19,047 spots are 19,047 independent patients.' },
];

export const work = [
  { n: '01', href: '/registry', title: 'Registry & integrity', meta: `${overview.tables} tables · triggers · roles`, img: 'CK17-7' },
  { n: '02', href: '/lineage', title: 'Provenance explorer', meta: '9-join lineage · impact analysis', img: 'CK17-208' },
  { n: '03', href: '/benchmarks', title: 'Benchmark lab', meta: 'B1–B5 · EXPLAIN ANALYZE', img: 'CK17-19' },
  { n: '04', href: '/science', title: 'Spatial science', meta: 'leave-one-patient-out × 8', img: 'CK17-25' },
  { n: '05', href: '/registry#audit', title: 'Audit trail', meta: 'written by triggers, not the app', img: 'CK17-129-4' },
];

export const samples = cohort.samples;

// Schema grouping mirrors docs/data-dictionary.md sections A-E.
export const schemaGroups = [
  { id: 'A', title: 'Registry', tables: ['data_sources', 'datasets', 'dataset_versions', 'dataset_files', 'import_jobs'] },
  { id: 'B', title: 'Scientific metadata', tables: ['subjects', 'samples', 'tissue_sections', 'label_definitions', 'label_values', 'subject_labels'] },
  { id: 'C', title: 'Provenance', tables: ['pipeline_versions', 'processing_runs', 'artifacts', 'feature_sets'] },
  { id: 'D', title: 'Experiments', tables: ['experiments', 'splits', 'split_assignments', 'model_configs', 'evaluation_runs', 'metric_definitions', 'metrics'] },
  { id: 'E', title: 'Audit & benchmarks', tables: ['audit_events', 'benchmark_scenarios', 'benchmark_runs', 'benchmark_plans', 'benchmark_measurements'] },
];

// A selection of the write attempts the test-suite makes and the database must refuse (tests/db/*.py).
export const refusals = [
  { attempt: 'Register the same content twice', state: '23505', rule: 'UNIQUE (dataset_id, content_checksum)' },
  { attempt: 'A file path containing ../', state: '23514', rule: 'CHECK on relative_path' },
  { attempt: 'Jump a job from pending straight to succeeded', state: '23514', rule: 'lifecycle trigger' },
  { attempt: 'Edit a job that already finished', state: '23514', rule: 'terminal rows are immutable' },
  { attempt: 'Point a job at another dataset’s version', state: '23503', rule: 'composite foreign key' },
  { attempt: 'Label a patient outside the vocabulary', state: '23503', rule: 'FK to label_values' },
  { attempt: 'Put a patient in train and test in one fold', state: '23505', rule: 'PK (split, fold, subject)' },
  { attempt: 'Test the same patient twice in one split', state: '23505', rule: 'partial unique index' },
  { attempt: 'Evaluate on features from another dataset version', state: '23503', rule: 'composite foreign key' },
  { attempt: 'Store a NaN metric', state: '23514', rule: 'finite-value CHECK' },
  { attempt: 'Store a metric without its patient count', state: '23514', rule: 'n_subjects ≥ 1' },
  { attempt: 'Delete a dataset version that has descendants', state: '23001', rule: 'ON DELETE RESTRICT' },
  { attempt: 'App role rewrites a metric', state: '42501', rule: 'least privilege' },
  { attempt: 'App role forges an audit row', state: '42501', rule: 'SECURITY DEFINER trigger only' },
];
