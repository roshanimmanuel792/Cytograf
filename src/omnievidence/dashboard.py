"""OmniEvidence dashboard. Every query is a named, parameterized file in db/queries/, run as the least-privilege app role.

Run: uv run streamlit run src/omnievidence/dashboard.py
"""
from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.graph_objects as go
import psycopg
import streamlit as st

from omnievidence.db import DATABASE_URL, ROOT, query

# Reference palette (dataviz skill, validated): categorical slots in fixed order, one sequential blue ramp.
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
INK, INK2, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e0", "#fcfcfb"
SEQ = [[0, "#cde2fb"], [0.33, "#86b6ef"], [0.66, "#2a78d6"], [1, "#0d366b"]]
GROUP = {"Responder": BLUE, "Non-Responder": ORANGE}
FAMILY = {"expression": BLUE, "expression_spatial": ORANGE}
FAMILY_LABEL = {"expression": "Expression only", "expression_spatial": "Expression + spatial neighbours"}

st.set_page_config(page_title="OmniEvidence", page_icon=":material/hub:", layout="wide")
st.markdown(f"""<style>
.block-container {{padding-top: 2.2rem; max-width: 1280px;}}
h1, h2, h3 {{letter-spacing: -0.02em;}}
.hero {{border-radius: 18px; padding: 26px 30px; margin-bottom: 18px; color: #fff;
        background: linear-gradient(120deg, #0d366b 0%, #1c5cab 55%, #2a78d6 100%);}}
.hero h1 {{color: #fff; margin: 0 0 4px 0; font-size: 2.1rem;}}
.hero p {{color: #cde2fb; margin: 0; font-size: 1.02rem;}}
.tile {{background: #fff; border: 1px solid {GRID}; border-radius: 14px; padding: 14px 16px; height: 100%;}}
.tile .v {{font-size: 1.75rem; font-weight: 650; color: {INK}; line-height: 1.15; font-variant-numeric: tabular-nums;}}
.tile .l {{font-size: .78rem; color: {INK2}; text-transform: uppercase; letter-spacing: .06em; margin-top: 2px;}}
.chain {{border-left: 3px solid #b7d3f6; margin-left: 8px; padding-left: 18px;}}
.hop {{position: relative; background: #fff; border: 1px solid {GRID}; border-radius: 12px; padding: 10px 14px; margin: 0 0 10px 0;}}
.hop:before {{content: ""; position: absolute; left: -26px; top: 15px; width: 11px; height: 11px; border-radius: 50%;
             background: {BLUE}; border: 2px solid {SURFACE};}}
.hop .k {{font-size: .72rem; color: {MUTED}; text-transform: uppercase; letter-spacing: .07em;}}
.hop .t {{font-weight: 600; color: {INK};}}
.hop code {{font-size: .78rem;}}
.caveat {{background: #fff7e6; border: 1px solid #f3d38b; border-radius: 12px; padding: 12px 16px; color: #5c4400;}}
.pill {{display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .78rem; font-weight: 600;}}
</style>""", unsafe_allow_html=True)


@st.cache_data(ttl=30)
def q(name: str, **params) -> pd.DataFrame:
    with psycopg.connect(DATABASE_URL) as c:
        c.execute("SET ROLE omnievidence_app")  # read path runs with the app's privileges only
        cur = c.execute(query(name), params or None)
        return pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])


@st.cache_data(ttl=30)
def sql(text: str, **params) -> pd.DataFrame:
    with psycopg.connect(DATABASE_URL) as c:
        c.execute("SET ROLE omnievidence_app")
        cur = c.execute(text, params or None)
        return pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])


def style(fig, height=360, legend=True):
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=36, b=8), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Inter, Segoe UI, sans-serif", size=13, color=INK2),
                      showlegend=legend, legend=dict(orientation="h", y=1.08, x=0, title=None),
                      hoverlabel=dict(bgcolor="#fff", bordercolor=GRID, font_color=INK), bargap=0.35)
    fig.update_xaxes(showgrid=False, linecolor=GRID, tickcolor=GRID, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, gridwidth=1, linecolor=GRID, zeroline=False)
    return fig


def tiles(items):
    for col, (label, value) in zip(st.columns(len(items)), items):
        col.markdown(f'<div class="tile"><div class="v">{value}</div><div class="l">{label}</div></div>', unsafe_allow_html=True)


