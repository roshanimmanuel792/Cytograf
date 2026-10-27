"""Export the registry into the website's content layer (site/src/data/*.json) and the tissue scans into WebP.

Presentation never queries PostgreSQL: every number on the site comes from a named query in db/queries/ run here as
the least-privilege app role, so re-running this after new imports/experiments/benchmarks refreshes the site.
Usage: uv run python -m omnievidence.export_site
"""
import gzip
import io
import json
import re
import subprocess
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg
from PIL import Image

from omnievidence.db import DATABASE_URL, ROOT, query

SITE = ROOT / "site"
DATA, PUBLIC = SITE / "src" / "data", SITE / "public"
RAW = ROOT / "data" / "raw" / "GSE301720"


def plain(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if hasattr(v, "total_seconds"):
        return v.total_seconds()
    return v


def rows(con, name=None, sql=None, **params):
    cur = con.execute(sql or query(name), params or None)
    cols = [d.name for d in cur.description]
    return [{c: plain(v) for c, v in zip(cols, r)} for r in cur.fetchall()]


def write(name, obj):
    (DATA / f"{name}.json").write_text(json.dumps(obj, indent=1, default=plain), encoding="utf-8")


def tissue_images(samples):
    """Real H&E scans from GEO (hires PNG, gzipped) -> 1400 px WebP for the hero, split-screen and cards."""
    out = PUBLIC / "tissue"
    out.mkdir(parents=True, exist_ok=True)
    for s in samples:
        dest = out / f"{s['sample_key']}.webp"
        if dest.exists():
            continue
        src = RAW / s["source_accession"] / f"{s['source_accession']}_{s['sample_key']}_tissue_hires_image.png.gz"
        with gzip.open(src) as f:
            img = Image.open(io.BytesIO(f.read())).convert("RGB")
        w, h = img.size
        img = img.crop((int(w * .1), int(h * .08), int(w * .9), int(h * .88)))  # drop the fiducial-dot frame
        img.thumbnail((1100, 1100))
        # colour-to-alpha against white: the slide background becomes transparent, stain colours are preserved
        # exactly when composited over white (and look like ink on paper over any other surface)
        rgb = np.asarray(img, dtype=np.float32)
        alpha = np.clip((255 - rgb).max(axis=2, keepdims=True) / 255 * 1.15, 1e-3, 1)
        colour = np.clip(255 - (255 - rgb) / alpha, 0, 255)
        alpha[alpha < 0.07] = 0  # slide-glass noise: invisible, but expensive to encode
        colour[alpha[..., 0] == 0] = 255
        rgba = np.concatenate([colour, alpha * 255], axis=2).astype(np.uint8)
        Image.fromarray(rgba, "RGBA").save(dest, "WEBP", quality=74, alpha_quality=60, method=6)


def spot_maps():
    """Per-section spot coordinates with observed and predicted program scores (rounded: display only)."""
    out = PUBLIC / "spots"
    out.mkdir(parents=True, exist_ok=True)
    pred = pd.read_csv(ROOT / "data" / "processed" / "spot_predictions.csv.gz")
    for sample, d in pred.groupby("sample"):
        (out / f"{sample}.json").write_text(json.dumps({
            "x": d.x.round().astype(int).tolist(), "y": d.y.round().astype(int).tolist(),
            "observed": d.target.round(3).tolist(), "expression": d.pred_expression.round(3).tolist(),
            "spatial": d.pred_expression_spatial.round(3).tolist(),
        }, separators=(",", ":")))


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    with psycopg.connect(DATABASE_URL) as con:
        con.execute("SET ROLE omnievidence_reader")  # read-only role (migration 0004)
        v = con.execute("SELECT max(dataset_version_id) FROM dataset_versions JOIN datasets USING (dataset_id) "
                        "WHERE accession = 'GSE301720'").fetchone()[0]
        samples = rows(con, sql="SELECT sa.sample_key, sa.source_accession, sa.tissue_site, sl.value AS response, "
                                "ts.n_spots_in_tissue AS spots FROM subjects su JOIN samples sa USING (subject_id) "
                                "JOIN tissue_sections ts USING (sample_id) JOIN subject_labels sl USING (subject_id) "
                                "WHERE su.dataset_version_id = %(v)s ORDER BY sa.source_accession", v=v)
        tests = subprocess.run(["uv", "run", "pytest", "--collect-only", "-q"], capture_output=True, text=True, cwd=ROOT).stdout
        n_tests = int(re.search(r"(\d+) tests? collected", tests).group(1))
        catalog = rows(con, "q17_schema_catalog")
        write("overview", {**rows(con, "q14_registry_overview")[0], "tables": len(catalog), "tests": n_tests,
                           "manifest": rows(con, "q01b_verify_manifest", dataset_version_id=v)[0],
                           "exported_at": datetime.now().isoformat(timespec="minutes")})
        write("cohort", {"samples": samples,
                         "compare": rows(con, "q06_cohort_compare", dataset_version_id=v, label_name="response status"),
                         "summary": rows(con, "q05_cohort_summary", dataset_version_id=v, label_name="response status")})
        write("registry", {"catalog": catalog, "audit_rollup": rows(con, "q12_audit_rollup"),
                           "imports": rows(con, "q02_import_status", accession="GSE301720"),
                           "recent_audit": rows(con, sql="SELECT audit_event_id, event_time, actor, action, entity_table, "
                                                         "entity_id, details ->> 'from' AS from_status FROM audit_events "
                                                         "ORDER BY audit_event_id DESC LIMIT 12")})
        metric_ids = [r["metric_id"] for r in rows(con, sql="SELECT metric_id FROM metrics WHERE fold IS NULL ORDER BY metric_id")]
        write("lineage", {"metrics": [rows(con, "q03_metric_lineage", metric_id=m)[0] for m in metric_ids],
                          "impact": rows(con, "q04_version_impact", dataset_version_id=v)})
        write("benchmarks", rows(con, "q15_benchmark_summary"))
        exps = rows(con, sql="SELECT experiment_id, name, task_definition, label_definition_id IS NOT NULL AS labelled "
                             "FROM experiments ORDER BY experiment_id")
        write("science", [{**e, "metrics": rows(con, "q16_experiment_metrics", experiment_id=e["experiment_id"])} for e in exps])
    tissue_images(samples)
    spot_maps()
    print(f"exported {len(catalog)} tables, {len(metric_ids)} metrics, {len(samples)} sections, {n_tests} tests")


if __name__ == "__main__":
    main()
