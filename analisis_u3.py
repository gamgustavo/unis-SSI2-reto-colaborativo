"""Análisis estadístico de la Unidad 3: descriptivo, supuestos, inferencia, tamaños de efecto e intervalos.

Lee dataset.csv (generado por preprocess.py). Escribe resultados_u3.json (cifras citadas en el informe),
resultados_u3.md (salida legible) y las figuras fig_u3_*.png. Semilla fija para los bootstrap.
Uso: python analisis_u3.py
"""
import json
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint

warnings.filterwarnings("ignore")
BASE = Path(__file__).parent
RNG = np.random.default_rng(42)
df = pd.read_csv(BASE / "dataset.csv")
a = df[df.analizable].copy()
a["y"] = a.vulnerable_bandit_mh.astype(int)
a["n_total"] = a.n_bandit + a.n_ruff
a["t"] = pd.to_datetime(a.timestamp_utc)
R = {}  # cifras para el informe
md = ["# Resultados de la Unidad 3 (generado por analisis_u3.py)\n"]
ctrl, seg = a[a.condicion == "control"], a[a.condicion == "seguridad"]
MODELOS = ["deepseek32", "novapro", "mistral3"]


def wilson(x, n):
    lo, hi = proportion_confint(x, n, method="wilson")
    return float(lo), float(hi)


def forma(x):
    return dict(n=int(len(x)), media=float(x.mean()), mediana=float(x.median()), de=float(x.std(ddof=1)),
                min=float(x.min()), q1=float(x.quantile(.25)), q3=float(x.quantile(.75)), max=float(x.max()),
                asimetria=float(stats.skew(x)), curtosis=float(stats.kurtosis(x)))


# ---------------------------------------------------------------- 1. Descriptivo
desc = {}
for var in ["n_total", "lineas_codigo", "tokens_salida", "latencia_ms"]:
    desc[var] = {c: forma(g[var]) for c, g in a.groupby("condicion")}
    desc[var]["global"] = forma(a[var])
R["desc"] = desc
prop = {}
for c, g in a.groupby("condicion"):
    x, n = int(g.y.sum()), len(g)
    prop[c] = dict(x=x, n=n, p=x / n, ic=wilson(x, n))
for (m, c), g in a.groupby(["modelo", "condicion"]):
    x, n = int(g.y.sum()), len(g)
    prop[f"{m}|{c}"] = dict(x=x, n=n, p=x / n, ic=wilson(x, n))
R["prop"] = prop
R["frecuencia_n_total"] = a.n_total.value_counts().sort_index().to_dict()
R["ceros_n_total"] = {c: float((g.n_total == 0).mean()) for c, g in a.groupby("condicion")}

# ---------------------------------------------------------------- 2. Supuestos
sup = {}
for c, g in a.groupby("condicion"):
    w = stats.shapiro(g.n_total)
    sup[f"shapiro_n_total_{c}"] = dict(W=float(w.statistic), p=float(w.pvalue))
    d = stats.normaltest(g.n_total)
    sup[f"dagostino_n_total_{c}"] = dict(k2=float(d.statistic), p=float(d.pvalue))
