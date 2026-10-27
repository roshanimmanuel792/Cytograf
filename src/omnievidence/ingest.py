"""M3 importer: register a GEO 10x Visium series (file manifest, subjects, samples, sections, labels) idempotently.

Design review section 4: extraction, hashing and parsing run before any transaction. Then short transactions:
T1 job 'pending' -> T2 claim 'running' -> T3 version + manifest + metadata + 'succeeded' atomically -> on error T4 'failed'.
Usage: uv run python -m omnievidence.ingest data/raw/GSE301720 GSE301720
"""
import csv
import gzip
import hashlib
import sys
import tarfile
from pathlib import Path

import psycopg

from omnievidence.db import DATABASE_URL, query

ROLES = [("matrix.mtx", "matrix"), ("barcodes", "barcodes"), ("features", "features"), ("tissue_positions", "positions"),
         ("scalefactors", "scalefactors"), ("series_matrix", "other"), (".png", "image"), (".jpg", "image"), (".tar", "archive")]


def extract(raw_dir: Path) -> None:
    """Unpack *_RAW.tar into per-GSM folders once; 'data' filter rejects absolute paths, links and traversal."""
    for tar in raw_dir.glob("*_RAW.tar"):
        with tarfile.open(tar) as t:
            for m in t.getmembers():
                target = raw_dir / m.name.split("_")[0] / m.name
                if not target.exists():
                    t.extract(m, target.parent, filter="data")


def manifest(raw_dir: Path) -> list[dict]:
    files = []
    for p in sorted(raw_dir.rglob("*")):
        if p.is_file():
            rel = p.relative_to(raw_dir).as_posix()
            h = hashlib.sha256()
            with p.open("rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            files.append(dict(relative_path=rel, role=next((r for k, r in ROLES if k in p.name), "other"),
                              format=p.suffix.lstrip(".") or "bin", sha256=h.hexdigest(), byte_size=p.stat().st_size))
    return files


def content_checksum(files: list[dict]) -> str:
    """Same definition as db/queries/q01b_verify_manifest.sql: sha256 over 'path<TAB>sha<LF>' in bytewise path order."""
    lines = sorted(files, key=lambda f: f["relative_path"].encode())
    return hashlib.sha256("".join(f"{f['relative_path']}\t{f['sha256']}\n" for f in lines).encode()).hexdigest()


def samples(raw_dir: Path) -> list[dict]:
    """Per-sample title, tissue and response from the GEO series matrix; in-tissue spots from tissue_positions."""
    rows = {}
    with gzip.open(next(raw_dir.glob("*_series_matrix.txt.gz")), "rt", encoding="utf-8") as f:
        for line in f:
            key, *vals = line.rstrip("\n").split("\t")
            vals = [v.strip('"') for v in vals]
            if key in ("!Sample_title", "!Sample_geo_accession"):
                rows[key] = vals
            elif key == "!Sample_characteristics_ch1":
                field, _, _ = vals[0].partition(": ")
                rows[field] = [v.partition(": ")[2] for v in vals]
    out = []
    for i, gsm in enumerate(rows["!Sample_geo_accession"]):
        pos = next((raw_dir / gsm).glob("*tissue_positions*"))
        with gzip.open(pos, "rt") as f:  # headerless SpaceRanger 1.x: barcode,in_tissue,array_row,array_col,pxl_row,pxl_col
            spots = sum(r[1] == "1" for r in csv.reader(f))
        out.append(dict(gsm=gsm, title=rows["!Sample_title"][i], tissue=rows["tissue"][i],
                        response=rows["response status"][i], spots=spots))
    return out


def insert_metadata(c, version_id: int, metas: list[dict]) -> None:
    label_id = c.execute(
        "INSERT INTO label_definitions (dataset_version_id, name, granularity, source_field) "
        "VALUES (%s, 'response status', 'subject', '!Sample_characteristics_ch1 response status') RETURNING label_definition_id",
        [version_id]).fetchone()[0]
    for v in sorted({m["response"] for m in metas}):
        c.execute("INSERT INTO label_values VALUES (%s, %s)", [label_id, v])
    for m in metas:
        subject_id = c.execute("INSERT INTO subjects (dataset_version_id, subject_key) VALUES (%s, %s) RETURNING subject_id",
                               [version_id, f"P-{m['gsm']}"]).fetchone()[0]
        sample_id = c.execute("INSERT INTO samples (subject_id, sample_key, source_accession, tissue_site) "
                              "VALUES (%s, %s, %s, %s) RETURNING sample_id",
                              [subject_id, m["title"], m["gsm"], m["tissue"]]).fetchone()[0]
        c.execute("INSERT INTO tissue_sections (sample_id, section_key, coordinate_system, n_spots_in_tissue) "
                  "VALUES (%s, 'S1', 'visium_v1_array', %s)", [sample_id, m["spots"]])
        c.execute("INSERT INTO subject_labels VALUES (%s, %s, %s, %s)", [subject_id, label_id, version_id, m["response"]])


