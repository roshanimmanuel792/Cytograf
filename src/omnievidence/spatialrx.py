"""SpatialRx: GSE301720 preprocessing and two leave-one-patient-out evaluations, with lineage registered in PostgreSQL.

Task A (design review 9.1): predict a per-spot T-cell/cytotoxic program score from (a) the spot's own expression vs
(b) own + spatial-neighbour expression. Target genes are excluded from features; gene selection and PCA are fit on
training patients only. Task C (9.3): patient-level responder classifier, a NEGATIVE CONTROL with a permutation test.
Compute runs outside transactions; each registration is one short transaction (design review section 4).
Usage: uv run python -m omnievidence.spatialrx
"""
import hashlib
import json
import platform
import subprocess
from pathlib import Path

import anndata as ad
import numpy as np
import pandas as pd
import psycopg
import scanpy as sc
import scipy.sparse as sp
import sklearn
from psycopg.types.json import Jsonb
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import r2_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

from omnievidence.db import DATABASE_URL, ROOT

RAW = ROOT / "data" / "raw" / "GSE301720"
OUT = ROOT / "data" / "processed"
TARGET_GENES = ["CD3D", "CD3E", "CD2", "CD8A", "GZMA", "GZMB", "NKG7", "PRF1", "CCL5"]
N_HVG, N_PCS, RIDGE_ALPHA, SEED, N_PERM = 2000, 30, 10.0, 0, 1000
rng = np.random.default_rng(SEED)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_rev() -> str:
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()


def load(con) -> ad.AnnData:
    """One AnnData of in-tissue spots for every section registered in the latest GSE301720 version."""
    meta = con.execute(
        "SELECT dv.dataset_version_id, su.subject_key, sa.sample_key, sa.source_accession, sa.tissue_site, sl.value "
        "FROM dataset_versions dv JOIN datasets d USING (dataset_id) JOIN subjects su USING (dataset_version_id) "
        "JOIN samples sa USING (subject_id) JOIN subject_labels sl USING (subject_id) "
        "WHERE d.accession = 'GSE301720' AND dv.dataset_version_id = (SELECT max(dataset_version_id) FROM dataset_versions "
        "JOIN datasets USING (dataset_id) WHERE accession = 'GSE301720' AND version_label = 'v1-full') ORDER BY sa.sample_key").fetchall()
    parts = []
    for dv, subject, title, gsm, tissue, response in meta:
        a = sc.read_10x_mtx(RAW / gsm, prefix=f"{gsm}_{title}_", var_names="gene_symbols", make_unique=True)
        pos = pd.read_csv(RAW / gsm / f"{gsm}_{title}_tissue_positions_list.csv.gz", header=None, index_col=0,
                          names=["barcode", "in_tissue", "array_row", "array_col", "pxl_row", "pxl_col"])
        a.obs = a.obs.join(pos.loc[a.obs_names])
        a.obs_names = [f"{gsm}:{b}" for b in a.obs_names]
        a.obs = a.obs.assign(subject=subject, sample=title, tissue=tissue, response=response)
        parts.append(a)
    adata = ad.concat(parts, merge="same")
    adata.uns["dataset_version_id"] = int(meta[0][0])
    sc.pp.normalize_total(adata, target_sum=1e4)  # per-spot operations only: nothing is fit across patients here
    sc.pp.log1p(adata)
    adata.obsm["spatial"] = adata.obs[["pxl_col", "pxl_row"]].to_numpy()
    return adata


def neighbour_mean(adata: ad.AnnData, x: np.ndarray) -> np.ndarray:
    """Mean of x over the 6 hexagonal Visium neighbours within the same section (none across patients)."""
    out = np.zeros_like(x)
    obs = adata.obs.reset_index(drop=True)
    for _, idx in obs.groupby("sample").indices.items():
        sub = obs.iloc[idx]
        lookup = {(r, c): i for i, r, c in zip(idx, sub.array_row, sub.array_col)}
        for i, r, c in zip(idx, sub.array_row, sub.array_col):
            nb = [lookup[k] for k in ((r, c - 2), (r, c + 2), (r - 1, c - 1), (r - 1, c + 1), (r + 1, c - 1), (r + 1, c + 1))
                  if k in lookup]
            out[i] = x[nb].mean(axis=0) if nb else x[i]
    return out


