import streamlit as st
import json
import os
import time
import base64
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
import feedparser
from google import genai
from pydantic import BaseModel

# --- CONFIGURATION DE LA PAGE ---
st.set_page_config(
    page_title="Briefing Matinal — L'essentiel de l'actualité",
    page_icon="🗞️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- STYLE ÉDITORIAL ÉPURÉ ---
st.markdown("""
<style>
    .block-container {
        padding-top: 2rem;
        padding-bottom: 3rem;
        max-width: 1100px;
    }
    .hero-title {
        font-size: 2.3rem;
        font-weight: 800;
        letter-spacing: -0.03em;
        margin-bottom: 0.2rem;
    }
    .hero-subtitle {
        font-size: 1.05rem;
        opacity: 0.75;
        margin-bottom: 1.5rem;
    }
    .badge-pill {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        background-color: rgba(59, 130, 246, 0.12);
        color: #2563eb;
        margin-bottom: 0.6rem;
    }
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
</style>
""", unsafe_allow_html=True)

for secret_key in ["GEMINI_API_KEY", "RESEND_API_KEY", "GITHUB_TOKEN"]:
    if secret_key in st.secrets:
        os.environ[secret_key] = st.secrets[secret_key]

REPO_GITHUB = "romain7-coder/veille-ia"

class BriefingSchema(BaseModel):
    titre_du_jour: str
    humeur_marche: str
    points_cles: list[str]
    analyse_approfondie: str
    a_surveiller: str

def appeler_modele_securise(client, prompt: str):
    modeles = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]
    derniere_erreur = None

    for modele in modeles:
        for _ in range(2):
            try:
                return client.models.generate_content(
                    model=modele,
                    contents=prompt,
                    config={
                        "response_mime_type": "application/json",
                        "response_schema": BriefingSchema,
                    },
                )
            except Exception as e:
                derniere_erreur = e
                if "503" in str(e) or "429" in str(e) or "UNAVAILABLE" in str(e):
                    time.sleep(2)
                    continue
                raise e
    raise derniere_erreur

def generer_veille_sur_mesure(sujet: str):
    requete_encodee = urllib.parse.quote(sujet)
    url_rss = f"https://news.google.com/rss/search?q={requete_encodee}&hl=fr&gl=FR&ceid=FR:fr"
    flux = feedparser.parse(url_rss)
    articles = flux.entries[:12]

    if not articles:
        return None

    contexte = "\n".join([f"- {a.title} ({a.get('published', '')})" for a in articles])
    sources_liste = [{"titre": a.title, "lien": a.link} for a in articles if hasattr(a, "link")]
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

    prompt = (
        f"Tu es rédacteur en chef d'une lettre d'information économique et stratégique. "
        f"Synthétise ces actualités récentes sur le sujet '{sujet}' en français avec un ton sobre, journalistique et précis.\n"
        f"- 'humeur_marche' : 2 phrases claires résumant la dynamique générale.\n"
        f"- 'points_cles' : 4 à 5 points détaillés (2 à 3 phrases par point avec contexte, faits et chiffres).\n"
        f"- 'analyse_approfondie' : décryptage de 3 paragraphes (180 à 250 mots) sur les enjeux de fond.\n"
        f"- 'a_surveiller' : 2 phrases sur les prochaines échéances clés.\n\n"
        f"Sources :\n{contexte}"
    )

    reponse = appeler_modele_securise(client, prompt)
    data = json.loads(reponse.text)
    date_paris = datetime.now(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y à %H:%M")

    return {
        "theme_id": "custom",
        "theme_nom": f"Dossier : {sujet}",
        "date": date_paris,
        "nb_sources": len(articles),
        "sources": sources_liste,
        **data
    }

def sauvegarder_abonne(email: str, themes: list[str], mots_cles: list[str]):
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        return False, "Service d'inscription temporairement indisponible."

    url = f"https://api.github.com/repos/{REPO_GITHUB}/contents/abonnes.json"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json"
    }

    res = requests.get(url, headers=headers)
    sha = None
    abonnes = []

    if res.status_code == 200:
        contenu_b64 = res.json()["content"]
        sha = res.json()["sha"]
        abonnes = json.loads(base64.b64decode(contenu_b64).decode("utf-8"))

    abonnes = [a for a in abonnes if a["email"].lower() != email.lower()]
    abonnes.append({
        "email": email.strip(),
        "themes": themes,
        "mots_cles": mots_cles
    })

    nouveau_contenu = base64.b64encode(
        json.dumps(abonnes, ensure_ascii=False, indent=2).encode("utf-8")
    ).decode("utf-8")

    payload = {
        "message": f"Inscription lecteur : {email}",
        "content": nouveau_contenu
    }
    if sha:
        payload["sha"] = sha

    put_res = requests.put(url, headers=headers, json=payload)
    if put_res.status_code in [200, 201]:
        return True, "Inscription confirmée. Vous recevrez votre édition chaque matin à 7h00."
    return False, "Impossible d'enregistrer votre inscription pour le moment."