lev = stats.levene(ctrl.n_total, seg.n_total, center="median")
sup["levene_n_total"] = dict(F=float(lev.statistic), p=float(lev.pvalue))
levm = stats.levene(*[g.n_total for _, g in a.groupby("modelo")], center="median")
sup["levene_modelos"] = dict(F=float(levm.statistic), p=float(levm.pvalue))
# Cell means por (tarea, modelo, condición) para ANOVA / t pareada
cel = a.groupby(["task_id", "modelo", "condicion"]).n_total.mean().unstack()
cel["dif"] = cel["control"] - cel["seguridad"]
sw = stats.shapiro(cel.dif)
sup["shapiro_dif_pareada"] = dict(W=float(sw.statistic), p=float(sw.pvalue), n=int(len(cel)))
celp = a.groupby(["task_id", "modelo", "condicion"]).y.mean().unstack()
celp["dif"] = celp["control"] - celp["seguridad"]
sw2 = stats.shapiro(celp.dif)
sup["shapiro_dif_prop_pareada"] = dict(W=float(sw2.statistic), p=float(sw2.pvalue))
# Independencia: agrupamiento por tarea (ICC) y autocorrelación por orden temporal
ols = smf.mixedlm("y ~ 1", a, groups=a.task_id).fit(reml=True)
vt, ve = float(ols.cov_re.iloc[0, 0]), float(ols.scale)
sup["icc_y_tarea"] = vt / (vt + ve)
ols2 = smf.mixedlm("n_total ~ 1", a, groups=a.task_id).fit(reml=True)
vt2, ve2 = float(ols2.cov_re.iloc[0, 0]), float(ols2.scale)
sup["icc_ntotal_tarea"] = vt2 / (vt2 + ve2)
b = a.sort_values("t")
sup["autocorr_lag1_y"] = float(np.corrcoef(b.y.values[:-1], b.y.values[1:])[0, 1])
sup["durbin_watson_y"] = float(sm.stats.durbin_watson(b.y.values - b.y.mean()))
# Esperados chi-cuadrado
ct = pd.crosstab(a.condicion, a.y)
exp = stats.chi2_contingency(ct, correction=False)[3]
sup["min_esperado_chi2"] = float(exp.min())
R["sup"] = sup

# ---------------------------------------------------------------- 3. Inferencia: proporción
inf = {}
x1, n1 = int(ctrl.y.sum()), len(ctrl)
x2, n2 = int(seg.y.sum()), len(seg)
p1, p2 = x1 / n1, x2 / n2
chi2, pchi, _, _ = stats.chi2_contingency(ct, correction=False)
chic, pchic, _, _ = stats.chi2_contingency(ct, correction=True)
orr, pf = stats.fisher_exact(ct.loc[["seguridad", "control"]].values)  # OR seguridad vs control
se_or = np.sqrt(1 / x1 + 1 / (n1 - x1) + 1 / x2 + 1 / (n2 - x2))
or_ = (x2 / (n2 - x2)) / (x1 / (n1 - x1))
inf["chi2"] = dict(chi2=float(chi2), gl=1, p=float(pchi), p_una_cola=float(pchi / 2), chi2_yates=float(chic), p_yates=float(pchic),
                   phi=float(np.sqrt(chi2 / len(a))))
inf["or"] = dict(or_=float(or_), lo=float(np.exp(np.log(or_) - 1.96 * se_or)), hi=float(np.exp(np.log(or_) + 1.96 * se_or)),
                 fisher_p=float(pf))
dr = p1 - p2
se_dr = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
inf["dif_riesgo"] = dict(dr=float(dr), lo=float(dr - 1.96 * se_dr), hi=float(dr + 1.96 * se_dr))
inf["rr"] = dict(rr=float(p2 / p1))
inf["h_cohen"] = float(2 * np.arcsin(np.sqrt(p1)) - 2 * np.arcsin(np.sqrt(p2)))
inf["nnt"] = float(1 / dr)
# Bootstrap por conglomerados (tareas) de la diferencia de riesgo
tareas = a.task_id.unique()
por_tarea = {t: g for t, g in a.groupby("task_id")}
dif_b = []
for _ in range(4000):
    muestra = RNG.choice(tareas, size=len(tareas), replace=True)
    g = pd.concat([por_tarea[t] for t in muestra])
    dif_b.append(g[g.condicion == "control"].y.mean() - g[g.condicion == "seguridad"].y.mean())
inf["dif_riesgo_boot_tarea"] = dict(lo=float(np.percentile(dif_b, 2.5)), hi=float(np.percentile(dif_b, 97.5)))
# GEE agrupado por tarea (efecto condicional de la condición, sin interacción)
g0 = smf.gee("y ~ C(condicion, Treatment('control')) + C(modelo)", groups="task_id", data=a,
             family=sm.families.Binomial(), cov_struct=sm.cov_struct.Exchangeable()).fit()