def task_a(adata: ad.AnnData):
    genes = [g for g in TARGET_GENES if g in adata.var_names]
    y = np.asarray(adata[:, genes].X.mean(axis=1)).ravel()
    X = adata[:, ~adata.var_names.isin(genes)].X.tocsc()
    subjects = adata.obs["subject"].to_numpy()
    folds, preds = [], {"expression": np.zeros_like(y), "expression_spatial": np.zeros_like(y)}
    for k, held in enumerate(sorted(set(subjects))):
        test, train = subjects == held, subjects != held
        mean = np.asarray(X[train].mean(axis=0)).ravel()  # gene selection on training patients only
        var = np.asarray(X[train].power(2).mean(axis=0)).ravel() - mean ** 2
        hvg = np.argsort(var)[-N_HVG:]
        Z = X[:, hvg].toarray().astype(np.float32)
        pca = PCA(N_PCS, random_state=SEED).fit(Z[train])
        own = pca.transform(Z)
        both = np.hstack([own, neighbour_mean(adata, own)])
        for fam, F in (("expression", own), ("expression_spatial", both)):
            scaler = StandardScaler().fit(F[train])
            model = Ridge(alpha=RIDGE_ALPHA).fit(scaler.transform(F[train]), y[train])
            preds[fam][test] = model.predict(scaler.transform(F[test]))
        folds.append(dict(fold=k, subject=held, n=int(test.sum()),
                          **{f"{fam}_{m}": fn(y[test], preds[fam][test]) for fam in preds
                             for m, fn in (("pearson_r", lambda a, b: float(np.corrcoef(a, b)[0, 1])), ("r2", r2_score))}))
        print(f"  task A fold {k} {held}: r own={folds[-1]['expression_pearson_r']:.3f} "
              f"own+nbr={folds[-1]['expression_spatial_pearson_r']:.3f}", flush=True)
    return genes, y, preds, folds


def bootstrap_ci(values, n=2000):
    v = np.asarray(values)
    means = [rng.choice(v, len(v)).mean() for _ in range(n)]
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def task_c(adata: ad.AnnData):
    """Pseudobulk per patient -> LOPO logistic regression -> AUC; permutation test on the same pipeline."""
    subjects = sorted(adata.obs["subject"].unique())
    pb = np.vstack([np.asarray(adata[adata.obs["subject"] == s].X.mean(axis=0)).ravel() for s in subjects])
    labels = adata.obs.groupby("subject", observed=True)["response"].first().loc[subjects]
    y = (labels == "Responder").to_numpy().astype(int)

    def lopo(yy):
        scores = np.zeros(len(yy))
        for i in range(len(yy)):
            tr = np.arange(len(yy)) != i
            top = np.argsort(pb[tr].var(axis=0))[-500:]  # gene selection inside the fold
            scaler = StandardScaler().fit(pb[tr][:, top])
            clf = LogisticRegression(C=0.1, max_iter=2000).fit(scaler.transform(pb[tr][:, top]), yy[tr])
            scores[i] = clf.predict_proba(scaler.transform(pb[i:i + 1, top]))[0, 1]
        return roc_auc_score(yy, scores), scores

    auc, scores = lopo(y)
    null = np.array([lopo(rng.permutation(y))[0] for _ in range(N_PERM)])
    p = float((1 + (null >= auc).sum()) / (1 + N_PERM))
    print(f"  task C: LOPO AUC={auc:.3f}, permutation p={p:.3f} (n=8 patients: uninformative by design)", flush=True)
    return dict(auc=float(auc), p=p, scores=dict(zip(subjects, scores.tolist())), y=dict(zip(subjects, y.tolist())))


