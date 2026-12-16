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
    "neon_story": "Test 2 — Storytelling Néon & Radar (Humainement.smart × CosmoVibes)",
    "prisma_3d": "Test 1 — Data-Journalisme 3D (Prisma × Info Finance)",
    "mix_signature": "Test 3 — Mix Signature (Prisma × Humainement.smart × Noctivum)",
    "whiteboard": "Test 4 — Tableau Blanc & Mascotte (Octo Savoir × Singe Explique)"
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
    type_scene: str
    titre_scene: str
    acteur_gauche: str
    acteur_droite: str
    valeur_centrale: str
    bulle_pensee: str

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
    texte_complet = f"{tid} {tnom}"

    if tid in THEMES_EDITION:
        return tid

    correspondances = [
        ("bourse", ["bourse", "marche", "finance", "actions", "cac"]),
        ("tech_innovation", ["tech", "innovation", "intelligence artificielle", "ia", "numerique", "digital"]),
        ("crypto", ["crypto", "bitcoin", "blockchain", "actifs numeriques", "web3"]),
        ("geopolitique", ["geopolitique", "international", "diplomatie", "monde"]),
        ("economie", ["economie", "macroeconomie", "inflation", "bce", "fed"]),
        ("immobilier", ["immobilier", "patrimoine", "logement", "scpi"]),
        ("energie", ["energie", "transition", "petrole", "electricite", "climat"]),
        ("sante", ["sante", "sciences", "biotech", "medecine", "pharma"]),
        ("industrie", ["industrie", "auto", "automobile", "defense", "aeronautique"]),
        ("consommation", ["consommation", "conso", "luxe", "retail", "distribution"]),
    ]
    for cle, mots in correspondances:
        if any(m in texte_complet for m in mots):
            return cle
    return tid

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
# LABORATOIRE VIDÉO — TYPOGRAPHIE GÉANTE LISIBLE SANS EFFORT + RENDU TURBO (~15s)
# ==============================================================================
def ease_out_cubic(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 1.0 - (1.0 - t) ** 3

def ease_out_back(t: float) -> float:
    t = min(1.0, max(0.0, t))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)

