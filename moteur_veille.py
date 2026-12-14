import os
import json
import time
from datetime import datetime
from zoneinfo import ZoneInfo
import feedparser
from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel
import resend

# Chargement des variables d'environnement locales (.env) si présentes
load_dotenv()

# Schéma de sortie structuré imposé à Gemini
class BriefingSchema(BaseModel):
    titre_du_jour: str
    humeur_marche: str
    points_cles: list[str]
    a_surveiller: str

# Définition des thématiques et de leurs flux RSS Google News
THEMES = [
    {
        "id": "bourse",
        "nom": "📈 Bourse & Marchés",
        "url_rss": "https://news.google.com/rss/search?q=bourse+march%C3%A9s+financiers+CAC40+Wall+Street&hl=fr&gl=FR&ceid=FR:fr"
    },
    {
        "id": "tech_ia",
        "nom": "🤖 Tech & Intelligence Artificielle",
        "url_rss": "https://news.google.com/rss/search?q=intelligence+artificielle+tech+startup+OpenAI+Google&hl=fr&gl=FR&ceid=FR:fr"
    },
    {
        "id": "crypto",
        "nom": "🪙 Crypto & Web3",
        "url_rss": "https://news.google.com/rss/search?q=cryptomonnaie+bitcoin+ethereum+blockchain&hl=fr&gl=FR&ceid=FR:fr"
    }
]

def generer_briefing_theme(client, theme: dict, date_paris: str) -> dict | None:
    """Récupère les actualités RSS d'un thème et génère sa synthèse avec Gemini."""
    print(f"🔎 Analyse du thème : {theme['nom']}...")
    flux = feedparser.parse(theme["url_rss"])
    articles = flux.entries[:12]

    if not articles:
        print(f"⚠️ Aucun article trouvé pour {theme['nom']}")
        return None

    contexte_articles = "\n".join(
        [f"- {a.title} ({a.get('published', '')})" for a in articles]
    )

    prompt = (
        f"Tu es un analyste senior spécialisé en veille stratégique. "
        f"Synthétise ces actualités récentes sur le thème '{theme['nom']}' en français. "
        f"Sois factuel, concis, percutant et orienté décision :\n\n{contexte_articles}"
    )

    reponse = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config={
            "response_mime_type": "application/json",
            "response_schema": BriefingSchema,
        },
    )

    donnees = json.loads(reponse.text)

    return {
        "theme_id": theme["id"],
        "theme_nom": theme["nom"],
        "date": date_paris,
        "nb_sources": len(articles),
        **donnees
    }

    reponse = None
    for modele in ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]:
        for _ in range(2):
            try:
                reponse = client.models.generate_content(
                    model=modele,
                    contents=prompt,
                    config={
                        "response_mime_type": "application/json",
                        "response_schema": BriefingSchema,
                    },
                )
                break
            except Exception as e:
                if "503" in str(e) or "429" in str(e) or "UNAVAILABLE" in str(e):
                    time.sleep(2)
                    continue
                raise e
        if reponse:
            break

def envoyer_emails_quotidiens(briefings_du_jour: list[dict]):
    """Envoie les briefings personnalisés par e-mail aux abonnés via Resend."""
    api_key = os.getenv("RESEND_API_KEY")
    if not api_key or not os.path.exists("abonnes.json"):
        print("ℹ️ Clé Resend absente ou aucun fichier abonnes.json trouvé : envoi d'e-mails ignoré.")
        return

    resend.api_key = api_key
    with open("abonnes.json", "r", encoding="utf-8") as f:
        abonnes = json.load(f)

    for abonne in abonnes:
        themes_abonne = [
            b for b in briefings_du_jour if b["theme_id"] in abonne.get("themes", [])
        ]
        if not themes_abonne:
            continue

        blocs_html = ""
        for b in themes_abonne:
            points_li = "".join(
                [f"<li style='margin-bottom:6px;'>{p}</li>" for p in b["points_cles"]]
            )
            blocs_html += f"""
            <div style="border:1px solid #e2e8f0; border-radius:10px; padding:16px; margin-bottom:20px; background:#ffffff;">
                <h2 style="margin:0 0 8px 0; color:#0f172a; font-size:18px;">{b['theme_nom']} — {b['titre_du_jour']}</h2>
                <p style="margin:0 0 12px 0; color:#64748b; font-size:13px;">🕒 {b['date']} • 📰 {b['nb_sources']} sources analysées</p>
                <div style="background:#eff6ff; padding:10px; border-radius:6px; color:#1e40af; margin-bottom:12px;">
                    <strong>Tendance :</strong> {b['humeur_marche']}
                </div>
                <ul style="padding-left:20px; color:#334155;">{points_li}</ul>
                <div style="background:#fefce8; padding:10px; border-radius:6px; color:#854d0e; margin-top:12px;">
                    👀 <strong>À surveiller :</strong> {b['a_surveiller']}
                </div>
            </div>
            """

        date_courte = themes_abonne[0]["date"].split(" ")[0]
        html_final = f"""
        <div style="font-family:sans-serif; max-width:650px; margin:auto; background:#f8fafc; padding:20px;">
            <h1 style="color:#0f172a; text-align:center;">📡 Votre Veille IA Matinale</h1>
            <p style="text-align:center; color:#475569;">Voici votre synthèse personnalisée du {date_courte}.</p>
            {blocs_html}
        </div>
        """

        try:
            resend.Emails.send({
                "from": "Veille IA <onboarding@resend.dev>",
                "to": abonne["email"],
                "subject": f"📡 Votre Veille IA du {date_courte}",
                "html": html_final
            })
            print(f"✅ E-mail envoyé avec succès à {abonne['email']}")
        except Exception as e:
            print(f"❌ Erreur d'envoi Resend pour {abonne['email']} : {e}")

def main():
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not gemini_key:
        raise ValueError("La variable GEMINI_API_KEY est introuvable.")

    client = genai.Client(api_key=gemini_key)
    date_paris = datetime.now(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y à %H:%M")

    briefings = []
    for theme in THEMES:
        try:
            resultat = generer_briefing_theme(client, theme, date_paris)
            if resultat:
                briefings.append(resultat)
        except Exception as e:
            print(f"❌ Erreur sur le thème {theme['nom']} : {e}")

    if not briefings:
        print("⚠️ Aucun briefing généré, arrêt sans écraser les fichiers existants.")
        return

    # 1. Sauvegarde des briefings du jour
    with open("briefings.json", "w", encoding="utf-8") as f:
        json.dump(briefings, f, ensure_ascii=False, indent=2)
    print("💾 briefings.json mis à jour.")

    # 2. Archivage dans historique.json (conservation sur ~15 jours)
    historique = []
    if os.path.exists("historique.json"):
        try:
            with open("historique.json", "r", encoding="utf-8") as f:
                historique = json.load(f)
        except Exception:
            historique = []

    historique.extend(briefings)
    historique = historique[-45:]
    with open("historique.json", "w", encoding="utf-8") as f:
        json.dump(historique, f, ensure_ascii=False, indent=2)
    print("📚 historique.json mis à jour.")

    # 3. Expédition des newsletters quotidiennes
    envoyer_emails_quotidiens(briefings)

if __name__ == "__main__":
    main()