def register_all(con, adata, h5ad: Path, pred_csv: Path, genes, folds, c_res, env):
    rev = git_rev()
    dv = adata.uns["dataset_version_id"]
    cfg = {"normalize_total": 1e4, "log1p": True, "in_tissue_only": True}
    cfg_hash = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()
    with con.transaction():
        con.execute("SET LOCAL ROLE omnievidence_app")  # append-only provenance: the app role cannot UPDATE pipeline_versions
        # One row per code revision (SemVer build metadata); earlier runs keep pointing at the code that produced them.
        version = f"1.0.0+{rev}"
        con.execute("INSERT INTO pipeline_versions (pipeline_name, version, code_revision, environment) "
                    "VALUES ('spatialrx-preprocess', %s, %s, %s) ON CONFLICT (pipeline_name, version) DO NOTHING",
                    [version, rev, Jsonb(env)])
        pv = con.execute("SELECT pipeline_version_id FROM pipeline_versions WHERE pipeline_name = 'spatialrx-preprocess' "
                         "AND version = %s", [version]).fetchone()[0]
        pr = con.execute("INSERT INTO processing_runs (pipeline_version_id, dataset_version_id, config, config_hash) "
                         "VALUES (%s, %s, %s, %s) RETURNING processing_run_id", [pv, dv, Jsonb(cfg), cfg_hash]).fetchone()[0]
        con.execute("UPDATE processing_runs SET status = 'running', started_at = now() WHERE processing_run_id = %s", [pr])
        art = {}
        for kind, p, fmt in (("anndata", h5ad, "h5ad"), ("predictions", pred_csv, "csv.gz")):
            art[kind] = con.execute(
                "INSERT INTO artifacts (processing_run_id, dataset_version_id, artifact_type, uri, format, sha256, byte_size) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING artifact_id",
                [pr, dv, kind, p.relative_to(ROOT).as_posix(), fmt, sha256(p), p.stat().st_size]).fetchone()[0]
        con.execute("UPDATE processing_runs SET status = 'succeeded', finished_at = now() WHERE processing_run_id = %s", [pr])

        defs = {
            ("expression", 1): ({"spot_level": True, "hvg_on_train": N_HVG, "pca_on_train": N_PCS, "excluded_genes": genes}, N_PCS),
            ("expression_spatial", 1): ({"spot_level": True, "hvg_on_train": N_HVG, "pca_on_train": N_PCS,
                                         "neighbour_mean": "6 hex neighbours, same section", "excluded_genes": genes}, 2 * N_PCS),
            ("expression", 2): ({"patient_pseudobulk": True, "top_var_genes_on_train": 500}, 500),
        }
        fs = {k: con.execute("INSERT INTO feature_sets (artifact_id, dataset_version_id, feature_family, version, definition, n_features) "
                             "VALUES (%s, %s, %s, %s, %s, %s) RETURNING feature_set_id",
                             [art["anndata"], dv, k[0], k[1], Jsonb(d), n]).fetchone()[0] for k, (d, n) in defs.items()}
        con.execute("INSERT INTO metric_definitions VALUES ('pearson_r', true, 'Pearson correlation, held-out spots'), "
                    "('r2', true, 'Coefficient of determination, held-out spots'), ('roc_auc', true, 'Area under ROC'), "
                    "('permutation_p', false, 'Permutation p-value of the observed metric') ON CONFLICT DO NOTHING")
        label = con.execute("SELECT label_definition_id FROM label_definitions WHERE dataset_version_id = %s AND name = 'response status'",
                            [dv]).fetchone()[0]
        subj = dict(con.execute("SELECT subject_key, subject_id FROM subjects WHERE dataset_version_id = %s", [dv]).fetchall())
        ordered = sorted(subj)

        def experiment(name, label_id, task):
            e = con.execute("INSERT INTO experiments (name, dataset_version_id, label_definition_id, task_definition) "
                            "VALUES (%s, %s, %s, %s) RETURNING experiment_id", [name, dv, label_id, task]).fetchone()[0]
            s = con.execute("INSERT INTO splits (experiment_id, dataset_version_id, strategy, n_folds, seed) "
                            "VALUES (%s, %s, 'leave_one_subject_out', %s, %s) RETURNING split_id", [e, dv, len(ordered), SEED]).fetchone()[0]
            with con.cursor() as cur:
                cur.executemany("INSERT INTO split_assignments VALUES (%s, %s, %s, %s, %s)",
                                [(s, dv, k, subj[x], "test" if x == held else "train")
                                 for k, held in enumerate(ordered) for x in ordered])
            return e, s

        def model(family, config):
            h = hashlib.sha256(json.dumps({"family": family, **config}, sort_keys=True).encode()).hexdigest()
            con.execute("INSERT INTO model_configs (family, config, config_hash) VALUES (%s, %s, %s) "
                        "ON CONFLICT (config_hash) DO NOTHING", [family, Jsonb(config), h])
            return con.execute("SELECT model_config_id FROM model_configs WHERE config_hash = %s", [h]).fetchone()[0]

        def evaluation(e, s, m, f, metrics):
            r = con.execute("INSERT INTO evaluation_runs (experiment_id, split_id, model_config_id, feature_set_id, dataset_version_id, "
                            "code_revision, environment) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING evaluation_run_id",
                            [e, s, m, f, dv, rev, Jsonb(env)]).fetchone()[0]
            con.execute("UPDATE evaluation_runs SET status = 'running', started_at = now() WHERE evaluation_run_id = %s", [r])
            with con.cursor() as cur:
                cur.executemany("INSERT INTO metrics (evaluation_run_id, metric_name, partition, fold, value, ci_low, ci_high, "
                                "ci_method, n_subjects, n_observations) VALUES (%s, %s, 'test', %s, %s, %s, %s, %s, %s, %s)",
                                [(r, *m_) for m_ in metrics])
            con.execute("UPDATE evaluation_runs SET status = 'succeeded', finished_at = now() WHERE evaluation_run_id = %s", [r])

        n_spots = sum(f["n"] for f in folds)
        ea, sa = experiment(f"spatial-context-tcell-{rev}", None,
                            f"Spot-level regression of mean log-expression of {', '.join(genes)} (T-cell/cytotoxic program) "
                            "from other genes; expression-only vs expression + 6-neighbour mean; leave-one-patient-out.")
        ridge = model("ridge", {"alpha": RIDGE_ALPHA, "standardize": True})
        for fam in ("expression", "expression_spatial"):
            rows = []
            for metric in ("pearson_r", "r2"):
                vals = [f[f"{fam}_{metric}"] for f in folds]
                rows += [(metric, f["fold"], f[f"{fam}_{metric}"], None, None, None, 1, f["n"]) for f in folds]
                lo, hi = bootstrap_ci(vals)
                rows.append((metric, None, float(np.mean(vals)), lo, hi, "percentile bootstrap over patients", len(folds), n_spots))
            evaluation(ea, sa, ridge, fs[(fam, 1)], rows)

        ec, sc_ = experiment(f"responder-negative-control-{rev}", label,
                             "NEGATIVE CONTROL: patient-level Responder vs Non-Responder from pseudobulk expression, "
                             "leave-one-patient-out, permutation test. 8 patients cannot support a predictive claim.")
        logit = model("logistic_regression", {"C": 0.1, "standardize": True, "top_var_genes": 500})
        evaluation(ec, sc_, logit, fs[("expression", 2)],
                   [("roc_auc", None, c_res["auc"], None, None, None, 8, 8),
                    ("permutation_p", None, c_res["p"], None, None, None, 8, 8)])
    return ea, ec


