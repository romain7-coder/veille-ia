import streamlit as st
import json
import os
import re
import time
import socket
import base64
import asyncio
import tempfile
import textwrap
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

# Empêche tout blocage réseau prolongé sur les flux RSS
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
    titre_ecran: str
    mot_cle_visuel: str
    prompt_image_minimaliste: str

class ScriptVideoSchema(BaseModel):
    titre_couverture: str
    description_post: str
    hashtags: str
    scenes: list[SceneVideoSchema]

def afficher_erreur_explicite(etape: str, erreur: Exception):
    """Affiche un diagnostic clair en français + les détails techniques dans un panneau replié."""
    msg = str(erreur)
    msg_up = msg.upper()

    if "API_KEY" in msg_up or "401" in msg_up or "403" in msg_up or "PERMISSION_DENIED" in msg_up:
        explication = (
            f"**Problème d'authentification API ({etape}) :** La clé `GEMINI_API_KEY` est manquante, expirée ou refusée par Google AI. "
            f"Vérifiez votre configuration dans *Settings → Secrets* sur Streamlit Cloud."
        )
    elif "429" in msg_up or "RESOURCE_EXHAUSTED" in msg_up or "QUOTA" in msg_up:
        explication = (
            f"**Limite de requêtes atteinte ({etape}) :** Le quota gratuit par minute de l'API Gemini est temporairement saturé. "
            f"Patientez 30 secondes puis relancez votre demande."
        )
    elif "404" in msg_up or "NOT_FOUND" in msg_up:
        explication = (
            f"**Modèle IA introuvable ({etape}) :** Le modèle configuré n'est pas reconnu ou n'est plus actif sur cette version de l'API."
        )
    elif "503" in msg_up or "UNAVAILABLE" in msg_up or "OVERLOADED" in msg_up:
        explication = (
            f"**Serveur IA surchargé ({etape}) :** Les serveurs Google Gemini subissent un pic de trafic momentané. Réessayez dans quelques instants."
        )
    elif "TIMEOUT" in msg_up or "TIMED OUT" in msg_up or "CONNECTION" in msg_up or "NAME RESOLUTION" in msg_up:
        explication = (
            f"**Délai réseau dépassé ({etape}) :** La connexion vers les sources d'actualités (Google News) ou l'API a pris trop de temps."
        )
    elif "JSON" in msg_up or "EXPECTING VALUE" in msg_up:
        explication = (
            f"**Erreur de format de données ({etape}) :** Les données reçues sont incomplètes ou mal structurées."
        )
    else:
        explication = (
            f"**Erreur inattendue lors de l'étape « {etape} » :** Une anomalie technique a interrompu l'opération."
        )

    st.error(explication)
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
        return None, f"Le fichier `{chemin}` est introuvable sur le serveur. Vérifiez que la génération automatique GitHub Actions a bien abouti."
    try:
        with open(chemin, "r", encoding="utf-8") as f:
            contenu = json.load(f)
        if not contenu:
            return None, f"Le fichier `{chemin}` existe mais est vide."
        return contenu, None
    except json.JSONDecodeError as e:
        return None, f"Le fichier `{chemin}` contient une erreur de syntaxe JSON (ligne {e.lineno}, colonne {e.colno}) : {e.msg}"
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
                    "temperature": 0.3,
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
# MODULE STUDIO VIDÉO AUTOMATISÉ (SCRIPT 65s + VOIX OFF + VISUELS 9:16 + MP4)
# ==============================================================================
def generer_script_video_ia(briefing: dict) -> dict:
    """Transforme un dossier d'actualité en storyboard vidéo de 65 secondes (5 scènes)."""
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
        "Tu es créateur de contenu viral sur TikTok, YouTube Shorts et Instagram Reels spécialisé en économie, tech et business.\n"
        "Transforme ce dossier d'actualité en une vidéo verticale percutante d'environ 65 secondes (150 à 165 mots au total répartis sur exactement 5 scènes) :\n"
        "- Scène 1 : Accroche choc (3-4 secondes) qui capte immédiatement l'attention.\n"
        "- Scène 2 : Fait majeur n°1 expliqué simplement avec chiffres/enjeux.\n"
        "- Scène 3 : Fait majeur n°2 ou mécanique cachée derrière l'actualité.\n"
        "- Scène 4 : Conséquence concrète pour les gens, les entreprises ou le portefeuille.\n"
        "- Scène 5 : Conclusion + appel à l'action naturel invitant à rejoindre le Briefing Matinal gratuit à 7h00 (lien en bio).\n\n"
        "Contraintes strictes :\n"
        "- 'narration' : texte français fluide, oral, naturel, sans astérisques ni crochets (il sera lu tel quel par la voix off IA).\n"
        "- 'titre_ecran' : 4 à 6 mots maximum en majuscules résumant la scène pour l'affichage graphique.\n"
        "- 'mot_cle_visuel' : 1 mot-clé en anglais désignant l'icône/forme géométrique centrale (ex. chart, rocket, shield, globe, coin, building, bolt, brain).\n"
        "- 'prompt_image_minimaliste' : prompt en anglais pour illustration minimaliste vectorielle sombre 9:16 sans texte.\n\n"
        f"Dossier source :\n{contexte}"
    )
    reponse = appeler_modele_securise(client, prompt, schema=ScriptVideoSchema)
    return json.loads(reponse.text)