def afficher_carte_briefing(b: dict, suffixe_cle: str = ""):
    nom_affiche = b["theme_nom"].replace("Intelligence Artificielle", "Innovation").replace("IA", "Innovation")
    with st.container(border=True):
        col1, col2 = st.columns([4, 1])
        with col1:
            st.markdown(f"<span class='badge-pill'>{nom_affiche}</span>", unsafe_allow_html=True)
            st.subheader(b["titre_du_jour"])
        with col2:
            st.caption(f"{b['date']}\n\n{b['nb_sources']} sources vérifiées")

        st.info(f"**En bref :** {b['humeur_marche']}")

        for point in b["points_cles"]:
            st.markdown(f"- {point}")

        analyse_longue = b.get("analyse_approfondie")
        if analyse_longue:
            with st.expander("Lire l'analyse approfondie"):
                st.markdown(analyse_longue)

        st.warning(f"**À surveiller :** {b['a_surveiller']}")

        sources = b.get("sources", [])
        col_src, col_dl = st.columns([3, 1])
        with col_src:
            if sources:
                with st.expander(f"Consulter les {len(sources)} sources"):
                    for s in sources:
                        parties = s["titre"].rsplit(" - ", 1)
                        titre_propre = parties[0]
                        media = parties[1] if len(parties) > 1 else "Source presse"
                        st.markdown(
                            f"• [{titre_propre}]({s['lien']}) — <span style='font-size:0.82rem; color:#64748b;'>{media}</span>",
                            unsafe_allow_html=True
                        )
        with col_dl:
            points_texte = "\n".join([f"- {p}" for p in b["points_cles"]])
            sources_texte = "\n".join([f"- [{s['titre']}]({s['lien']})" for s in sources])
            contenu_export = (
                f"# {nom_affiche} — {b['titre_du_jour']}\n"
                f"{b['date']} • {b['nb_sources']} sources\n\n"
                f"**En bref :** {b['humeur_marche']}\n\n"
                f"## Faits marquants\n{points_texte}\n\n"
                f"## Analyse approfondie\n{analyse_longue or ''}\n\n"
                f"**À surveiller :** {b['a_surveiller']}\n\n"
                f"## Sources\n{sources_texte}\n"
            )
            st.download_button(
                label="Exporter (.md)",
                data=contenu_export,
                file_name=f"briefing_{b['theme_id']}_{b['date'].split(' ')[0].replace('/', '-')}.md",
                mime="text/markdown",
                key=f"dl_{b['theme_id']}_{b['date']}_{suffixe_cle}",
                use_container_width=True
            )

# --- EN-TÊTE ÉDITORIAL ---
st.markdown("<div class='hero-title'>Briefing Matinal</div>", unsafe_allow_html=True)
st.markdown(
    "<div class='hero-subtitle'>L'essentiel de l'actualité économique, technologique et financière synthétisé chaque matin à 7h00.</div>",
    unsafe_allow_html=True
)

# --- RECHERCHE SUR MESURE ---
with st.container(border=True):
    col_input, col_btn = st.columns([4, 1])
    with col_input:
        sujet_custom = st.text_input(
            "Dossier sur mesure",
            placeholder="Rechercher un sujet précis (ex. Immobilier France, NVIDIA, Transition énergétique...)",
            label_visibility="collapsed"
        )
    with col_btn:
        lancer_custom = st.button("Analyser", use_container_width=True, type="primary")

    if lancer_custom and sujet_custom.strip():
        with st.spinner("Rédaction du dossier en cours..."):
            try:
                resultat_custom = generer_veille_sur_mesure(sujet_custom.strip())
                if resultat_custom:
                    st.session_state["briefing_custom"] = resultat_custom
                else:
                    st.warning("Aucune actualité récente trouvée sur ce sujet.")
            except Exception:
                st.error("Le service est momentanément sollicité. Veuillez réessayer dans quelques secondes.")

    if "briefing_custom" in st.session_state:
        afficher_carte_briefing(st.session_state["briefing_custom"], suffixe_cle="custom")

