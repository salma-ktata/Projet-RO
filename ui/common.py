"""Elements communs a toutes les pages : session, styles, petits composants d'affichage."""
import os
from dataclasses import dataclass

import streamlit as st
from streamlit_folium import st_folium

from core import theme as th
from core.data import load_folder
from core.pipeline import Scenario, run
from core.theme import num

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")

ss = st.session_state
PAGES = {}   # nom -> st.Page, rempli par app.py (pour st.switch_page et st.page_link)


# ============================================================ session

def init_session():
    if "data" not in ss:
        ss.data = load_folder()
        ss.source = "Référence (data/)"
    # chaque cle est initialisee separement : une session ouverte avant l'ajout d'une cle
    # (application relancee apres une mise a jour du code) la recoit aussi
    for key, value in {
        "result": None,           # dernier calcul (page Optimisation)
        "result_data": None,      # donnees utilisees pour ce calcul
        "result_scenario": None,
        "comparison": None,       # tableau des KPI (page Comparer)
        "comparison_data": None,
        "m4_curve": None,         # courbe cout / protection de M4 ...
        "m4_curve_for": None,     # ... et le calcul auquel elle se rapporte
        "version": 0,             # change -> les editeurs de tables repartent des donnees
        "alone": {},              # resultats des pages « Modules » (un par module)
        "custom_scenarios": [],   # scenarios ajoutes depuis Optimisation (page Comparer)
    }.items():
        ss.setdefault(key, value)


def reference_chain():
    """Chaine M1 -> M2 -> M4 -> M3 de reference sur les donnees de la session (mise en cache).
    Les pages « Modules » en tirent les entrees par defaut de chaque module."""
    if ss.get("ref_chain_for") is not ss.data:
        with st.spinner("Calcul de la chaîne de référence (M1 → M2 → M4 → M3)…"):
            ss.ref_chain = run(ss.data, Scenario("Référence"))
            ss.ref_chain_for = ss.data
    return ss.ref_chain


def page_result(key):
    """Resultat d'une page « Modules » s'il existe, sans erreur et calcule sur les donnees
    actuelles ; sinon None. Il contient aussi les entrees du module (m1, m2, demande...)."""
    out = ss.alone.get(key)
    if out and out["for"] is ss.data and out["res"][key].get("ok"):
        return out
    return None


def pick_source(page, sources, label="Entrées"):
    """Choix de la source des entrees d'une page « Modules ».

    sources : liste de (cle, libelle, entrees), la premiere etant la chaine de reference ;
    entrees = None si cette source n'est pas encore disponible. Renvoie (cle, entrees, change) ;
    change = True quand la source (ou son resultat) a change depuis le dernier affichage :
    la page remet alors ses entrees par defaut a jour.
    """
    available = {k: (label, inputs) for k, label, inputs in sources if inputs is not None}
    key = kept(f"{page}_src", sources[0][0])
    if ss[key] not in available:
        ss[key] = sources[0][0]
    st.radio(label, list(available), format_func=lambda k: available[k][0], key=key,
             horizontal=True)
    keep(f"{page}_src")
    missing = [label for k, label, inputs in sources if inputs is None]
    if missing:
        st.caption("Pas encore disponible : " + ", ".join(m[0].lower() + m[1:] for m in missing)
                   + ". Résolvez d'abord ce module sur sa page (avec les données actuelles).")
    chosen, inputs = ss[key], available[ss[key]][1]
    stamp = (chosen, id(inputs))
    changed = ss.get(f"{page}_src_seen") != stamp
    ss[f"{page}_src_seen"] = stamp
    return chosen, inputs, changed


def replace_data(new, source):
    ss.data = new
    ss.source = source
    ss.version += 1   # les editeurs de tables repartent des nouvelles donnees


def flash(message):
    """Message de confirmation affiche apres le rechargement de la page."""
    ss.flash = message
    st.rerun()


def kept(key, default):
    """Cle d'un widget dont la valeur est conservee quand on change de page."""
    if "w_" + key not in ss:
        ss["w_" + key] = ss.get("keep_" + key, default)
    return "w_" + key


def keep(*keys):
    for key in keys:
        ss["keep_" + key] = ss["w_" + key]


def data_key(name):
    """Nom de widget lie aux donnees chargees : sa valeur par defaut est relue quand les
    donnees ou les parametres changent (nouvel objet Data)."""
    return f"{name}_{id(ss.data)}"