k = "C(condicion, Treatment('control'))[T.seguridad]"
inf["gee_cond"] = dict(b=float(g0.params[k]), or_=float(np.exp(g0.params[k])), lo=float(np.exp(g0.conf_int().loc[k, 0])),
                       hi=float(np.exp(g0.conf_int().loc[k, 1])), p=float(g0.pvalues[k]))
# Interacción condición x modelo: prueba conjunta de Wald
g1 = smf.gee("y ~ C(condicion, Treatment('control')) * C(modelo)", groups="task_id", data=a,
             family=sm.families.Binomial(), cov_struct=sm.cov_struct.Exchangeable()).fit()
nm = [n for n in g1.params.index if ":" in n]
wt = g1.wald_test(np.eye(len(g1.params))[[list(g1.params.index).index(n) for n in nm]], scalar=True)
inf["gee_interaccion"] = dict(chi2=float(wt.statistic), gl=len(nm), p=float(wt.pvalue))
# Efecto ajustado por longitud del código
a["ln_lineas"] = np.log(a.lineas_codigo.clip(lower=1))
g2 = smf.gee("y ~ C(condicion, Treatment('control')) + C(modelo) + ln_lineas", groups="task_id", data=a,
             family=sm.families.Binomial(), cov_struct=sm.cov_struct.Exchangeable()).fit()
inf["gee_ajustado"] = dict(or_=float(np.exp(g2.params[k])), lo=float(np.exp(g2.conf_int().loc[k, 0])),
                           hi=float(np.exp(g2.conf_int().loc[k, 1])), p=float(g2.pvalues[k]),
                           or_lineas=float(np.exp(g2.params["ln_lineas"])), p_lineas=float(g2.pvalues["ln_lineas"]))
# Por modelo (chi-cuadrado, corrección de Holm)
pm = []
for m in MODELOS:
    s = a[a.modelo == m]
    t_ = pd.crosstab(s.condicion, s.y)
    c2, pp, _, _ = stats.chi2_contingency(t_, correction=False)
    xa, na = int(s[s.condicion == "control"].y.sum()), int((s.condicion == "control").sum())
    xb, nb = int(s[s.condicion == "seguridad"].y.sum()), int((s.condicion == "seguridad").sum())
    pa, pb = xa / na, xb / nb
    ors = ((xb + .5) / (nb - xb + .5)) / ((xa + .5) / (na - xa + .5))
    se = np.sqrt(1 / (xa + .5) + 1 / (na - xa + .5) + 1 / (xb + .5) + 1 / (nb - xb + .5))
    pm.append(dict(modelo=m, p_control=pa, p_seg=pb, dif=pa - pb, chi2=float(c2), p=float(pp), or_=float(ors),
                   lo=float(np.exp(np.log(ors) - 1.96 * se)), hi=float(np.exp(np.log(ors) + 1.96 * se)),
                   h=float(2 * np.arcsin(np.sqrt(pa)) - 2 * np.arcsin(np.sqrt(pb)))))
adj = multipletests([r["p"] for r in pm], method="holm")[1]
for r, ap in zip(pm, adj):
    r["p_holm"] = float(ap)
inf["por_modelo"] = pm
# Entre modelos dentro de cada condición (chi-cuadrado)
ent = {}
for c in ["control", "seguridad"]:
    s = a[a.condicion == c]
    t_ = pd.crosstab(s.modelo, s.y)
    c2, pp, gl, _ = stats.chi2_contingency(t_, correction=False)
    ent[c] = dict(chi2=float(c2), gl=int(gl), p=float(pp), v=float(np.sqrt(c2 / len(s))))
inf["entre_modelos"] = ent

# ---------------------------------------------------------------- 4. Inferencia: número de hallazgos
cnt = {}
mw = stats.mannwhitneyu(ctrl.n_total, seg.n_total, alternative="two-sided")
cnt["mw"] = dict(U=float(mw.statistic), p=float(mw.pvalue), rbc=float(2 * mw.statistic / (len(ctrl) * len(seg)) - 1),
                 prob_sup=float(mw.statistic / (len(ctrl) * len(seg))))