async def _synthetiser_voix_edge_async(texte: str, chemin_mp3: str, voix: str):
    import edge_tts
    communicate = edge_tts.Communicate(texte, voice=voix, rate="+8%")
    await communicate.save(chemin_mp3)

def generer_audio_voix_off(texte: str, chemin_mp3: str, voix: str = "fr-FR-HenriNeural"):
    """Génère le fichier MP3 de voix off française via Edge-TTS."""
    loop = asyncio.new_event_loop()
    try:
        asyncio.set_event_loop(loop)
        loop.run_until_complete(_synthetiser_voix_edge_async(texte, chemin_mp3, voix))
    finally:
        loop.close()

def creer_visuel_minimaliste_9_16(
    client,
    scene: dict,
    index_scene: int,
    total_scenes: int,
    rubrique_nom: str,
    utiliser_ia_image: bool = True
) -> Image.Image:
    """
    Génère un visuel vertical 1080x1920 minimaliste :
    1) Tente Imagen 3 via l'API Google si activé,
    2) Sinon génère un visuel éditorial minimaliste vectoriel haute définition (fond sombre + géométrie néon douce + typographie).
    """
    W, H = 1080, 1920
    img_base = None

    if utiliser_ia_image and client is not None:
        try:
            res_img = client.models.generate_images(
                model="imagen-3.0-generate-002",
                prompt=scene.get("prompt_image_minimaliste", "Minimalist dark geometric finance illustration, 9:16"),
                config=types.GenerateImagesConfig(
                    number_of_images=1,
                    aspect_ratio="9:16",
                    output_mime_type="image/png"
                )
            )
            if res_img and getattr(res_img, "generated_images", None):
                img_bytes = res_img.generated_images[0].image.image_bytes
                img_base = Image.open(BytesIO(img_bytes)).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
        except Exception:
            img_base = None

    if img_base is None:
        # Génération graphique minimaliste éditoriale (fond bleu nuit #0B1120 + formes géométriques épurées)
        palettes = [
            ((11, 17, 32), (56, 189, 248), (16, 185, 129)),   # Bleu nuit / Cyan / Émeraude
            ((15, 23, 42), (99, 102, 241), (56, 189, 248)),   # Ardoise / Indigo / Cyan
            ((10, 20, 28), (16, 185, 129), (245, 158, 11)),   # Pétrole / Émeraude / Or
            ((17, 17, 34), (244, 63, 94), (99, 102, 241)),    # Sombre / Corail / Indigo
            ((11, 17, 32), (245, 158, 11), (56, 189, 248)),   # Nuit / Or / Cyan
        ]
        bg_col, accent1, accent2 = palettes[index_scene % len(palettes)]
        img_base = Image.new("RGB", (W, H), bg_col)
        draw = ImageDraw.Draw(img_base)

        # Grille minimaliste très discrète
        grid_col = tuple(min(255, c + 14) for c in bg_col)
        for gx in range(90, W, 180):
            draw.line([(gx, 0), (gx, H)], fill=grid_col, width=2)
        for gy in range(160, H, 180):
            draw.line([(0, gy), (W, gy)], fill=grid_col, width=2)

        # Illustration géométrique centrale minimaliste (zone haute/centrale y=480..980)
        cx, cy = W // 2, 740
        draw.ellipse([cx - 250, cy - 250, cx + 250, cy + 250], outline=accent1, width=6)
        draw.ellipse([cx - 185, cy - 185, cx + 185, cy + 185], outline=accent2, width=3)

        mot_vis = scene.get("mot_cle_visuel", "").lower()
        if any(k in mot_vis for k in ["chart", "graph", "market", "finance", "bourse"]):
            pts = [(cx - 130, cy + 70), (cx - 45, cy - 10), (cx + 25, cy + 35), (cx + 130, cy - 95)]
            draw.line(pts, fill=accent2, width=14)
            for px, py in pts:
                draw.ellipse([px - 14, py - 14, px + 14, py + 14], fill=(255, 255, 255))
        elif any(k in mot_vis for k in ["shield", "law", "security", "lock"]):
            poly = [(cx, cy - 130), (cx + 115, cy - 75), (cx + 95, cy + 65), (cx, cy + 145), (cx - 95, cy + 65), (cx - 115, cy - 75)]
            draw.polygon(poly, outline=accent2, width=10)
        elif any(k in mot_vis for k in ["rocket", "growth", "tech", "ai", "brain"]):
            draw.polygon([(cx, cy - 145), (cx + 95, cy + 65), (cx, cy + 25), (cx - 95, cy + 65)], outline=accent2, width=10)
            draw.ellipse([cx - 28, cy - 35, cx + 28, cy + 21], fill=accent1)
        else:
            # Symbole d'ondes / globe minimaliste
            draw.ellipse([cx - 115, cy - 115, cx + 115, cy + 115], outline=(255, 255, 255), width=8)
            draw.ellipse([cx - 55, cy - 115, cx + 55, cy + 115], outline=accent1, width=5)
            draw.line([(cx - 115, cy), (cx + 115, cy)], fill=accent2, width=5)

    # Incrustation de l'habillage éditorial & des sous-titres dynamiques
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    # Bandeau sombre dégradé en haut et en bas pour garantir une lisibilité parfaite
    odraw.rectangle([0, 0, W, 340], fill=(8, 12, 24, 195))
    odraw.rectangle([0, 1060, W, H], fill=(8, 12, 24, 215))

    # Chargement des polices (DejaVuSans disponible sur Linux/Streamlit Cloud et Windows)
    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeui.ttf"
    ]
    font_reg_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/arial.ttf"
    ]
    f_badge = f_titre = f_sous_titre = None
    for fp in font_paths:
        if os.path.exists(fp):
            f_badge = ImageFont.truetype(fp, 34)
            f_titre = ImageFont.truetype(fp, 54)
            break
    for frp in font_reg_paths:
        if os.path.exists(frp):
            f_sous_titre = ImageFont.truetype(frp, 42)
            break
    if f_badge is None:
        f_badge = ImageFont.load_default()
        f_titre = ImageFont.load_default()
        f_sous_titre = ImageFont.load_default()

    # Badge supérieur : Briefing Matinal + Rubrique
    rub_clean = re.sub(r"[^\w\s&•-]", "", rubrique_nom).strip().upper()
    header_txt = f"BRIEFING MATINAL  •  {rub_clean[:24]}"
    odraw.rounded_rectangle([80, 120, W - 80, 195], radius=36, fill=(37, 99, 235, 220))
    odraw.text((W // 2, 158), header_txt, font=f_badge, fill=(255, 255, 255, 255), anchor="mm")

    # Barre de progression des scènes
    seg_w = (W - 160 - (total_scenes - 1) * 14) // total_scenes
    for s_i in range(total_scenes):
        x0 = 80 + s_i * (seg_w + 14)
        col_bar = (16, 185, 129, 255) if s_i <= index_scene else (255, 255, 255, 70)
        odraw.rounded_rectangle([x0, 225, x0 + seg_w, 237], radius=6, fill=col_bar)

    # Titre fort de la scène (jaune vif / blanc)
    titre_sc = nettoyer_espacement(scene.get("titre_ecran", "")).upper()
    lignes_titre = textwrap.wrap(titre_sc, width=24)[:2]
    y_t = 1145
    for lt in lignes_titre:
        odraw.text((W // 2, y_t), lt, font=f_titre, fill=(250, 204, 21, 255), anchor="mm")
        y_t += 68

    # Sous-titre narratif lisible (4 lignes max)
    narration_sc = nettoyer_espacement(scene.get("narration", ""))
    lignes_nar = textwrap.wrap(narration_sc, width=36)[:5]
    y_n = y_t + 38
    for ln in lignes_nar:
        odraw.text((W // 2, y_n), ln, font=f_sous_titre, fill=(241, 245, 249, 255), anchor="mm")
        y_n += 56

    final_rgba = Image.alpha_composite(img_base.convert("RGBA"), overlay)
    return final_rgba.convert("RGB")

def assembler_video_mp4_complete(briefing: dict, voix: str = "fr-FR-HenriNeural", utiliser_ia_image: bool = True) -> dict:
    """
    Pipeline complet 100% automatisé :
    Script 65s -> Voix off MP3 -> Visuels 9:16 -> Montage MP4 final.
    """
    from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips

    script_data = generer_script_video_ia(briefing)
    scenes = script_data.get("scenes", [])
    if not scenes:
        raise ValueError("Le scénario vidéo généré ne contient aucune scène.")

    client = obtenir_client_gemini()
    rubrique_nom = briefing.get("theme_nom", "Actualité")

    with tempfile.TemporaryDirectory() as tmpdir:
        clips_video = []
        clips_audio = []

        for idx, sc in enumerate(scenes):
            narration = sc.get("narration", "").strip()
            if not narration:
                continue

            chemin_audio_sc = os.path.join(tmpdir, f"scene_{idx}.mp3")
            generer_audio_voix_off(narration, chemin_audio_sc, voix=voix)

            audio_clip = AudioFileClip(chemin_audio_sc)
            duree = max(audio_clip.duration + 0.15, 2.5)
            clips_audio.append(audio_clip)

            img_pil = creer_visuel_minimaliste_9_16(
                client=client,
                scene=sc,
                index_scene=idx,
                total_scenes=len(scenes),
                rubrique_nom=rubrique_nom,
                utiliser_ia_image=utiliser_ia_image
            )
            arr_img = np.array(img_pil)

            # Léger mouvement Ken Burns (zoom progressif de 1.0 à 1.06) pour dynamiser la scène
            clip_img = (
                ImageClip(arr_img)
                .set_duration(duree)
                .resize(lambda t: 1.0 + 0.05 * (t / duree))
                .set_position("center")
                .set_audio(audio_clip)
            )
            clips_video.append(clip_img)

        if not clips_video:
            raise ValueError("Impossible d'assembler les séquences vidéo.")

        video_finale = concatenate_videoclips(clips_video, method="compose")
        chemin_mp4 = os.path.join(tmpdir, "briefing_short.mp4")

        video_finale.write_videofile(
            chemin_mp4,
            fps=24,
            codec="libx264",
            audio_codec="aac",
            preset="ultrafast",
            threads=2,
            logger=None
        )

        with open(chemin_mp4, "rb") as f_mp4:
            mp4_bytes = f_mp4.read()

        duree_totale = round(video_finale.duration, 1)

        # Libération propre des ressources mémoire
        video_finale.close()
        for c in clips_video:
            c.close()
        for a in clips_audio:
            a.close()

    return {
        "mp4_bytes": mp4_bytes,
        "duree": duree_totale,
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
                            afficher_erreur_explicite("Décryptage ciblé", err)

            if f"res_angle_{cle_unique}" in st.session_state:
                st.markdown(st.session_state[f"res_angle_{cle_unique}"])

        # --- OUTIL INTERACTIF 2 : STUDIO VIDÉO AUTOMATISÉ (TIKTOK / SHORTS / REELS) ---
        with st.expander("🎬 Studio Vidéo TikTok / Shorts (Génération MP4 automatique)"):
            st.caption("Transforme automatiquement ce dossier en vidéo verticale 9:16 avec script 65s, voix off IA, visuels minimalistes et sous-titres.")
            c_v1, c_v2, c_v3 = st.columns([1.4, 1.3, 1.3])
            with c_v1:
                voix_choisie = st.selectbox(
                    "Voix off française",
                    options=["fr-FR-HenriNeural", "fr-FR-DeniseNeural", "fr-FR-RemyMultilingualNeural"],
                    format_func=lambda v: {
                        "fr-FR-HenriNeural": "Henri (Homme, dynamique)",
                        "fr-FR-DeniseNeural": "Denise (Femme, journalistique)",
                        "fr-FR-RemyMultilingualNeural": "Rémy (Homme, posé)"
                    }[v],
                    key=f"voix_{cle_unique}"
                )
            with c_v2:
                style_visuel = st.selectbox(
                    "Style des visuels",
                    options=["Minimaliste éditorial (Ultra-rapide)", "Illustrations IA Imagen 3 + Fallback"],
                    key=f"style_vis_{cle_unique}"
                )
            with c_v3:
                st.write("")
                lancer_video = st.button(
                    "Générer la vidéo MP4",
                    key=f"btn_vid_{cle_unique}",
                    type="primary",
                    use_container_width=True
                )

            if lancer_video:
                with st.spinner("Production complète en cours (écriture du script, synthèse vocale, rendu 9:16 et montage MP4)..."):
                    try:
                        utiliser_img_ia = "Imagen" in style_visuel
                        resultat_vid = assembler_video_mp4_complete(
                            b,
                            voix=voix_choisie,
                            utiliser_ia_image=utiliser_img_ia
                        )
                        st.session_state[f"vid_ready_{cle_unique}"] = resultat_vid
                    except Exception as err_vid:
                        afficher_erreur_explicite("Production vidéo automatique", err_vid)

            if f"vid_ready_{cle_unique}" in st.session_state:
                vid_pack = st.session_state[f"vid_ready_{cle_unique}"]
                sc_info = vid_pack["script_data"]
                col_player, col_meta = st.columns([1.1, 1.9])
                with col_player:
                    st.video(vid_pack["mp4_bytes"])
                    st.download_button(
                        label=f"Télécharger la vidéo (.mp4 • {vid_pack['duree']}s)",
                        data=vid_pack["mp4_bytes"],
                        file_name=f"short_{b.get('theme_id', 'actu')}_{date_affiche.split(' ')[0].replace('/', '-')}.mp4",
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
                        [f"[Scène {i+1} • {s.get('titre_ecran', '')}]\n{s.get('narration', '')}" for i, s in enumerate(sc_info.get("scenes", []))]
                    )
                    with st.expander("Voir le script complet des 5 scènes"):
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