def ease_in_out_sine(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return -(math.cos(math.pi * t) - 1.0) / 2.0

def generer_script_video_ia(briefing: dict) -> dict:
    """Découpe l'actualité en 8 scènes avec des repères visuels géants ultra-lisibles."""
    client = obtenir_client_gemini()
    resume = briefing.get("humeur_marche") or briefing.get("synthese_executive", "")
    faits = briefing.get("points_cles") or briefing.get("signaux_operationnels", [])
    contexte = (
        f"Rubrique : {briefing.get('theme_nom', '')}\n"
        f"Titre : {briefing.get('titre_du_jour', '')}\n"
        f"Synthèse : {resume}\n"
        f"Faits clés : {' '.join(faits)}\n"
        f"Analyse : {briefing.get('analyse_approfondie', '')}\n"
        f"À surveiller : {briefing.get('a_surveiller', '')}"
    )

    prompt = (
        "Tu es réalisateur de vidéos TikTok/Shorts virales (style Humainement.smart, Prisma et CosmoVibes).\n"
        "Écris une narration orale fluide, directe et captivante découpée en EXACTEMENT 8 séquences (140 à 160 mots au total, ~55s) :\n"
        "- Scène 1 : Hook choc immédiat dès la première seconde (pas de bonjour).\n"
        "- Scène 2 : Contexte clair et acteurs impliqués.\n"
        "- Scène 3 : Chiffre clé ou bascule majeure.\n"
        "- Scène 4 : Explication visuelle du mécanisme (qui transfère quoi à qui).\n"
        "- Scène 5 : Tension ou point de vigilance.\n"
        "- Scène 6 : Conséquence concrète dans le quotidien.\n"
        "- Scène 7 : Ce qui se profile ensuite.\n"
        "- Scène 8 : Conclusion forte + invitation au Briefing Matinal gratuit à 7h00.\n\n"
        "Règles pour 'narration' : phrases orales naturelles, courtes, avec de vraies virgules et points, sans aucun symbole spécial.\n"
        "Pour chaque scène, remplis des textes visuels COURTS et PERCUTANTS (destinés à être affichés en très gros à l'écran) :\n"
        "- 'titre_scene' : titre visuel d'accroche de 2 à 3 mots en majuscules (ex. 'LE CHOC DES TAUX', 'QUI PAIE LA NOTE ?', 'LA BASCULE 2026').\n"
        "- 'type_scene' : OBLIGATOIREMENT parmi :\n"
        "   * 'flux_acteurs' : échange ou transfert d'argent/d'énergie entre acteur_gauche et acteur_droite\n"
        "   * 'courbe_hausse' : croissance, record, ascension\n"
        "   * 'courbe_baisse' : chute, ralentissement, alerte rouge\n"
        "   * 'comparaison_blocs' : rapport de force entre deux éléments\n"
        "   * 'systeme_monde' : rayonnement mondial, radar, satellites, tech/IA\n"
        "   * 'bouclier_decision' : protection, décision stratégique, solution\n"
        "- 'acteur_gauche' : nom ultra-court (1 mot, ex. 'BANQUES', 'ÉTAT', 'IA', 'MARCHÉS').\n"
        "- 'acteur_droite' : nom ultra-court (1 mot, ex. 'TOI', 'PME', 'MÉNAGES', 'EUROPE').\n"
        "- 'valeur_centrale' : chiffre ou mot choc ultra-court (ex. '+14,5 %', '320 MDS €', 'ALERTE', '7H00') ou vide si inutile.\n"
        "- 'bulle_pensee' : mot-clé très court de 1 à 2 mots dans la bulle lumineuse (ex. 'POURQUOI ?', 'OPPORTUNITÉ', 'DANGER') ou vide.\n\n"
        f"Dossier source :\n{contexte}"
    )
    reponse = appeler_modele_securise(client, prompt, schema=ScriptVideoSchema)
    return json.loads(reponse.text)

async def _synthetiser_une_scene_edge(texte: str, chemin_mp3: str, voix: str) -> list[dict]:
    import edge_tts
    communicate = edge_tts.Communicate(texte, voice=voix, rate="+9%", pitch="+2Hz")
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

def generer_audios_parallele(taches: list[tuple[str, str]], voix: str = "fr-FR-HenriNeural") -> list[list[dict]]:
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
    sr = 22050
    n_samples = int(sr * duree_sec)
    t = np.linspace(0, duree_sec, n_samples, endpoint=False)

    freqs = [65.41, 98.00, 155.56, 196.00]
    signal = np.zeros_like(t)
    for i, f in enumerate(freqs):
        lfo = 0.55 + 0.45 * np.sin(2 * np.pi * (0.12 + 0.03 * i) * t + i)
        signal += lfo * np.sin(2 * np.pi * f * t)
    resp = 0.78 + 0.22 * np.sin(2 * np.pi * 0.26 * t)
    signal = (signal * resp) / (np.max(np.abs(signal)) + 1e-6) * 0.05

    rng = np.random.default_rng(12)
    bruit_blanc = rng.normal(0, 1, n_samples)

    for idx_tr, t_tr in enumerate(instants_transitions):
        i_start = max(0, int((t_tr - 0.14) * sr))
        i_end = min(n_samples, int((t_tr + 0.18) * sr))
        if i_end > i_start:
            dur_w = i_end - i_start
            env_w = np.sin(np.linspace(0, np.pi, dur_w)) ** 2
            souffle = np.convolve(bruit_blanc[i_start:i_end], np.ones(18) / 18.0, mode="same")
            signal[i_start:i_end] += souffle * env_w * 0.085

        if idx_tr > 0:
            i_d_start = max(0, int((t_tr + 0.10) * sr))
            i_d_end = min(n_samples, int((t_tr + 0.42) * sr))
            if i_d_end > i_d_start:
                t_d = np.linspace(0, (i_d_end - i_d_start) / sr, i_d_end - i_d_start, endpoint=False)
                env_d = np.exp(-t_d * 14.0) * np.sin(np.minimum(1.0, t_d * 120.0) * np.pi / 2)
                ding = 0.65 * np.sin(2 * np.pi * 880.0 * t_d) + 0.35 * np.sin(2 * np.pi * 1318.5 * t_d)
                signal[i_d_start:i_d_end] += ding * env_d * 0.065

    signal = np.clip(signal, -0.95, 0.95)
    audio_int16 = (signal * 32767).astype(np.int16)
    wavfile.write(chemin_wav, sr, audio_int16)

def construire_groupes_sous_titres(timings_list: list[dict]) -> list[list[dict]]:
    """Groupe par 2 à 3 mots max (<= 13 caractères) pour permettre une police géante de 104px."""
    groupes = []
    courant = []
    longueur_chars = 0

    for item in timings_list:
        mot = item["mot"]
        nouvelle_long = longueur_chars + len(mot) + (1 if courant else 0)
        if courant and (len(courant) >= 3 or nouvelle_long > 13):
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

def construire_fond_da(W: int, H: int, style_da: str) -> Image.Image:
    y, x = np.ogrid[:H, :W]
    cx, cy = W * 0.5, H * 0.42

    if style_da == "whiteboard":
        base = np.ones((H, W, 3), dtype=np.float32) * np.array([245, 247, 250], dtype=np.float32)
        rng = np.random.default_rng(42)
        grain = rng.normal(0, 2.0, (H, W, 1))
        return Image.fromarray(np.clip(base + grain, 0, 255).astype(np.uint8), mode="RGB")

    dist = np.sqrt(((x - cx) / (W * 0.72)) ** 2 + ((y - cy) / (H * 0.58)) ** 2)
    dist = np.clip(dist, 0.0, 1.0)[..., None]

    if style_da == "prisma_3d":
        c_in = np.array([20, 22, 28], dtype=np.float32)
        c_out = np.array([5, 6, 9], dtype=np.float32)
        halo_col = np.array([245, 158, 11], dtype=np.float32)
    elif style_da == "neon_story":
        c_in = np.array([15, 17, 29], dtype=np.float32)
        c_out = np.array([3, 4, 8], dtype=np.float32)
        halo_col = np.array([244, 63, 94], dtype=np.float32)
    else:  # mix_signature
        c_in = np.array([16, 24, 42], dtype=np.float32)
        c_out = np.array([5, 8, 16], dtype=np.float32)
        halo_col = np.array([56, 189, 248], dtype=np.float32)

    fond = c_in * (1.0 - dist) + c_out * dist
    dist_halo = np.sqrt(((x - cx) / 320.0) ** 2 + ((y - cy) / 280.0) ** 2)
    halo_mask = np.exp(-dist_halo ** 2 * 1.4)[..., None]
    fond = np.clip(fond + halo_col * 0.16 * halo_mask, 0, 255)

    rng = np.random.default_rng(7)
    grain = rng.normal(0, 2.5, (H, W, 1))
    fond = np.clip(fond + grain, 0, 255).astype(np.uint8)
    return Image.fromarray(fond, mode="RGB")

# --- PRIMITIVES RAPIDES AVEC LUEUR NÉON VECTORIELLE ---
def tracer_ligne_neon(draw, pts, col_neon, col_coeur, width_coeur, est_clair=False):
    if len(pts) < 2:
        return
    if not est_clair:
        c_glow1 = tuple(max(0, c // 4) for c in col_neon)
        c_glow2 = tuple(max(0, c // 2) for c in col_neon)
        draw.line(pts, fill=c_glow1, width=width_coeur + 16, joint="curve")
        draw.line(pts, fill=c_glow2, width=width_coeur + 8, joint="curve")
    draw.line(pts, fill=col_coeur, width=width_coeur, joint="curve")

def dessiner_texte_fort(draw, pos, texte, font, fill, est_clair=False, stroke_w=5, anchor="mm"):
    """Affiche un texte ultra-lisible avec contour noir épais sur fond sombre."""
    if est_clair:
        draw.text(pos, texte, font=font, fill=fill, anchor=anchor)
    else:
        draw.text(pos, texte, font=font, fill=fill, stroke_width=stroke_w, stroke_fill=(0, 0, 0), anchor=anchor)

def dessiner_personnage_organique(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    echelle: float,
    col_corps: tuple,
    col_halo: tuple,
    t_abs: float,
    vitesse_marche: float = 0.0,
    posture: str = "neutre",
    label: str = "",
    font_lbl=None,
    est_clair: bool = False
):
    s = echelle
    resp = 3.0 * s * math.sin(t_abs * 3.2)
    phase_pas = t_abs * 7.5
    balancement_jambe = math.sin(phase_pas) * 18.0 * s * vitesse_marche
    rebond_pas = abs(math.cos(phase_pas)) * 4.5 * s * vitesse_marche
    y_bassin = y - 46.0 * s - rebond_pas
    y_epaule = y - 92.0 * s - rebond_pas + resp

    pulse_halo = 1.0 + 0.08 * math.sin(t_abs * 3.0)
    rx_h = int(42 * s * pulse_halo)
    ry_h = int(10 * s * pulse_halo)
    c_glow = tuple(max(0, c // 3) for c in col_halo)
    draw.ellipse([int(x - rx_h - 6), int(y - ry_h - 3), int(x + rx_h + 6), int(y + ry_h + 3)], outline=c_glow, width=6)
    draw.ellipse([int(x - rx_h), int(y - ry_h), int(x + rx_h), int(y + ry_h)], outline=col_halo, width=3)

    w_jambe = max(4, int(6 * s))
    pied_g_x = x - 11 * s + balancement_jambe
    pied_d_x = x + 11 * s - balancement_jambe
    pied_g_y = y - max(0.0, math.sin(phase_pas)) * 7.0 * s * vitesse_marche
    pied_d_y = y - max(0.0, -math.sin(phase_pas)) * 7.0 * s * vitesse_marche

    draw.line([(x, y_bassin), (pied_g_x, pied_g_y)], fill=col_corps, width=w_jambe)
    draw.line([(x, y_bassin), (pied_d_x, pied_d_y)], fill=col_corps, width=w_jambe)
    draw.line([(x, y_epaule), (x, y_bassin)], fill=col_corps, width=max(5, int(7 * s)))

    w_bras = max(4, int(5 * s))
    bal_bras = math.sin(phase_pas + math.pi) * 14.0 * s * vitesse_marche
    geste_doux = 5.0 * s * math.sin(t_abs * 2.6)

    if posture == "pointe_droite":
        draw.line([(x, y_epaule + 8 * s), (x + 24 * s, y_epaule + 4 * s + geste_doux), (x + 46 * s, y_epaule - 6 * s + geste_doux)], fill=col_corps, width=w_bras)
        draw.line([(x, y_epaule + 8 * s), (x - 18 * s, y_epaule + 34 * s)], fill=col_corps, width=w_bras)
    elif posture == "pointe_gauche":
        draw.line([(x, y_epaule + 8 * s), (x - 24 * s, y_epaule + 4 * s + geste_doux), (x - 46 * s, y_epaule - 6 * s + geste_doux)], fill=col_corps, width=w_bras)
        draw.line([(x, y_epaule + 8 * s), (x + 18 * s, y_epaule + 34 * s)], fill=col_corps, width=w_bras)
    elif posture == "victoire":
        draw.line([(x, y_epaule + 8 * s), (x - 26 * s, y_epaule - 20 * s + geste_doux)], fill=col_corps, width=w_bras)
        draw.line([(x, y_epaule + 8 * s), (x + 26 * s, y_epaule - 20 * s - geste_doux)], fill=col_corps, width=w_bras)
    elif posture == "reflexion":
        draw.line([(x, y_epaule + 8 * s), (x + 20 * s, y_epaule + 14 * s), (x + 11 * s, y_epaule - 8 * s)], fill=col_corps, width=w_bras)
        draw.line([(x, y_epaule + 8 * s), (x - 18 * s, y_epaule + 36 * s)], fill=col_corps, width=w_bras)
    else:
        draw.line([(x, y_epaule + 8 * s), (x - 18 * s + bal_bras, y_epaule + 36 * s)], fill=col_corps, width=w_bras)
        draw.line([(x, y_epaule + 8 * s), (x + 18 * s - bal_bras, y_epaule + 36 * s)], fill=col_corps, width=w_bras)

    r_tete = 18.0 * s
    tete_x = x + (3.0 * s if posture in ("pointe_droite", "reflexion") else (-3.0 * s if posture == "pointe_gauche" else 0.0))
    tete_y = y_epaule - r_tete - 3.0 * s
    draw.ellipse(
        [int(tete_x - r_tete - 9), int(tete_y - r_tete - 9), int(tete_x + r_tete + 9), int(tete_y + r_tete + 9)],
        outline=c_glow,
        width=6
    )
    draw.ellipse(
        [int(tete_x - r_tete - 4), int(tete_y - r_tete - 4), int(tete_x + r_tete + 4), int(tete_y + r_tete + 4)],
        outline=col_halo,
        width=3
    )
    draw.ellipse(
        [int(tete_x - r_tete), int(tete_y - r_tete), int(tete_x + r_tete), int(tete_y + r_tete)],
        fill=col_corps
    )

    # Label acteur XXL bien lisible sous le personnage
    if label and font_lbl:
        dessiner_texte_fort(
            draw,
            (int(x), int(y + 48 * s)),
            label[:14],
            font_lbl,
            col_corps,
            est_clair=est_clair,
            stroke_w=5
        )

def dessiner_bulle_pensee_animee(draw, x, y, texte, prog_apparition, col_bord, col_fond, col_txt, font_b):
    if not texte or prog_apparition <= 0.05:
        return
    p = ease_out_back(min(1.0, prog_apparition * 1.7))
    c1_p = ease_out_cubic(min(1.0, prog_apparition * 3.0))
    c2_p = ease_out_cubic(min(1.0, max(0.0, prog_apparition * 3.0 - 0.3)))
    if c1_p > 0:
        draw.ellipse([int(x - 38), int(y + 58), int(x - 38 + 14 * c1_p), int(y + 58 + 14 * c1_p)], fill=col_bord)
    if c2_p > 0:
        draw.ellipse([int(x - 18), int(y + 34), int(x - 18 + 20 * c2_p), int(y + 34 + 20 * c2_p)], fill=col_bord)

    bbox = draw.textbbox((0, 0), texte, font=font_b)
    bw = int(((bbox[2] - bbox[0]) + 68) * p)
    bh = int(84 * p)
    if bw > 30 and bh > 28:
        draw.rounded_rectangle(
            [int(x - bw // 2), int(y - bh // 2), int(x + bw // 2), int(y + bh // 2)],
            radius=36,
            fill=col_fond,
            outline=col_bord,
            width=5
        )
        if p > 0.72:
            draw.text((int(x), int(y)), texte, font=font_b, fill=col_txt, anchor="mm")

def dessiner_bloc_isometrique(draw, cx, cy, w, h, col_top, col_left, col_right, label="", font_lbl=None, txt_col=(255, 255, 255), est_clair=False):
    dx = w // 2
    dy = int(w * 0.28)
    top_pts = [(cx, cy - h - dy), (cx + dx, cy - h), (cx, cy - h + dy), (cx - dx, cy - h)]
    left_pts = [(cx - dx, cy - h), (cx, cy - h + dy), (cx, cy + dy), (cx - dx, cy)]
    right_pts = [(cx, cy - h + dy), (cx + dx, cy - h), (cx + dx, cy), (cx, cy + dy)]
    draw.polygon(left_pts, fill=col_left, outline=(255, 255, 255))
    draw.polygon(right_pts, fill=col_right, outline=(255, 255, 255))
    draw.polygon(top_pts, fill=col_top, outline=(255, 255, 255))
    if label and font_lbl:
        dessiner_texte_fort(
            draw,
            (cx, cy + dy + 44),
            label[:14],
            font_lbl,
            txt_col,
            est_clair=est_clair,
            stroke_w=5
        )

def dessiner_mascotte_prof(draw, x, y, t_abs):
    bob = int(4 * math.sin(t_abs * 3.8))
    draw.ellipse([x - 48, y - 80 + bob, x + 48, y + 10 + bob], fill=(99, 102, 241), outline=(15, 23, 42), width=4)
    for dx in [-32, -12, 12, 32]:
        draw.ellipse([x + dx - 11, y - 5 + bob, x + dx + 11, y + 18 + bob], fill=(79, 70, 229), outline=(15, 23, 42), width=3)
    draw.ellipse([x - 28, y - 55 + bob, x - 4, y - 31 + bob], fill=(255, 255, 255), outline=(15, 23, 42), width=3)
    draw.ellipse([x + 4, y - 55 + bob, x + 28, y - 31 + bob], fill=(255, 255, 255), outline=(15, 23, 42), width=3)
    draw.line([(x - 4, y - 43 + bob), (x + 4, y - 43 + bob)], fill=(15, 23, 42), width=3)
    draw.ellipse([x - 19, y - 47 + bob, x - 11, y - 39 + bob], fill=(15, 23, 42))
    draw.ellipse([x + 13, y - 47 + bob, x + 21, y - 39 + bob], fill=(15, 23, 42))
    ang = -0.5 + 0.1 * math.sin(t_abs * 4.2)
    bx2 = int(x + 45 + 65 * math.cos(ang))
    by2 = int(y - 45 + 65 * math.sin(ang) + bob)
    draw.line([(x + 42, y - 42 + bob), (bx2, by2)], fill=(217, 119, 6), width=5)
    draw.ellipse([bx2 - 6, by2 - 6, bx2 + 6, by2 + 6], fill=(239, 68, 68))

def dessiner_grille_3d_sol(draw, W, y_horizon, y_bas, col_grille):
    for i in range(6):
        ratio = (i / 5.0) ** 1.5
        yg = int(y_horizon + (y_bas - y_horizon) * ratio)
        draw.line([(40, yg), (W - 40, yg)], fill=col_grille, width=2)
    cx = W // 2
    for offset in [-320, -210, -105, 0, 105, 210, 320]:
        draw.line([(cx + int(offset * 0.45), y_horizon), (cx + int(offset * 1.35), y_bas)], fill=col_grille, width=2)

# --- RENDU ULTRA-RAPIDE AVEC TYPOGRAPHIE GÉANTE IMPACTANTE ---
def rendre_frame_da(
    fond_precalcule: Image.Image,
    style_da: str,
    scene: dict,
    index_scene: int,
    total_scenes: int,
    prog_scene: float,
    t_abs: float,
    mots_chunk: list[str],
    index_mot_actif: int,
    fonts: tuple
) -> np.ndarray:
    W, H = 720, 1280
    f_geant, f_titre_sc, f_label, f_bulle, f_sub = fonts

    est_clair = (style_da == "whiteboard")
    c_texte_main = (15, 23, 42) if est_clair else (255, 255, 255)

    if style_da == "prisma_3d":
        c_accent = (245, 158, 11)
        c_accent2 = (56, 189, 248)
    elif style_da == "neon_story":
        c_accent = (244, 63, 94)
        c_accent2 = (250, 204, 21)
    elif style_da == "whiteboard":
        c_accent = (220, 38, 38)
        c_accent2 = (37, 99, 235)
    else:  # mix_signature
        c_accent = (250, 204, 21)
        c_accent2 = (56, 189, 248)

    e_in = ease_out_cubic(min(1.0, prog_scene * 2.4))

    z = 1.0 + 0.065 * ease_in_out_sine(prog_scene)
    pan_x = 10.0 * math.sin(t_abs * 0.7 + index_scene)
    pan_y = 6.0 * math.cos(t_abs * 0.6 + index_scene)
    cx = int(W // 2 + pan_x)
    cy = int(495 + pan_y)

    img = fond_precalcule.copy()
    draw = ImageDraw.Draw(img)

    type_sc = (scene.get("type_scene") or "flux_acteurs").lower()
    titre_sc = nettoyer_espacement(scene.get("titre_scene", "")).strip().upper()[:24]
    act_g = nettoyer_espacement(scene.get("acteur_gauche", "")).strip().upper()[:14]
    act_d = nettoyer_espacement(scene.get("acteur_droite", "")).strip().upper()[:14]
    val_c = nettoyer_espacement(scene.get("valeur_centrale", "")).strip().upper()[:12]
    bulle_txt = nettoyer_espacement(scene.get("bulle_pensee", "")).strip().upper()[:18]

    # 1. GROS TITRE D'ACCROCHE EN HAUT DE L'ÉCRAN (52 PX, ULTRA-LISIBLE)
    if titre_sc:
        y_tit = int(115 - 18 * (1.0 - e_in))
        dessiner_texte_fort(
            draw,
            (W // 2, y_tit),
            titre_sc,
            f_titre_sc,
            c_accent2 if not est_clair else (15, 23, 42),
            est_clair=est_clair,
            stroke_w=6
        )

    if style_da == "whiteboard":
        draw.rounded_rectangle([34, 165, W - 34, 800], radius=18, fill=(255, 255, 255), outline=(15, 23, 42), width=5)
        dessiner_mascotte_prof(draw, 118, 835, t_abs)
    elif style_da in ("prisma_3d", "mix_signature"):
        dessiner_grille_3d_sol(draw, W, 550, 775, (38, 44, 58) if style_da == "prisma_3d" else (30, 48, 78))
    elif style_da == "neon_story":
        etoiles = [
            (85, 190, 1.8), (630, 215, 2.2), (135, 320, 1.5), (585, 295, 2.0),
            (220, 235, 2.5), (505, 225, 1.7), (175, 400, 1.3), (545, 390, 1.6)
        ]
        for sx, sy, vit_e in etoiles:
            r_s = max(2, int(2.5 + 1.5 * math.sin(t_abs * vit_e + sx)))
            draw.ellipse([sx - r_s, sy - r_s, sx + r_s, sy + r_s], fill=(226, 232, 240))

        decal_sol = int((t_abs * 20) % 28)
        y_sol = int(635 + pan_y)
        for hx in range(52 - decal_sol, W - 52, 28):
            if hx >= 52:
                draw.line([(hx, y_sol), (min(W - 52, hx + 14), y_sol)], fill=(148, 163, 184), width=4)

    if "flux" in type_sc:
        if style_da in ("prisma_3d", "whiteboard"):
            h_g = int((85 * e_in + 16 * math.sin(t_abs * 2.2)) * z)
            h_d = int(((65 + 75 * ease_out_cubic(prog_scene)) * e_in) * z)
            dessiner_bloc_isometrique(
                draw, int(cx - 175 * z), int(605 + pan_y), int(140 * z), h_g,
                (55, 65, 81) if not est_clair else (203, 213, 225),
                (31, 41, 55) if not est_clair else (148, 163, 184),
                (17, 24, 39) if not est_clair else (100, 116, 139),
                label=act_g, font_lbl=f_label, txt_col=c_texte_main, est_clair=est_clair
            )
            dessiner_bloc_isometrique(
                draw, int(cx + 175 * z), int(605 + pan_y), int(140 * z), h_d,
                c_accent,
                tuple(max(0, c - 45) for c in c_accent),
                tuple(max(0, c - 85) for c in c_accent),
                label=act_d, font_lbl=f_label, txt_col=c_texte_main, est_clair=est_clair
            )
        else:
            avancement_marche = max(0.0, 1.0 - prog_scene * 2.8)
            x_g = cx - 220 * z + 45 * ease_out_cubic(min(1.0, prog_scene * 2.8))
            y_sol = 635 + pan_y
            posture_g = "neutre" if avancement_marche > 0.2 else "pointe_droite"
            dessiner_personnage_organique(
                draw, x_g, y_sol, 1.25 * z, c_texte_main, c_accent2, t_abs,
                vitesse_marche=avancement_marche, posture=posture_g, label=act_g, font_lbl=f_label, est_clair=est_clair
            )
            dessiner_personnage_organique(
                draw, cx + 175 * z, y_sol, 1.25 * z, c_texte_main, c_accent, t_abs,
                vitesse_marche=0.0, posture="victoire" if prog_scene > 0.5 else "reflexion",
                label=act_d, font_lbl=f_label, est_clair=est_clair
            )
            if bulle_txt:
                dessiner_bulle_pensee_animee(
                    draw, cx + 150 * z, y_sol - 220 * z, bulle_txt, prog_scene,
                    c_accent2, (18, 24, 42), (255, 255, 255), f_bulle
                )

        pts_arc = []
        nb_steps = max(2, int(20 * e_in))
        x_start_a = cx - 145 * z
        span_a = 290 * z
        y_base_a = 435 + pan_y
        for step in range(nb_steps + 1):
            u = step / 20.0
            ax = int(x_start_a + u * span_a)
            ay = int(y_base_a - 110 * z * math.sin(u * math.pi))
            pts_arc.append((ax, ay))
        tracer_ligne_neon(draw, pts_arc, c_accent2, c_accent2, 6, est_clair)

        if e_in > 0.7:
            for p_i in range(3):
                u_p = ((t_abs * 0.8 + p_i * 0.33) % 1.0)
                px = int(x_start_a + u_p * span_a)
                py = int(y_base_a - 110 * z * math.sin(u_p * math.pi))
                draw.ellipse([px - 12, py - 12, px + 12, py + 12], fill=c_accent, outline=(255, 255, 255), width=2)

        if val_c:
            y_val = int(245 + pan_y - 8 * math.sin(t_abs * 2.5))
            dessiner_texte_fort(draw, (cx, y_val), val_c, f_geant, c_accent, est_clair=est_clair, stroke_w=8)

    elif "hausse" in type_sc:
        ancres = [
            (int(cx - 245 * z), int(635 + pan_y)),
            (int(cx - 120 * z), int(555 + pan_y)),
            (int(cx - 5 * z), int(580 + pan_y)),
            (int(cx + 120 * z), int(415 + pan_y)),
            (int(cx + 245 * z), int(270 + pan_y))
        ]
        prog_courbe = ease_in_out_sine(min(1.0, prog_scene * 1.35))
        total_seg = len(ancres) - 1
        pos_exacte = prog_courbe * total_seg
        seg_idx = min(total_seg - 1, int(pos_exacte))
        frac = pos_exacte - seg_idx

        pts_visibles = ancres[:seg_idx + 1]
        x0, y0 = ancres[seg_idx]
        x1, y1 = ancres[seg_idx + 1]
        px = int(x0 + (x1 - x0) * frac)
        py = int(y0 + (y1 - y0) * frac)
        pts_visibles.append((px, py))

        tracer_ligne_neon(draw, pts_visibles, c_accent2, c_accent2, 10, est_clair)
        draw.ellipse([px - 24, py - 24, px + 24, py + 24], outline=c_accent, width=4)
        draw.ellipse([px - 14, py - 14, px + 14, py + 14], fill=(255, 255, 255), outline=c_accent2, width=4)

        if style_da in ("neon_story", "mix_signature"):
            dessiner_personnage_organique(
                draw, cx - 195 * z, 635 + pan_y, 1.15 * z, c_texte_main, c_accent2, t_abs,
                posture="pointe_droite", label=act_g, font_lbl=f_label, est_clair=est_clair
            )

        if val_c:
            dessiner_texte_fort(draw, (int(cx - 55), int(265 + pan_y)), val_c, f_geant, c_accent, est_clair=est_clair, stroke_w=8)
        if act_d:
            dessiner_texte_fort(draw, (int(cx - 55), int(355 + pan_y)), act_d, f_label, c_texte_main, est_clair=est_clair, stroke_w=5)

    elif "baisse" in type_sc:
        ancres = [
            (int(cx - 245 * z), int(285 + pan_y)),
            (int(cx - 120 * z), int(365 + pan_y)),
            (int(cx - 5 * z), int(340 + pan_y)),
            (int(cx + 120 * z), int(505 + pan_y)),
            (int(cx + 245 * z), int(630 + pan_y))
        ]
        prog_courbe = ease_in_out_sine(min(1.0, prog_scene * 1.35))
        total_seg = len(ancres) - 1
        pos_exacte = prog_courbe * total_seg
        seg_idx = min(total_seg - 1, int(pos_exacte))
        frac = pos_exacte - seg_idx

        pts_visibles = ancres[:seg_idx + 1]
        x0, y0 = ancres[seg_idx]
        x1, y1 = ancres[seg_idx + 1]
        px = int(x0 + (x1 - x0) * frac)
        py = int(y0 + (y1 - y0) * frac)
        pts_visibles.append((px, py))

        col_alerte = (244, 63, 94)
        tracer_ligne_neon(draw, pts_visibles, col_alerte, col_alerte, 10, est_clair)
        draw.ellipse([px - 24, py - 24, px + 24, py + 24], outline=col_alerte, width=4)
        draw.ellipse([px - 14, py - 14, px + 14, py + 14], fill=(255, 255, 255), outline=col_alerte, width=4)

        if val_c:
            dessiner_texte_fort(draw, (int(cx + 75), int(265 + pan_y)), val_c, f_geant, col_alerte, est_clair=est_clair, stroke_w=8)
        if act_g:
            dessiner_texte_fort(draw, (int(cx + 75), int(355 + pan_y)), act_g, f_label, c_texte_main, est_clair=est_clair, stroke_w=5)

    elif "comparaison" in type_sc:
        h1 = int(225 * z * ease_out_back(min(1.0, prog_scene * 1.5)))
        h2 = int(135 * z * ease_out_back(min(1.0, max(0.0, prog_scene * 1.5 - 0.15))))
        dessiner_bloc_isometrique(
            draw, int(cx - 125 * z), int(630 + pan_y), int(155 * z), max(12, h1),
            c_accent,
            tuple(max(0, c - 45) for c in c_accent),
            tuple(max(0, c - 85) for c in c_accent),
            label=act_g, font_lbl=f_label, txt_col=c_texte_main, est_clair=est_clair
        )
        dessiner_bloc_isometrique(
            draw, int(cx + 125 * z), int(630 + pan_y), int(155 * z), max(12, h2),
            (100, 116, 139), (71, 85, 105), (51, 65, 85),
            label=act_d, font_lbl=f_label, txt_col=c_texte_main, est_clair=est_clair
        )
        if val_c:
            dessiner_texte_fort(draw, (cx, int(235 + pan_y)), val_c, f_geant, c_accent, est_clair=est_clair, stroke_w=8)

    elif "monde" in type_sc:
        R = int(145 * z * e_in)
        c_glow_m = tuple(max(0, c // 3) for c in c_accent)
        for onde_i in range(3):
            r_onde = R + int(((t_abs * 45 + onde_i * 46) % 140))
            draw.ellipse([cx - r_onde, cy - r_onde, cx + r_onde, cy + r_onde], outline=c_accent, width=3)
        if R > 15:
            if not est_clair:
                draw.ellipse([cx - R - 6, cy - R - 6, cx + R + 6, cy + R + 6], outline=c_glow_m, width=10)
            draw.ellipse([cx - R, cy - R, cx + R, cy + R], outline=c_texte_main, width=5)
            for lat in range(-115, 120, 26):
                if abs(lat) < R:
                    w_l = int(math.sqrt(max(0, R * R - lat * lat)))
                    draw.line([(cx - w_l, cy + lat), (cx + w_l, cy + lat)], fill=c_accent2, width=2)
        if val_c:
            dessiner_texte_fort(draw, (cx, int(235 + pan_y)), val_c, f_geant, c_accent, est_clair=est_clair, stroke_w=8)

    else:  # bouclier_decision
        s_b = e_in * z
        y_b0 = 465 + pan_y
        poly_b = [
            (cx, int(y_b0 - 155 * s_b)),
            (int(cx + 130 * s_b), int(y_b0 - 95 * s_b)),
            (int(cx + 106 * s_b), int(y_b0 + 68 * s_b)),
            (cx, int(y_b0 + 155 * s_b)),
            (int(cx - 106 * s_b), int(y_b0 + 68 * s_b)),
            (int(cx - 130 * s_b), int(y_b0 - 95 * s_b))
        ]
        draw.polygon(poly_b, outline=c_accent, width=6)
        if prog_scene > 0.25:
            p_coche = ease_out_cubic(min(1.0, (prog_scene - 0.25) * 2.5))
            pts_c = [(cx - 44, int(y_b0)), (int(cx - 44 + 36 * p_coche), int(y_b0 + 40 * p_coche))]
            if p_coche > 0.5:
                p2 = (p_coche - 0.5) * 2.0
                pts_c.append((int(cx - 8 + 68 * p2), int(y_b0 + 40 - 86 * p2)))
            tracer_ligne_neon(draw, pts_c, c_accent2, c_accent2, 12, est_clair)
        if val_c:
            dessiner_texte_fort(draw, (cx, int(235 + pan_y)), val_c, f_geant, c_accent, est_clair=est_clair, stroke_w=8)

    # ==========================================================================
    # SOUS-TITRES MASSIFS (104 PX, PLEINE LARGEUR, MOT PARLÉ MIS EN VALEUR)
    # ==========================================================================
    if mots_chunk:
        max_w_sub = W - 36
        espacement = 26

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

        y_sub_start = 965 if len(lignes_sub) == 1 else 910
        for l_idx, (items_ligne, tot_w) in enumerate(lignes_sub):
            y_cur = y_sub_start + l_idx * 124
            x_cur = (W - tot_w) // 2
            for idx_m, mot_up, mw in items_ligne:
                est_actif = (idx_m == index_mot_actif)
                col_mot = c_accent if est_actif else c_texte_main

                if est_clair:
                    draw.text((x_cur, y_cur), mot_up, font=f_sub, fill=col_mot, anchor="lm")
                else:
                    draw.text(
                        (x_cur, y_cur),
                        mot_up,
                        font=f_sub,
                        fill=col_mot,
                        stroke_width=8,
                        stroke_fill=(0, 0, 0),
                        anchor="lm"
                    )
                if est_actif:
                    draw.rectangle([x_cur, y_cur + 58, x_cur + mw, y_cur + 67], fill=c_accent)
                x_cur += mw + espacement

    return np.array(img)

def charger_polices_studio():
    font_bold_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/impact.ttf",
        "C:/Windows/Fonts/arialbd.ttf"
    ]
    for fp in font_bold_paths:
        if os.path.exists(fp):
            return (
                ImageFont.truetype(fp, 114),  # f_geant (chiffres et mots choc XXL)
                ImageFont.truetype(fp, 52),   # f_titre_sc (gros titre d'accroche en haut)
                ImageFont.truetype(fp, 44),   # f_label (noms d'acteurs bien visibles)
                ImageFont.truetype(fp, 38),   # f_bulle (bulles de pensée XXL)
                ImageFont.truetype(fp, 102),  # f_sub (sous-titres pleine largeur)
            )
    d = ImageFont.load_default()
    return (d, d, d, d, d)

def generer_apercu_image_da(briefing: dict, style_da: str) -> bytes:
    """Génère en 1 seconde un aperçu visuel haute définition de la DA choisie."""
    fonts_pack = charger_polices_studio()
    fond = construire_fond_da(720, 1280, style_da)
    resume = briefing.get("humeur_marche") or briefing.get("synthese_executive", "")
    mots_exemple = (resume.split()[:2]) or ["L'ANALYSE", "CLÉ"]
    scene_demo = {
        "type_scene": "flux_acteurs",
        "titre_scene": "CE QUI CHANGE",
        "acteur_gauche": "BANQUES",
        "acteur_droite": "ENTREPRISES",
        "valeur_centrale": "+14,5 %",
        "bulle_pensee": "QUEL IMPACT ?"
    }
    frame = rendre_frame_da(
        fond_precalcule=fond,
        style_da=style_da,
        scene=scene_demo,
        index_scene=2,
        total_scenes=8,
        prog_scene=0.65,
        t_abs=4.2,
        mots_chunk=mots_exemple,
        index_mot_actif=1,
        fonts=fonts_pack
    )
    buf = BytesIO()
    Image.fromarray(frame).save(buf, format="PNG")
    return buf.getvalue()

def assembler_video_mp4_complete(briefing: dict, voix: str = "fr-FR-HenriNeural", style_da: str = "neon_story") -> dict:
    """Assemble la vidéo MP4 ultra-rapide (~15-20s) avec typographie géante et synthèse audio parallèle."""
    from moviepy.editor import VideoClip, AudioFileClip, CompositeAudioClip, concatenate_videoclips

    script_data = generer_script_video_ia(briefing)
    scenes = script_data.get("scenes", [])
    if not scenes:
        raise ValueError("Le scénario vidéo généré ne contient aucune scène.")

    fonts_pack = charger_polices_studio()
    fond_studio = construire_fond_da(720, 1280, style_da)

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
            marge_fin = 0.04 if idx == 0 else 0.10
            duree = max(audio_clip.duration + marge_fin, 2.0)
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

            def creer_make_frame(sc_data, s_i, mots_list, grp_list, dur, t_start):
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
                        groupe_idx = idx_mot_global // 2
                        chunk = mots_list[groupe_idx * 2 : (groupe_idx + 1) * 2]
                        mot_actif = idx_mot_global % 2

                    frame = rendre_frame_da(
                        fond_precalcule=fond_studio,
                        style_da=style_da,
                        scene=sc_data,
                        index_scene=s_i,
                        total_scenes=total_sc,
                        prog_scene=ratio_t,
                        t_abs=t_absolu,
                        mots_chunk=chunk,
                        index_mot_actif=mot_actif,
                        fonts=fonts_pack
                    )

                    if s_i > 0 and t < 0.16:
                        alpha = 0.5 + 0.5 * (t / 0.16)
                        frame = (frame * alpha).astype(np.uint8)
                    elif t > dur - 0.14:
                        alpha = 0.5 + 0.5 * max(0.0, (dur - t) / 0.14)
                        frame = (frame * alpha).astype(np.uint8)

                    return frame
                return make_frame

            clip_s = VideoClip(
                creer_make_frame(sc_obj, pos_idx, mots, groupes_s, duree_s, t_debut_global),
                duration=duree_s
            ).set_audio(d_sc["audio"])
            clips_video.append(clip_s)
            temps_cumule += duree_s

        video_finale = concatenate_videoclips(clips_video, method="compose")

        chemin_musique = os.path.join(tmpdir, "bg_music_sfx.wav")
        musique_clip = None
        try:
            generer_bande_son_complete_avec_sfx(video_finale.duration + 0.5, instants_transitions, chemin_musique)
            musique_clip = AudioFileClip(chemin_musique).set_duration(video_finale.duration)
            audio_mix = CompositeAudioClip([video_finale.audio, musique_clip])
            video_finale = video_finale.set_audio(audio_mix)
        except Exception:
            pass

        chemin_mp4 = os.path.join(tmpdir, "briefing_da.mp4")
        video_finale.write_videofile(
            chemin_mp4,
            fps=24,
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

        # --- OUTIL INTERACTIF 2 : LABORATOIRE VIDÉO TYPO XXL ---
        with st.expander("🎬 Laboratoire Vidéo — Typographie XXL & Rendu Rapide (~15s • 100 % gratuit)"):
            st.caption("Titres visuels géants, sous-titres pleine largeur synchronisés au mot près, halo néon et sound design.")
            c_da1, c_da2 = st.columns([2.2, 1.3])
            with c_da1:
                style_da_choisi = st.selectbox(
                    "Direction Artistique",
                    options=list(STYLES_DA_VIDEO.keys()),
                    format_func=lambda k: STYLES_DA_VIDEO[k],
                    key=f"da_{cle_unique}"
                )
            with c_da2:
                voix_choisie = st.selectbox(
                    "Voix off",
                    options=["fr-FR-HenriNeural", "fr-FR-DeniseNeural", "fr-FR-RemyMultilingualNeural"],
                    format_func=lambda v: {
                        "fr-FR-HenriNeural": "Henri (Dynamique)",
                        "fr-FR-DeniseNeural": "Denise (Journaliste)",
                        "fr-FR-RemyMultilingualNeural": "Rémy (Posé)"
                    }[v],
                    key=f"voix_{cle_unique}"
                )

            col_b_prev, col_b_vid = st.columns(2)
            with col_b_prev:
                tester_apercu = st.button(
                    "Aperçu instantané (1s)",
                    key=f"btn_prev_{cle_unique}",
                    use_container_width=True
                )
            with col_b_vid:
                lancer_video = st.button(
                    "Générer la vidéo rapide (.mp4)",
                    key=f"btn_vid_{cle_unique}",
                    type="primary",
                    use_container_width=True
                )

            if tester_apercu:
                st.session_state[f"prev_img_{cle_unique}"] = generer_apercu_image_da(b, style_da_choisi)

            if f"prev_img_{cle_unique}" in st.session_state:
                col_img_p, col_txt_p = st.columns([1, 2])
                with col_img_p:
                    st.image(st.session_state[f"prev_img_{cle_unique}"], caption=STYLES_DA_VIDEO[style_da_choisi])
                with col_txt_p:
                    st.info("Aperçu de la nouvelle typographie géante. Clique sur **Générer la vidéo rapide (.mp4)** pour lancer le rendu.")

            if lancer_video:
                with st.spinner(f"Génération rapide de la vidéo ({STYLES_DA_VIDEO[style_da_choisi]}) en cours (~15-20s)..."):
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
                        file_name=f"briefing_{style_da_choisi}_{date_affiche.split(' ')[0].replace('/', '-')}.mp4",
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
                        [f"[Scène {i+1} • {s.get('titre_scene', '')}]\n{s.get('narration', '')}" for i, s in enumerate(sc_info.get("scenes", []))]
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