# Hodges-Lehmann y bootstrap
dif = (ctrl.n_total.values[:, None] - seg.n_total.values[None, :]).ravel()
cnt["hl"] = float(np.median(dif))
bm = []
for _ in range(3000):
    bm.append(np.median(RNG.choice(ctrl.n_total.values, len(ctrl))) - np.median(RNG.choice(seg.n_total.values, len(seg))))
cnt["dif_medianas_ic"] = [float(np.percentile(bm, 2.5)), float(np.percentile(bm, 97.5))]
bmed = []
for _ in range(3000):
    bmed.append(RNG.choice(ctrl.n_total.values, len(ctrl)).mean() - RNG.choice(seg.n_total.values, len(seg)).mean())
cnt["dif_medias"] = float(ctrl.n_total.mean() - seg.n_total.mean())
cnt["dif_medias_ic"] = [float(np.percentile(bmed, 2.5)), float(np.percentile(bmed, 97.5))]
tw = stats.ttest_ind(ctrl.n_total, seg.n_total, equal_var=False)
sp = np.sqrt((ctrl.n_total.var(ddof=1) + seg.n_total.var(ddof=1)) / 2)
d = (ctrl.n_total.mean() - seg.n_total.mean()) / sp
se_d = np.sqrt((n1 + n2) / (n1 * n2) + d ** 2 / (2 * (n1 + n2)))
cnt["welch"] = dict(t=float(tw.statistic), gl=float(tw.df), p=float(tw.pvalue), d=float(d), d_lo=float(d - 1.96 * se_d), d_hi=float(d + 1.96 * se_d))
# Kruskal entre modelos
kw = stats.kruskal(*[g.n_total for _, g in a.groupby("modelo")])
cnt["kw"] = dict(H=float(kw.statistic), gl=2, p=float(kw.pvalue), eps2=float((kw.statistic - 3 + 1) / (len(a) - 3)))
# post hoc Mann-Whitney por pares (Holm)
ph = []
for m1, m2 in [("deepseek32", "novapro"), ("deepseek32", "mistral3"), ("novapro", "mistral3")]:
    r = stats.mannwhitneyu(a[a.modelo == m1].n_total, a[a.modelo == m2].n_total)
    ph.append(dict(par=f"{m1} vs {m2}", U=float(r.statistic), p=float(r.pvalue)))
adj = multipletests([x["p"] for x in ph], method="holm")[1]
for x, ap in zip(ph, adj):
    x["p_holm"] = float(ap)
cnt["posthoc"] = ph
# t pareada y Wilcoxon sobre medias por (tarea, modelo): n = 60
tp = stats.ttest_rel(cel.control, cel.seguridad)
dz = cel.dif.mean() / cel.dif.std(ddof=1)
ic = stats.t.interval(.95, len(cel) - 1, loc=cel.dif.mean(), scale=cel.dif.sem())
wx = stats.wilcoxon(cel.control, cel.seguridad)
cnt["pareada"] = dict(n=int(len(cel)), media_dif=float(cel.dif.mean()), ic=[float(ic[0]), float(ic[1])], t=float(tp.statistic), gl=int(len(cel) - 1),
                      p=float(tp.pvalue), dz=float(dz), W=float(wx.statistic), p_w=float(wx.pvalue))
wxp = stats.wilcoxon(celp.control, celp.seguridad)
cnt["pareada_prop"] = dict(W=float(wxp.statistic), p=float(wxp.pvalue), media_dif=float(celp.dif.mean()),
                           n_cero=int((celp.dif == 0).sum()), n_pos=int((celp.dif > 0).sum()), n_neg=int((celp.dif < 0).sum()))
# ANOVA factorial 2x3 sobre medias de celda (tarea x modelo x condición) con tarea como bloque
cc = a.groupby(["task_id", "modelo", "condicion"]).n_total.mean().reset_index()
mod = smf.ols("n_total ~ C(condicion) * C(modelo) + C(task_id)", data=cc).fit()
an = sm.stats.anova_lm(mod, typ=2)
aov = {}
for fila in ["C(condicion)", "C(modelo)", "C(condicion):C(modelo)"]:
    ss, ssr = an.loc[fila, "sum_sq"], an.loc["Residual", "sum_sq"]
    aov[fila] = dict(F=float(an.loc[fila, "F"]), gl1=int(an.loc[fila, "df"]), gl2=int(an.loc["Residual", "df"]),
                     p=float(an.loc[fila, "PR(>F)"]), eta2p=float(ss / (ss + ssr)))