def hero(title, subtitle):
    st.markdown(f'<div class="hero"><h1>{title}</h1><p>{subtitle}</p></div>', unsafe_allow_html=True)


def latest_experiment(prefix):
    df = sql("SELECT experiment_id, name FROM experiments WHERE name LIKE %(p)s ORDER BY experiment_id DESC LIMIT 1", p=prefix + "%")
    return None if df.empty else df.iloc[0]


def version_id():
    df = sql("SELECT max(dataset_version_id) AS v FROM dataset_versions dv JOIN datasets d USING (dataset_id) "
             "WHERE d.accession = 'GSE301720'")
    return None if df.empty or pd.isna(df.v[0]) else int(df.v[0])


# ---------------------------------------------------------------- pages
def overview():
    hero("OmniEvidence", "A PostgreSQL research-data registry with versioning, provenance, integrity and measured performance. "
         "SpatialRx supplies the spatial-transcriptomics workload: GSE301720, 10x Visium HNSCC.")
    o = q("q14_registry_overview").iloc[0]
    tiles([("Dataset versions", f"{o.versions:,}"), ("Files checksummed", f"{o.files:,}"),
           ("Raw data registered", f"{o.bytes / 1e6:,.0f} MB"), ("Patients", f"{o.subjects:,}"), ("Tissue spots", f"{o.spots:,}")])
    st.write("")
    tiles([("Experiments", f"{o.experiments:,}"), ("Evaluation runs", f"{o.evaluation_runs:,}"), ("Metrics", f"{o.metrics:,}"),
           ("Audit events", f"{o.audit_events:,}"), ("Benchmark timings", f"{o.benchmark_measurements:,}")])
    v = version_id()
    if v is None:
        st.info("No GSE301720 version registered yet: run `uv run python -m omnievidence.ingest data/raw/GSE301720 GSE301720 v1-full`.")
        return
    st.subheader("Cohort")
    left, right = st.columns([1.15, 1])
    per = sql("SELECT sa.sample_key, sa.tissue_site, sl.value AS response, ts.n_spots_in_tissue AS spots "
              "FROM subjects su JOIN samples sa USING (subject_id) JOIN tissue_sections ts USING (sample_id) "
              "JOIN subject_labels sl USING (subject_id) WHERE su.dataset_version_id = %(v)s ORDER BY sl.value, ts.n_spots_in_tissue DESC", v=v)
    fig = go.Figure()
    for grp, color in GROUP.items():
        d = per[per.response == grp]
        fig.add_bar(x=d.sample_key, y=d.spots, name=grp, marker=dict(color=color, cornerradius=4),
                    customdata=d.tissue_site, hovertemplate="<b>%{x}</b><br>%{y:,} in-tissue spots<br>%{customdata}<extra>" + grp + "</extra>")
    fig.update_layout(title=dict(text="In-tissue spots per patient (one section each)", font=dict(size=14, color=INK)))
    left.plotly_chart(style(fig), width="stretch")
    comp = q("q06_cohort_compare", dataset_version_id=v, label_name="response status")
    right.markdown("**Patient-level comparison (Q6)** — aggregated per patient first, so no pseudo-replication")
    right.dataframe(comp.rename(columns={"label_value": "group", "n_subjects": "patients", "median_spots_per_subject": "median spots",
                                         "min_spots": "min", "max_spots": "max"}), hide_index=True, width="stretch")
    right.markdown("**Cohort summary with subtotals (Q5, `GROUPING SETS`)**")
    right.dataframe(q("q05_cohort_summary", dataset_version_id=v, label_name="response status"), hide_index=True, width="stretch")
    st.markdown('<div class="caveat"><b>Scope.</b> 8 patients, one label each (4 vs 4), with tissue site and slide unverified as confounders. '
                'Every number here is descriptive; no predictive claim about treatment response is supported.</div>', unsafe_allow_html=True)


