import os
import json
import time
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
import feedparser
from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel
import resend

load_dotenv()

class BriefingSchema(BaseModel):
    titre_du_jour: str
    humeur_marche: str
    points_cles: list[str]
    analyse_approfondie: str
    a_surveiller: str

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

def appeler_gemini_securise(client, prompt: str):
    """Appelle Gemini avec tentatives automatiques et modèle de secours contre les erreurs 503."""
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

def generer_briefing_rss(client, theme_id: str, theme_nom: str, url_rss: str, date_paris: str) -> dict | None:
    """Analyse un flux RSS et produit un briefing détaillé avec sources cliquables."""
    print(f"🔎 Analyse : {theme_nom}...")
    flux = feedparser.parse(url_rss)
    articles = flux.entries[:12]

    if not articles:
        print(f"⚠️ Aucun article trouvé pour {theme_nom}")
        return None

    contexte_articles = "\n".join(
        [f"- {a.title} ({a.get('published', '')})" for a in articles]
    )
    sources_liste = [
        {"titre": a.title, "lien": a.link} for a in articles if hasattr(a, "link")
    ]

    prompt = (
        f"Tu es un analyste senior spécialisé en veille stratégique. "
        f"Synthétise ces actualités récentes sur le thème '{theme_nom}' en français.\n"
        f"Consignes de rédaction impératives :\n"
        f"- 'humeur_marche' : 2 phrases claires résumant la dynamique générale.\n"
        f"- 'points_cles' : liste de 4 à 5 points détaillés. Chaque point doit faire 2 à 3 phrases complètes avec du contexte, des faits précis et des chiffres (pas une simple phrase courte).\n"
        f"- 'analyse_approfondie' : un décryptage complet de 3 paragraphes (environ 180 à 250 mots) expliquant les enjeux de fond, les causes et les conséquences à moyen terme.\n"
        f"- 'a_surveiller' : 2 phrases précises sur les prochains événements ou signaux clés.\n\n"
        f"Actualités brutes :\n{contexte_articles}"
    )

    reponse = appeler_gemini_securise(client, prompt)
    donnees = json.loads(reponse.text)

    return {
        "theme_id": theme_id,
        "theme_nom": theme_nom,
        "date": date_paris,
        "nb_sources": len(articles),
        "sources": sources_liste,
        **donnees
    }

def construire_bloc_html(b: dict) -> str:
    """Formate un briefing en bloc HTML riche pour l'e-mail matinal."""
    points_li = "".join(
        [f"<li style='margin-bottom:10px; line-height:1.5;'>{p}</li>" for p in b["points_cles"]]
    )
    analyse_html = b.get("analyse_approfondie", "").replace("\n", "<br>")
    sources_html = "".join(
        [f"<li style='margin-bottom:4px;'><a href='{s['lien']}' style='color:#2563eb; text-decoration:none;'>{s['titre']}</a></li>" for s in b.get("sources", [])[:6]]
    )

    return f"""
    <div style="border:1px solid #e2e8f0; border-radius:10px; padding:20px; margin-bottom:24px; background:#ffffff;">
        <h2 style="margin:0 0 8px 0; color:#0f172a; font-size:19px;">{b['theme_nom']} — {b['titre_du_jour']}</h2>
        <p style="margin:0 0 14px 0; color:#64748b; font-size:13px;">🕒 {b['date']} • 📰 {b['nb_sources']} sources analysées</p>
        <div style="background:#eff6ff; padding:12px; border-radius:6px; color:#1e40af; margin-bottom:14px; line-height:1.5;">
            <strong>Tendance :</strong> {b['humeur_marche']}
        </div>
        <h3 style="font-size:15px; color:#0f172a; margin-bottom:8px;">📌 Points clés détaillés</h3>
        <ul style="padding-left:20px; color:#334155;">{points_li}</ul>
        <div style="background:#f8fafc; border-left:3px solid #3b82f6; padding:12px; margin:14px 0; color:#1e293b; line-height:1.6; font-size:14px;">
            <strong>📖 Analyse approfondie :</strong><br>{analyse_html}
        </div>
        <div style="background:#fefce8; padding:12px; border-radius:6px; color:#854d0e; margin-top:12px; line-height:1.5;">
            👀 <strong>À surveiller :</strong> {b['a_surveiller']}
        </div>
        <div style="margin-top:14px; padding-top:10px; border-top:1px solid #f1f5f9; font-size:12px;">
            <strong style="color:#475569;">📚 Principales sources :</strong>
            <ul style="padding-left:18px; margin-top:6px;">{sources_html}</ul>
        </div>
    </div>
    """

