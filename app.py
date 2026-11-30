"""Interface Streamlit - NetPlan 5G Tunis.
Lancement : streamlit run app.py

Organisation :
  ui/common.py         session, styles, composants communs
  ui/pages/            Accueil, Donnees, Optimisation (chaine complete), Comparer
  ui/modules/          un fichier par module (description, resultats, page du module seul) ;
                       la liste des modules et leur ordre sont dans ui/modules/__init__.py
"""
import os

import streamlit as st

from core import theme as th
from core.theme import num
from ui.common import ASSETS, PAGES, init_session, inject_styles, ss
from ui.modules import MODULES
from ui.pages import accueil, comparer, donnees, optimisation

st.set_page_config(page_title="NetPlan 5G Tunis",
                   page_icon=os.path.join(ASSETS, "logo-icon.png"), layout="wide")
init_session()
inject_styles()

# ============================================================ navigation

PAGES.update({
    "accueil": st.Page(accueil.page, title="Accueil", default=True),
    "donnees": st.Page(donnees.page, title="Données", url_path="donnees"),
    "optimisation": st.Page(optimisation.page, title="Optimisation", url_path="optimisation"),
    "comparer": st.Page(comparer.page, title="Comparer des scénarios", url_path="comparer"),
})
PAGES.update({s.key: st.Page(s.page, title=f"{s.code} · {s.title}", url_path=s.url)
              for s in MODULES})

st.logo(os.path.join(ASSETS, "logo.svg"), icon_image=os.path.join(ASSETS, "logo-icon.svg"),
        size="large")
current = st.navigation({
    "Général": [PAGES["accueil"], PAGES["donnees"]],
    "Chaîne complète": [PAGES["optimisation"], PAGES["comparer"]],
    "Modules": [PAGES[s.key] for s in MODULES],
})
current.run()


# ============================================================ barre laterale

def sidebar_summary():
    data = ss.data
    html = ['<div class="np-side"><hr><h4>Données chargées</h4><dl>',
            f"<dt>Zones</dt><dd>{len(data.zones)}</dd>",
            f"<dt>Sites candidats</dt><dd>{len(data.sites)}</dd>",
            f"<dt>Liens fibre</dt><dd>{len(data.links)}</dd>",
            f"<dt>Budget</dt><dd>{num(data.params['budget_kdt'], unit='kDT')}</dd></dl>",
            f'<div class="muted">{ss.source}</div><hr><h4>Dernier calcul</h4>']
    res = ss.result
    if not res:
        html.append('<div class="muted">Aucun calcul</div>')
    else:
        ok = not res["error"]
        color = th.PRIMARY if ok else th.ERROR
        html.append(f'<div class="name"><span class="dot" style="background:{color}"></span>'
                    f'{res["name"]}</div>')
        detail = "Optimal" if ok else '<span class="err">Infaisable</span>'
        if res.get("wall"):
            detail += f" · {th.seconds(res['wall'])}"
        html.append(f'<div class="muted">{detail}</div>')
        if ss.result_data is not ss.data:
            html.append('<div class="warn">Données modifiées depuis : à relancer</div>')
    html.append("</div>")
    st.sidebar.html("".join(html))


sidebar_summary()
