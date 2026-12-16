import os
import re
import json
import time
import socket
import unicodedata
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
import feedparser
from google import genai
from google.genai import types
from pydantic import BaseModel

socket.setdefaulttimeout(8)

# --- LES 10 RUBRIQUES EXACTES ALIGNÉES AVEC APP.PY ---
THEMES_CONFIG = [
    {
        "theme_id": "bourse",
        "theme_nom": "📈 Bourse",
        "requete": "CAC 40 Wall Street bourse actions indices résultats entreprises",
        "requete_secours": "marchés financiers bourse Paris actions"
    },
    {
        "theme_id": "tech_innovation",
        "theme_nom": "💻 Tech",
        "requete": "technologie intelligence artificielle innovation semi-conducteurs cloud",
        "requete_secours": "actualité tech numérique innovation entreprises"
    },
    {
        "theme_id": "crypto",
        "theme_nom": "🪙 Crypto",
        "requete": "Bitcoin Ethereum cryptomonnaies ETF crypto blockchain régulation",
        "requete_secours": "marché crypto Bitcoin actifs numériques"
    },
    {
        "theme_id": "geopolitique",
        "theme_nom": "🌍 Géopolitique",
        "requete": "géopolitique international diplomatie sanctions commerce mondial",
        "requete_secours": "actualité internationale relations diplomatie"
    },
    {
        "theme_id": "economie",
        "theme_nom": "🏦 Économie",
        "requete": "économie France Europe BCE Fed inflation taux croissance PIB",
        "requete_secours": "conjoncture économique France Europe"
    },
    {
        "theme_id": "immobilier",
        "theme_nom": "🏢 Immobilier",
        "requete": "immobilier France taux crédit logement SCPI construction DPE",
        "requete_secours": "marché immobilier prix logement France"
    },
    {
        "theme_id": "energie",
        "theme_nom": "⚡ Énergie",
        "requete": "énergie pétrole gaz électricité nucléaire renouvelables transition",
        "requete_secours": "prix énergie électricité pétrole Europe"
    },
    {
        "theme_id": "sante",
        "theme_nom": "🏥 Santé",
        "requete": "santé laboratoire pharmaceutique biotech médecine recherche médicale",
        "requete_secours": "actualité santé industrie pharmaceutique"
    },
    {
        "theme_id": "industrie",
        "theme_nom": "🏭 Industrie",
        "requete": "industrie automobile aéronautique défense usines production France",
        "requete_secours": "secteur industriel automobile défense Europe"
    },
    {
        "theme_id": "consommation",
        "theme_nom": "🛍️ Conso & Luxe",
        "requete": "consommation grande distribution luxe LVMH retail pouvoir d'achat",
        "requete_secours": "commerce distribution luxe consommation France"
    }
]


class BriefingSchema(BaseModel):
    titre_du_jour: str
    humeur_marche: str
    points_cles: list[str]
    analyse_approfondie: str
    a_surveiller: str


def normaliser_texte(texte: str) -> str:
    if not texte:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texte).lower())
    return "".join([c for c in nfkd if not unicodedata.combining(c)])


def est_titre_valide(titre: str) -> bool:
    """Filtre les dépêches trop courtes, vides ou purement promotionnelles."""
    titre_base = titre.rsplit(" - ", 1)[0].strip()
    if len(titre_base) < 28:
        return False
    mots_bannis = ["horoscope", "météo du jour", "programme tv", "people", "faits divers"]
    t_norm = normaliser_texte(titre_base)
    return not any(m in t_norm for m in mots_bannis)


def recuperer_articles_propres(requete: str, requete_secours: str = "", max_articles: int = 12) -> list[dict]:
    """Récupère les articles Google News, déduplique par titre normalisé et filtre le bruit."""
    articles_retenus = []
    cles_vues = set()

    for q in [f"{requete} when:2d", requete, requete_secours]:
        if not q.strip():
            continue
        url = f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&hl=fr&gl=FR&ceid=FR:fr"
        try:
            resp = requests.get(url, timeout=6, headers={"User-Agent": "Mozilla/5.0"})
            flux = feedparser.parse(resp.content)
            entrees = flux.entries
        except Exception:
            flux = feedparser.parse(url)
            entrees = flux.entries

        for entry in entrees:
            titre = getattr(entry, "title", "").strip()
            lien = getattr(entry, "link", "").strip()
            publie = getattr(entry, "published", "")
            if not titre or not lien or not est_titre_valide(titre):
                continue

            titre_base = titre.rsplit(" - ", 1)[0].strip()
            cle_dedup = re.sub(r"\W+", "", normaliser_texte(titre_base))[:55]
            if cle_dedup and cle_dedup not in cles_vues:
                cles_vues.add(cle_dedup)
                articles_retenus.append({
                    "titre": titre,
                    "lien": lien,
                    "published": publie
                })
            if len(articles_retenus) >= max_articles:
                return articles_retenus

        if len(articles_retenus) >= 6:
            break

    return articles_retenus


