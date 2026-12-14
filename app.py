import streamlit as st
import json
import subprocess
import sys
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

# --- CONFIGURATION ---
st.set_page_config(page_title="Veille IA — À la carte", page_icon="📡", layout="wide")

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

def appeler_gemini_securise(client, prompt: str):
    """Tente l'appel sur le modèle principal avec retry et bascule sur un modèle de secours en cas de pic 503."""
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
    """Récupère les actualités RSS du sujet saisi et génère un briefing détaillé avec sources cliquables."""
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
        f"Tu es un analyste senior spécialisé en veille stratégique. "
        f"Synthétise ces actualités récentes sur le thème '{sujet}' en français.\n"
        f"Consignes de rédaction impératives :\n"
        f"- 'humeur_marche' : 2 phrases claires résumant la dynamique générale.\n"
        f"- 'points_cles' : liste de 4 à 5 points détaillés. Chaque point doit faire 2 à 3 phrases complètes avec du contexte, des faits précis et des chiffres.\n"
        f"- 'analyse_approfondie' : un décryptage complet de 3 paragraphes (180 à 250 mots) expliquant les enjeux de fond et les perspectives.\n"
        f"- 'a_surveiller' : 2 phrases précises sur les prochains événements clés.\n\n"
        f"Actualités brutes :\n{contexte}"
    )

    reponse = appeler_gemini_securise(client, prompt)
    data = json.loads(reponse.text)
    date_paris = datetime.now(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y à %H:%M")

    return {
        "theme_id": "custom",
        "theme_nom": f"🎯 Sur mesure : {sujet}",
        "date": date_paris,
        "nb_sources": len(articles),
        "sources": sources_liste,
        **data
    }

def sauvegarder_abonne_github(email: str, themes: list[str], mots_cles: list[str]):
    """Enregistre ou met à jour l'abonné (thèmes + mots-clés personnalisés) dans abonnes.json sur GitHub."""
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        return False, "Token GitHub non configuré dans les Secrets."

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
        "message": f"Mise à jour abonnement newsletter : {email}",
        "content": nouveau_contenu
    }
    if sha:
        payload["sha"] = sha

    put_res = requests.put(url, headers=headers, json=payload)
    if put_res.status_code in [200, 201]:
        return True, "Préférences enregistrées ! Vous recevrez vos thèmes et sujets suivis chaque matin à 7h00."
    return False, f"Erreur GitHub ({put_res.status_code}) : {put_res.text}"

def afficher_carte_briefing(b: dict, suffixe_cle: str = ""):
    with st.container(border=True):
        col1, col2 = st.columns([3, 1])
        with col1:
            st.subheader(f"{b['theme_nom']} — {b['titre_du_jour']}")
        with col2:
            st.caption(f"🕒 {b['date']} • 📰 {b['nb_sources']} sources")

        st.info(f"**Tendance :** {b['humeur_marche']}")
        st.markdown("**Points clés à retenir :**")
        for point in b["points_cles"]:
            st.markdown(f"- {point}")

        # Bouton "Voir plus" pour déplier l'analyse longue
        analyse_longue = b.get("analyse_approfondie")
        if analyse_longue:
            with st.expander("📖 Voir plus : Analyse approfondie & enjeux"):
                st.markdown(analyse_longue)

        st.warning(f"👀 **À surveiller :** {b['a_surveiller']}")

        # Liste des sources cliquables
        sources = b.get("sources", [])
        if sources:
            with st.expander(f"📚 Sources analysées ({len(sources)} articles)"):
                for s in sources:
                    st.markdown(f"- [{s['titre']}]({s['lien']})")

        points_texte = "\n".join([f"- {p}" for p in b["points_cles"]])
        sources_texte = "\n".join([f"- [{s['titre']}]({s['lien']})" for s in sources])
        contenu_export = (
            f"# {b['theme_nom']} — {b['titre_du_jour']}\n"
            f"Date : {b['date']} | Sources analysées : {b['nb_sources']}\n\n"
            f"**Tendance :** {b['humeur_marche']}\n\n"
            f"## Points clés à retenir\n{points_texte}\n\n"
            f"## Analyse approfondie\n{analyse_longue or ''}\n\n"
            f"**À surveiller :** {b['a_surveiller']}\n\n"
            f"## Sources\n{sources_texte}\n"
        )
        st.download_button(
            label="📥 Télécharger ce briefing complet (.md)",
            data=contenu_export,
            file_name=f"briefing_{b['theme_id']}_{b['date'].split(' ')[0].replace('/', '-')}.md",
            mime="text/markdown",
            key=f"dl_{b['theme_id']}_{b['date']}_{suffixe_cle}"
        )

# --- INTERFACE PRINCIPALE ---
st.title("📡 Veille IA — Votre briefing matinal à la carte")