def provenance():
    hero("Provenance", "Trace any metric back to the exact files, code and configuration that produced it, and forward to what a dataset version affects.")
    metrics = sql("SELECT m.metric_id, e.name, m.metric_name, fs.feature_family, m.fold, round(m.value::numeric, 4) AS value "
                  "FROM metrics m JOIN evaluation_runs er USING (evaluation_run_id) JOIN experiments e USING (experiment_id) "
                  "JOIN feature_sets fs USING (feature_set_id) WHERE m.fold IS NULL ORDER BY m.metric_id DESC")
    if metrics.empty:
        st.info("No metrics yet: run `uv run python -m omnievidence.spatialrx`.")
        return
    labels = {r.metric_id: f"#{r.metric_id} · {r.metric_name} = {r.value} · {r.feature_family} · {r.name}" for r in metrics.itertuples()}
    mid = st.selectbox("Metric", list(labels), format_func=labels.get)
    lin = q("q03_metric_lineage", metric_id=int(mid)).iloc[0]
    left, right = st.columns([1.1, 1])
    hops = [("Metric", f"{lin.metric_name} = {lin.value:.4f}", f"n_subjects {lin.n_subjects}"),
            ("Evaluation run", f"#{lin.evaluation_run_id}", f"code <code>{lin.eval_revision}</code>"),
            ("Model", lin.model_family, f"config <code>{lin.model_cfg}…</code>"),
            ("Split", lin.strategy.replace("_", " "), f"{lin.n_folds} folds, grouped by patient"),
            ("Feature set", f"{lin.feature_family} v{lin.fs_version}", ""),
            ("Artifact", f"<code>{lin.artifact_uri}</code>", f"sha256 <code>{lin.artifact_sha}…</code>"),
            ("Processing run", f"#{lin.processing_run_id} · {lin.pipeline_name} {lin.pipeline_version}", f"code <code>{lin.pipeline_revision}</code>"),
            ("Dataset version", f"{lin.accession} · {lin.version_label}", f"manifest <code>{lin.content_checksum}…</code>")]
    left.markdown("**Forward lineage (Q3: 9 joins, every hop a NOT NULL foreign key)**")
    left.markdown('<div class="chain">' + "".join(
        f'<div class="hop"><div class="k">{k}</div><div class="t">{t}</div><div>{s}</div></div>' for k, t, s in hops) + "</div>",
        unsafe_allow_html=True)
    v = version_id()
    right.markdown("**Impact analysis (Q4)**: everything derived from this dataset version")
    imp = q("q04_version_impact", dataset_version_id=v)
    right.dataframe(imp, hide_index=True, width="stretch")
    right.markdown("**Manifest integrity (Q1b)**: SHA-256 recomputed inside PostgreSQL")
    man = q("q01b_verify_manifest", dataset_version_id=v).iloc[0]
    ok = bool(man.manifest_matches)
    right.markdown(f'<span class="pill" style="background:{"#e3f4ec" if ok else "#fde8e8"};color:{"#0b6b46" if ok else "#9b1c1c"}">'
                   f'{"✓ checksum matches" if ok else "✗ checksum mismatch"}</span> &nbsp; {man.n_files} files · {float(man.total_bytes) / 1e6:,.1f} MB',
                   unsafe_allow_html=True)