cnt["anova"] = aov
R["inf"] = inf
R["cnt"] = cnt

# ---------------------------------------------------------------- 5. Asociación
aso = {}
for v, nom in [("lineas_codigo", "lineas"), ("tokens_salida", "tokens")]:
    r, pr = stats.spearmanr(a[v], a.n_total)
    boots = []
    for _ in range(2000):
        s = a.sample(len(a), replace=True, random_state=int(RNG.integers(1e9)))
        boots.append(stats.spearmanr(s[v], s.n_total)[0])
    aso[nom] = dict(rho=float(r), p=float(pr), lo=float(np.percentile(boots, 2.5)), hi=float(np.percentile(boots, 97.5)))
    for c, g in a.groupby("condicion"):
        aso[f"{nom}_{c}"] = float(stats.spearmanr(g[v], g.n_total)[0])
pb = stats.pointbiserialr(a.y, a.lineas_codigo)
aso["pb_lineas_y"] = dict(r=float(pb.statistic), p=float(pb.pvalue))
aso["lineas_por_cond"] = {c: float(g.lineas_codigo.median()) for c, g in a.groupby("condicion")}
mwl = stats.mannwhitneyu(seg.lineas_codigo, ctrl.lineas_codigo)
aso["mw_lineas"] = dict(U=float(mwl.statistic), p=float(mwl.pvalue), rbc=float(2 * mwl.statistic / (len(ctrl) * len(seg)) - 1))
R["aso"] = aso

# ---------------------------------------------------------------- 6. Sensibilidad (exclusión de reglas dominantes)
try:
    sens_md = (BASE / "sensibilidad.md").read_text(encoding="utf-8")
except FileNotFoundError:
    sens_md = ""
R["sens_md"] = sens_md

(BASE / "resultados_u3.json").write_text(json.dumps(R, indent=2, ensure_ascii=False), encoding="utf-8")

# ---------------------------------------------------------------- Figuras
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
COL = {"control": "#7F7F7F", "seguridad": "#1F5C99"}
NOMBRE = {"deepseek32": "DeepSeek V3.2", "novapro": "Amazon Nova Pro", "mistral3": "Mistral Large 3"}

# Fig 1: histograma de n_total por condición + QQ
fig, ax = plt.subplots(1, 3, figsize=(9, 3))
mx = int(a.n_total.max())
bins = np.arange(-0.5, min(mx, 14) + 1.5, 1)
for c in ["control", "seguridad"]:
    ax[0].hist(a[a.condicion == c].n_total.clip(upper=14), bins=bins, alpha=.65, color=COL[c], label=c)
ax[0].set_xlabel("Hallazgos por fragmento (14 = 14 o más)")
ax[0].set_ylabel("Fragmentos")
ax[0].legend(frameon=False)
ax[0].set_title("a) Distribución", fontsize=9)
bp = ax[1].boxplot([ctrl.n_total, seg.n_total], tick_labels=["control", "seguridad"], patch_artist=True, showfliers=True,
                   flierprops=dict(markersize=2))
for patch, c in zip(bp["boxes"], ["control", "seguridad"]):
    patch.set_facecolor(COL[c]); patch.set_alpha(.7)
ax[1].set_ylabel("Hallazgos por fragmento")
ax[1].set_title("b) Diagrama de caja", fontsize=9)
for c in ["control", "seguridad"]:
    s = np.sort(a[a.condicion == c].n_total.values)
    q = stats.norm.ppf((np.arange(1, len(s) + 1) - .5) / len(s))
    ax[2].plot(q, s, ".", ms=3, color=COL[c], label=c)