# 1. BARRE DE VEILLE PERSONNALISÉE À LA VOLÉE
with st.container(border=True):
    st.markdown("### 🔍 Générer une veille personnalisée instantanée")
    col_input, col_btn = st.columns([4, 1])
    with col_input:
        sujet_custom = st.text_input(
            "Sujet",
            placeholder="Ex: Actualités NVIDIA, Immobilier France, Réglementation IA Europe...",
            label_visibility="collapsed"
        )
    with col_btn:
        lancer_custom = st.button("✨ Analyser", use_container_width=True, type="primary")

    if lancer_custom and sujet_custom.strip():
        with st.spinner(f"Recherche et synthèse approfondie sur « {sujet_custom} »..."):
            try:
                resultat_custom = generer_veille_sur_mesure(sujet_custom.strip())
                if resultat_custom:
                    st.session_state["briefing_custom"] = resultat_custom
                else:
                    st.warning("Aucune actualité récente trouvée sur ce sujet précis.")
            except Exception as e:
                st.error(f"Erreur lors de la génération : {e}")

    if "briefing_custom" in st.session_state:
        afficher_carte_briefing(st.session_state["briefing_custom"], suffixe_cle="custom")

st.divider()

# --- BARRE LATÉRALE ---
with st.sidebar:
    st.header("⚙️ Vos thèmes à la carte")
    themes_disponibles = {
        "bourse": "📈 Bourse & Marchés",
        "tech_ia": "🤖 Tech & Intelligence Artificielle",
        "crypto": "🪙 Crypto & Web3"
    }

    themes_choisis = [
        cle for cle, label in themes_disponibles.items()
        if st.checkbox(label, value=True, key=f"chk_{cle}")
    ]

    st.divider()

    # 2. FORMULAIRE D'INSCRIPTION NEWSLETTER + SUIVI MOTS-CLÉS
    st.header("📬 Recevoir par e-mail (7h00)")
    with st.form("form_newsletter"):
        email_user = st.text_input("Votre adresse e-mail", placeholder="vous@exemple.com")
        themes_email = st.multiselect(
            "Thèmes standards",
            options=list(themes_disponibles.keys()),
            default=list(themes_disponibles.keys()),
            format_func=lambda x: themes_disponibles[x]
        )
        mots_cles_input = st.text_input(
            "Sujets sur mesure (séparés par des virgules)",
            placeholder="Ex: NVIDIA, Immobilier France, GTA 6"
        )
        submit_sub = st.form_submit_button("Enregistrer ma veille matinale", use_container_width=True)
        if submit_sub:
            mots_cles_liste = [m.strip() for m in mots_cles_input.split(",") if m.strip()]
            if "@" not in email_user or (not themes_email and not mots_cles_liste):
                st.error("Saisis un e-mail valide et au moins un thème ou un sujet sur mesure.")
            else:
                with st.spinner("Enregistrement sur GitHub..."):
                    ok, msg = sauvegarder_abonne_github(email_user, themes_email, mots_cles_liste)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)

    st.divider()

    # 3. SÉLECTEUR D'ARCHIVES / HISTORIQUE
    st.header("📅 Archives & Historique")
    mode_affichage = st.radio(
        "Période",
        ["Briefing du jour", "Consulter les archives"],
        label_visibility="collapsed"
    )

    st.divider()
    if st.button("🔄 Actualiser maintenant", use_container_width=True):
        with st.spinner("Analyse approfondie des actualités en cours..."):
            res = subprocess.run([sys.executable, "moteur_veille.py"], capture_output=True, text=True)
        if res.returncode != 0:
            st.error(f"Erreur :\n{res.stderr}")
        else:
            st.rerun()

# --- CHARGEMENT ET AFFICHAGE DES BRIEFINGS ---
if mode_affichage == "Briefing du jour":
    if not os.path.exists("briefings.json"):
        st.warning("Aucun briefing disponible.")
        st.stop()
    with open("briefings.json", "r", encoding="utf-8") as f:
        donnees = json.load(f)
else:
    if not os.path.exists("historique.json"):
        st.info("L'historique se remplira automatiquement dès la prochaine exécution matinale.")
        st.stop()
    with open("historique.json", "r", encoding="utf-8") as f:
        tout_historique = json.load(f)

    dates_dispos = sorted(
        list({b["date"].split(" ")[0] for b in tout_historique}),
        reverse=True
    )
    date_selectionnee = st.selectbox("📆 Choisir une date d'archive :", dates_dispos)
    donnees = [b for b in tout_historique if b["date"].startswith(date_selectionnee)]

briefings_filtres = [b for b in donnees if b.get("theme_id") in themes_choisis]

if not briefings_filtres:
    st.info("Coche au moins un thème dans le menu à gauche pour afficher les briefings.")
else:
    for idx, b in enumerate(briefings_filtres):
        afficher_carte_briefing(b, suffixe_cle=f"{mode_affichage}_{idx}")