def experiments():
    hero("Experiments", "Leave-one-patient-out evaluations. Every spot of a patient stays on the same side of each split.")
    exp = latest_experiment("spatial-context-tcell")
    if exp is None:
        st.info("No experiments yet: run `uv run python -m omnievidence.spatialrx`.")
        return
    m = q("q16_experiment_metrics", experiment_id=int(exp.experiment_id))
    agg = m[m.fold.isna()]
    st.subheader("Task A: does spatial context help predict a T-cell program?")
    cols = st.columns(4)
    for i, (fam, metric) in enumerate([(f, mm) for mm in ("pearson_r", "r2") for f in ("expression", "expression_spatial")]):
        r = agg[(agg.feature_family == fam) & (agg.metric_name == metric)].iloc[0]
        cols[i].markdown(f'<div class="tile"><div class="v" style="color:{FAMILY[fam]}">{r.value:.3f}</div>'
                         f'<div class="l">{metric} · {FAMILY_LABEL[fam]}</div>'
                         f'<div style="font-size:.8rem;color:{MUTED};margin-top:4px">95% CI {r.ci_low:.3f}–{r.ci_high:.3f} · '
                         f'{r.n_subjects} patients</div></div>', unsafe_allow_html=True)
    folds = m[m.fold.notna() & (m.metric_name == "pearson_r")].pivot_table(index="subject_key", columns="feature_family", values="value")
    folds = folds.sort_values("expression")
    fig = go.Figure()
    for s, row in folds.iterrows():  # slope segment per patient
        fig.add_scatter(x=[row.expression, row.expression_spatial], y=[s, s], mode="lines",
                        line=dict(color=GRID, width=2), showlegend=False, hoverinfo="skip")
    for fam in ("expression", "expression_spatial"):
        fig.add_scatter(x=folds[fam], y=folds.index, mode="markers", name=FAMILY_LABEL[fam],
                        marker=dict(color=FAMILY[fam], size=12, line=dict(color=SURFACE, width=2)),
                        hovertemplate="<b>%{y}</b><br>Pearson r %{x:.3f}<extra>" + FAMILY_LABEL[fam] + "</extra>")
    fig.update_layout(title=dict(text="Held-out Pearson r per patient (each row = one fold)", font=dict(size=14, color=INK)))
    fig.update_xaxes(title="Pearson r on the held-out patient's spots", gridcolor=GRID, showgrid=True)
    st.plotly_chart(style(fig, height=380), width="stretch")
    delta = (folds.expression_spatial - folds.expression)
    st.markdown(f"Spatial context changed held-out r by **{delta.median():+.3f}** (median over patients; "
                f"improved in **{(delta > 0).sum()} of {len(delta)}** patients). The spatial model was not required to win.")
    st.markdown('<div class="caveat"><b>Why is R² negative while r is ~0.5?</b> Within a held-out patient the model orders spots '
                'reasonably well (correlation), but its predictions sit at the wrong overall level for that patient, so squared error '
                'exceeds that of predicting the patient\'s own mean. This is consistent with between-patient shifts the model cannot '
                'learn from 7 training patients. Neither number supports a clinical claim.</div>', unsafe_allow_html=True)

    st.subheader("Spatial map")
    pred = pd.read_csv(ROOT / "data" / "processed" / "spot_predictions.csv.gz")
    sample = st.selectbox("Patient section", sorted(pred["sample"].unique()))
    d = pred[pred["sample"] == sample]
    panels = st.columns(3)
    lo, hi = d.target.quantile(0.01), d.target.quantile(0.99)
    for col, (field, title) in zip(panels, [("target", "Observed program score"), ("pred_expression", "Predicted · expression only"),
                                            ("pred_expression_spatial", "Predicted · + spatial")]):
        f = go.Figure(go.Scattergl(x=d.x, y=d.y, mode="markers", marker=dict(color=d[field], colorscale=SEQ, cmin=lo, cmax=hi, size=5,
                                   colorbar=dict(thickness=8, len=0.7) if field == "target" else None, showscale=field == "target"),
                                   hovertemplate="score %{marker.color:.2f}<extra></extra>"))
        f.update_yaxes(autorange="reversed", visible=False, scaleanchor="x")
        f.update_xaxes(visible=False)
        f.update_layout(title=dict(text=title, font=dict(size=13, color=INK)))
        col.plotly_chart(style(f, height=340, legend=False), width="stretch")

    st.subheader("Task C: responder classifier (negative control)")
    c = latest_experiment("responder-negative-control")
    cm = q("q16_experiment_metrics", experiment_id=int(c.experiment_id))
    auc = cm[cm.metric_name == "roc_auc"].value.iloc[0]
    p = cm[cm.metric_name == "permutation_p"].value.iloc[0]
    tiles([("LOPO ROC AUC", f"{auc:.3f}"), ("Permutation p (1,000 shuffles)", f"{p:.3f}"), ("Patients", "8 (4 vs 4)")])
    st.write("")
    st.markdown('<div class="caveat"><b>Read this as a negative control.</b> With 8 patients each fold tests one person, and the '
                'smallest attainable p-value for a perfect 4-vs-4 separation is about 1/70. This run exists to exercise the lineage '
                'and metric tables honestly, not to predict immunotherapy response.</div>', unsafe_allow_html=True)