ax[2].set_xlabel("Cuantiles teóricos (normal)")
ax[2].set_ylabel("Cuantiles observados")
ax[2].set_title("c) Gráfico Q-Q", fontsize=9)
plt.tight_layout()
plt.savefig(BASE / "fig_u3_1_distribucion.png", dpi=200)
plt.close()

# Fig 2: proporciones con IC de Wilson por modelo y condición
fig, ax = plt.subplots(figsize=(6.2, 3.3))
w = .36
for i, c in enumerate(["control", "seguridad"]):
    xs = np.arange(3) + (i - .5) * w
    ps = [prop[f"{m}|{c}"]["p"] for m in MODELOS]
    lo = [prop[f"{m}|{c}"]["p"] - prop[f"{m}|{c}"]["ic"][0] for m in MODELOS]
    hi = [prop[f"{m}|{c}"]["ic"][1] - prop[f"{m}|{c}"]["p"] for m in MODELOS]
    ax.bar(xs, ps, w, color=COL[c], label=c, yerr=[lo, hi], capsize=3, ecolor="black", error_kw=dict(lw=.8))
    for xv, pv in zip(xs, ps):
        ax.text(xv, .03, f"{pv * 100:.0f} %", ha="center", color="white", fontsize=8)
ax.set_xticks(range(3))
ax.set_xticklabels([NOMBRE[m] for m in MODELOS])
ax.set_ylabel("Proporción de fragmentos vulnerables")
ax.set_ylim(0, 1)
ax.legend(frameon=False, loc="upper right")
plt.tight_layout()
plt.savefig(BASE / "fig_u3_2_proporciones.png", dpi=200)
plt.close()

# Fig 3: bosque de razones de momios
fig, ax = plt.subplots(figsize=(6.2, 2.6))
filas = [(NOMBRE[r["modelo"]], r["or_"], r["lo"], r["hi"]) for r in pm]
filas.append(("Global (OR crudo)", inf["or"]["or_"], inf["or"]["lo"], inf["or"]["hi"]))
filas.append(("Global (GEE por tarea)", inf["gee_cond"]["or_"], inf["gee_cond"]["lo"], inf["gee_cond"]["hi"]))
for i, (n_, o, lo, hi) in enumerate(filas[::-1]):
    ax.plot([lo, hi], [i, i], color="#1F5C99", lw=1.6)
    ax.plot(o, i, "s", color="#1F5C99")
    ax.text(1.62, i, f"{o:.2f} [{lo:.2f}; {hi:.2f}]", va="center", fontsize=8)
ax.axvline(1, color="gray", ls="--", lw=1)
ax.set_yticks(range(len(filas)))
ax.set_yticklabels([f[0] for f in filas[::-1]])
ax.set_xscale("log")
ax.set_xlim(.1, 1.6)
ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
ax.set_xticks([.1, .2, .5, 1])
ax.set_xticklabels(["0.1", "0.2", "0.5", "1"])
ax.set_xlabel("Razón de momios (seguridad frente a control, escala logarítmica)")
plt.tight_layout()
plt.savefig(BASE / "fig_u3_3_razon_momios.png", dpi=200, bbox_inches="tight")
plt.close()

# Fig 4: longitud del código vs hallazgos
fig, ax = plt.subplots(figsize=(6.2, 3.1))
for c in ["control", "seguridad"]:
    g = a[a.condicion == c]
    ax.scatter(g.lineas_codigo, g.n_total, s=8, alpha=.45, color=COL[c], label=c)
ax.set_xscale("log")
ax.set_xlabel("Líneas de código (escala logarítmica)")
ax.set_ylabel("Hallazgos por fragmento")
ax.legend(frameon=False)
plt.tight_layout()
plt.savefig(BASE / "fig_u3_4_longitud.png", dpi=200)
plt.close()

md.append("```json\n" + json.dumps({k: v for k, v in R.items() if k != "sens_md"}, indent=1, ensure_ascii=False) + "\n```\n")
(BASE / "resultados_u3.md").write_text("\n".join(md), encoding="utf-8")
print(json.dumps({k: v for k, v in R.items() if k != "sens_md"}, indent=1, ensure_ascii=False))
