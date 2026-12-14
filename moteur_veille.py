import os
import time
import json
from datetime import datetime
from zoneinfo import ZoneInfo
import feedparser
from google import genai
from dotenv import load_dotenv

# 1. Chargement sécurisé de la clé API depuis le fichier .env
load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# 2. Catalogue des thèmes "à la carte"
THEMES = {
    "bourse": {
        "nom": "Bourse & Marchés",
        "role": "analyste financier senior",
        "flux": [
            "https://news.google.com/rss/search?q=bourse+CAC+40+actions&hl=fr&gl=FR&ceid=FR:fr",
            "https://news.google.com/rss/search?q=marchés+financiers+Wall+Street+économie&hl=fr&gl=FR&ceid=FR:fr"
        ]
    },
    "tech_ia": {
        "nom": "Tech & Intelligence Artificielle",
        "role": "analyste spécialisé en nouvelles technologies et IA",
        "flux": [
            "https://news.google.com/rss/search?q=intelligence+artificielle+startup+tech&hl=fr&gl=FR&ceid=FR:fr",
            "https://news.google.com/rss/search?q=OpenAI+Google+Apple+Microsoft+tech&hl=fr&gl=FR&ceid=FR:fr"
        ]
    },
    "crypto": {
        "nom": "Crypto & Web3",
        "role": "analyste des marchés crypto-actifs",
        "flux": [
            "https://news.google.com/rss/search?q=Bitcoin+Ethereum+cryptomonnaie&hl=fr&gl=FR&ceid=FR:fr"
        ]
    }
}

def generer_veille_theme(cle_theme, config_theme):
    print(f"\n📡 Récupération des actualités : {config_theme['nom']}...")
    articles_bruts = []
    for url in config_theme["flux"]:
        flux = feedparser.parse(url, agent="Mozilla/5.0")
        for entry in flux.entries[:8]:
            articles_bruts.append(f"- {entry.title}")

    if not articles_bruts:
        print(f"⚠️ Aucun article trouvé pour {config_theme['nom']}.")
        return None

    texte_a_analyser = "\n".join(articles_bruts)
    print(f"🧠 Synthèse IA en cours ({len(articles_bruts)} articles analysés)...")

    prompt = f"""
Tu es un {config_theme['role']} qui rédige un briefing matinal ultra-clair.
Analyse ces actualités brutes et génère une synthèse structurée UNIQUEMENT au format JSON valide, avec cette structure exacte :
{{
  "titre_du_jour": "Un titre accrocheur résumant la tendance majeure",
  "humeur_marche": "Positif / Négatif / Mitigé (en 1 phrase)",
  "points_cles": [
    "Point essentiel 1 avec chiffres, noms d'entreprises ou projets précis",
    "Point essentiel 2",
    "Point essentiel 3"
  ],
  "a_surveiller": "Ce qu'il faut garder à l'œil aujourd'hui en 1 ou 2 phrases"
}}

RÈGLE STRICTE : Base-toi UNIQUEMENT sur les actualités fournies ci-dessous. Cite des noms précis. N'invente aucune généralité.

Actualités brutes :
{texte_a_analyser}
"""

    for tentative in range(1, 4):
        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config={"response_mime_type": "application/json"}
            )
            synthese = json.loads(response.text)
            synthese["theme_id"] = cle_theme
            synthese["theme_nom"] = config_theme["nom"]
            synthese["date"] = date_actuelle = datetime.now(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y à %H:%M")
            synthese["nb_sources"] = len(articles_bruts)
            return synthese
        except Exception as e:
            print(f"⚠️ Tentative {tentative}/3 échouée ({e}), nouvelle tentative dans {tentative * 3}s...")
            time.sleep(tentative * 3)

    print(f"❌ Échec de génération pour {config_theme['nom']}.")
    return None

# 3. Exécution sur tous les thèmes et sauvegarde dans briefings.json
if __name__ == "__main__":
    resultats_du_jour = []
    for cle, config in THEMES.items():
        briefing = generer_veille_theme(cle, config)
        if briefing:
            resultats_du_jour.append(briefing)
        time.sleep(2)
    # Sauvegarde dans le fichier JSON qui alimentera notre futur site web et Notion
    with open("briefings.json", "w", encoding="utf-8") as f:
        json.dump(resultats_du_jour, f, indent=2, ensure_ascii=False)

    print("\n✅ Terminé ! Tous les briefings ont été sauvegardés dans 'briefings.json'.")