# ============================================================ libelles

def factor(x):
    return "×" + num(x, 1)


# colonnes des tables -> (libelle affiche, aide). Les noms des colonnes ne changent pas.
COLUMNS = {
    "zone_id": ("Zone", "zone_id"), "site_id": ("Site", "site_id"),
    "link_id": ("Lien", "link_id"), "name": ("Nom", "name"),
    "lat": ("Latitude", "lat"), "lon": ("Longitude", "lon"),
    "population_k": ("Population (k hab.)", "population_k, en milliers d'habitants"),
    "critical": ("Critique (0/1)", "critical : 1 = la zone doit être couverte"),
    "dem_voice": ("Voix (Mbps)", "dem_voice"), "dem_video": ("Vidéo (Mbps)", "dem_video"),
    "dem_data": ("Internet (Mbps)", "dem_data"),
    "cost_kdt": ("Coût (kDT)", "cost_kdt"), "capacity_gbps": ("Capacité (Gbps)", "capacity_gbps"),
    "radius_km": ("Rayon (km)", "radius_km"),
    "u": ("De", "u : site_id ou CORE"), "v": ("Vers", "v : site_id ou CORE"),
    "length_km": ("Longueur (km)", "length_km"),
    "service": ("Service", "service : voice, video ou data"), "label": ("Libellé", "label"),
    "revenue_per_gbps": ("Revenu (DT/Gbps)", "revenue_per_gbps"),
    "min_ratio": ("Part minimale servie", "min_ratio, entre 0 et 1"),
    "period": ("Période", "period"), "load_factor": ("Facteur de charge", "load_factor"),
    "energy_price_dt_kwh": ("Prix de l'électricité (DT/kWh)", "energy_price_dt_kwh (M5)"),
}


def column_config(df):
    return {c: st.column_config.Column(COLUMNS[c][0], help=COLUMNS[c][1])
            for c in df.columns if c in COLUMNS}


# ============================================================ composants

@dataclass
class View:
    """Ce dont l'affichage des resultats d'un module a besoin (onglet ou page du module)."""
    data: object                # Data utilisees pour le calcul
    res: dict                   # resultats {"m1": ..., "m2": ..., ...}
    tables: dict                # result_tables(data, res)
    key: str = "opt"            # prefixe des widgets (deux affichages ne se melangent pas)
    protection_label: str = ""  # M4 : niveau de protection
    fibre_mult: float = 1.0     # M4 : pour la courbe cout / protection
    demand_mult: float = 1.0


def page_header(title, subtitle=None):
    st.title(title)
    if subtitle:
        st.html(f'<div class="np-sub">{subtitle}</div>')


def note(text):
    st.html(f'<div class="np-note">{text}</div>')


def show_problems(err):
    """Message d'erreur : une ligne par probleme trouve dans les donnees."""
    problems = getattr(err, "problems", [str(err)])
    st.error("Données refusées. Corrigez les points suivants puis recommencez :\n\n"
             + "\n".join(f"- {p}" for p in problems))


def show_map(fmap, key, height):
    st_folium(fmap, key=key, height=height, use_container_width=True, returned_objects=[])


def plot(fig):
    st.plotly_chart(fig, theme=None, config=th.PLOTLY_CONFIG)


def card(module, label, value, unit="", sub="", warn=False):
    """Une carte d'indicateur. module = "m1".."m4", ou "total" s'il cumule plusieurs modules.
    value = None : indicateur non calcule."""
    color = th.MODULE_COLORS.get(module, th.TEXT_2)
    tint = th.MODULE_TINTS.get(module, th.BG_2)
    tag = module.upper() if module in th.MODULE_COLORS else "Total"
    head = (f'<div class="np-kpi" style="--c:{color};--t:{tint}"><div class="l">{label}'
            f'<span class="tag">{tag}</span></div>')
    if value is None:
        return head + '<div class="v na">–</div><div class="s">non calculé</div></div>'
    return (head + f'<div class="v">{value}<span class="u">{unit}</span></div>'
            f'<div class="s{" warn" if warn else ""}">{sub}</div></div>')


def kpi_row(cards):
    many = " many" if len(cards) > 4 else ""
    st.html(f'<div class="np-kpis{many}" style="--n:{len(cards)}">{"".join(cards)}</div>')


def status_line(parts):
    st.html(f'<div class="np-status">{" · ".join(parts)}</div>')