def main():
    env = {"python": platform.python_version(), "scanpy": sc.__version__, "anndata": ad.__version__,
           "sklearn": sklearn.__version__, "numpy": np.__version__, "seed": SEED}
    OUT.mkdir(parents=True, exist_ok=True)
    with psycopg.connect(DATABASE_URL, autocommit=True) as con:
        adata = load(con)
    print(f"loaded {adata.n_obs} spots x {adata.n_vars} genes from {adata.obs['subject'].nunique()} patients", flush=True)
    h5ad = OUT / "gse301720_lognorm.h5ad"
    adata.write_h5ad(h5ad, compression="gzip")
    genes, y, preds, folds = task_a(adata)
    c_res = task_c(adata)
    pred_csv = OUT / "spot_predictions.csv.gz"
    pd.DataFrame({"spot": adata.obs_names, "subject": adata.obs["subject"].to_numpy(), "sample": adata.obs["sample"].to_numpy(),
                  "response": adata.obs["response"].to_numpy(), "x": adata.obs["pxl_col"].to_numpy(),
                  "y": adata.obs["pxl_row"].to_numpy(), "target": y, "pred_expression": preds["expression"],
                  "pred_expression_spatial": preds["expression_spatial"]}).to_csv(pred_csv, index=False)
    with psycopg.connect(DATABASE_URL) as con:
        ea, ec = register_all(con, adata, h5ad, pred_csv, genes, folds, c_res, env)
    print(f"registered experiments {ea} (task A) and {ec} (task C)")


if __name__ == "__main__":
    main()