def benchmarks():
    hero("Benchmarks", "Index decisions made by measurement: SYNTHETIC metadata at 10⁶ metrics, 20 timed sweeps, correctness checked first.")
    b = q("q15_benchmark_summary")
    if b.empty:
        st.info("No benchmark runs yet: run `uv run python benchmarks/run.py S M`.")
        return
    profiles = sorted(b.scale_profile.unique(), key=lambda s: (s[0] != "M", s))
    prof = st.segmented_control("Scale profile / physical layout", profiles, default=profiles[0])
    d = b[b.scale_profile == prof]
    for scen, g in d.groupby("scenario", sort=True):
        st.markdown(f"**{scen} · {g.workload_id.iloc[0]}** — {g.question.iloc[0]}")
        left, right = st.columns([1.5, 1])
        colors = [MUTED if v == "baseline" else (BLUE if "faster" in str(dec) else "#b4b2a9")
                  for v, dec in zip(g.variant, g.decision)]
        fig = go.Figure(go.Bar(y=g.variant, x=g.median_ms, orientation="h", marker=dict(color=colors, cornerradius=4),
                               error_x=dict(type="data", symmetric=False, array=g.q3_ms - g.median_ms,
                                            arrayminus=g.median_ms - g.q1_ms, color=INK2, thickness=1.5, width=4),
                               customdata=g[["q1_ms", "q3_ms", "reps"]],
                               hovertemplate="<b>%{y}</b><br>median %{x:.2f} ms<br>IQR %{customdata[0]:.2f}–%{customdata[1]:.2f} ms"
                                             "<br>%{customdata[2]} repetitions<extra></extra>"))
        fig.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
        fig.update_xaxes(title="median ms per sweep (whiskers = IQR)", showgrid=True, gridcolor=GRID)
        left.plotly_chart(style(fig, height=70 + 46 * len(g), legend=False), width="stretch")
        right.dataframe(g.assign(index=g.index_bytes.map(lambda x: "–" if not x else f"{x / 1024:,.0f} KiB"),
                                  decision=g.decision.str.split(" (", regex=False).str[0])[
            ["variant", "median_ms", "index", "decision"]].round(2), hide_index=True, width="stretch")
    st.caption("Blue = faster than baseline with disjoint IQRs (the pre-stated adoption rule). Full report: "
               "benchmarks/reports/2026-10-24-index-benchmarks.md. Adopted indexes are in migration 0003.")


def operations():
    hero("Operations & audit", "Import lifecycle, health checks and a tamper-resistant audit trail written by triggers, not by the app.")
    v = sql("SELECT accession FROM datasets ORDER BY dataset_id")
    acc = st.selectbox("Dataset", v.accession.tolist()) if not v.empty else None
    if acc:
        st.markdown("**Import attempts (Q2, latest per idempotency key)**")
        st.dataframe(q("q02_import_status", accession=acc), hide_index=True, width="stretch")
    left, right = st.columns(2)
    now = datetime.now(timezone.utc)
    left.markdown("**Health check (Q8)**: stale or failed imports, orphaned artifacts")
    h = q("q08_health_check", as_of=now, stale_after=timedelta(hours=6))
    if h.empty:  # a bare conditional expression would be rendered by Streamlit "magic"
        left.success("No findings.")
    else:
        left.dataframe(h, hide_index=True, width="stretch")
    right.markdown("**Audit transitions (Q12)**")
    a = q("q12_audit_rollup")
    fig = go.Figure()
    for i, (state, color) in enumerate([("status:pending", "#b7d3f6"), ("status:running", "#5598e7"),
                                        ("status:succeeded", "#1c5cab"), ("status:failed", ORANGE)]):
        s = a[a.action == state]
        if not s.empty:
            fig.add_bar(x=s.entity_table, y=s.n, name=state.split(":")[1], marker=dict(color=color, cornerradius=4))
    right.plotly_chart(style(fig.update_layout(barmode="group"), height=300), width="stretch")
    st.markdown("**Recent audit events**")
    st.dataframe(sql("SELECT audit_event_id, event_time, actor, action, entity_table, entity_id, details ->> 'from' AS from_status "
                     "FROM audit_events ORDER BY audit_event_id DESC LIMIT 25"), hide_index=True, width="stretch")


pg = st.navigation([st.Page(overview, title="Overview", icon=":material/space_dashboard:", default=True), st.Page(provenance, title="Provenance", icon=":material/account_tree:"),
                    st.Page(experiments, title="Experiments", icon=":material/science:"), st.Page(benchmarks, title="Benchmarks", icon=":material/speed:"),
                    st.Page(operations, title="Operations & audit", icon=":material/verified_user:")])
st.sidebar.markdown(f"<div style='color:{MUTED};font-size:.8rem'>PostgreSQL · role <code>omnievidence_app</code><br>"
                    "read-only path, parameterized queries</div>", unsafe_allow_html=True)
pg.run()