def register(raw_dir: Path, accession: str, version_label: str, url: str = DATABASE_URL) -> tuple[int, bool]:
    """Return (dataset_version_id, created). Re-running on identical content returns the existing version."""
    extract(raw_dir)
    files, metas = manifest(raw_dir), samples(raw_dir)
    checksum = content_checksum(files)
    key = f"{accession}@{checksum[:16]}"
    with psycopg.connect(url, autocommit=True) as c:
        c.execute("SET ROLE omnievidence_app")  # least privilege: no DELETE, lifecycle-only UPDATE (migration 0004)
        c.execute("INSERT INTO data_sources (name, base_url, terms_ref) VALUES ('NCBI GEO', 'https://www.ncbi.nlm.nih.gov/geo/', "
                  "'https://www.ncbi.nlm.nih.gov/home/about/policies/') ON CONFLICT (name) DO NOTHING")
        c.execute("INSERT INTO datasets (source_id, accession, title) SELECT source_id, %s, %s FROM data_sources "
                  "WHERE name = 'NCBI GEO' ON CONFLICT (source_id, accession) DO NOTHING", [accession, f"{accession} 10x Visium"])
        dataset_id = c.execute("SELECT dataset_id FROM datasets JOIN data_sources USING (source_id) "
                               "WHERE name = 'NCBI GEO' AND accession = %s", [accession]).fetchone()[0]
        try:  # T1
            job_id = c.execute("INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (%s, %s) RETURNING import_job_id",
                               [dataset_id, key]).fetchone()[0]
        except psycopg.errors.UniqueViolation:  # a live or succeeded attempt exists for this exact content
            status, vid = c.execute("SELECT status, dataset_version_id FROM import_jobs WHERE idempotency_key = %s "
                                    "AND status <> 'failed'", [key]).fetchone()
            if status != "succeeded":
                raise RuntimeError(f"import {key} is already {status}")
            return vid, False
        if c.execute("UPDATE import_jobs SET status = 'running', started_at = now() "  # T2: only one worker can claim
                     "WHERE import_job_id = %s AND status = 'pending' RETURNING 1", [job_id]).fetchone() is None:
            raise RuntimeError(f"job {job_id} was claimed by another worker")
        try:
            with c.transaction():  # T3: all or nothing
                params = {"dataset_id": dataset_id, "version_label": version_label, "content_checksum": checksum}
                row = c.execute(query("q01_register_version"), params).fetchone() or (
                    c.execute("SELECT dataset_version_id, false FROM dataset_versions "
                              "WHERE dataset_id = %(dataset_id)s AND content_checksum = %(content_checksum)s", params).fetchone())
                vid, created = row
                if created:
                    with c.cursor() as cur:
                        cur.executemany("INSERT INTO dataset_files (dataset_version_id, relative_path, role, format, sha256, byte_size) "
                                        "VALUES (%(v)s, %(relative_path)s, %(role)s, %(format)s, %(sha256)s, %(byte_size)s)",
                                        [{**f, "v": vid} for f in files])
                    insert_metadata(c, vid, metas)
                c.execute("UPDATE import_jobs SET status = 'succeeded', finished_at = now(), dataset_version_id = %s "
                          "WHERE import_job_id = %s", [vid, job_id])
        except Exception as e:  # T4: keep the failed attempt for audit; a retry may reuse the key
            c.execute("UPDATE import_jobs SET status = 'failed', finished_at = now(), error_summary = %s WHERE import_job_id = %s",
                      [f"{type(e).__name__}: {e}"[:500], job_id])
            raise
    return vid, created


if __name__ == "__main__":
    raw, acc = Path(sys.argv[1]), sys.argv[2]
    print(register(raw, acc, sys.argv[3] if len(sys.argv) > 3 else "v1"))
