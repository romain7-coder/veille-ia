import streamlit as st
import json
import os
import re
import time
import socket
import base64
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
import feedparser
from google import genai
from pydantic import BaseModel

# Empêche tout blocage réseau prolongé sur les flux RSS
socket.setdefaulttimeout(10)

# --- CONFIGURATION MULTI-PLATEFORME DE LA PAGE ---
st.set_page_config(
    page_title="Briefing Matinal — L'essentiel de l'actualité",
    page_icon="🗞️",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# --- STYLE ÉDITORIAL & RESPONSIVE ---
st.markdown("""
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="apple-mobile-web-app-title" content="Briefing Matinal">
<meta name="mobile-web-app-capable" content="yes">

<style>
    /* Espace suffisant en haut pour éviter que le titre soit coupé */
    .block-container {
        padding-top: 3.2rem !important;
        padding-bottom: 3rem;
        padding-left: 1.2rem;
        padding-right: 1.2rem;
        max-width: 1120px;
    }
    /* Masquer complètement la barre latérale inutilisée */
    [data-testid="stSidebar"], [data-testid="collapsedControl"] {
        display: none !important;
    }
    /* Onglets pleine largeur divisés en 3 parts égales (Option 1) */
    div[data-baseweb="tab-list"] {
        display: flex !important;
        width: 100% !important;
        gap: 0 !important;
    }
    div[data-baseweb="tab-list"] > button {
        flex: 1 1 0px !important;
        width: 33.333% !important;
        max-width: none !important;
        display: flex !important;
        justify-content: center !important;
        align-items: center !important;
        text-align: center !important;
    }
    div[data-baseweb="tab-list"] > button > div {
        width: 100% !important;
        display: flex !important;
        justify-content: center !important;
    }
    .hero-title {
        font-size: 2.3rem;
        font-weight: 800;
        letter-spacing: -0.03em;
        margin-bottom: 0.25rem;
        line-height: 1.2;
    }
    .hero-subtitle {
        font-size: 1.05rem;
        opacity: 0.75;
        margin-bottom: 1.4rem;
        line-height: 1.45;
    }
    .badge-pill {
        display: inline-block;
        padding: 4px 11px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        background-color: rgba(59, 130, 246, 0.12);
        color: #2563eb;
        margin-bottom: 0.6rem;
    }
    .badge-pro {
        display: inline-block;
        padding: 4px 11px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 700;
        background-color: rgba(16, 185, 129, 0.14);
        color: #059669;
        margin-bottom: 0.6rem;
    }
    .baro-card {
        border: 1px solid rgba(148, 163, 184, 0.25);
        border-radius: 8px;
        padding: 12px 14px;
        height: 100%;
        margin-bottom: 8px;
    }
    .baro-label {
        font-size: 0.72rem;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        opacity: 0.65;
        font-weight: 700;
        margin-bottom: 4px;
    }
    .baro-val {
        font-size: 1.02rem;
        font-weight: 700;
        margin-bottom: 4px;
    }
    .baro-desc {
        font-size: 0.82rem;
        opacity: 0.8;
        line-height: 1.35;
    }
    /* Zones tactiles confortables sur mobile et tablette */
    button[kind="primary"], button[kind="secondary"], .stDownloadButton button {
        min-height: 44px !important;
        border-radius: 8px !important;
    }
    /* Évite le zoom automatique sur iOS Safari lors de la saisie */
    input, textarea, select {
        font-size: 16px !important;
    }
    /* Adaptation spécifique smartphones (< 768px) */
    @media (max-width: 768px) {
        .block-container {
            padding-top: 2.8rem !important;
            padding-left: 0.85rem;
            padding-right: 0.85rem;
        }
        .hero-title {
            font-size: 1.8rem;
        }
        .hero-subtitle {
            font-size: 0.95rem;
            margin-bottom: 1rem;
        }
        h3 {
            font-size: 1.2rem !important;
            line-height: 1.3 !important;
        }
        div[data-baseweb="tab-list"] > button p {
            font-size: 0.82rem !important;
        }
    }
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
</style>
""", unsafe_allow_html=True)

for secret_key in ["GEMINI_API_KEY", "RESEND_API_KEY", "GITHUB_TOKEN"]:
    if secret_key in st.secrets:
        os.environ[secret_key] = st.secrets[secret_key]

REPO_GITHUB = "romain7-coder/veille-ia"

PROFILS_METIERS = {
    "Trader Crypto & DeFi": {
        "requete_defaut": "Bitcoin ETF flux liquidations funding rate SEC MiCA DeFi",
        "focus": "Flux institutionnels (ETF spot), liquidations, funding rates, annonces macro (Fed/CPI), régulation (SEC/MiCA), mises à jour protocoles et mouvements on-chain majeurs."
    },
    "Gérant de Portefeuille / Finance": {
        "requete_defaut": "taux obligataires Fed BCE résultats trimestriels valorisation actions",
        "focus": "Rendements obligataires, politique monétaire, révisions de bénéfices (EPS), valorisations sectorielles, flux de capitaux et indicateurs macroéconomiques avancés."
    },
    "Directeur Achats & Supply Chain": {
        "requete_defaut": "matières premières fret maritime pénurie chaîne approvisionnement coûts",
        "focus": "Prix des matières premières et métaux, indices du fret maritime, tensions logistiques, goulets d'étranglement fournisseurs et droits de douane."
    },
    "Juriste Affaires & Conformité": {
        "requete_defaut": "réglementation européenne directive conformité RGPD sanctions jurisprudence",
        "focus": "Nouvelles directives européennes, décisions des régulateurs (AMF, CNIL, Autorité de la concurrence), obligations de conformité et évolutions jurisprudentielles."
    },
    "Investisseur Immobilier Pro": {
        "requete_defaut": "taux crédit immobilier SCPI rendement locatif fiscalité construction",
        "focus": "Évolution des taux d'emprunt, rendements locatifs, valorisation des SCPI et foncières, normes énergétiques (DPE) et fiscalité immobilière."
    },
    "Profil métier personnalisé...": {
        "requete_defaut": "",
        "focus": "Données chiffrées, signaux faibles opérationnels, évolutions réglementaires et décisions stratégiques directement exploitables dans l'exercice de ce métier."
    }
}

class BriefingSchema(BaseModel):
    titre_du_jour: str
    humeur_marche: str
    points_cles: list[str]
    analyse_approfondie: str
    a_surveiller: str

def nettoyer_espacement(texte: str) -> str:
    if not texte:
        return ""
    return re.sub(r'(?<=[a-zà-ÿ0-9])(?=[A-ZÀ-Ý])', ' ', texte)

@st.cache_data(ttl=300)
def charger_fichier_json(chemin: str):
    if not os.path.exists(chemin):
        return None
    try:
        with open(chemin, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

def appeler_modele_securise(client, prompt: str, schema=BriefingSchema):
    modeles = ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
    derniere_erreur = None

    seuils_securite = [
        {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
    ]

    for modele in modeles:
        for _ in range(2):
            try:
                config = {"safety_settings": seuils_securite}
                if schema is not None:
                    config["response_mime_type"] = "application/json"
                    config["response_schema"] = schema

                reponse = client.models.generate_content(
                    model=modele,
                    contents=prompt,
                    config=config,
                )
                if not reponse.text:
                    raise ValueError("Réponse vide reçue.")
                return reponse
            except Exception as e:
                derniere_erreur = e
                err_str = str(e).upper()
                if "503" in err_str or "429" in err_str or "UNAVAILABLE" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                    time.sleep(1.5)
                    continue
                break
    raise derniere_erreur

def generer_decryptage_angle(briefing: dict, angle: str) -> str:
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    contexte = (
        f"Rubrique : {briefing['theme_nom']}\n"
        f"Titre : {briefing['titre_du_jour']}\n"
        f"En bref : {briefing['humeur_marche']}\n"
        f"Faits : {' '.join(briefing['points_cles'])}\n"
        f"Analyse : {briefing.get('analyse_approfondie', '')}"
    )
    prompt = (
        f"Tu es analyste économique senior. En te basant strictement sur le dossier ci-dessous, "
        f"réponds en français à la demande suivante : « {angle} ».\n"
        f"Sois direct, concret et structuré en 2 courts paragraphes ou 3 points clés maximum (120 mots max).\n\n"
        f"Dossier :\n{contexte}"
    )
    reponse = appeler_modele_securise(client, prompt, schema=None)
    return reponse.text

def generer_veille_sur_mesure(sujet: str, metier: str = "", focus_metier: str = ""):
    requete_encodee = urllib.parse.quote(sujet)
    url_rss = f"https://news.google.com/rss/search?q={requete_encodee}&hl=fr&gl=FR&ceid=FR:fr"
    flux = feedparser.parse(url_rss)
    articles = flux.entries[:15]

    if not articles:
        return None

    contexte = "\n".join([f"- {a.title} ({a.get('published', '')})" for a in articles])
    sources_liste = [{"titre": a.title, "lien": a.link} for a in articles if hasattr(a, "link")]
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

    if metier:
        prompt = (
            f"Tu es analyste senior spécialisé pour un professionnel exerçant le métier : '{metier}'. "
            f"Analyse ces actualités récentes sur '{sujet}' en français avec un niveau de précision technique élevé et une typographie française normale (espaces entre tous les mots).\n"
            f"Critères prioritaires pour ce métier : {focus_metier}\n"
            f"- 'humeur_marche' : 2 phrases techniques résumant le biais dominant, la volatilité ou la dynamique opérationnelle immédiate.\n"
            f"- 'points_cles' : 5 signaux précis et chiffrés (seuils, volumes, flux, décisions, taux, textes) rédigés en phrases complètes avec espaces normaux.\n"
            f"- 'analyse_approfondie' : décryptage opérationnel de 3 paragraphes (200 à 260 mots) : 1) Catalyseurs et mécanique de fond, 2) Risques techniques ou réglementaires immédiats, 3) Scénarios à surveiller à court terme.\n"
            f"- 'a_surveiller' : 2 phrases listant les prochaines échéances critiques, publications de chiffres ou seuils décisifs.\n\n"
            f"Sources :\n{contexte}"
        )
        badge_nom = f"Veille Métier • {metier} ({sujet})"
    else:
        prompt = (
            f"Tu es rédacteur en chef d'une lettre d'information économique et stratégique. "
            f"Synthétise de manière factuelle, neutre et journalistique ces actualités récentes sur le sujet '{sujet}' en français avec une typographie normale (espaces entre tous les mots) :\n"
            f"- 'humeur_marche' : 2 phrases claires résumant la dynamique générale.\n"
            f"- 'points_cles' : 4 à 5 points détaillés (2 à 3 phrases par point avec contexte, faits et chiffres).\n"
            f"- 'analyse_approfondie' : décryptage de 3 paragraphes (180 à 250 mots) sur les enjeux de fond.\n"
            f"- 'a_surveiller' : 2 phrases sur les prochaines échéances clés.\n\n"
            f"Sources :\n{contexte}"
        )
        badge_nom = f"Dossier : {sujet}"

    reponse = appeler_modele_securise(client, prompt, schema=BriefingSchema)
    data = json.loads(reponse.text)
    date_paris = datetime.now(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y à %H:%M")

    return {
        "theme_id": "pro_metier" if metier else "custom",
        "theme_nom": badge_nom,
        "est_pro": bool(metier),
        "date": date_paris,
        "nb_sources": len(articles),
        "sources": sources_liste,
        **data
    }

def sauvegarder_abonne(email: str, themes: list[str], mots_cles: list[str], profil_pro: dict | None = None):
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        return False, "Service d'inscription temporairement indisponible."

    url = f"https://api.github.com/repos/{REPO_GITHUB}/contents/abonnes.json"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json"
    }

    res = requests.get(url, headers=headers, timeout=10)
    sha = None
    abonnes = []

    if res.status_code == 200:
        contenu_b64 = res.json()["content"]
        sha = res.json()["sha"]
        abonnes = json.loads(base64.b64decode(contenu_b64).decode("utf-8"))

    abonnes = [a for a in abonnes if a["email"].lower() != email.lower()]
    entree = {
        "email": email.strip(),
        "themes": themes,
        "mots_cles": mots_cles
    }
    if profil_pro:
        entree["profil_pro"] = profil_pro

    abonnes.append(entree)

    nouveau_contenu = base64.b64encode(
        json.dumps(abonnes, ensure_ascii=False, indent=2).encode("utf-8")
    ).decode("utf-8")

    payload = {
        "message": f"Inscription lecteur : {email}",
        "content": nouveau_contenu
    }
    if sha:
        payload["sha"] = sha

    put_res = requests.put(url, headers=headers, json=payload, timeout=10)
    if put_res.status_code in [200, 201]:
        return True, "Inscription confirmée. Vous recevrez votre édition chaque matin à 7h00."
    return False, "Impossible d'enregistrer votre inscription pour le moment."

def afficher_carte_briefing(b: dict, suffixe_cle: str = ""):
    nom_affiche = b["theme_nom"].replace("Intelligence Artificielle", "Innovation").replace("IA", "Innovation")
    cle_unique = f"{b['theme_id']}_{b['date']}_{suffixe_cle}"
    classe_badge = "badge-pro" if b.get("est_pro") else "badge-pill"

    with st.container(border=True):
        col1, col2 = st.columns([4, 1])
        with col1:
            st.markdown(f"<span class='{classe_badge}'>{nom_affiche}</span>", unsafe_allow_html=True)
            st.subheader(nettoyer_espacement(b["titre_du_jour"]))
        with col2:
            st.caption(f"{b['date']} • {b['nb_sources']} sources")

        st.info(f"**En bref :** {nettoyer_espacement(b['humeur_marche'])}")

        points_propres = [nettoyer_espacement(p) for p in b["points_cles"]]
        for point in points_propres:
            st.markdown(f"- {point}")

        analyse_longue = nettoyer_espacement(b.get("analyse_approfondie", ""))
        if analyse_longue:
            with st.expander("Lire l'analyse approfondie"):
                st.markdown(analyse_longue)

        st.warning(f"**À surveiller :** {nettoyer_espacement(b['a_surveiller'])}")

        # --- MODE DÉCRYPTAGE / IMPACT INTERACTIF ---
        with st.expander("Décryptage & Impact ciblé"):
            angles_predefinis = [
                "Conséquences concrètes pour les entreprises et PME françaises",
                "Qui sont les gagnants et les perdants de cette situation ?",
                "Expliquer les enjeux et le contexte en 30 secondes",
                "Question libre..."
            ]
            choix_angle = st.selectbox(
                "Angle d'analyse",
                angles_predefinis,
                key=f"sel_angle_{cle_unique}",
                label_visibility="collapsed"
            )
            question_finale = choix_angle
            if choix_angle == "Question libre...":
                question_finale = st.text_input(
                    "Votre question sur ce dossier",
                    placeholder="Ex. Quel impact sur les taux immobiliers d'ici 6 mois ?",
                    key=f"txt_angle_{cle_unique}",
                    label_visibility="collapsed"
                )

            if st.button("Obtenir l'éclairage", key=f"btn_angle_{cle_unique}", use_container_width=True):
                if question_finale and question_finale.strip():
                    with st.spinner("Rédaction de l'éclairage..."):
                        try:
                            reponse_angle = generer_decryptage_angle(b, question_finale.strip())
                            st.session_state[f"res_angle_{cle_unique}"] = reponse_angle
                        except Exception:
                            st.error("Le service est momentanément sollicité. Veuillez réessayer dans quelques secondes.")

            if f"res_angle_{cle_unique}" in st.session_state:
                st.markdown(st.session_state[f"res_angle_{cle_unique}"])

        # --- SOURCES & EXPORT ---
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
            points_texte = "\n".join([f"- {p}" for p in points_propres])
            sources_texte = "\n".join([f"- [{s['titre']}]({s['lien']})" for s in sources])
            contenu_export = (
                f"# {nom_affiche} — {b['titre_du_jour']}\n"
                f"{b['date']} • {b['nb_sources']} sources\n\n"
                f"**En bref :** {b['humeur_marche']}\n\n"
                f"## Faits marquants\n{points_texte}\n\n"
                f"## Analyse approfondie\n{analyse_longue}\n\n"
                f"**À surveiller :** {b['a_surveiller']}\n\n"
                f"## Sources\n{sources_texte}\n"
            )
            st.download_button(
                label="Exporter (.md)",
                data=contenu_export,
                file_name=f"briefing_{b['theme_id']}_{b['date'].split(' ')[0].replace('/', '-')}.md",
                mime="text/markdown",
                key=f"dl_{cle_unique}",
                use_container_width=True
            )

# --- EN-TÊTE ÉDITORIAL ---
st.markdown("<div class='hero-title'>Briefing Matinal</div>", unsafe_allow_html=True)
st.markdown(
    "<div class='hero-subtitle'>L'essentiel de l'actualité économique, technologique et financière synthétisé chaque matin à 7h00.</div>",
    unsafe_allow_html=True
)

# --- BAROMÈTRE & CHIFFRES CLÉS DU JOUR ---
baro = charger_fichier_json("barometre.json")
if baro:
    b_col1, b_col2, b_col3, b_col4 = st.columns(4)
    cartes_baro = [
        (b_col1, "📈 Marchés", baro.get("tendance_marches", ""), baro.get("detail_marches", "")),
        (b_col2, "🌍 Géopolitique", baro.get("fait_geopolitique", ""), baro.get("detail_geopolitique", "")),
        (b_col3, "⚡ Secteur clé", baro.get("secteur_mouvement", ""), baro.get("detail_secteur", "")),
        (b_col4, "📅 À l'agenda", baro.get("agenda_jour", ""), baro.get("detail_agenda", "")),
    ]
    for col, label, val, desc in cartes_baro:
        with col:
            st.markdown(
                f"<div class='baro-card'>"
                f"<div class='baro-label'>{label}</div>"
                f"<div class='baro-val'>{val}</div>"
                f"<div class='baro-desc'>{desc}</div>"
                f"</div>",
                unsafe_allow_html=True
            )
    st.write("")

# --- OUTILS : 3 ONGLETS PLEINE LARGEUR ---
with st.container(border=True):
    onglet_standard, onglet_metier, onglet_email = st.tabs([
        "Dossier sur mesure",
        "Veille Métier & Haute Précision",
        "Recevoir l'édition à 7h00"
    ])

    with onglet_standard:
        col_input, col_btn = st.columns([4, 1])
        with col_input:
            sujet_custom = st.text_input(
                "Dossier sur mesure",
                placeholder="Rechercher un sujet précis (ex. Immobilier France, NVIDIA, Transition énergétique...)",
                label_visibility="collapsed"
            )
        with col_btn:
            lancer_custom = st.button("Analyser", use_container_width=True, type="primary", key="btn_std")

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

    with onglet_metier:
        col_m1, col_m2 = st.columns([1.3, 2])
        with col_m1:
            profil_choisi = st.selectbox(
                "Profil professionnel",
                options=list(PROFILS_METIERS.keys()),
                label_visibility="collapsed"
            )
        with col_m2:
            if profil_choisi == "Profil métier personnalisé...":
                metier_exact = st.text_input(
                    "Votre métier",
                    placeholder="Indiquez votre fonction (ex. Analyste fusion-acquisition, Pharmacien...)",
                    label_visibility="collapsed"
                )
            else:
                metier_exact = profil_choisi
                st.caption(PROFILS_METIERS[profil_choisi]["focus"])

        col_q_pro, col_btn_pro = st.columns([4, 1])
        with col_q_pro:
            requete_pro = st.text_input(
                "Sujet ou actifs ciblés",
                value=PROFILS_METIERS[profil_choisi]["requete_defaut"],
                placeholder="Ex. BTC funding rate ETF spot SEC, ou Ethereum layer 2 TVL...",
                label_visibility="collapsed"
            )
        with col_btn_pro:
            lancer_pro = st.button("Lancer la veille", use_container_width=True, type="primary", key="btn_pro")

        if lancer_pro and requete_pro.strip() and metier_exact.strip():
            with st.spinner("Extraction des signaux opérationnels..."):
                try:
                    focus_texte = PROFILS_METIERS[profil_choisi]["focus"]
                    resultat_pro = generer_veille_sur_mesure(
                        requete_pro.strip(),
                        metier=metier_exact.strip(),
                        focus_metier=focus_texte
                    )
                    if resultat_pro:
                        st.session_state["briefing_custom"] = resultat_pro
                    else:
                        st.warning("Aucun signal récent trouvé sur ces critères précis.")
                except Exception:
                    st.error("Le service est momentanément sollicité. Veuillez réessayer dans quelques secondes.")

    with onglet_email:
        st.caption("Recevez gratuitement chaque matin à 7h00 votre sélection de rubriques, mots-clés et veille métier.")
        with st.form("form_newsletter_integre"):
            col_em1, col_em2 = st.columns([1.2, 2])
            with col_em1:
                email_user = st.text_input("Adresse e-mail", placeholder="nom@entreprise.fr")
                metier_email = st.text_input(
                    "Option Veille Métier (rôle)",
                    placeholder="Ex. Trader Crypto, Acheteur, Juriste"
                )
            with col_em2:
                themes_disponibles_form = {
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
                themes_email = st.multiselect(
                    "Rubriques incluses",
                    options=list(themes_disponibles_form.keys()),
                    default=["bourse", "tech_innovation", "economie"],
                    format_func=lambda x: themes_disponibles_form[x]
                )
                col_mc1, col_mc2 = st.columns(2)
                with col_mc1:
                    mots_cles_input = st.text_input(
                        "Sujets libres",
                        placeholder="Ex. NVIDIA, Immobilier, Luxe"
                    )
                with col_mc2:
                    criteres_email = st.text_input(
                        "Indicateurs Veille Métier",
                        placeholder="Ex. Bitcoin ETF flux funding rate"
                    )

            submit_sub = st.form_submit_button("S'abonner gratuitement à l'édition de 7h00", use_container_width=True, type="primary")
            if submit_sub:
                mots_cles_liste = [m.strip() for m in mots_cles_input.split(",") if m.strip()]
                profil_pro_data = None
                if metier_email.strip() and criteres_email.strip():
                    profil_pro_data = {
                        "metier": metier_email.strip(),
                        "requete": criteres_email.strip()
                    }
                if "@" not in email_user or (not themes_email and not mots_cles_liste and not profil_pro_data):
                    st.error("Veuillez saisir un e-mail valide et au moins une rubrique ou un sujet.")
                else:
                    with st.spinner("Validation..."):
                        ok, msg = sauvegarder_abonne(email_user, themes_email, mots_cles_liste, profil_pro_data)
                        if ok:
                            st.success(msg)
                        else:
                            st.error(msg)

    if "briefing_custom" in st.session_state:
        afficher_carte_briefing(st.session_state["briefing_custom"], suffixe_cle="custom")

st.write("")

# --- BARRE DE NAVIGATION ET FILTRES INTÉGRÉS ---
themes_disponibles = {
    "bourse": "📈 Bourse",
    "tech_innovation": "💻 Tech",
    "crypto": "🪙 Crypto",
    "geopolitique": "🌍 Géopolitique",
    "economie": "🏦 Économie",
    "immobilier": "🏢 Immobilier",
    "energie": "⚡ Énergie",
    "sante": "🏥 Santé",
    "industrie": "🏭 Industrie",
    "consommation": "🛍️ Conso & Luxe"
}

col_mode, col_filtre_rapide = st.columns([1.4, 2.6])
with col_mode:
    mode_affichage = st.segmented_control(
        "Édition",
        options=["Édition du jour", "Éditions précédentes"],
        default="Édition du jour",
        label_visibility="collapsed"
    )
    if not mode_affichage:
        mode_affichage = "Édition du jour"

with col_filtre_rapide:
    filtre_rapide = st.segmented_control(
        "Affichage",
        options=["Toutes les rubriques", "Sélection personnalisée"],
        default="Toutes les rubriques",
        label_visibility="collapsed"
    )

if filtre_rapide == "Sélection personnalisée":
    themes_choisis = st.pills(
        "Choisissez vos rubriques",
        options=list(themes_disponibles.keys()),
        default=["bourse", "tech_innovation", "crypto"],
        selection_mode="multi",
        format_func=lambda x: themes_disponibles[x],
        label_visibility="collapsed"
    )
else:
    themes_choisis = list(themes_disponibles.keys())

st.write("")

# --- AFFICHAGE DU CONTENU PRINCIPAL (LECTURE EN CACHE) ---
if mode_affichage == "Édition du jour":
    donnees = charger_fichier_json("briefings.json")
    if not donnees:
        st.info("L'édition du jour est en cours de préparation.")
        st.stop()
else:
    tout_historique = charger_fichier_json("historique.json")
    if not tout_historique:
        st.info("Aucune édition archivée disponible pour le moment.")
        st.stop()

    col_date, col_search_arch = st.columns([1, 2])
    with col_date:
        dates_dispos = ["Toutes les dates"] + sorted(
            list({b["date"].split(" ")[0] for b in tout_historique}),
            reverse=True
        )
        date_selectionnee = st.selectbox("Date de parution", dates_dispos)
    with col_search_arch:
        mot_cle_archive = st.text_input(
            "Rechercher dans les archives",
            placeholder="Filtrer par mot-clé (ex. BCE, pétrole, immobilier, Bitcoin...)"
        )

    donnees = tout_historique
    if date_selectionnee != "Toutes les dates":
        donnees = [b for b in donnees if b["date"].startswith(date_selectionnee)]

    if mot_cle_archive.strip():
        terme = mot_cle_archive.strip().lower()
        donnees = [
            b for b in donnees
            if terme in b.get("titre_du_jour", "").lower()
            or terme in b.get("humeur_marche", "").lower()
            or terme in b.get("analyse_approfondie", "").lower()
            or any(terme in p.lower() for p in b.get("points_cles", []))
        ]
        st.caption(f"{len(donnees)} dossier(s) trouvé(s) pour « {mot_cle_archive.strip()} »")

briefings_filtres = [
    b for b in donnees
    if b.get("theme_id") in themes_choisis
    or (b.get("theme_id") == "tech_ia" and "tech_innovation" in themes_choisis)
]

if not briefings_filtres:
    st.info("Aucun dossier ne correspond aux critères sélectionnés.")
else:
    for idx, b in enumerate(briefings_filtres):
        afficher_carte_briefing(b, suffixe_cle=f"{mode_affichage}_{idx}")