def lister_modeles_flash_actifs(client) -> list[str]:
    """Détecte automatiquement les modèles Gemini Flash actifs compatibles avec generateContent."""
    modeles_valides = []
    try:
        for m in client.models.list():
            nom_court = getattr(m, "name", "").replace("models/", "")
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
    return list(dict.fromkeys(modeles_valides + ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash", "gemini-1.5-flash"]))


def generer_dossier_rubrique(client, modeles: list[str], theme: dict, date_paris: str) -> dict:
    articles = recuperer_articles_propres(
        theme["requete"],
        requete_secours=theme.get("requete_secours", ""),
        max_articles=12
    )
    contexte_sources = (
        "\n".join([f"- {a['titre']} ({a['published']})" for a in articles])
        if articles else f"Aucune dépêche RSS récente ; synthétise la situation actuelle du secteur : {theme['theme_nom']}."
    )

    prompt = (
        f"Tu es rédacteur en chef d'une lettre d'information économique et financière.\n"
        f"Rédige la synthèse du matin pour la rubrique « {theme['theme_nom']} » en français avec une typographie soignée :\n"
        f"- 'titre_du_jour' : titre journalistique précis et factuel résumant l'actualité majeure de la rubrique.\n"
        f"- 'humeur_marche' : 2 phrases claires donnant la tendance générale du secteur.\n"
        f"- 'points_cles' : 4 faits marquants détaillés (2 phrases chacun avec contexte, acteurs et chiffres).\n"
        f"- 'analyse_approfondie' : décryptage de 3 paragraphes (180 à 230 mots) sur les enjeux de fond et impacts.\n"
        f"- 'a_surveiller' : 2 phrases sur les prochaines échéances, publications ou indicateurs clés.\n\n"
        f"Sources récentes dédupliquées :\n{contexte_sources}"
    )

    seuils_securite = [
        types.SafetySetting(category="HARM_CATEGORY_HATE_SPEECH", threshold="BLOCK_NONE"),
        types.SafetySetting(category="HARM_CATEGORY_HARASSMENT", threshold="BLOCK_NONE"),
        types.SafetySetting(category="HARM_CATEGORY_SEXUALLY_EXPLICIT", threshold="BLOCK_NONE"),
        types.SafetySetting(category="HARM_CATEGORY_DANGEROUS_CONTENT", threshold="BLOCK_NONE"),
    ]

    derniere_erreur = None
    for modele in modeles:
        for _ in range(2):
            try:
                reponse = client.models.generate_content(
                    model=modele,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        safety_settings=seuils_securite,
                        temperature=0.3,
                        response_mime_type="application/json",
                        response_schema=BriefingSchema,
                    ),
                )
                if reponse.text:
                    data = json.loads(reponse.text)
                    return {
                        "theme_id": theme["theme_id"],
                        "theme_nom": theme["theme_nom"],
                        "est_pro": False,
                        "date": date_paris,
                        "nb_sources": len(articles),
                        "sources": [{"titre": a["titre"], "lien": a["lien"]} for a in articles],
                        **data
                    }
            except Exception as e:
                derniere_erreur = e
                time.sleep(1.0)

    raise RuntimeError(f"Échec génération pour {theme['theme_nom']} : {derniere_erreur}")


def executer_veille_matinale():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Variable d'environnement GEMINI_API_KEY manquante.")

    client = genai.Client(api_key=api_key)
    modeles = lister_modeles_flash_actifs(client)
    date_paris = datetime.now(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y à %H:%M")

    briefings_du_jour = []
    for theme in THEMES_CONFIG:
        print(f"Génération de la rubrique : {theme['theme_nom']}...")
        dossier = generer_dossier_rubrique(client, modeles, theme, date_paris)
        briefings_du_jour.append(dossier)
        time.sleep(0.5)

    # Sauvegarde de briefings.json (les 10 rubriques garanties)
    with open("briefings.json", "w", encoding="utf-8") as f:
        json.dump(briefings_du_jour, f, ensure_ascii=False, indent=2)

    # Mise à jour de historique.json (conservation des 300 derniers dossiers)
    historique = []
    if os.path.exists("historique.json"):
        try:
            with open("historique.json", "r", encoding="utf-8") as f:
                ancien = json.load(f)
                if isinstance(ancien, list):
                    historique = ancien
        except Exception:
            historique = []

    date_courte = date_paris.split(" ")[0]
    historique_filtre = [
        h for h in historique
        if isinstance(h, dict) and not h.get("date", "").startswith(date_courte)
    ]
    nouvel_historique = (briefings_du_jour + historique_filtre)[:300]

    with open("historique.json", "w", encoding="utf-8") as f:
        json.dump(nouvel_historique, f, ensure_ascii=False, indent=2)

    print(f"Terminé : {len(briefings_du_jour)} rubriques enregistrées dans briefings.json et historique.json.")


if __name__ == "__main__":
    executer_veille_matinale()