st.write("")

# --- BARRE LATÉRALE ---
with st.sidebar:
    st.subheader("Rubriques")
    themes_disponibles = {
        "bourse": "📈 Bourse & Marchés",
        "tech_innovation": "💻 Tech & Innovation",
        "crypto": "🪙 Crypto & Actifs numériques",
        "geopolitique": "🌍 Géopolitique & International",
        "economie": "🏦 Économie & Macroéconomie",
        "immobilier": "🏢 Immobilier & Patrimoine",
        "energie": "⚡ Énergie & Transition",
        "sante": "🏥 Santé & Sciences",
        "industrie": "🏭 Industrie, Auto & Défense",
        "consommation": "🛍️ Consommation, Luxe & Retail"
    }

    tout_cocher = st.checkbox("Tout afficher (10 rubriques)", value=False)
    themes_par_defaut = ["bourse", "tech_innovation", "crypto"]

    themes_choisis = [
        cle for cle, label in themes_disponibles.items()
        if st.checkbox(
            label,
            value=(True if tout_cocher else cle in themes_par_defaut),
            key=f"chk_{cle}_{tout_cocher}"
        )
    ]

    st.divider()

    st.subheader("Édition matinale par e-mail")
    st.caption("Recevez gratuitement votre sélection chaque jour à 7h00.")
    with st.form("form_newsletter"):
        email_user = st.text_input("Adresse e-mail", placeholder="nom@entreprise.fr")
        themes_email = st.multiselect(
            "Rubriques",
            options=list(themes_disponibles.keys()),
            default=["bourse", "tech_innovation", "economie"],
            format_func=lambda x: themes_disponibles[x]
        )
        mots_cles_input = st.text_input(
            "Sujets personnalisés",
            placeholder="Ex. NVIDIA, Immobilier, Luxe"
        )
        submit_sub = st.form_submit_button("S'abonner gratuitement", use_container_width=True, type="primary")
        if submit_sub:
            mots_cles_liste = [m.strip() for m in mots_cles_input.split(",") if m.strip()]
            if "@" not in email_user or (not themes_email and not mots_cles_liste):
                st.error("Veuillez saisir un e-mail valide et au moins une rubrique ou un sujet.")
            else:
                with st.spinner("Validation..."):
                    ok, msg = sauvegarder_abonne(email_user, themes_email, mots_cles_liste)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)

    st.divider()

    st.subheader("Archives")
    mode_affichage = st.radio(
        "Édition",
        ["Édition du jour", "Éditions précédentes"],
        label_visibility="collapsed"
    )

# --- AFFICHAGE DU CONTENU PRINCIPAL ---
if mode_affichage == "Édition du jour":
    if not os.path.exists("briefings.json"):
        st.info("L'édition du jour est en cours de préparation.")
        st.stop()
    with open("briefings.json", "r", encoding="utf-8") as f:
        donnees = json.load(f)
else:
    if not os.path.exists("historique.json"):
        st.info("Aucune édition archivée disponible pour le moment.")
        st.stop()
    with open("historique.json", "r", encoding="utf-8") as f:
        tout_historique = json.load(f)

    dates_dispos = sorted(
        list({b["date"].split(" ")[0] for b in tout_historique}),
        reverse=True
    )
    date_selectionnee = st.selectbox("Date de parution", dates_dispos)
    donnees = [b for b in tout_historique if b["date"].startswith(date_selectionnee)]

briefings_filtres = [
    b for b in donnees
    if b.get("theme_id") in themes_choisis
    or (b.get("theme_id") == "tech_ia" and "tech_innovation" in themes_choisis)
]

if not briefings_filtres:
    st.info("Sélectionnez au moins une rubrique dans le menu latéral.")
else:
    for idx, b in enumerate(briefings_filtres):
        afficher_carte_briefing(b, suffixe_cle=f"{mode_affichage}_{idx}")