def envoyer_emails_quotidiens(client, briefings_du_jour: list[dict], date_paris: str):
    """Envoie les thèmes standards + les mots-clés personnalisés de chaque abonné."""
    api_key = os.getenv("RESEND_API_KEY")
    if not api_key or not os.path.exists("abonnes.json"):
        print("ℹ️ Clé Resend absente ou aucun abonné : envoi ignoré.")
        return

    resend.api_key = api_key
    with open("abonnes.json", "r", encoding="utf-8") as f:
        abonnes = json.load(f)

    cache_mots_cles = {}

    for abonne in abonnes:
        blocs_abonne = [
            b for b in briefings_du_jour if b["theme_id"] in abonne.get("themes", [])
        ]

        # Génération des veilles sur mesure enregistrées par l'abonné
        for mot_cle in abonne.get("mots_cles", []):
            mc_clean = mot_cle.strip()
            if not mc_clean:
                continue
            mc_lower = mc_clean.lower()
            if mc_lower not in cache_mots_cles:
                url_rss = f"https://news.google.com/rss/search?q={urllib.parse.quote(mc_clean)}&hl=fr&gl=FR&ceid=FR:fr"
                try:
                    cache_mots_cles[mc_lower] = generer_briefing_rss(
                        client, f"custom_{mc_lower}", f"🎯 Suivi : {mc_clean}", url_rss, date_paris
                    )
                except Exception as e:
                    print(f"⚠️ Erreur mot-clé '{mc_clean}' : {e}")
                    cache_mots_cles[mc_lower] = None

            if cache_mots_cles[mc_lower]:
                blocs_abonne.append(cache_mots_cles[mc_lower])

        if not blocs_abonne:
            continue

        blocs_html = "".join([construire_bloc_html(b) for b in blocs_abonne])
        date_courte = date_paris.split(" ")[0]
        html_final = f"""
        <div style="font-family:sans-serif; max-width:680px; margin:auto; background:#f8fafc; padding:20px;">
            <h1 style="color:#0f172a; text-align:center;">📡 Votre Veille IA Matinale</h1>
            <p style="text-align:center; color:#475569;">Votre synthèse approfondie du {date_courte}.</p>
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
            print(f"❌ Erreur d'envoi Resend ({abonne['email']}) : {e}")

def main():
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not gemini_key:
        raise ValueError("La variable GEMINI_API_KEY est introuvable.")

    client = genai.Client(api_key=gemini_key)
    date_paris = datetime.now(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y à %H:%M")

    briefings = []
    for theme in THEMES:
        try:
            resultat = generer_briefing_rss(client, theme["id"], theme["nom"], theme["url_rss"], date_paris)
            if resultat:
                briefings.append(resultat)
        except Exception as e:
            print(f"❌ Erreur sur le thème {theme['nom']} : {e}")

    if not briefings:
        print("⚠️ Aucun briefing généré, arrêt sans écraser les fichiers.")
        return

    with open("briefings.json", "w", encoding="utf-8") as f:
        json.dump(briefings, f, ensure_ascii=False, indent=2)
    print("💾 briefings.json mis à jour.")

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

    envoyer_emails_quotidiens(client, briefings, date_paris)

if __name__ == "__main__":
    main()