def model_status(name, result):
    """Ligne d'etat d'un module resolu seul : statut, taille du modele, temps."""
    parts = [f"<b>{name}</b>"]
    if not result.get("ok"):
        parts.append('<span class="err">pas de solution</span>')
    elif result.get("optimal", True):
        parts.append('<span class="ok">solution optimale</span>')
    else:
        parts.append(f'<span class="err">non prouvé optimal (écart '
                     f'{th.pct(100 * result["gap"], 1)})</span>')
    if result.get("size") and result["size"] != (0, 0):
        parts.append(f"{num(result['size'][0])} variables, {num(result['size'][1])} contraintes")
    if "time" in result:
        parts.append(f"résolu en {th.seconds(result['time'])}")
    status_line(parts)


# ============================================================ styles

def inject_styles():
    st.html(f"""<style>
[data-testid="stMainBlockContainer"] {{ padding-top: 2.5rem; max-width: 1440px; }}
h1 {{ letter-spacing: -0.015em; }}
.np-sub {{ color: {th.TEXT_2}; font-size: 16px; margin: -0.5rem 0 1.3rem; }}
/* cartes KPI : une couleur par module ; --n = nombre de cartes de la rangee */
.np-kpis {{ display: grid; grid-template-columns: repeat(var(--n, 6), minmax(0, 1fr)); gap: 12px;
            margin: 0.3rem 0 0.5rem; }}
@media (max-width: 1700px) {{ .np-kpis.many {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }} }}
.np-kpi {{ border: 1px solid {th.BORDER}; border-radius: 4px;
           padding: 11px 15px 12px; background: {th.BG}; }}
.np-kpi .l {{ display: flex; justify-content: space-between; align-items: baseline;
              font-size: 14px; font-weight: 600; color: {th.TEXT}; }}
.np-kpi .tag {{ font-size: 11px; font-weight: 700; color: var(--c); background: var(--t);
                border-radius: 3px; padding: 1px 6px; }}
.np-kpi .v {{ font-size: 30px; font-weight: 700; color: {th.TEXT}; line-height: 1.3;
              margin-top: 2px; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.np-kpi .v.na {{ color: {th.NEUTRAL}; }}
.np-kpi .u {{ font-size: 15px; font-weight: 600; color: var(--c); margin-left: 5px; }}
.np-kpi .s {{ font-size: 13px; color: {th.TEXT_2}; line-height: 1.4; }}
.np-kpi .s.warn {{ color: {th.ACCENT_TEXT}; font-weight: 600; }}
.np-status {{ font-size: 13.5px; color: {th.TEXT_2}; margin-bottom: 0.5rem;
              font-variant-numeric: tabular-nums; }}
.np-status b {{ font-weight: 700; color: {th.TEXT}; }}
.np-status .ok {{ color: {th.PRIMARY}; font-weight: 600; }}
.np-status .err {{ color: {th.ERROR}; font-weight: 600; }}
.np-note {{ font-size: 14px; color: {th.ACCENT_TEXT}; margin: 0.2rem 0 0.8rem; }}
.np-from {{ font-size: 14px; color: {th.TEXT_2}; background: {th.BG_2}; border: 1px solid {th.BORDER};
            border-radius: 4px; padding: 8px 12px; margin: 0 0 0.8rem; }}
.np-from b {{ color: {th.TEXT}; }}
/* tableau des modules (accueil) */
.np-table {{ border-collapse: collapse; width: 100%; font-size: 15px; }}
.np-table th {{ text-align: left; font-weight: 700; color: {th.TEXT_2}; font-size: 13px;
                border-bottom: 2px solid {th.BORDER}; padding: 6px 12px 7px 0; }}
.np-table td {{ border-bottom: 1px solid {th.BORDER}; padding: 10px 12px 10px 0;
                vertical-align: top; }}
.np-table .badge, .np-badge {{ display: inline-block; font-weight: 700; font-size: 13px; color: #fff;
                    border-radius: 3px; padding: 2px 8px; }}
/* accueil : bandeau, cartes, etapes */
.np-hero {{ display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr); gap: 28px;
            align-items: center; border-radius: 10px; padding: 34px 40px; color: #fff;
            background: radial-gradient(circle at 85% 20%, #1D8591 0%, transparent 55%),
                        linear-gradient(135deg, #0A5961 0%, {th.PRIMARY} 45%, #164E7E 100%);
            margin-bottom: 1.1rem; }}
.np-hero-brand {{ display: flex; align-items: center; gap: 10px; font-size: 15px; font-weight: 700;
                  letter-spacing: 0.04em; text-transform: uppercase; opacity: 0.92; }}
.np-hero-logo {{ display: inline-flex; background: #fff; border-radius: 6px; padding: 4px; }}
.np-hero-logo img {{ width: 22px; height: 22px; }}
.np-hero h1 {{ color: #fff; font-size: 2.15rem; line-height: 1.2; margin: 14px 0 12px;
               padding: 0; letter-spacing: -0.02em; }}
.np-hero p {{ font-size: 16px; line-height: 1.6; margin: 0; color: #E3F0F1; max-width: 720px; }}
.np-hero-chips {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 18px; }}
.np-hero-chips span {{ font-size: 13px; font-weight: 600; border: 1px solid rgba(255,255,255,0.35);
                       background: rgba(255,255,255,0.1); border-radius: 20px; padding: 3px 12px; }}
.np-hero-art img {{ width: 100%; height: 260px; display: block; }}
@media (max-width: 1000px) {{ .np-hero {{ grid-template-columns: 1fr; }}
                              .np-hero-art {{ display: none; }} }}
.np-section {{ font-size: 1.3rem; font-weight: 700; color: {th.TEXT}; margin: 1.8rem 0 0.7rem;
               letter-spacing: -0.01em; }}
.np-feature h3 {{ font-size: 1.05rem; margin: 0 0 6px; padding: 0; color: {th.PRIMARY}; }}
.np-feature p {{ font-size: 14.5px; line-height: 1.55; color: {th.TEXT_2}; margin: 0; }}
.np-steps {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }}
.np-step {{ display: flex; gap: 14px; align-items: flex-start; background: {th.BG_2};
            border-radius: 8px; padding: 16px 18px; }}
.np-step .n {{ flex: none; width: 32px; height: 32px; border-radius: 50%; background: {th.PRIMARY};
               color: #fff; font-weight: 700; display: grid; place-items: center; }}
.np-step b {{ font-size: 15px; color: {th.TEXT}; }}
.np-step p {{ font-size: 14px; line-height: 1.5; color: {th.TEXT_2}; margin: 3px 0 0; }}
.np-foot {{ font-size: 13px; color: {th.TEXT_2}; text-align: center; margin: 2rem 0 0.5rem;
            padding-top: 14px; border-top: 1px solid {th.BORDER}; }}
/* onglets et navigation */
[data-testid="stTab"] p {{ font-size: 15.5px; font-weight: 600; }}
[data-testid="stSidebarNav"] a span {{ font-size: 15px; }}
[data-testid="stSidebarNav"] a[aria-current="page"] span {{ font-weight: 700;
                                                             color: {th.PRIMARY}; }}
/* barre laterale */
.np-side {{ font-size: 14px; color: {th.TEXT}; font-variant-numeric: tabular-nums; }}
.np-side h4 {{ font-size: 12px; font-weight: 700; color: {th.PRIMARY}; text-transform: uppercase;
               letter-spacing: 0.05em; margin: 0 0 6px; padding: 0; }}
.np-side dl {{ display: grid; grid-template-columns: auto 1fr; gap: 3px 12px; margin: 0 0 6px;
               padding: 0; }}
.np-side dt {{ color: {th.TEXT_2}; margin: 0; padding: 0; font-weight: 400; }}
.np-side dd {{ margin: 0; padding: 0; text-align: right; font-weight: 700; }}
.np-side .muted {{ color: {th.TEXT_2}; font-size: 13px; }}
.np-side .name {{ font-weight: 600; }}
.np-side .err {{ color: {th.ERROR}; font-weight: 600; }}
.np-side .warn {{ color: {th.ACCENT_TEXT}; font-weight: 600; font-size: 13px; }}
.np-side .dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%;
                 margin-right: 7px; vertical-align: 1px; }}
.np-side hr {{ border: 0; border-top: 1px solid {th.BORDER}; margin: 14px 0; }}
.stMultiSelect [data-tag] {{ background-color: {th.PRIMARY_4} !important;
                             color: {th.TEXT} !important; font-weight: 600; }}
.stMultiSelect [data-tag] button {{ color: {th.TEXT_2} !important; }}
</style>""")
