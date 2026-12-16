import streamlit as st
import json
import os
import re
import math
import time
import socket
import base64
import asyncio
import tempfile
import unicodedata
import urllib.parse
from io import BytesIO
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import requests
import feedparser
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from google import genai
from google.genai import types
from pydantic import BaseModel

socket.setdefaulttimeout(6)

# --- CONFIGURATION MULTI-PLATEFORME DE LA PAGE ---
st.set_page_config(
    page_title="Briefing Matinal — Intelligence Économique & Veille Métier",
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
    .block-container {
        padding-top: 2rem !important;
        padding-bottom: 3rem;
        padding-left: 1.2rem;
        padding-right: 1.2rem;
        max-width: 1120px;
    }
    [data-testid="stSidebar"], [data-testid="collapsedControl"] {
        display: none !important;
    }
    header[data-testid="stHeader"],
    [data-testid="stToolbar"],
    [data-testid="stDecoration"],
    [data-testid="stStatusWidget"],
    #MainMenu,
    footer {
        display: none !important;
        visibility: hidden !important;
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
        margin-bottom: 1.2rem;
        line-height: 1.45;
    }
    .freshness-bar {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        font-size: 0.82rem;
        opacity: 0.78;
        padding: 5px 12px;
        border-radius: 999px;
        border: 1px solid rgba(148, 163, 184, 0.28);
        margin-bottom: 0.9rem;
    }
    .freshness-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background-color: #10b981;
        display: inline-block;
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
    .kpi-box {
        border-left: 3px solid #10b981;
        background-color: rgba(16, 185, 129, 0.06);
        padding: 10px 14px;
        border-radius: 0 8px 8px 0;
        margin-bottom: 10px;
    }
    button[kind="primary"], button[kind="secondary"], .stDownloadButton button {
        min-height: 44px !important;
        border-radius: 8px !important;
    }
    input, textarea, select {
        font-size: 16px !important;
    }
    @media (max-width: 768px) {
        .block-container {
            padding-top: 1.5rem !important;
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
    }
</style>
""", unsafe_allow_html=True)

for secret_key in ["GEMINI_API_KEY", "RESEND_API_KEY", "GITHUB_TOKEN"]:
    if secret_key in st.secrets:
        os.environ[secret_key] = st.secrets[secret_key]

REPO_GITHUB = "romain7-coder/veille-ia"

THEMES_EDITION = {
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

PROFILS_METIERS = {
    "Dirigeant PME / CEO": {
        "requete_defaut": "aides entreprises fiscalité PME conjoncture France taux crédit BPI",
        "focus": "Coût du financement, dispositifs d'aides BPI/État, évolution de la consommation des ménages, tensions sur les coûts salariaux et opportunités de croissance externe."
    },
    "Expert-Comptable & Fiscaliste": {
        "requete_defaut": "loi de finances fiscalité entreprise TVA IS contrôle fiscal BOFiP",
        "focus": "Nouvelles mesures fiscales (IS, TVA, CFE), doctrine administrative (BOFiP), obligations déclaratives, facturation électronique et jurisprudence fiscale."
    },
    "Directeur Achats & Supply Chain": {
        "requete_defaut": "matières premières fret maritime pénurie chaîne approvisionnement coûts",
        "focus": "Prix des matières premières et métaux, indices du fret maritime/aérien, risques de rupture fournisseurs, droits de douane et coûts énergétiques."
    },
    "Juriste Affaires & Conformité": {
        "requete_defaut": "réglementation européenne directive conformité RGPD sanctions jurisprudence",
        "focus": "Directives européennes (CSRD, AI Act, DORA), sanctions CNIL/AMF/Autorité de la concurrence, obligations de conformité et revirements de jurisprudence."
    },
    "DRH & Droit Social": {
        "requete_defaut": "droit du travail URSSAF cotisations sociales accord branche télétravail",
        "focus": "Évolutions du Code du travail, barèmes URSSAF, négociations de branches, réformes retraite/chômage et jurisprudence de la Cour de cassation sociale."
    },
    "Gérant de Portefeuille / Finance": {
        "requete_defaut": "taux obligataires Fed BCE résultats trimestriels valorisation actions",
        "focus": "Rendements souverains (OAT 10 ans, Bund, Treasury), politique monétaire Fed/BCE, révisions de BPA, flux sectoriels et indicateurs PMI."
    },
    "Trader Crypto & DeFi": {
        "requete_defaut": "Bitcoin ETF flux liquidations funding rate SEC MiCA DeFi",
        "focus": "Flux nets ETF spot, niveaux de liquidations, funding rates, annonces macro (CPI/FOMC), cadre réglementaire SEC/MiCA et mouvements on-chain majeurs."
    },
    "Investisseur Immobilier Pro": {
        "requete_defaut": "taux crédit immobilier SCPI rendement locatif fiscalité construction DPE",
        "focus": "Barèmes des taux immobiliers, collecte et valorisation des SCPI, calendrier DPE/passoires thermiques, fiscalité locative (LMNP) et mises en chantier."
    },
    "Consultant Cybersécurité & DSI": {
        "requete_defaut": "cyberattaque faille critique ANSSI ransomware NIS2 cloud souverain",
        "focus": "Vulnérabilités critiques (CVE), alertes CERT-FR/ANSSI, application de la directive NIS2, incidents majeurs chez les éditeurs et gouvernance IA."
    },
    "Directeur Marketing & E-commerce": {
        "requete_defaut": "e-commerce consommation IA marketing Google algorithme retail media",
        "focus": "Tendances d'achat en ligne, mises à jour des algorithmes (Google/Meta), coût d'acquisition (CAC), retail media et réglementation publicitaire."
    },
    "Profil métier personnalisé...": {
        "requete_defaut": "",
        "focus": "Données chiffrées, signaux faibles opérationnels, évolutions réglementaires et décisions stratégiques directement exploitables dans l'exercice de ce métier."
    }
}

STYLES_DA_VIDEO = {
    "auto_theme": "Automatique (Adapté à la rubrique : Santé, Luxe, Tech, Bourse...)",
    "neon_story": "Néon & Radar (Sombre • Rose & Or)",
    "prisma_3d": "Data-Journalisme 3D (Sombre • Ambre & Cyan)",
    "whiteboard": "Tableau Blanc Éditorial (Clair • Bleu & Rouge)"
}

UNIVERS_THEMATIQUES = {
    "sante": {
        "label": "SANTÉ & MÉDECINE",
        "bg_in": (10, 32, 38),
        "bg_out": (4, 12, 16),
        "accent": (16, 185, 129),    # Vert émeraude médical
        "accent2": (56, 189, 248),   # Bleu clinique
        "clair": False,
        "symbole": "croix_adn"
    },
    "consommation": {
        "label": "LUXE & CONSOMMATION",
        "bg_in": (28, 22, 18),
        "bg_out": (10, 8, 6),
        "accent": (212, 175, 55),    # Or champagne luxe
        "accent2": (245, 222, 179),  # Crème doré
        "clair": False,
        "symbole": "diamant"
    },
    "tech_innovation": {
        "label": "TECH & INNOVATION",
        "bg_in": (16, 20, 44),
        "bg_out": (5, 7, 18),
        "accent": (139, 92, 246),    # Violet IA
        "accent2": (34, 211, 238),   # Cyan néon
        "clair": False,
        "symbole": "puce_ia"
    },
    "crypto": {
        "label": "CRYPTO & BLOCKCHAIN",
        "bg_in": (26, 18, 38),
        "bg_out": (8, 5, 14),
        "accent": (247, 147, 26),    # Orange Bitcoin
        "accent2": (168, 85, 247),   # Violet Web3
        "clair": False,
        "symbole": "jeton"
    },
    "energie": {
        "label": "ÉNERGIE & CLIMAT",
        "bg_in": (14, 30, 24),
        "bg_out": (5, 12, 9),
        "accent": (250, 204, 21),    # Jaune électrique
        "accent2": (52, 211, 153),   # Vert renouvelable
        "clair": False,
        "symbole": "eclair"
    },
    "immobilier": {
        "label": "IMMOBILIER & PATRIMOINE",
        "bg_in": (22, 26, 36),
        "bg_out": (9, 11, 16),
        "accent": (245, 158, 11),    # Ambre pierre
        "accent2": (148, 163, 184),  # Acier architectural
        "clair": False,
        "symbole": "immeuble"
    },
    "geopolitique": {
        "label": "GÉOPOLITIQUE & MONDE",
        "bg_in": (28, 16, 24),
        "bg_out": (10, 5, 9),
        "accent": (244, 63, 94),     # Rouge diplomatique
        "accent2": (96, 165, 250),   # Bleu mondial
        "clair": False,
        "symbole": "globe"
    },
    "bourse": {
        "label": "BOURSE & MARCHÉS",
        "bg_in": (15, 23, 42),
        "bg_out": (4, 7, 15),
        "accent": (34, 197, 94),     # Vert haussier
        "accent2": (56, 189, 248),   # Bleu finance
        "clair": False,
        "symbole": "bougies"
    },
    "economie": {
        "label": "ÉCONOMIE & BANQUES",
        "bg_in": (18, 25, 38),
        "bg_out": (6, 9, 16),
        "accent": (59, 130, 246),    # Bleu institutionnel
        "accent2": (250, 204, 21),   # Or monétaire
        "clair": False,
        "symbole": "colonnes"
    },
    "industrie": {
        "label": "INDUSTRIE & DÉFENSE",
        "bg_in": (24, 24, 27),
        "bg_out": (9, 9, 11),
        "accent": (249, 115, 22),    # Orange industriel
        "accent2": (161, 161, 170),  # Titane
        "clair": False,
        "symbole": "engrenage"
    }
}

class BriefingSchema(BaseModel):
    titre_du_jour: str
    humeur_marche: str
    points_cles: list[str]
    analyse_approfondie: str
    a_surveiller: str

class BriefingProSchema(BaseModel):
    titre_du_jour: str
    synthese_executive: str
    chiffres_cles: list[str]
    signaux_operationnels: list[str]
    analyse_approfondie: str
    opportunites: list[str]
    risques_menaces: list[str]
    plan_action_recommande: list[str]
    a_surveiller: str

class SceneVideoSchema(BaseModel):
    narration: str
    visuel_type: str
    titre_scene: str
    element_gauche: str
    element_droite: str
    chiffre_choc: str
    pourcentage_jauge: int

class ScriptVideoSchema(BaseModel):
    titre_couverture: str
    description_post: str
    hashtags: str
    scenes: list[SceneVideoSchema]

def afficher_erreur_explicite(etape: str, erreur: Exception, dans_expander: bool = False):
    msg = str(erreur)
    msg_up = msg.upper()

    if "API_KEY" in msg_up or "401" in msg_up or "403" in msg_up or "PERMISSION_DENIED" in msg_up:
        explication = f"**Problème d'authentification API ({etape}) :** La clé `GEMINI_API_KEY` est manquante ou refusée."
    elif "429" in msg_up or "RESOURCE_EXHAUSTED" in msg_up or "QUOTA" in msg_up:
        explication = f"**Limite de requêtes atteinte ({etape}) :** Quota API temporairement saturé. Patientez 30 secondes."
    elif "404" in msg_up or "NOT_FOUND" in msg_up:
        explication = f"**Modèle IA introuvable ({etape}) :** Le modèle configuré n'est plus actif."
    elif "NO MODULE NAMED" in msg_up:
        explication = f"**Dépendance manquante ({etape}) :** Streamlit Cloud installe encore `requirements.txt`, patientez 1 minute et rechargez."
    else:
        explication = f"**Erreur lors de l'étape « {etape} » :** `{type(erreur).__name__}: {msg}`"

    st.error(explication)
    if not dans_expander:
        with st.expander("Voir le détail technique de l'erreur"):
            st.code(f"{type(erreur).__name__}: {msg}", language="text")

def nettoyer_espacement(texte: str) -> str:
    if not texte:
        return ""
    return re.sub(r'(?<=[a-zà-ÿ0-9])(?=[A-ZÀ-Ý])', ' ', str(texte))

def normaliser_texte(texte: str) -> str:
    if not texte:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texte).lower())
    return "".join([c for c in nfkd if not unicodedata.combining(c)])

def identifier_cle_theme(b: dict) -> str:
    tid = normaliser_texte(b.get("theme_id", "")).strip()
    tnom = normaliser_texte(b.get("theme_nom", "")).strip()
    titre = normaliser_texte(b.get("titre_du_jour", "")).strip()
    texte_complet = f"{tid} {tnom} {titre}"

    if tid in THEMES_EDITION:
        return tid

    correspondances = [
        ("sante", ["sante", "sciences", "biotech", "medecine", "pharma", "hopital", "medicament", "vaccin"]),
        ("consommation", ["consommation", "conso", "luxe", "retail", "distribution", "lvmh", "hermes", "mode", "beaute"]),
        ("crypto", ["crypto", "bitcoin", "blockchain", "actifs numeriques", "web3", "ethereum", "solana"]),
        ("energie", ["energie", "transition", "petrole", "electricite", "climat", "nucleaire", "solaire", "gaz"]),
        ("immobilier", ["immobilier", "patrimoine", "logement", "scpi", "loyer", "credit immobilier"]),
        ("geopolitique", ["geopolitique", "international", "diplomatie", "monde", "guerre", "otan", "chine", "etats-unis"]),
        ("bourse", ["bourse", "marche", "finance", "actions", "cac", "nasdaq", "wall street"]),
        ("tech_innovation", ["tech", "innovation", "intelligence artificielle", "ia", "numerique", "digital", "nvidia", "apple"]),
        ("industrie", ["industrie", "auto", "automobile", "defense", "aeronautique", "usine"]),
        ("economie", ["economie", "macroeconomie", "inflation", "bce", "fed", "pib", "banque"]),
    ]
    for cle, mots in correspondances:
        if any(m in texte_complet for m in mots):
            return cle
    return "economie"

def dedupliquer_sources_affichage(sources: list[dict]) -> list[dict]:
    vues = set()
    propres = []
    for s in sources:
        if not isinstance(s, dict):
            continue
        titre = str(s.get("titre", "")).strip()
        cle = re.sub(r"\W+", "", normaliser_texte(titre.rsplit(" - ", 1)[0]))[:55]
        if cle and cle not in vues:
            vues.add(cle)
            propres.append(s)
    return propres

def obtenir_indicateur_fraicheur(chemin: str, donnees: list | None) -> str:
    horodatage_fichier = None
    if os.path.exists(chemin):
        ts = os.path.getmtime(chemin)
        dt_paris = datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(ZoneInfo("Europe/Paris"))
        aujourd_hui = datetime.now(ZoneInfo("Europe/Paris")).date()
        if dt_paris.date() == aujourd_hui:
            horodatage_fichier = f"Aujourd'hui à {dt_paris.strftime('%H:%M')}"
        else:
            horodatage_fichier = dt_paris.strftime("Le %d/%m/%Y à %H:%M")

    if not horodatage_fichier and isinstance(donnees, list) and donnees:
        horodatage_fichier = donnees[0].get("date", "Date inconnue")

    nb_rubriques = len(donnees) if isinstance(donnees, list) else 0
    return f"Dernière mise à jour : **{horodatage_fichier or 'Non disponible'}** • {nb_rubriques} rubrique(s) publiée(s)"

def extraire_mots_cles_rss(phrase: str) -> str:
    mots_vides = {
        "j'ai", "jai", "une", "un", "des", "les", "le", "la", "de", "du", "d'", "en", "et", "ou",
        "pour", "sur", "dans", "avec", "mon", "ma", "mes", "entreprise", "societe", "société",
        "activite", "activité", "fait", "faire", "besoin", "veux", "voudrais", "cherche", "suis",
        "est", "sont", "plus", "très", "tres", "qui", "que", "quoi", "comment", "info", "infos",
        "information", "informations", "donne", "moi"
    }
    nettoye = re.sub(r"[^\w\sàâäéèêëïîôöùûüç-]", " ", phrase.lower())
    mots = [m for m in nettoye.split() if len(m) > 2 and m not in mots_vides]
    if not mots:
        return phrase.strip()
    return " ".join(mots[:5])

def charger_fichier_json_fiable(chemin: str):
    if not os.path.exists(chemin):
        return None, f"Le fichier `{chemin}` est introuvable sur le serveur."
    try:
        with open(chemin, "r", encoding="utf-8") as f:
            contenu = json.load(f)
        if not contenu:
            return None, f"Le fichier `{chemin}` existe mais est vide."
        return contenu, None
    except json.JSONDecodeError as e:
        return None, f"Le fichier `{chemin}` contient une erreur de syntaxe JSON (ligne {e.lineno}) : {e.msg}"
    except Exception as e:
        return None, f"Impossible de lire `{chemin}` : {type(e).__name__} — {e}"

@st.cache_resource
def obtenir_client_gemini():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None
    return genai.Client(api_key=api_key)

@st.cache_data(ttl=3600)
def lister_modeles_flash_actifs() -> list[str]:
    client = obtenir_client_gemini()
    if client is None:
        return []
    modeles_valides = []
    try:
        for m in client.models.list():
            nom = getattr(m, "name", "")
            nom_court = nom.replace("models/", "")
            methodes = getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None) or []
            if (
                "gemini" in nom_court.lower()
                and "flash" in nom_court.lower()
                and "image" not in nom_court.lower()
                and "audio" not in nom_court.lower()
            ):
                if not methodes or "generateContent" in methodes:
                    modeles_valides.append(nom_court)
    except Exception:
        pass

    modeles_valides.sort(reverse=True)
    return modeles_valides

def appeler_modele_securise(client, prompt: str, schema=BriefingSchema):
    if client is None:
        raise RuntimeError("Clé API_KEY GEMINI_API_KEY manquante dans les secrets.")

    modeles_detectes = lister_modeles_flash_actifs()
    modeles_fallback = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash", "gemini-1.5-flash"]
    modeles = list(dict.fromkeys(modeles_detectes + modeles_fallback))
    derniere_erreur = None

    seuils_securite = [
        types.SafetySetting(category="HARM_CATEGORY_HATE_SPEECH", threshold="BLOCK_NONE"),
        types.SafetySetting(category="HARM_CATEGORY_HARASSMENT", threshold="BLOCK_NONE"),
        types.SafetySetting(category="HARM_CATEGORY_SEXUALLY_EXPLICIT", threshold="BLOCK_NONE"),
        types.SafetySetting(category="HARM_CATEGORY_DANGEROUS_CONTENT", threshold="BLOCK_NONE"),
    ]

    for modele in modeles:
        for _ in range(2):
            try:
                config_kwargs = {
                    "safety_settings": seuils_securite,
                    "temperature": 0.35,
                }
                if schema is not None:
                    config_kwargs["response_mime_type"] = "application/json"
                    config_kwargs["response_schema"] = schema

                reponse = client.models.generate_content(
                    model=modele,
                    contents=prompt,
                    config=types.GenerateContentConfig(**config_kwargs),
                )
                if not reponse.text:
                    raise ValueError("Réponse vide reçue du modèle.")
                return reponse
            except Exception as e:
                derniere_erreur = e
                err_str = str(e).upper()
                if "503" in err_str or "429" in err_str or "UNAVAILABLE" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                    time.sleep(0.8)
                    continue
                break
    raise derniere_erreur

# ==============================================================================
# LABORATOIRE VIDÉO — THÉMATIQUE, ULTRA-RAPIDE (~6s), 8 VISUELS VARIÉS, VOIX FLUIDE
# ==============================================================================
def ease_out_cubic(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 1.0 - (1.0 - t) ** 3

def ease_out_back(t: float) -> float:
    t = min(1.0, max(0.0, t))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)

def resoudre_univers_visuel(briefing: dict, style_da: str) -> dict:
    """Adapte automatiquement les couleurs, icônes et décor au thème de l'article."""
    cle_theme = identifier_cle_theme(briefing)
    base_theme = UNIVERS_THEMATIQUES.get(cle_theme, UNIVERS_THEMATIQUES["economie"]).copy()

    if style_da == "neon_story":
        base_theme.update({"bg_in": (15, 17, 29), "bg_out": (3, 4, 8), "accent": (244, 63, 94), "accent2": (250, 204, 21), "clair": False})
    elif style_da == "prisma_3d":
        base_theme.update({"bg_in": (20, 22, 28), "bg_out": (5, 6, 9), "accent": (245, 158, 11), "accent2": (56, 189, 248), "clair": False})
    elif style_da == "whiteboard":
        base_theme.update({"bg_in": (248, 250, 252), "bg_out": (235, 240, 248), "accent": (220, 38, 38), "accent2": (37, 99, 235), "clair": True})

    return base_theme

def generer_script_video_ia(briefing: dict) -> dict:
    """Génère 8 scènes avec 8 mises en scène visuelles différentes et ancrées dans le sujet exact."""
    client = obtenir_client_gemini()
    cle_theme = identifier_cle_theme(briefing)
    univers = UNIVERS_THEMATIQUES.get(cle_theme, UNIVERS_THEMATIQUES["economie"])
    resume = briefing.get("humeur_marche") or briefing.get("synthese_executive", "")
    faits = briefing.get("points_cles") or briefing.get("signaux_operationnels", [])
    contexte = (
        f"Domaine : {univers['label']} ({briefing.get('theme_nom', '')})\n"
        f"Titre : {briefing.get('titre_du_jour', '')}\n"
        f"Synthèse : {resume}\n"
        f"Faits clés : {' '.join(faits)}\n"
        f"Analyse : {briefing.get('analyse_approfondie', '')}\n"
        f"À surveiller : {briefing.get('a_surveiller', '')}"
    )

    prompt = (
        f"Tu es réalisateur de vidéos d'actualité verticales (TikTok / Shorts / Reels) spécialisé dans l'univers : {univers['label']}.\n"
        "Écris une narration orale fluide, naturelle et chaleureuse (comme un journaliste qui explique à un ami, SANS ton robotique) en EXACTEMENT 8 scènes (135 à 155 mots au total) :\n"
        "- Scène 1 : Accroche immédiate sur le fait marquant.\n"
        "- Scène 2 : Ce qui se passe concrètement dans ce secteur.\n"
        "- Scène 3 : Le chiffre clé ou la bascule mesurable.\n"
        "- Scène 4 : Comment le mécanisme fonctionne.\n"
        "- Scène 5 : Le point de tension ou risque principal.\n"
        "- Scène 6 : L'impact concret pour les gens ou les entreprises.\n"
        "- Scène 7 : Ce qu'il va se passer prochainement.\n"
        "- Scène 8 : Conclusion claire + rendez-vous demain à 7h sur Briefing Matinal.\n\n"
        "RÈGLE ESSENTIELLE POUR UNE VOIX FLUIDE : utilise des phrases courtes, des virgules naturelles pour les respirations, et écris les sigles ou unités en toutes lettres si besoin (ex. 'milliards d'euros', 'pour cent').\n\n"
        "Pour chaque scène, choisis UN 'visuel_type' DIFFÉRENT parmi ces 8 types (ne répète JAMAIS le même type deux fois de suite) :\n"
        "1. 'embleme_theme' : grand emblème animé du secteur (croix/ADN santé, diamant luxe, puce IA, éclair énergie, etc.) avec ondes.\n"
        "2. 'jauge_circulaire' : grand anneau de progression lumineux avec un pourcentage (remplis 'pourcentage_jauge' entre 15 et 95).\n"
        "3. 'barres_comparaison' : 4 barres verticales animées montrant l'évolution.\n"
        "4. 'balance_forces' : duel/équilibre visuel entre 'element_gauche' et 'element_droite'.\n"
        "5. 'courbe_dynamique' : courbe ascendante ou descendante avec point lumineux.\n"
        "6. 'radar_cible' : radar de détection avec points d'impact et focus central.\n"
        "7. 'chronometre_alerte' : compte à rebours / échéance critique avec aiguille animée.\n"
        "8. 'bouclier_action' : bouclier protecteur ou validation stratégique.\n\n"
        "Remplis aussi pour chaque scène :\n"
        "- 'titre_scene' : 2 à 3 mots max en MAJUSCULES résumant la scène (ex. 'ALERTE SANTÉ', 'MARCHÉ DU LUXE', 'LE CHIFFRE CLÉ').\n"
        "- 'element_gauche' : 1 mot max en MAJUSCULES (ex. 'PATIENTS', 'MAISONS', 'PRIX').\n"
        "- 'element_droite' : 1 mot max en MAJUSCULES (ex. 'HÔPITAUX', 'CLIENTS', 'COÛTS').\n"
        "- 'chiffre_choc' : chiffre ou mot court de 8 caractères MAX (ex. '+18 %', '42 MDS', 'RECORD', 'URGENT').\n"
        "- 'pourcentage_jauge' : entier entre 20 et 95.\n\n"
        f"Dossier source :\n{contexte}"
    )
    reponse = appeler_modele_securise(client, prompt, schema=ScriptVideoSchema)
    return json.loads(reponse.text)

async def _synthetiser_une_scene_edge(texte: str, chemin_mp3: str, voix: str) -> list[dict]:
    import edge_tts
    # Cadence naturelle (+2%) et pitch neutre (0Hz) pour une voix humaine sans effet robot
    communicate = edge_tts.Communicate(texte, voice=voix, rate="+2%", pitch="+0Hz")
    timings_mots = []
    with open(chemin_mp3, "wb") as f_audio:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f_audio.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                debut_s = chunk["offset"] / 10_000_000.0
                duree_s = max(0.08, chunk["duration"] / 10_000_000.0)
                mot_txt = chunk["text"].strip()
                if mot_txt:
                    timings_mots.append({
                        "mot": mot_txt,
                        "debut": debut_s,
                        "fin": debut_s + duree_s
                    })
    return timings_mots

async def _synthetiser_toutes_scenes_parallele(taches: list[tuple[str, str]], voix: str) -> list[list[dict]]:
    coros = [_synthetiser_une_scene_edge(txt, path, voix) for txt, path in taches]
    return await asyncio.gather(*coros, return_exceptions=True)

def generer_audios_parallele(taches: list[tuple[str, str]], voix: str = "fr-FR-VivienneMultilingualNeural") -> list[list[dict]]:
    try:
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            resultats = loop.run_until_complete(_synthetiser_toutes_scenes_parallele(taches, voix))
        finally:
            loop.close()
    except Exception:
        resultats = [None] * len(taches)

    timings_finaux = []
    for idx, (txt, path) in enumerate(taches):
        res = resultats[idx] if idx < len(resultats) else None
        if isinstance(res, list) and os.path.exists(path) and os.path.getsize(path) > 500:
            timings_finaux.append(res)
        else:
            from gtts import gTTS
            gTTS(text=txt, lang="fr", slow=False).save(path)
            timings_finaux.append([])
    return timings_finaux

def generer_bande_son_complete_avec_sfx(duree_sec: float, instants_transitions: list[float], chemin_wav: str):
    from scipy.io import wavfile
    sr = 16000  # 16 kHz suffisant et 2x plus rapide à générer/mixer
    n_samples = int(sr * duree_sec)
    t = np.linspace(0, duree_sec, n_samples, endpoint=False)

    freqs = [65.41, 98.00, 155.56]
    signal = np.zeros_like(t)
    for i, f in enumerate(freqs):
        lfo = 0.6 + 0.4 * np.sin(2 * np.pi * (0.12 + 0.03 * i) * t + i)
        signal += lfo * np.sin(2 * np.pi * f * t)
    signal = signal / (np.max(np.abs(signal)) + 1e-6) * 0.042

    rng = np.random.default_rng(12)
    bruit_blanc = rng.normal(0, 1, n_samples)

    for idx_tr, t_tr in enumerate(instants_transitions):
        i_start = max(0, int((t_tr - 0.12) * sr))
        i_end = min(n_samples, int((t_tr + 0.15) * sr))
        if i_end > i_start:
            dur_w = i_end - i_start
            env_w = np.sin(np.linspace(0, np.pi, dur_w)) ** 2
            souffle = np.convolve(bruit_blanc[i_start:i_end], np.ones(14) / 14.0, mode="same")
            signal[i_start:i_end] += souffle * env_w * 0.075

    signal = np.clip(signal, -0.95, 0.95)
    wavfile.write(chemin_wav, sr, (signal * 32767).astype(np.int16))

def construire_groupes_sous_titres(timings_list: list[dict]) -> list[list[dict]]:
    """Groupe par 2 à 3 mots courts (<= 16 caractères) pour garantir une lecture confortable sans débordement."""
    groupes = []
    courant = []
    longueur_chars = 0

    for item in timings_list:
        mot = item["mot"]
        nouvelle_long = longueur_chars + len(mot) + (1 if courant else 0)
        if courant and (len(courant) >= 3 or nouvelle_long > 16):
            groupes.append(courant)
            courant = [item]
            longueur_chars = len(mot)
        else:
            courant.append(item)
            longueur_chars = nouvelle_long

    if courant:
        if len(courant) == 1 and len(courant[0]["mot"]) <= 3 and groupes:
            groupes[-1].extend(courant)
        else:
            groupes.append(courant)
    return groupes

def construire_fond_univers(W: int, H: int, univers: dict) -> Image.Image:
    y, x = np.ogrid[:H, :W]
    cx, cy = W * 0.5, H * 0.42

    if univers.get("clair"):
        base = np.ones((H, W, 3), dtype=np.float32) * np.array(univers["bg_in"], dtype=np.float32)
        return Image.fromarray(base.astype(np.uint8), mode="RGB")

    dist = np.sqrt(((x - cx) / (W * 0.75)) ** 2 + ((y - cy) / (H * 0.60)) ** 2)
    dist = np.clip(dist, 0.0, 1.0)[..., None]

    c_in = np.array(univers["bg_in"], dtype=np.float32)
    c_out = np.array(univers["bg_out"], dtype=np.float32)
    halo_col = np.array(univers["accent"], dtype=np.float32)

    fond = c_in * (1.0 - dist) + c_out * dist
    dist_halo = np.sqrt(((x - cx) / 310.0) ** 2 + ((y - cy) / 270.0) ** 2)
    halo_mask = np.exp(-dist_halo ** 2 * 1.5)[..., None]
    fond = np.clip(fond + halo_col * 0.18 * halo_mask, 0, 255).astype(np.uint8)
    return Image.fromarray(fond, mode="RGB")

def dessiner_texte_ajuste(draw, pos, texte, font_base, max_w, fill, est_clair=False, stroke_w=5, anchor="mm"):
    """Ajuste automatiquement la taille de police si le texte est trop large pour ne jamais couper un mot."""
    if not texte:
        return
    bbox = draw.textbbox((0, 0), texte, font=font_base)
    w_txt = bbox[2] - bbox[0]
    font_use = font_base
    if w_txt > max_w and hasattr(font_base, "path") and hasattr(font_base, "size"):
        nouvelle_taille = max(22, int(font_base.size * (max_w / w_txt)))
        font_use = ImageFont.truetype(font_base.path, nouvelle_taille)

    if est_clair:
        draw.text(pos, texte, font=font_use, fill=fill, anchor=anchor)
    else:
        draw.text(pos, texte, font=font_use, fill=fill, stroke_width=stroke_w, stroke_fill=(0, 0, 0), anchor=anchor)

def dessiner_symbole_sectoriel(draw, symbole: str, cx: int, cy: int, r: int, c_acc: tuple, c_acc2: tuple, t_abs: float):
    """Dessine un emblème vectoriel animé propre à la rubrique (Santé, Luxe, Tech, Énergie, Crypto, etc.)."""
    pulse = 1.0 + 0.06 * math.sin(t_abs * 3.5)
    R = int(r * pulse)

    if symbole == "croix_adn":
        # Santé : Croix médicale lumineuse + battement cardiaque ECG
        ep = int(R * 0.34)
        draw.rounded_rectangle([cx - ep, cy - R, cx + ep, cy + R], radius=16, fill=c_acc, outline=(255, 255, 255), width=4)
        draw.rounded_rectangle([cx - R, cy - ep, cx + R, cy + ep], radius=16, fill=c_acc, outline=(255, 255, 255), width=4)
        ecg_pts = [
            (cx - R - 50, cy), (cx - 45, cy), (cx - 25, cy - 45),
            (cx, cy + 55), (cx + 25, cy - 60), (cx + 45, cy), (cx + R + 50, cy)
        ]
        draw.line(ecg_pts, fill=(255, 255, 255), width=6)

    elif symbole == "diamant":
        # Luxe : Diamant taillé facetté avec reflets dorés
        pts_ext = [
            (cx - int(R * 0.65), cy - int(R * 0.55)),
            (cx + int(R * 0.65), cy - int(R * 0.55)),
            (cx + R, cy - int(R * 0.1)),
            (cx, cy + R),
            (cx - R, cy - int(R * 0.1))
        ]
        draw.polygon(pts_ext, fill=c_acc, outline=(255, 255, 255))
        draw.line([(cx - R, cy - int(R * 0.1)), (cx + R, cy - int(R * 0.1))], fill=(255, 255, 255), width=4)
        draw.line([(cx - int(R * 0.35), cy - int(R * 0.55)), (cx, cy + R)], fill=c_acc2, width=3)
        draw.line([(cx + int(R * 0.35), cy - int(R * 0.55)), (cx, cy + R)], fill=c_acc2, width=3)

    elif symbole == "puce_ia":
        # Tech & IA : Processeur central avec broches rayonnantes
        draw.rounded_rectangle([cx - R, cy - R, cx + R, cy + R], radius=22, fill=(24, 32, 58), outline=c_acc2, width=6)
        draw.rounded_rectangle([cx - R // 2, cy - R // 2, cx + R // 2, cy + R // 2], radius=12, fill=c_acc)
        for off in [-60, -20, 20, 60]:
            draw.line([(cx + off, cy - R - 28), (cx + off, cy - R)], fill=c_acc2, width=5)
            draw.line([(cx + off, cy + R), (cx + off, cy + R + 28)], fill=c_acc2, width=5)
            draw.line([(cx - R - 28, cy + off), (cx - R, cy + off)], fill=c_acc2, width=5)
            draw.line([(cx + R, cy + off), (cx + R + 28, cy + off)], fill=c_acc2, width=5)

    elif symbole == "eclair":
        # Énergie : Éclair haute tension
        pts_e = [
            (cx + 15, cy - R), (cx - 55, cy + 10), (cx - 5, cy + 10),
            (cx - 20, cy + R), (cx + 60, cy - 12), (cx + 8, cy - 12)
        ]
        draw.polygon(pts_e, fill=c_acc, outline=(255, 255, 255))

    elif symbole == "jeton":
        # Crypto : Pièce numérique hexagonale
        draw.ellipse([cx - R, cy - R, cx + R, cy + R], fill=c_acc, outline=(255, 255, 255), width=6)
        draw.ellipse([cx - int(R * 0.75), cy - int(R * 0.75), cx + int(R * 0.75), cy + int(R * 0.75)], outline=(255, 255, 255), width=4)
        draw.line([(cx, cy - int(R * 0.48)), (cx, cy + int(R * 0.48))], fill=(255, 255, 255), width=8)
        draw.line([(cx - 28, cy - 18), (cx + 28, cy - 18)], fill=(255, 255, 255), width=7)
        draw.line([(cx - 28, cy + 18), (cx + 28, cy + 18)], fill=(255, 255, 255), width=7)

    elif symbole == "immeuble":
        # Immobilier : Tour architecturale
        draw.rectangle([cx - int(R * 0.65), cy - R, cx + int(R * 0.65), cy + R], fill=(30, 41, 59), outline=c_acc, width=5)
        for wy in range(cy - R + 24, cy + R - 30, 38):
            for wx in [cx - 42, cx + 10]:
                draw.rectangle([wx, wy, wx + 32, wy + 22], fill=c_acc)

    elif symbole == "globe":
        # Géopolitique : Sphère méridiens
        draw.ellipse([cx - R, cy - R, cx + R, cy + R], outline=c_acc, width=6)
        draw.ellipse([cx - int(R * 0.48), cy - R, cx + int(R * 0.48), cy + R], outline=c_acc2, width=4)
        draw.line([(cx - R, cy), (cx + R, cy)], fill=c_acc2, width=4)

    else:
        # Bourse / Économie / Industrie : Chandeliers financiers dynamiques
        barres = [(-75, 45, -20, c_acc2), (-25, 10, -70, c_acc), (25, 65, 10, c_acc2), (75, -10, -95, c_acc)]
        for bx, y_bas, y_haut, col_b in barres:
            draw.line([(cx + bx, cy + y_haut - 20), (cx + bx, cy + y_bas + 20)], fill=(255, 255, 255), width=4)
            draw.rectangle([cx + bx - 16, cy + y_haut, cx + bx + 16, cy + y_bas], fill=col_b, outline=(255, 255, 255), width=2)

def preparer_decor_statique_scene(
    fond_univers: Image.Image,
    univers: dict,
    scene: dict,
    index_scene: int,
    total_scenes: int,
    fonts: tuple
) -> Image.Image:
    """Pré-dessine UNE SEULE FOIS le décor fixe et le titre de la scène pour un rendu ultra-rapide."""
    W, H = 720, 1280
    _, f_badge, f_titre_sc, _, _ = fonts
    est_clair = univers.get("clair", False)
    c_acc = univers["accent"]
    c_acc2 = univers["accent2"]
    c_txt = (15, 23, 42) if est_clair else (255, 255, 255)

    img = fond_univers.copy()
    draw = ImageDraw.Draw(img)

    # 1. Badge rubrique en haut (ex: SANTÉ & MÉDECINE • 3/8)
    badge_txt = f"{univers['label']}  •  {index_scene + 1}/{total_scenes}"
    bbox_b = draw.textbbox((0, 0), badge_txt, font=f_badge)
    bw = (bbox_b[2] - bbox_b[0]) + 44
    draw.rounded_rectangle(
        [W // 2 - bw // 2, 58, W // 2 + bw // 2, 108],
        radius=25,
        fill=(255, 255, 255) if est_clair else (20, 26, 40),
        outline=c_acc,
        width=3
    )
    draw.text((W // 2, 83), badge_txt, font=f_badge, fill=c_acc if not est_clair else (15, 23, 42), anchor="mm")

    # 2. Titre de scène lisible et centré (44 px)
    titre_sc = nettoyer_espacement(scene.get("titre_scene", "")).strip().upper()[:26]
    if titre_sc:
        dessiner_texte_ajuste(
            draw,
            (W // 2, 165),
            titre_sc,
            f_titre_sc,
            max_w=W - 60,
            fill=c_txt,
            est_clair=est_clair,
            stroke_w=5
        )

    # 3. Cadre central épuré pour l'illustration de la scène
    draw.rounded_rectangle(
        [44, 225, W - 44, 795],
        radius=28,
        fill=(255, 255, 255) if est_clair else (12, 16, 28),
        outline=c_acc2,
        width=3
    )

    return img

def animer_frame_scene(
    decor_scene: Image.Image,
    univers: dict,
    scene: dict,
    index_scene: int,
    prog_scene: float,
    t_abs: float,
    mots_chunk: list[str],
    index_mot_actif: int,
    fonts: tuple
) -> np.ndarray:
    """Dessine uniquement les éléments animés et sous-titres par-dessus le décor pré-calculé."""
    W, H = 720, 1280
    f_geant, _, _, f_label, f_sub = fonts
    est_clair = univers.get("clair", False)
    c_acc = univers["accent"]
    c_acc2 = univers["accent2"]
    c_txt = (15, 23, 42) if est_clair else (255, 255, 255)

    img = decor_scene.copy()
    draw = ImageDraw.Draw(img)

    e_in = ease_out_cubic(min(1.0, prog_scene * 2.5))
    visuel = (scene.get("visuel_type") or "embleme_theme").lower()
    el_g = nettoyer_espacement(scene.get("element_gauche", "")).strip().upper()[:12]
    el_d = nettoyer_espacement(scene.get("element_droite", "")).strip().upper()[:12]
    chiffre = nettoyer_espacement(scene.get("chiffre_choc", "")).strip().upper()[:10]
    pct = max(15, min(95, int(scene.get("pourcentage_jauge") or 68)))

    cx, cy = W // 2, 495

    if "embleme" in visuel:
        # Ondes concentriques + emblème exact de la rubrique (Santé, Luxe, Tech, Énergie...)
        for k in range(3):
            r_onde = int(95 + ((t_abs * 55 + k * 55) % 165))
            draw.ellipse([cx - r_onde, cy - r_onde, cx + r_onde, cy + r_onde], outline=c_acc2, width=3)
        dessiner_symbole_sectoriel(draw, univers["symbole"], cx, cy - 15, int(105 * e_in), c_acc, c_acc2, t_abs)
        if chiffre:
            dessiner_texte_ajuste(draw, (cx, 725), chiffre, f_geant, W - 120, c_acc, est_clair, stroke_w=6)

    elif "jauge" in visuel:
        # Jauge circulaire animée avec pourcentage central
        R = 165
        draw.ellipse([cx - R, cy - R, cx + R, cy + R], outline=(51, 65, 85), width=24)
        angle_fin = -90 + int(360 * (pct / 100.0) * ease_out_cubic(min(1.0, prog_scene * 1.6)))
        draw.arc([cx - R, cy - R, cx + R, cy + R], start=-90, end=angle_fin, fill=c_acc, width=24)
        val_aff = chiffre if chiffre else f"{int(pct * e_in)} %"
        dessiner_texte_ajuste(draw, (cx, cy - 10), val_aff, f_geant, 250, c_txt, est_clair, stroke_w=6)
        if el_g:
            dessiner_texte_ajuste(draw, (cx, cy + 62), el_g, f_label, 240, c_acc2, est_clair, stroke_w=4)

    elif "barres" in visuel:
        # 4 barres de progression verticales
        valeurs = [0.42, 0.58, 0.76, 1.0]
        labels_b = ["T1", "T2", "T3", el_d or "ACTUEL"]
        for i, v in enumerate(valeurs):
            bx = cx - 180 + i * 120
            h_bar = int(260 * v * ease_out_back(min(1.0, max(0.0, prog_scene * 1.8 - i * 0.12))))
            col_b = c_acc if i == 3 else c_acc2
            draw.rounded_rectangle([bx - 34, 660 - max(12, h_bar), bx + 34, 660], radius=12, fill=col_b)
            dessiner_texte_ajuste(draw, (bx, 700), labels_b[i][:8], f_label, 105, c_txt, est_clair, stroke_w=4)
        if chiffre:
            dessiner_texte_ajuste(draw, (cx, 305), chiffre, f_geant, W - 120, c_acc, est_clair, stroke_w=6)

    elif "balance" in visuel:
        # Duel visuel entre deux pôles (ex: PATIENTS vs HÔPITAUX, MAISONS vs CLIENTS)
        inclinaison = 28 * math.sin(t_abs * 2.2)
        draw.line([(cx - 185, int(cy + inclinaison)), (cx + 185, int(cy - inclinaison))], fill=c_txt, width=8)
        draw.polygon([(cx, cy + 12), (cx - 26, cy + 75), (cx + 26, cy + 75)], fill=c_acc2)
        # Plateau gauche
        draw.rounded_rectangle([cx - 265, int(cy + inclinaison - 45), cx - 75, int(cy + inclinaison + 35)], radius=16, fill=c_acc2)
        dessiner_texte_ajuste(draw, (cx - 170, int(cy + inclinaison - 5)), el_g or "AVANT", f_label, 175, (15, 23, 42), True)
        # Plateau droit
        draw.rounded_rectangle([cx + 75, int(cy - inclinaison - 45), cx + 265, int(cy - inclinaison + 35)], radius=16, fill=c_acc)
        dessiner_texte_ajuste(draw, (cx + 170, int(cy - inclinaison - 5)), el_d or "APRÈS", f_label, 175, (15, 23, 42), True)
        if chiffre:
            dessiner_texte_ajuste(draw, (cx, 305), chiffre, f_geant, W - 120, c_acc, est_clair, stroke_w=6)

    elif "courbe" in visuel:
        # Courbe dynamique ascendante
        pts = [(cx - 220, 650), (cx - 110, 580), (cx, 605), (cx + 110, 445), (cx + 220, 320)]
        nb = max(2, int(len(pts) * min(1.0, prog_scene * 1.6)))
        pts_vis = pts[:nb]
        if len(pts_vis) >= 2:
            draw.line(pts_vis, fill=c_acc, width=12, joint="curve")
        px, py = pts_vis[-1]
        draw.ellipse([px - 18, py - 18, px + 18, py + 18], fill=(255, 255, 255), outline=c_acc, width=5)
        if chiffre:
            dessiner_texte_ajuste(draw, (cx - 65, 345), chiffre, f_geant, 340, c_acc, est_clair, stroke_w=6)
        if el_d:
            dessiner_texte_ajuste(draw, (cx, 720), el_d, f_label, W - 120, c_txt, est_clair, stroke_w=4)

    elif "radar" in visuel:
        # Radar de surveillance avec balayage rotatif
        for r_rad in [75, 135, 195]:
            draw.ellipse([cx - r_rad, cy - r_rad, cx + r_rad, cy + r_rad], outline=c_acc2, width=3)
        ang = t_abs * 3.0
        draw.line([(cx, cy), (int(cx + 195 * math.cos(ang)), int(cy + 195 * math.sin(ang)))], fill=c_acc, width=6)
        draw.ellipse([cx + 75, cy - 85, cx + 99, cy - 61], fill=c_acc)
        draw.ellipse([cx - 110, cy + 55, cx - 86, cy + 79], fill=c_acc2)
        if chiffre:
            dessiner_texte_ajuste(draw, (cx, 735), chiffre, f_geant, W - 120, c_acc, est_clair, stroke_w=6)

    elif "chronometre" in visuel:
        # Chronomètre d'échéance / urgence
        R = 160
        draw.ellipse([cx - R, cy - R, cx + R, cy + R], outline=c_acc, width=10)
        draw.rectangle([cx - 32, cy - R - 26, cx + 32, cy - R], fill=c_acc)
        ang_aig = -math.pi / 2 + prog_scene * 2 * math.pi
        draw.line([(cx, cy), (int(cx + 115 * math.cos(ang_aig)), int(cy + 115 * math.sin(ang_aig)))], fill=c_txt, width=8)
        if chiffre:
            dessiner_texte_ajuste(draw, (cx, 735), chiffre, f_geant, W - 120, c_acc, est_clair, stroke_w=6)

    else:
        # Bouclier stratégique avec coche animée
        s = e_in
        poly = [
            (cx, int(cy - 175 * s)), (int(cx + 145 * s), int(cy - 110 * s)),
            (int(cx + 120 * s), int(cy + 75 * s)), (cx, int(cy + 175 * s)),
            (int(cx - 120 * s), int(cy + 75 * s)), (int(cx - 145 * s), int(cy - 110 * s))
        ]
        draw.polygon(poly, outline=c_acc, width=8)
        draw.line([(cx - 48, cy + 5), (cx - 10, cy + 48), (cx + 62, cy - 42)], fill=c_acc2, width=12)
        if chiffre:
            dessiner_texte_ajuste(draw, (cx, 735), chiffre, f_geant, W - 120, c_acc, est_clair, stroke_w=6)

    # ==========================================================================
    # SOUS-TITRES PROPORTIONNÉS (62 PX DANS UN BANDEAU CONTRASTÉ, JAMAIS COUPÉS)
    # ==========================================================================
    if mots_chunk:
        max_w_sub = W - 96
        espacement = 20

        lignes_sub = []
        ligne_mots = []
        largeur_ligne = 0
        for idx_m, mot in enumerate(mots_chunk):
            mot_up = mot.upper()
            bbox_m = draw.textbbox((0, 0), mot_up, font=f_sub)
            mw = bbox_m[2] - bbox_m[0]
            ajout = mw + (espacement if ligne_mots else 0)
            if ligne_mots and (largeur_ligne + ajout > max_w_sub):
                lignes_sub.append((ligne_mots, largeur_ligne))
                ligne_mots = [(idx_m, mot_up, mw)]
                largeur_ligne = mw
            else:
                ligne_mots.append((idx_m, mot_up, mw))
                largeur_ligne += ajout
        if ligne_mots:
            lignes_sub.append((ligne_mots, largeur_ligne))

        # Fond pilule sombre derrière les sous-titres pour une lisibilité parfaite
        nb_l = len(lignes_sub)
        h_box = 96 if nb_l == 1 else 174
        y_box_center = 985
        draw.rounded_rectangle(
            [36, y_box_center - h_box // 2, W - 36, y_box_center + h_box // 2],
            radius=24,
            fill=(255, 255, 255) if est_clair else (10, 14, 24),
            outline=c_acc,
            width=3
        )

        y_sub_start = y_box_center if nb_l == 1 else (y_box_center - 40)
        for l_idx, (items_ligne, tot_w) in enumerate(lignes_sub):
            y_cur = y_sub_start + l_idx * 78
            x_cur = (W - tot_w) // 2
            for idx_m, mot_up, mw in items_ligne:
                est_actif = (idx_m == index_mot_actif)
                col_mot = c_acc if est_actif else c_txt
                draw.text((x_cur, y_cur), mot_up, font=f_sub, fill=col_mot, anchor="lm")
                if est_actif:
                    draw.rectangle([x_cur, y_cur + 36, x_cur + mw, y_cur + 42], fill=c_acc)
                x_cur += mw + espacement

    return np.array(img)

def charger_polices_studio():
    font_bold_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeui.ttf"
    ]
    for fp in font_bold_paths:
        if os.path.exists(fp):
            return (
                ImageFont.truetype(fp, 86),  # f_geant (chiffres clés bien cadrés)
                ImageFont.truetype(fp, 24),  # f_badge (rubrique en haut)
                ImageFont.truetype(fp, 44),  # f_titre_sc (titre de scène)
                ImageFont.truetype(fp, 34),  # f_label (éléments visuels)
                ImageFont.truetype(fp, 62),  # f_sub (sous-titres lisibles sans déborder)
            )
    d = ImageFont.load_default()
    return (d, d, d, d, d)

def generer_apercu_image_da(briefing: dict, style_da: str) -> bytes:
    """Génère en moins de 0.5s un aperçu fidèle au thème exact de l'article."""
    fonts_pack = charger_polices_studio()
    univers = resoudre_univers_visuel(briefing, style_da)
    fond = construire_fond_univers(720, 1280, univers)
    resume = briefing.get("humeur_marche") or briefing.get("synthese_executive", "")
    mots_exemple = (resume.split()[:3]) or ["L'ESSENTIEL", "DU", "JOUR"]
    scene_demo = {
        "visuel_type": "embleme_theme",
        "titre_scene": briefing.get("titre_du_jour", "ANALYSE DU JOUR")[:24],
        "element_gauche": "IMPACT",
        "element_droite": "MARCHÉ",
        "chiffre_choc": "+14,5 %",
        "pourcentage_jauge": 75
    }
    decor = preparer_decor_statique_scene(fond, univers, scene_demo, 0, 8, fonts_pack)
    frame = animer_frame_scene(
        decor_scene=decor,
        univers=univers,
        scene=scene_demo,
        index_scene=0,
        prog_scene=0.65,
        t_abs=2.5,
        mots_chunk=mots_exemple,
        index_mot_actif=1,
        fonts=fonts_pack
    )
    buf = BytesIO()
    Image.fromarray(frame).save(buf, format="PNG")
    return buf.getvalue()

def assembler_video_mp4_complete(briefing: dict, voix: str = "fr-FR-VivienneMultilingualNeural", style_da: str = "auto_theme") -> dict:
    """Assemble la vidéo MP4 en ~6-10s : thématique auto, 8 visuels variés, sous-titres proportionnés et voix fluide."""
    from moviepy.editor import VideoClip, AudioFileClip, CompositeAudioClip, concatenate_videoclips

    script_data = generer_script_video_ia(briefing)
    scenes = script_data.get("scenes", [])
    if not scenes:
        raise ValueError("Le scénario vidéo généré ne contient aucune scène.")

    fonts_pack = charger_polices_studio()
    univers = resoudre_univers_visuel(briefing, style_da)
    fond_univers = construire_fond_univers(720, 1280, univers)

    with tempfile.TemporaryDirectory() as tmpdir:
        scenes_valides = []
        taches_audio = []
        for idx, sc in enumerate(scenes):
            narration = nettoyer_espacement(sc.get("narration", "")).strip()
            if narration:
                chemin_mp3 = os.path.join(tmpdir, f"scene_{idx}.mp3")
                scenes_valides.append((sc, narration, chemin_mp3))
                taches_audio.append((narration, chemin_mp3))

        if not scenes_valides:
            raise ValueError("Impossible d'assembler les séquences animées.")

        liste_timings = generer_audios_parallele(taches_audio, voix=voix)

        clips_video = []
        clips_audio = []
        donnees_scenes = []

        for idx, (sc, narration, chemin_audio_sc) in enumerate(scenes_valides):
            timings_mots = liste_timings[idx]
            audio_clip = AudioFileClip(chemin_audio_sc)
            duree = max(audio_clip.duration + 0.08, 2.0)
            clips_audio.append(audio_clip)

            groupes_smart = construire_groupes_sous_titres(timings_mots) if timings_mots else []

            donnees_scenes.append({
                "scene": sc,
                "mots": narration.split(),
                "groupes_smart": groupes_smart,
                "duree": duree,
                "audio": audio_clip
            })

        total_sc = len(donnees_scenes)
        temps_cumule = 0.0
        instants_transitions = []

        for pos_idx, d_sc in enumerate(donnees_scenes):
            duree_s = d_sc["duree"]
            sc_obj = d_sc["scene"]
            mots = d_sc["mots"]
            groupes_s = d_sc["groupes_smart"]
            t_debut_global = temps_cumule
            instants_transitions.append(t_debut_global)

            # Décor statique de la scène généré UNE SEULE FOIS (gain de vitesse massif)
            decor_sc = preparer_decor_statique_scene(fond_univers, univers, sc_obj, pos_idx, total_sc, fonts_pack)

            def creer_make_frame(decor_img, sc_data, s_i, mots_list, grp_list, dur, t_start):
                def make_frame(t):
                    ratio_t = min(1.0, max(0.0, t / dur))
                    t_absolu = t_start + t

                    if grp_list:
                        groupe_courant = grp_list[-1]
                        for grp in grp_list:
                            if t <= grp[-1]["fin"] + 0.12:
                                groupe_courant = grp
                                break
                        chunk = [it["mot"] for it in groupe_courant]
                        mot_actif = 0
                        for idx_g, it in enumerate(groupe_courant):
                            if t >= it["debut"]:
                                mot_actif = idx_g
                    else:
                        idx_mot_global = min(len(mots_list) - 1, int(ratio_t * len(mots_list)))
                        groupe_idx = idx_mot_global // 3
                        chunk = mots_list[groupe_idx * 3 : (groupe_idx + 1) * 3]
                        mot_actif = idx_mot_global % 3

                    return animer_frame_scene(
                        decor_scene=decor_img,
                        univers=univers,
                        scene=sc_data,
                        index_scene=s_i,
                        prog_scene=ratio_t,
                        t_abs=t_absolu,
                        mots_chunk=chunk,
                        index_mot_actif=mot_actif,
                        fonts=fonts_pack
                    )
                return make_frame

            clip_s = VideoClip(
                creer_make_frame(decor_sc, sc_obj, pos_idx, mots, groupes_s, duree_s, t_debut_global),
                duration=duree_s
            ).set_audio(d_sc["audio"])
            clips_video.append(clip_s)
            temps_cumule += duree_s

        video_finale = concatenate_videoclips(clips_video, method="compose")

        chemin_musique = os.path.join(tmpdir, "bg_music_sfx.wav")
        musique_clip = None
        try:
            generer_bande_son_complete_avec_sfx(video_finale.duration + 0.4, instants_transitions, chemin_musique)
            musique_clip = AudioFileClip(chemin_musique).set_duration(video_finale.duration)
            audio_mix = CompositeAudioClip([video_finale.audio, musique_clip])
            video_finale = video_finale.set_audio(audio_mix)
        except Exception:
            pass

        chemin_mp4 = os.path.join(tmpdir, "briefing_da.mp4")
        video_finale.write_videofile(
            chemin_mp4,
            fps=15,
            codec="libx264",
            audio_codec="aac",
            preset="ultrafast",
            threads=4,
            logger=None
        )

        with open(chemin_mp4, "rb") as f_mp4:
            mp4_bytes = f_mp4.read()

        duree_reelle = round(video_finale.duration, 1)

        video_finale.close()
        if musique_clip:
            musique_clip.close()
        for c in clips_video:
            c.close()
        for a in clips_audio:
            a.close()

    return {
        "mp4_bytes": mp4_bytes,
        "duree": duree_reelle,
        "script_data": script_data
    }

def recuperer_articles_rss(requete: str, max_articles: int = 12):
    requete_encodee = urllib.parse.quote(requete)
    url_rss = f"https://news.google.com/rss/search?q={requete_encodee}&hl=fr&gl=FR&ceid=FR:fr"
    try:
        resp = requests.get(url_rss, timeout=5, headers={"User-Agent": "Mozilla/5.0"})
        flux = feedparser.parse(resp.content)
        entrees = flux.entries
    except Exception:
        flux = feedparser.parse(url_rss)
        entrees = flux.entries

    vues = set()
    articles_propres = []
    for a in entrees:
        titre = getattr(a, "title", "").strip()
        titre_base = titre.rsplit(" - ", 1)[0].strip()
        if len(titre_base) < 25:
            continue
        cle = re.sub(r"\W+", "", normaliser_texte(titre_base))[:55]
        if cle and cle not in vues:
            vues.add(cle)
            articles_propres.append(a)
        if len(articles_propres) >= max_articles:
            break
    return articles_propres

def generer_decryptage_angle(briefing: dict, angle: str) -> str:
    client = obtenir_client_gemini()
    resume = briefing.get("humeur_marche") or briefing.get("synthese_executive", "")
    faits = briefing.get("points_cles") or briefing.get("signaux_operationnels", [])
    contexte_dossier = (
        f"Rubrique : {briefing.get('theme_nom', '')}\n"
        f"Titre : {briefing.get('titre_du_jour', '')}\n"
        f"Synthèse : {resume}\n"
        f"Faits : {' '.join(faits)}\n"
        f"Analyse : {briefing.get('analyse_approfondie', '')}"
    )

    mots_cles = extraire_mots_cles_rss(angle)
    articles_directs = recuperer_articles_rss(mots_cles, max_articles=8) if mots_cles else []
    contexte_web = (
        "\n".join([f"- {a.title} ({a.get('published', '')})" for a in articles_directs])
        if articles_directs else "Aucune dépêche complémentaire trouvée."
    )

    prompt = (
        f"Tu es analyste et journaliste spécialisé. Réponds directement, concrètement et en français à la question de l'utilisateur : « {angle} ».\n"
        f"Règles :\n"
        f"1. Donne d'abord la réponse factuelle et précise en t'appuyant sur les actualités récentes ci-dessous et tes connaissances à jour.\n"
        f"2. Relie ensuite brièvement avec le contexte du dossier si pertinent.\n"
        f"3. Ne dis jamais « le dossier ne contient pas l'information » : réponds directement à la demande (150 à 200 mots max).\n\n"
        f"Actualités récentes trouvées sur cette question :\n{contexte_web}\n\n"
        f"Contexte du dossier initial :\n{contexte_dossier}"
    )
    reponse = appeler_modele_securise(client, prompt, schema=None)
    return reponse.text

def generer_veille_sur_mesure(
    sujet: str,
    metier: str = "",
    focus_metier: str = "",
    horizon: str = "7 derniers jours",
    objectif: str = "Prise de décision rapide",
    acteurs_surveilles: str = "",
    contexte_client: dict | None = None
):
    mots_cles_rss = extraire_mots_cles_rss(sujet)
    if acteurs_surveilles.strip():
        mots_cles_rss = f"{mots_cles_rss} {acteurs_surveilles.strip()}"

    filtre_temps = ""
    if "24h" in horizon:
        filtre_temps = " when:1d"
    elif "7 jours" in horizon:
        filtre_temps = " when:7d"
    elif "30 jours" in horizon:
        filtre_temps = " when:30d"

    articles = recuperer_articles_rss(mots_cles_rss + filtre_temps, max_articles=12)

    if not articles:
        articles = recuperer_articles_rss(mots_cles_rss, max_articles=12)
    if not articles and len(mots_cles_rss.split()) > 1:
        articles = recuperer_articles_rss(mots_cles_rss.split()[0] + " marché France", max_articles=10)

    contexte = (
        "\n".join([f"- {a.title} ({a.get('published', '')})" for a in articles])
        if articles else f"Aucune dépêche RSS immédiate trouvée ; appuie-toi sur les tendances économiques et sectorielles actuelles en France concernant : {sujet}."
    )
    sources_liste = [{"titre": a.title, "lien": a.link} for a in articles if hasattr(a, "link")]
    client = obtenir_client_gemini()
    date_paris = datetime.now(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y à %H:%M")

    if metier:
        consigne_acteurs = (
            f"Acteurs / concurrents / régulateurs spécifiquement surveillés : {acteurs_surveilles}.\n"
            if acteurs_surveilles.strip() else ""
        )
        bloc_cadrage_client = ""
        if contexte_client:
            bloc_cadrage_client = (
                f"Cadrage précis du client :\n"
                f"- Secteur d'activité & Taille d'entreprise : {contexte_client.get('secteur_taille', 'Non précisé')}\n"
                f"- Zone géographique d'opération : {contexte_client.get('zone_geo', 'France')}\n"
                f"- Problématique ou enjeu prioritaire à résoudre : {contexte_client.get('probleme_prioritaire', 'Non précisé')}\n"
                f"- Indicateurs / métriques suivis au quotidien : {contexte_client.get('indicateurs_suivis', 'Non précisé')}\n"
                f"IMPORTANT : Adapte impérativement chaque recommandation, risque et analyse à la taille de cette structure, à sa zone géographique et à son problème prioritaire.\n"
            )

        prompt = (
            f"Tu es directeur de la veille stratégique et consultant senior dédié à un professionnel exerçant le métier : '{metier}'.\n"
            f"Produis un rapport d'intelligence décisionnelle complet, dense, chiffré et directement exploitable sur le sujet : '{sujet}'.\n"
            f"Horizon d'analyse : {horizon} | Objectif prioritaire du client : {objectif}.\n"
            f"Critères métiers essentiels : {focus_metier}\n"
            f"{consigne_acteurs}"
            f"{bloc_cadrage_client}"
            f"Règles strictes de rédaction en français (typographie normale avec espaces entre tous les mots) :\n"
            f"- 'titre_du_jour' : titre analytique percutant résumant l'enjeu majeur.\n"
            f"- 'synthese_executive' : 3 phrases denses donnant immédiatement la conclusion opérationnelle pour ce métier et sa problématique.\n"
            f"- 'chiffres_cles' : 4 données chiffrées exactes tirées des sources ou du marché français (taux, montants, variations %, seuils, dates).\n"
            f"- 'signaux_operationnels' : 4 à 5 faits détaillés (2 phrases chacun) expliquant ce qui change concrètement sur le terrain.\n"
            f"- 'analyse_approfondie' : rapport structuré en 4 paragraphes détaillés (260 à 340 mots au total) couvrant : "
            f"1) Mécanique de fond et catalyseurs, 2) Conséquences directes sur l'activité et les marges/opérations du métier '{metier}', "
            f"3) Cadre réglementaire, fiscal ou concurrentiel, 4) Scénarios probables à 3 mois.\n"
            f"- 'opportunites' : 3 leviers ou fenêtres d'opportunité concrètes à saisir pour développer son activité.\n"
            f"- 'risques_menaces' : 3 risques opérationnels, financiers ou réglementaires à anticiper.\n"
            f"- 'plan_action_recommande' : 3 actions concrètes et immédiates que ce professionnel doit entreprendre cette semaine pour résoudre son problème.\n"
            f"- 'a_surveiller' : 2 phrases listant les prochaines échéances, publications ou seuils critiques.\n\n"
            f"Sources récentes :\n{contexte}"
        )
        reponse = appeler_modele_securise(client, prompt, schema=BriefingProSchema)
        data = json.loads(reponse.text)
        return {
            "theme_id": "pro_metier",
            "theme_nom": f"Veille Métier • {metier} ({horizon})",
            "est_pro": True,
            "objectif_pro": objectif,
            "date": date_paris,
            "nb_sources": len(articles),
            "sources": sources_liste,
            **data
        }
    else:
        prompt = (
            f"Tu es rédacteur en chef d'une lettre d'information économique et stratégique. "
            f"Synthétise de manière factuelle, neutre et journalistique ces actualités récentes sur le sujet '{sujet}' en français avec une typographie normale :\n"
            f"- 'humeur_marche' : 2 phrases claires résumant la dynamique générale.\n"
            f"- 'points_cles' : 4 points détaillés (2 phrases par point avec contexte, faits et chiffres).\n"
            f"- 'analyse_approfondie' : décryptage de 3 paragraphes (180 à 230 mots) sur les enjeux de fond.\n"
            f"- 'a_surveiller' : 2 phrases sur les prochaines échéances clés.\n\n"
            f"Sources :\n{contexte}"
        )
        reponse = appeler_modele_securise(client, prompt, schema=BriefingSchema)
        data = json.loads(reponse.text)
        return {
            "theme_id": "custom",
            "theme_nom": f"Dossier : {sujet}",
            "est_pro": False,
            "date": date_paris,
            "nb_sources": len(articles),
            "sources": sources_liste,
            **data
        }

def sauvegarder_abonne(email: str, themes: list[str], mots_cles: list[str], profil_pro: dict | None = None):
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        return False, "Configuration manquante : la variable `GITHUB_TOKEN` n'est pas définie dans les secrets de l'application."

    url = f"https://api.github.com/repos/{REPO_GITHUB}/contents/abonnes.json"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json"
    }

    try:
        res = requests.get(url, headers=headers, timeout=10)
        sha = None
        abonnes = []

        if res.status_code == 200:
            contenu_b64 = res.json()["content"]
            sha = res.json()["sha"]
            abonnes = json.loads(base64.b64decode(contenu_b64).decode("utf-8"))
        elif res.status_code != 404:
            return False, f"Erreur GitHub lors de la lecture des abonnés (Code HTTP {res.status_code}) : {res.text[:120]}"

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
        return False, f"Échec de l'enregistrement sur GitHub (Code HTTP {put_res.status_code}) : {put_res.text[:150]}"
    except Exception as e:
        return False, f"Erreur réseau lors de l'inscription : {type(e).__name__} — {e}"

def afficher_carte_briefing(b: dict, suffixe_cle: str = ""):
    if not isinstance(b, dict):
        st.warning("Un dossier mal formaté a été ignoré dans l'affichage.")
        return

    nom_brut = b.get("theme_nom", "Actualité")
    nom_affiche = nom_brut.replace("Intelligence Artificielle", "Innovation").replace("IA", "Innovation")
    date_affiche = b.get("date", "Aujourd'hui")
    sources = dedupliquer_sources_affichage(b.get("sources", []))
    nb_sources = len(sources) if sources else b.get("nb_sources", 0)
    cle_unique = f"{b.get('theme_id', 'item')}_{date_affiche}_{suffixe_cle}"
    est_rapport_pro = b.get("est_pro") and "synthese_executive" in b
    classe_badge = "badge-pro" if b.get("est_pro") else "badge-pill"

    with st.container(border=True):
        col1, col2 = st.columns([4, 1])
        with col1:
            st.markdown(f"<span class='{classe_badge}'>{nom_affiche}</span>", unsafe_allow_html=True)
            st.subheader(nettoyer_espacement(b.get("titre_du_jour", "Synthèse du jour")))
        with col2:
            st.caption(f"{date_affiche} • {nb_sources} sources")

        if est_rapport_pro:
            st.info(f"**Synthèse exécutive :** {nettoyer_espacement(b.get('synthese_executive', ''))}")

            chiffres = [nettoyer_espacement(c) for c in b.get("chiffres_cles", [])]
            if chiffres:
                st.markdown("**Chiffres & Indicateurs clés**")
                c_cols = st.columns(min(len(chiffres), 3))
                for idx_c, ch in enumerate(chiffres):
                    with c_cols[idx_c % len(c_cols)]:
                        st.markdown(f"<div class='kpi-box'>{ch}</div>", unsafe_allow_html=True)

            st.markdown("**Signaux opérationnels & Faits marquants**")
            points_propres = [nettoyer_espacement(p) for p in b.get("signaux_operationnels", [])]
            for point in points_propres:
                st.markdown(f"- {point}")

            col_opp, col_risk = st.columns(2)
            with col_opp:
                with st.container(border=True):
                    st.markdown("**Opportunités à saisir**")
                    for opp in b.get("opportunites", []):
                        st.markdown(f"✅ {nettoyer_espacement(opp)}")
            with col_risk:
                with st.container(border=True):
                    st.markdown("**Risques & Points de vigilance**")
                    for rsk in b.get("risques_menaces", []):
                        st.markdown(f"⚠️ {nettoyer_espacement(rsk)}")

            analyse_longue = nettoyer_espacement(b.get("analyse_approfondie", ""))
            if analyse_longue:
                with st.expander("Lire l'analyse approfondie (4 axes stratégiques)", expanded=True):
                    st.markdown(analyse_longue)

            actions = [nettoyer_espacement(a) for a in b.get("plan_action_recommande", [])]
            if actions:
                st.success("**Plan d'action recommandé cette semaine :**\n" + "\n".join([f"- {act}" for act in actions]))

            st.warning(f"**Prochaines échéances à surveiller :** {nettoyer_espacement(b.get('a_surveiller', ''))}")

        else:
            st.info(f"**En bref :** {nettoyer_espacement(b.get('humeur_marche', ''))}")

            points_propres = [nettoyer_espacement(p) for p in b.get("points_cles", [])]
            for point in points_propres:
                st.markdown(f"- {point}")

            analyse_longue = nettoyer_espacement(b.get("analyse_approfondie", ""))
            if analyse_longue:
                with st.expander("Lire l'analyse approfondie"):
                    st.markdown(analyse_longue)

            if b.get("a_surveiller"):
                st.warning(f"**À surveiller :** {nettoyer_espacement(b.get('a_surveiller', ''))}")

        # --- OUTIL INTERACTIF 1 : DÉCRYPTAGE & IMPACT CIBLÉ ---
        with st.expander("Décryptage & Impact ciblé"):
            angles_predefinis = [
                "Conséquences concrètes sur la rentabilité et les coûts",
                "Qui sont les gagnants et les perdants de cette évolution ?",
                "Argumentaire client / commercial en 3 points",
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
                    placeholder="Ex. Quel impact sur nos contrats fournisseurs ?",
                    key=f"txt_angle_{cle_unique}",
                    label_visibility="collapsed"
                )

            if st.button("Obtenir l'éclairage", key=f"btn_angle_{cle_unique}", use_container_width=True):
                if question_finale and question_finale.strip():
                    with st.spinner("Recherche en direct et rédaction de l'éclairage..."):
                        try:
                            reponse_angle = generer_decryptage_angle(b, question_finale.strip())
                            st.session_state[f"res_angle_{cle_unique}"] = reponse_angle
                        except Exception as err:
                            afficher_erreur_explicite("Décryptage ciblé", err, dans_expander=True)

            if f"res_angle_{cle_unique}" in st.session_state:
                st.markdown(st.session_state[f"res_angle_{cle_unique}"])

        # --- OUTIL INTERACTIF 2 : LABORATOIRE VIDÉO THÉMATIQUE & EXPRESS ---
        with st.expander("🎬 Laboratoire Vidéo — Adapté à la rubrique & Ultra-Rapide (~8s)"):
            univers_detecte = resoudre_univers_visuel(b, "auto_theme")
            st.caption(f"Univers détecté automatiquement : **{univers_detecte['label']}** • 8 visuels variés • Voix naturelle fluide.")
            c_da1, c_da2 = st.columns([2.2, 1.3])
            with c_da1:
                style_da_choisi = st.selectbox(
                    "Style visuel",
                    options=list(STYLES_DA_VIDEO.keys()),
                    format_func=lambda k: STYLES_DA_VIDEO[k],
                    key=f"da_{cle_unique}"
                )
            with c_da2:
                voix_choisie = st.selectbox(
                    "Voix off naturelle",
                    options=["fr-FR-VivienneMultilingualNeural", "fr-FR-RemyMultilingualNeural", "fr-FR-DeniseNeural"],
                    format_func=lambda v: {
                        "fr-FR-VivienneMultilingualNeural": "Vivienne (Fluide & Naturelle)",
                        "fr-FR-RemyMultilingualNeural": "Rémy (Posé & Naturel)",
                        "fr-FR-DeniseNeural": "Denise (Journaliste)"
                    }[v],
                    key=f"voix_{cle_unique}"
                )

            col_b_prev, col_b_vid = st.columns(2)
            with col_b_prev:
                tester_apercu = st.button(
                    "Aperçu du thème",
                    key=f"btn_prev_{cle_unique}",
                    use_container_width=True
                )
            with col_b_vid:
                lancer_video = st.button(
                    "Générer la vidéo (.mp4)",
                    key=f"btn_vid_{cle_unique}",
                    type="primary",
                    use_container_width=True
                )

            if tester_apercu:
                st.session_state[f"prev_img_{cle_unique}"] = generer_apercu_image_da(b, style_da_choisi)

            if f"prev_img_{cle_unique}" in st.session_state:
                col_img_p, col_txt_p = st.columns([1, 2])
                with col_img_p:
                    st.image(st.session_state[f"prev_img_{cle_unique}"], caption=univers_detecte["label"])
                with col_txt_p:
                    st.info("Aperçu du thème visuel et des sous-titres proportionnés. Clique sur **Générer la vidéo (.mp4)**.")

            if lancer_video:
                with st.spinner("Génération rapide de la vidéo (~8 secondes)..."):
                    try:
                        resultat_vid = assembler_video_mp4_complete(
                            b,
                            voix=voix_choisie,
                            style_da=style_da_choisi
                        )
                        st.session_state[f"vid_ready_{cle_unique}"] = resultat_vid
                    except Exception as err_vid:
                        afficher_erreur_explicite("Production vidéo animée", err_vid, dans_expander=True)

            if f"vid_ready_{cle_unique}" in st.session_state:
                vid_pack = st.session_state[f"vid_ready_{cle_unique}"]
                sc_info = vid_pack["script_data"]
                col_player, col_meta = st.columns([1.1, 1.9])
                with col_player:
                    st.video(vid_pack["mp4_bytes"])
                    st.download_button(
                        label=f"Télécharger la vidéo (.mp4 • {vid_pack['duree']}s)",
                        data=vid_pack["mp4_bytes"],
                        file_name=f"briefing_{identifier_cle_theme(b)}_{date_affiche.split(' ')[0].replace('/', '-')}.mp4",
                        mime="video/mp4",
                        key=f"dl_mp4_{cle_unique}",
                        use_container_width=True
                    )
                with col_meta:
                    st.markdown(f"**Couverture suggérée :** `{sc_info.get('titre_couverture', '')}`")
                    st.text_area(
                        "Description + Hashtags prêts à copier",
                        value=f"{sc_info.get('description_post', '')}\n\n{sc_info.get('hashtags', '')}",
                        height=115,
                        key=f"desc_vid_{cle_unique}"
                    )
                    script_complet_txt = "\n\n".join(
                        [f"[Scène {i+1} • {s.get('titre_scene', '')} ({s.get('visuel_type', '')})]\n{s.get('narration', '')}" for i, s in enumerate(sc_info.get("scenes", []))]
                    )
                    st.markdown("**Storyboard des 8 scènes :**")
                    st.text(script_complet_txt)

        # --- SOURCES & EXPORT ---
        col_src, col_dl = st.columns([3, 1])
        with col_src:
            if sources:
                with st.expander(f"Consulter les {len(sources)} sources"):
                    for s in sources:
                        parties = s.get("titre", "").rsplit(" - ", 1)
                        titre_propre = parties[0]
                        media = parties[1] if len(parties) > 1 else "Source presse"
                        st.markdown(
                            f"• [{titre_propre}]({s.get('lien', '#')}) — <span style='font-size:0.82rem; color:#64748b;'>{media}</span>",
                            unsafe_allow_html=True
                        )
        with col_dl:
            points_texte = "\n".join([f"- {p}" for p in points_propres])
            sources_texte = "\n".join([f"- [{s.get('titre', '')}]({s.get('lien', '')})" for s in sources])
            resume_export = b.get("synthese_executive") or b.get("humeur_marche", "")
            bloc_actions_export = ""
            if est_rapport_pro:
                bloc_actions_export = (
                    f"\n## Plan d'action recommandé\n"
                    + "\n".join([f"- {a}" for a in b.get("plan_action_recommande", [])])
                    + "\n"
                )
            contenu_export = (
                f"# {nom_affiche} — {b.get('titre_du_jour', '')}\n"
                f"{date_affiche} • {nb_sources} sources\n\n"
                f"**Synthèse :** {resume_export}\n\n"
                f"## Faits & Signaux clés\n{points_texte}\n\n"
                f"## Analyse approfondie\n{analyse_longue}\n"
                f"{bloc_actions_export}\n"
                f"**À surveiller :** {b.get('a_surveiller', '')}\n\n"
                f"## Sources\n{sources_texte}\n"
            )
            st.download_button(
                label="Exporter le rapport (.md)",
                data=contenu_export,
                file_name=f"rapport_{b.get('theme_id', 'veille')}_{date_affiche.split(' ')[0].replace('/', '-')}.md",
                mime="text/markdown",
                key=f"dl_{cle_unique}",
                use_container_width=True
            )

# --- INITIALISATION DES ÉTATS PERSISTANTS ---
defaults_state = {
    "onglet_outil": "edition",
    "saved_sujet_dossier": "",
    "saved_profil_pro": "Dirigeant PME / CEO",
    "saved_metier_custom": "",
    "saved_secteur_taille": "PME (10 à 250 salariés)",
    "saved_zone_geo": "National (France entière)",
    "saved_probleme_prio": "",
    "saved_indicateurs_suivis": "",
    "saved_horizon_pro": "7 derniers jours (Hebdo)",
    "saved_objectif_pro": "Prise de décision rapide",
    "saved_acteurs_pro": "",
    "saved_requete_pro": PROFILS_METIERS["Dirigeant PME / CEO"]["requete_defaut"],
    "saved_mode_edition": "Édition du jour",
    "saved_filtre_rapide": "Toutes les rubriques",
    "pills_rubriques_edition": ["bourse", "tech_innovation"],
}
for k, v in defaults_state.items():
    if k not in st.session_state:
        st.session_state[k] = v

# --- EN-TÊTE ÉDITORIAL ---
st.markdown("<div class='hero-title'>Briefing Matinal</div>", unsafe_allow_html=True)
st.markdown(
    "<div class='hero-subtitle'>L'essentiel de l'actualité économique, technologique et financière synthétisé chaque matin à 7h00.</div>",
    unsafe_allow_html=True
)

# --- BARRE DE NAVIGATION PRINCIPALE (4 ESPACES INDÉPENDANTS) ---
c_tab0, c_tab1, c_tab2, c_tab3 = st.columns(4)
with c_tab0:
    if st.button(
        "Édition du jour",
        use_container_width=True,
        type="primary" if st.session_state["onglet_outil"] == "edition" else "secondary",
        key="nav_edition"
    ):
        st.session_state["onglet_outil"] = "edition"
        st.rerun()
with c_tab1:
    if st.button(
        "Dossier sur mesure",
        use_container_width=True,
        type="primary" if st.session_state["onglet_outil"] == "dossier" else "secondary",
        key="nav_dossier"
    ):
        st.session_state["onglet_outil"] = "dossier"
        st.rerun()
with c_tab2:
    if st.button(
        "Veille Métier & Pro",
        use_container_width=True,
        type="primary" if st.session_state["onglet_outil"] == "metier" else "secondary",
        key="nav_metier"
    ):
        st.session_state["onglet_outil"] = "metier"
        st.rerun()
with c_tab3:
    if st.button(
        "Recevoir à 7h00",
        use_container_width=True,
        type="primary" if st.session_state["onglet_outil"] == "email" else "secondary",
        key="nav_email"
    ):
        st.session_state["onglet_outil"] = "email"
        st.rerun()

st.write("")

# ==============================================================================
# ESPACE 1 : ÉDITION DU JOUR & ARCHIVES (TOTALEMENT INDÉPENDANT)
# ==============================================================================
if st.session_state["onglet_outil"] == "edition":
    donnees_jour_meta, err_donnees_meta = charger_fichier_json_fiable("briefings.json")
    if donnees_jour_meta:
        texte_fraicheur = obtenir_indicateur_fraicheur("briefings.json", donnees_jour_meta)
        st.markdown(
            f"<div class='freshness-bar'><span class='freshness-dot'></span><span>{texte_fraicheur}</span></div>",
            unsafe_allow_html=True
        )

    col_mode, col_filtre_rapide = st.columns([1.4, 2.6])
    with col_mode:
        mode_affichage = st.segmented_control(
            "Édition",
            options=["Édition du jour", "Éditions précédentes"],
            default=st.session_state["saved_mode_edition"],
            key="ctrl_mode_edition",
            label_visibility="collapsed"
        )
        if not mode_affichage:
            mode_affichage = st.session_state["saved_mode_edition"]
        st.session_state["saved_mode_edition"] = mode_affichage

    with col_filtre_rapide:
        filtre_rapide = st.segmented_control(
            "Affichage",
            options=["Toutes les rubriques", "Sélection personnalisée"],
            default=st.session_state["saved_filtre_rapide"],
            key="ctrl_filtre_rapide",
            label_visibility="collapsed"
        )
        if not filtre_rapide:
            filtre_rapide = st.session_state["saved_filtre_rapide"]
        st.session_state["saved_filtre_rapide"] = filtre_rapide

    if filtre_rapide == "Sélection personnalisée":
        col_pills, col_actions_pills = st.columns([4.2, 1.3])
        with col_pills:
            rubriques_selectionnees = st.pills(
                "Choisissez vos rubriques",
                options=list(THEMES_EDITION.keys()),
                selection_mode="multi",
                format_func=lambda x: THEMES_EDITION[x],
                key="pills_rubriques_edition",
                label_visibility="collapsed"
            )
            if rubriques_selectionnees is None:
                rubriques_selectionnees = []
        with col_actions_pills:
            c_all, c_reset = st.columns(2)
            with c_all:
                if st.button("Tout", key="btn_pills_all", help="Sélectionner les 10 rubriques", use_container_width=True):
                    st.session_state["pills_rubriques_edition"] = list(THEMES_EDITION.keys())
                    st.rerun()
            with c_reset:
                if st.button("Réinit.", key="btn_pills_reset", help="Décocher toutes les rubriques", use_container_width=True):
                    st.session_state["pills_rubriques_edition"] = []
                    st.rerun()
    else:
        rubriques_selectionnees = list(THEMES_EDITION.keys())

    st.write("")

    if mode_affichage == "Édition du jour":
        donnees, err_donnees = donnees_jour_meta, err_donnees_meta
        if err_donnees or not isinstance(donnees, list):
            st.error(f"**Impossible d'afficher l'Édition du jour :** {err_donnees or 'Format de fichier invalide (une liste de dossiers était attendue).'}")
            st.stop()
    else:
        tout_historique, err_hist = charger_fichier_json_fiable("historique.json")
        if err_hist or not isinstance(tout_historique, list):
            st.error(f"**Impossible d'afficher les Éditions précédentes :** {err_hist or 'Format de fichier invalide.'}")
            st.stop()

        col_date, col_search_arch = st.columns([1, 2])
        with col_date:
            dates_dispos = ["Toutes les dates"] + sorted(
                list({b.get("date", "").split(" ")[0] for b in tout_historique if isinstance(b, dict) and b.get("date")}),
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
            donnees = [b for b in donnees if isinstance(b, dict) and b.get("date", "").startswith(date_selectionnee)]

        if mot_cle_archive.strip():
            terme = mot_cle_archive.strip().lower()
            donnees = [
                b for b in donnees
                if isinstance(b, dict) and (
                    terme in b.get("titre_du_jour", "").lower()
                    or terme in b.get("humeur_marche", "").lower()
                    or terme in b.get("analyse_approfondie", "").lower()
                    or any(terme in str(p).lower() for p in b.get("points_cles", []))
                )
            ]
            st.caption(f"{len(donnees)} dossier(s) trouvé(s) pour « {mot_cle_archive.strip()} »")

    if filtre_rapide == "Toutes les rubriques":
        briefings_filtres = donnees
    else:
        briefings_filtres = [
            b for b in donnees
            if isinstance(b, dict) and identifier_cle_theme(b) in rubriques_selectionnees
        ]

    if not briefings_filtres:
        if filtre_rapide == "Sélection personnalisée" and not rubriques_selectionnees:
            st.info("Aucune rubrique sélectionnée. Cliquez sur une rubrique ci-dessus ou sur **Tout** pour afficher l'édition complète.")
        else:
            noms_choisis = ", ".join([THEMES_EDITION[k] for k in rubriques_selectionnees])
            rubriques_presentes = sorted(list({
                THEMES_EDITION.get(identifier_cle_theme(b), b.get("theme_nom", "Autre"))
                for b in donnees if isinstance(b, dict)
            }))
            st.info(
                f"Aucun dossier disponible pour : **{noms_choisis}** dans ce fichier.\n\n"
                f"**Rubriques actuellement présentes dans l'édition :** {', '.join(rubriques_presentes)}"
            )
    else:
        for idx, b in enumerate(briefings_filtres):
            cle_dossier = identifier_cle_theme(b) or f"idx_{idx}"
            try:
                afficher_carte_briefing(b, suffixe_cle=f"{mode_affichage}_{cle_dossier}_{idx}")
            except Exception as err_carte:
                afficher_erreur_explicite(f"Affichage du dossier #{idx + 1}", err_carte)

# ==============================================================================
# ESPACE 2 : DOSSIER SUR MESURE (ISOLÉ + MÉMOIRE PERSISTANTE)
# ==============================================================================
elif st.session_state["onglet_outil"] == "dossier":
    with st.container(border=True):
        st.markdown("### Dossier sur mesure")
        st.caption("Saisissez n'importe quel sujet, entreprise ou thématique pour obtenir une synthèse journalistique immédiate.")
        col_input, col_btn = st.columns([4, 1])
        with col_input:
            sujet_custom = st.text_input(
                "Dossier sur mesure",
                value=st.session_state["saved_sujet_dossier"],
                placeholder="Rechercher un sujet précis (ex. Immobilier France, NVIDIA, Transition énergétique...)",
                label_visibility="collapsed"
            )
            st.session_state["saved_sujet_dossier"] = sujet_custom
        with col_btn:
            lancer_custom = st.button("Analyser", use_container_width=True, type="primary", key="btn_std")

        if lancer_custom:
            if not sujet_custom.strip():
                st.warning("Veuillez saisir un sujet ou un mot-clé avant de lancer l'analyse.")
            else:
                with st.spinner("Rédaction rapide du dossier..."):
                    try:
                        resultat_custom = generer_veille_sur_mesure(sujet_custom.strip())
                        if resultat_custom:
                            st.session_state["briefing_dossier"] = resultat_custom
                        else:
                            st.warning("Aucune actualité récente trouvée sur ce sujet.")
                    except Exception as e:
                        afficher_erreur_explicite("Génération du dossier sur mesure", e)

    if "briefing_dossier" in st.session_state:
        st.write("")
        afficher_carte_briefing(st.session_state["briefing_dossier"], suffixe_cle="dossier_seul")

# ==============================================================================
# ESPACE 3 : VEILLE MÉTIER & PRO (ISOLÉE + MÉMOIRE PERSISTANTE)
# ==============================================================================
elif st.session_state["onglet_outil"] == "metier":
    with st.container(border=True):
        st.markdown("### Veille Métier & Intelligence Décisionnelle")
        st.caption("Configurez votre profil professionnel pour recevoir un rapport chiffré, les risques, les opportunités et un plan d'action adapté.")

        liste_profils = list(PROFILS_METIERS.keys())
        idx_profil = liste_profils.index(st.session_state["saved_profil_pro"]) if st.session_state["saved_profil_pro"] in liste_profils else 0

        col_m1, col_m2 = st.columns([1.3, 2])
        with col_m1:
            profil_choisi = st.selectbox(
                "Votre métier / fonction",
                options=liste_profils,
                index=idx_profil
            )
            if profil_choisi != st.session_state["saved_profil_pro"]:
                st.session_state["saved_profil_pro"] = profil_choisi
                st.session_state["saved_requete_pro"] = PROFILS_METIERS[profil_choisi]["requete_defaut"]
                st.rerun()

        with col_m2:
            if profil_choisi != "Profil métier personnalisé...":
                metier_exact = profil_choisi
                st.write("")
                st.info(f"**Axes surveillés automatiquement :** {PROFILS_METIERS[profil_choisi]['focus']}")
            else:
                metier_exact = st.text_input(
                    "Intitulé exact de votre poste ou activité *",
                    value=st.session_state["saved_metier_custom"],
                    placeholder="Ex. Pharmacien titulaire, Directeur d'usine agroalimentaire, Architecte..."
                )
                st.session_state["saved_metier_custom"] = metier_exact

        contexte_client_perso = None
        if profil_choisi == "Profil métier personnalisé...":
            with st.container(border=True):
                st.markdown("**Diagnostic rapide de votre activité (pour un rapport 100 % sur mesure)**")
                tailles_liste = [
                    "Indépendant / Profession libérale",
                    "TPE (1 à 10 salariés)",
                    "PME (10 à 250 salariés)",
                    "ETI / Grand Groupe (+250 salariés)",
                    "Secteur public / Association"
                ]
                zones_liste = [
                    "Local / Régional (France)",
                    "National (France entière)",
                    "Union Européenne",
                    "International / Import-Export"
                ]
                col_q1, col_q2 = st.columns(2)
                with col_q1:
                    secteur_taille = st.selectbox(
                        "1. Taille de votre structure",
                        tailles_liste,
                        index=tailles_liste.index(st.session_state["saved_secteur_taille"])
                    )
                    st.session_state["saved_secteur_taille"] = secteur_taille

                    zone_geo = st.selectbox(
                        "2. Périmètre géographique d'activité",
                        zones_liste,
                        index=zones_liste.index(st.session_state["saved_zone_geo"])
                    )
                    st.session_state["saved_zone_geo"] = zone_geo

                with col_q2:
                    probleme_prioritaire = st.text_input(
                        "3. Quel est votre défi ou problème prioritaire actuel ? *",
                        value=st.session_state["saved_probleme_prio"],
                        placeholder="Ex. Hausse des coûts matières, recrutement, baisse de marge, norme 2026..."
                    )
                    st.session_state["saved_probleme_prio"] = probleme_prioritaire

                    indicateurs_suivis = st.text_input(
                        "4. Quels chiffres ou signaux surveillez-vous ?",
                        value=st.session_state["saved_indicateurs_suivis"],
                        placeholder="Ex. Prix de l'énergie, taux d'intérêt, aides publiques, prix concurrents..."
                    )
                    st.session_state["saved_indicateurs_suivis"] = indicateurs_suivis

                contexte_client_perso = {
                    "secteur_taille": secteur_taille,
                    "zone_geo": zone_geo,
                    "probleme_prioritaire": probleme_prioritaire,
                    "indicateurs_suivis": indicateurs_suivis
                }

        horizons_liste = ["Dernières 24h (Urgent)", "7 derniers jours (Hebdo)", "30 derniers jours (Tendance)"]
        objectifs_liste = [
            "Prise de décision rapide",
            "Détection de risques & conformité",
            "Opportunités commerciales & marché",
            "Préparation réunion / COMEX"
        ]

        col_opt1, col_opt2, col_opt3 = st.columns([1, 1.3, 1.5])
        with col_opt1:
            horizon_choisi = st.selectbox(
                "Période d'analyse",
                horizons_liste,
                index=horizons_liste.index(st.session_state["saved_horizon_pro"])
            )
            st.session_state["saved_horizon_pro"] = horizon_choisi

        with col_opt2:
            objectif_choisi = st.selectbox(
                "Objectif du rapport",
                objectifs_liste,
                index=objectifs_liste.index(st.session_state["saved_objectif_pro"])
            )
            st.session_state["saved_objectif_pro"] = objectif_choisi

        with col_opt3:
            acteurs_surveilles = st.text_input(
                "Concurrents ou régulateurs ciblés (optionnel)",
                value=st.session_state["saved_acteurs_pro"],
                placeholder="Ex. URSSAF, BPI, Amazon, ANSSI..."
            )
            st.session_state["saved_acteurs_pro"] = acteurs_surveilles

        col_q_pro, col_btn_pro = st.columns([4, 1])
        with col_q_pro:
            requete_pro = st.text_input(
                "Sujet, secteur ou mots-clés de recherche *",
                value=st.session_state["saved_requete_pro"],
                placeholder="Ex. marché bougies artisanales France, ou coût transport routier..."
            )
            st.session_state["saved_requete_pro"] = requete_pro

        with col_btn_pro:
            st.write("")
            lancer_pro = st.button("Générer le rapport", use_container_width=True, type="primary", key="btn_pro")

        if lancer_pro:
            if not metier_exact.strip() or not requete_pro.strip():
                st.warning("Champs requis manquants : veuillez préciser l'intitulé de votre métier et le sujet de recherche.")
            else:
                with st.spinner("Génération rapide de votre rapport métier..."):
                    try:
                        focus_texte = PROFILS_METIERS[profil_choisi]["focus"]
                        resultat_pro = generer_veille_sur_mesure(
                            requete_pro.strip(),
                            metier=metier_exact.strip(),
                            focus_metier=focus_texte,
                            horizon=horizon_choisi,
                            objectif=objectif_choisi,
                            acteurs_surveilles=acteurs_surveilles,
                            contexte_client=contexte_client_perso
                        )
                        if resultat_pro:
                            st.session_state["briefing_metier"] = resultat_pro
                        else:
                            st.warning("Aucun signal récent trouvé sur ces critères.")
                    except Exception as e:
                        afficher_erreur_explicite("Génération de la Veille Métier", e)

    if "briefing_metier" in st.session_state:
        st.write("")
        afficher_carte_briefing(st.session_state["briefing_metier"], suffixe_cle="metier_seul")

# ==============================================================================
# ESPACE 4 : ABONNEMENT MATINAL À 7H00 (ISOLÉ)
# ==============================================================================
elif st.session_state["onglet_outil"] == "email":
    with st.container(border=True):
        st.markdown("### Recevoir votre édition chaque matin à 7h00")
        st.caption("Configurez votre briefing quotidien sur mesure livré directement dans votre boîte mail professionnelle.")
        with st.form("form_newsletter_integre"):
            col_em1, col_em2 = st.columns([1.2, 2])
            with col_em1:
                email_user = st.text_input("Adresse e-mail professionnelle", placeholder="nom@entreprise.fr")
                metier_email = st.text_input(
                    "Option Veille Métier (votre poste)",
                    placeholder="Ex. Dirigeant PME, Acheteur, Juriste"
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
                        placeholder="Ex. aides PME fiscalité taux BPI"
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
                    st.error("Validation impossible : veuillez saisir une adresse e-mail valide (contenant `@`) et sélectionner au moins une rubrique ou un sujet.")
                else:
                    with st.spinner("Enregistrement de votre abonnement..."):
                        ok, msg = sauvegarder_abonne(email_user, themes_email, mots_cles_liste, profil_pro_data)
                        if ok:
                            st.success(msg)
                        else:
                            st.error(msg)