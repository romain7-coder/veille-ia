import os
import re
import json
import time
import socket
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from zoneinfo import ZoneInfo
import feedparser
from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel
import resend

# Empêche tout blocage réseau prolongé sur les flux RSS
socket.setdefaulttimeout(10)
load_dotenv()

class BriefingSchema(BaseModel):
    titre_du_jour: str
    humeur_marche: str
    points_cles: list[str]
    analyse_approfondie: str
    a_surveiller: str

class BarometreSchema(BaseModel):
    tendance_marches: str
    detail_marches: str
    fait_geopolitique: str
    detail_geopolitique: str
    secteur_mouvement: str
    detail_secteur: str
    agenda_jour: str
    detail_agenda: str

THEMES = [
    {
        "id": "bourse",
        "nom": "📈 Bourse & Marchés",
        "url_rss": "https://news.google.com/rss/search?q=bourse+march%C3%A9s+financiers+CAC40+Wall+Street&hl=fr&gl=FR&ceid=FR:fr"
    },
    {
        "id": "tech_innovation",
        "nom": "💻 Tech & Innovation",
        "url_rss": "https://news.google.com/rss/search?q=technologie+innovation+startup+num%C3%A9rique+Google+Apple&hl=fr&gl=FR&ceid=FR:fr"
    },
    {
        "id": "crypto",
        "nom": "🪙 Crypto & Actifs numériques",
        "url_rss": "https://news.google.com/rss/search?q=cryptomonnaie+bitcoin+ethereum+blockchain&hl=fr&gl=FR&ceid=FR:fr"
    },
    {
        "id": "geopolitique",
        "nom": "🌍 Géopolitique & International",
        "url_rss": "https://news.google.com/rss/search?q=g%C3%A9opolitique+diplomatie+relations+internationales+Union+Europ%C3%A9enne&hl=fr&gl=FR&ceid=FR:fr"
    },
    {
        "id": "economie",
        "nom": "🏦 Économie & Macroéconomie",
        "url_rss": "https://news.google.com/rss/search?q=%C3%A9conomie+inflation+taux+BCE+croissance+PIB&hl=fr&gl=FR&ceid=FR:fr"
    },
    {
        "id": "immobilier",
        "nom": "🏢 Immobilier & Patrimoine",
        "url_rss": "https://news.google.com/rss/search?q=immobilier+cr%C3%A9dit+logement+investissement+patrimoine&hl=fr&gl=FR&ceid=FR:fr"
    },
    {
        "id": "energie",
        "nom": "⚡ Énergie & Transition",
        "url_rss": "https://news.google.com/rss/search?q=%C3%A9nergie+nucl%C3%A9aire+renouvelable+p%C3%A9trole+%C3%A9lectricit%C3%A9&hl=fr&gl=FR&ceid=FR:fr"
    },
    {
        "id": "sante",
        "nom": "🏥 Santé & Sciences",
        "url_rss": "https://news.google.com/rss/search?q=sant%C3%A9+biotech+m%C3%A9decine+recherche+scientifique+pharmacie&hl=fr&gl=FR&ceid=FR:fr"
    },
    {
        "id": "industrie",
        "nom": "🏭 Industrie, Auto & Défense",
        "url_rss": "https://news.google.com/rss/search?q=industrie+automobile+a%C3%A9ronautique+d%C3%A9fense+usine&hl=fr&gl=FR&ceid=FR:fr"
    },
    {
        "id": "consommation",
        "nom": "🛍️ Consommation, Luxe & Retail",
        "url_rss": "https://news.google.com/rss/search?q=luxe+distribution+commerce+consommation+LVMH&hl=fr&gl=FR&ceid=FR:fr"
    }
]

def nettoyer_espacement(texte: str) -> str:
    if not texte:
        return ""
    return re.sub(r'(?<=[a-zà-ÿ0-9])(?=[A-ZÀ-Ý])', ' ', texte)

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

def generer_briefing_rss(client, theme_id: str, theme_nom: str, url_rss: str, date_paris: str) -> dict | None:
    print(f"Rédaction : {theme_nom}...")
    flux = feedparser.parse(url_rss)
    articles = flux.entries[:12]

    if not articles:
        return None

    contexte_articles = "\n".join(
        [f"- {a.title} ({a.get('published', '')})" for a in articles]
    )
    sources_liste = [
        {"titre": a.title, "lien": a.link} for a in articles if hasattr(a, "link")
    ]

    prompt = (
        f"Tu es rédacteur en chef d'une lettre d'information économique et stratégique. "
        f"Synthétise de manière factuelle, neutre et journalistique ces actualités récentes sur le thème '{theme_nom}' en français avec une typographie normale (espaces entre tous les mots) :\n"
        f"- 'humeur_marche' : 2 phrases claires résumant la dynamique générale.\n"
        f"- 'points_cles' : liste de 4 à 5 points détaillés (2 à 3 phrases complètes par point avec contexte, faits précis et chiffres).\n"
        f"- 'analyse_approfondie' : un décryptage de 3 paragraphes (180 à 250 mots) expliquant les enjeux de fond et les conséquences à moyen terme.\n"
        f"- 'a_surveiller' : 2 phrases précises sur les prochains événements clés.\n\n"
        f"Sources brutes :\n{contexte_articles}"
    )

    reponse = appeler_modele_securise(client, prompt, schema=BriefingSchema)
    donnees = json.loads(reponse.text)

    return {
        "theme_id": theme_id,
        "theme_nom": theme_nom,
        "date": date_paris,
        "nb_sources": len(articles),
        "sources": sources_liste,
        **donnees
    }

def generer_barometre_jour(client, briefings: list[dict], date_paris: str) -> dict | None:
    if not briefings:
        return None

    resume_global = "\n".join(
        [f"- {b['theme_nom']} : {b['titre_du_jour']} ({b['humeur_marche']})" for b in briefings]
    )
    prompt = (
        "À partir de ces synthèses matinales, extrais 4 indicateurs ultra-concis pour un tableau de bord exécutif en français :\n"
        "- 'tendance_marches' (max 3 mots, ex: 'Prudence sur les taux') et 'detail_marches' (1 phrase courte max 12 mots)\n"
        "- 'fait_geopolitique' (max 3 mots) et 'detail_geopolitique' (1 phrase courte max 12 mots)\n"
        "- 'secteur_mouvement' (max 3 mots, ex: 'Énergie & Tech') et 'detail_secteur' (1 phrase courte max 12 mots)\n"
        "- 'agenda_jour' (max 3 mots, ex: 'Décision BCE') et 'detail_agenda' (1 phrase courte max 12 mots)\n\n"
        f"Synthèses :\n{resume_global}"
    )
    try:
        reponse = appeler_modele_securise(client, prompt, schema=BarometreSchema)
        data = json.loads(reponse.text)
        return {"date": date_paris, **data}
    except Exception as e:
        print(f"Erreur baromètre : {e}")
        return None

def construire_bloc_html(b: dict) -> str:
    points_li = "".join(
        [f"<li style='margin-bottom:10px; line-height:1.6;'>{nettoyer_espacement(p)}</li>" for p in b["points_cles"]]
    )
    analyse_html = nettoyer_espacement(b.get("analyse_approfondie", "")).replace("\n", "<br>")
    sources_html = ""
    for s in b.get("sources", [])[:6]:
        parties = s["titre"].rsplit(" - ", 1)
        titre_propre = parties[0]
        media = parties[1] if len(parties) > 1 else "Source"
        sources_html += (
            f"<li style='margin-bottom:6px;'>"
            f"<a href='{s['lien']}' style='color:#0f172a; text-decoration:underline; font-weight:500;'>{titre_propre}</a> "
            f"<span style='color:#64748b; font-size:11px;'>({media})</span>"
            f"</li>"
        )

    return f"""
    <div style="border:1px solid #e2e8f0; border-radius:8px; padding:24px; margin-bottom:24px; background:#ffffff;">
        <div style="font-size:12px; font-weight:700; color:#2563eb; text-transform:uppercase; letter-spacing:0.05em; margin-bottom:6px;">{b['theme_nom']}</div>
        <h2 style="margin:0 0 8px 0; color:#0f172a; font-size:20px; line-height:1.3;">{nettoyer_espacement(b['titre_du_jour'])}</h2>
        <p style="margin:0 0 16px 0; color:#64748b; font-size:13px;">{b['date']} • {b['nb_sources']} sources vérifiées</p>
        <div style="background:#f8fafc; border-left:3px solid #0f172a; padding:12px 16px; color:#1e293b; margin-bottom:16px; line-height:1.5;">
            <strong>En bref :</strong> {nettoyer_espacement(b['humeur_marche'])}
        </div>
        <ul style="padding-left:20px; color:#334155; margin-bottom:18px;">{points_li}</ul>
        <div style="background:#f8fafc; padding:14px 16px; border-radius:6px; margin:16px 0; color:#1e293b; line-height:1.6; font-size:14px;">
            <strong>Analyse approfondie</strong><br><br>{analyse_html}
        </div>
        <div style="background:#fffbeb; padding:12px 16px; border-radius:6px; color:#92400e; margin-top:14px; line-height:1.5; font-size:14px;">
            <strong>À surveiller :</strong> {nettoyer_espacement(b['a_surveiller'])}
        </div>
        <div style="margin-top:16px; padding-top:12px; border-top:1px solid #f1f5f9; font-size:12px;">
            <strong style="color:#475569;">Sources de référence :</strong>
            <ul style="padding-left:18px; margin-top:6px;">{sources_html}</ul>
        </div>
    </div>
    """

def envoyer_emails_quotidiens(client, briefings_du_jour: list[dict], date_paris: str):
    api_key = os.getenv("RESEND_API_KEY")
    if not api_key or not os.path.exists("abonnes.json"):
        return

    resend.api_key = api_key
    with open("abonnes.json", "r", encoding="utf-8") as f:
        abonnes = json.load(f)

    cache_mots_cles = {}

    for abonne in abonnes:
        blocs_abonne = [
            b for b in briefings_du_jour if b["theme_id"] in abonne.get("themes", [])
        ]

        profil_pro = abonne.get("profil_pro")
        if profil_pro and profil_pro.get("metier") and profil_pro.get("requete"):
            metier = profil_pro["metier"].strip()
            req = profil_pro["requete"].strip()
            cle_pro = f"pro_{metier.lower()}_{req.lower()}"
            if cle_pro not in cache_mots_cles:
                url_rss = f"https://news.google.com/rss/search?q={urllib.parse.quote(req)}&hl=fr&gl=FR&ceid=FR:fr"
                try:
                    flux = feedparser.parse(url_rss)
                    articles = flux.entries[:15]
                    if articles:
                        contexte = "\n".join([f"- {a.title} ({a.get('published', '')})" for a in articles])
                        sources_liste = [{"titre": a.title, "lien": a.link} for a in articles if hasattr(a, "link")]
                        prompt_pro = (
                            f"Tu es analyste senior spécialisé pour un professionnel exerçant le métier : '{metier}'. "
                            f"Analyse ces actualités récentes sur '{req}' en français avec un niveau de précision technique élevé et une typographie normale (espaces entre tous les mots).\n"
                            f"- 'humeur_marche' : 2 phrases techniques résumant le biais dominant ou la dynamique opérationnelle.\n"
                            f"- 'points_cles' : 5 signaux précis et chiffrés directement exploitables par un '{metier}'.\n"
                            f"- 'analyse_approfondie' : décryptage opérationnel de 3 paragraphes (200 à 260 mots) : catalyseurs, risques techniques/réglementaires et scénarios court terme.\n"
                            f"- 'a_surveiller' : 2 phrases listant les prochaines échéances critiques ou seuils décisifs.\n\n"
                            f"Sources :\n{contexte}"
                        )
                        rep = appeler_modele_securise(client, prompt_pro, schema=BriefingSchema)
                        data_pro = json.loads(rep.text)
                        cache_mots_cles[cle_pro] = {
                            "theme_id": "pro_metier",
                            "theme_nom": f"Veille Métier • {metier} ({req})",
                            "date": date_paris,
                            "nb_sources": len(articles),
                            "sources": sources_liste,
                            **data_pro
                        }
                    else:
                        cache_mots_cles[cle_pro] = None
                except Exception:
                    cache_mots_cles[cle_pro] = None

            if cache_mots_cles.get(cle_pro):
                blocs_abonne.insert(0, cache_mots_cles[cle_pro])

        for mot_cle in abonne.get("mots_cles", []):
            mc_clean = mot_cle.strip()
            if not mc_clean:
                continue
            mc_lower = mc_clean.lower()
            if mc_lower not in cache_mots_cles:
                url_rss = f"https://news.google.com/rss/search?q={urllib.parse.quote(mc_clean)}&hl=fr&gl=FR&ceid=FR:fr"
                try:
                    cache_mots_cles[mc_lower] = generer_briefing_rss(
                        client, f"custom_{mc_lower}", f"Dossier : {mc_clean}", url_rss, date_paris
                    )
                except Exception:
                    cache_mots_cles[mc_lower] = None

            if cache_mots_cles[mc_lower]:
                blocs_abonne.append(cache_mots_cles[mc_lower])

        if not blocs_abonne:
            continue

        blocs_html = "".join([construire_bloc_html(b) for b in blocs_abonne])
        date_courte = date_paris.split(" ")[0]
        html_final = f"""
        <div style="font-family:-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width:680px; margin:auto; background:#f1f5f9; padding:28px 16px;">
            <div style="text-align:center; margin-bottom:24px;">
                <h1 style="color:#0f172a; margin:0; font-size:24px; letter-spacing:-0.02em;">Briefing Matinal</h1>
                <p style="color:#64748b; margin:6px 0 0 0; font-size:14px;">Édition du {date_courte}</p>
            </div>
            {blocs_html}
        </div>
        """

        try:
            resend.Emails.send({
                "from": "Briefing Matinal <onboarding@resend.dev>",
                "to": abonne["email"],
                "subject": f"Briefing Matinal — Édition du {date_courte}",
                "html": html_final
            })
            print(f"Édition envoyée à {abonne['email']}")
        except Exception as e:
            print(f"Erreur d'envoi ({abonne['email']}) : {e}")

def main():
    debut = time.time()
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not gemini_key:
        raise ValueError("Clé API manquante.")

    client = genai.Client(api_key=gemini_key)
    date_paris = datetime.now(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y à %H:%M")

    # Traitement parallèle (5 rubriques simultanées) pour descendre sous 40 secondes
    resultats_par_id = {}
    with ThreadPoolExecutor(max_workers=5) as executor:
        futurs = {
            executor.submit(generer_briefing_rss, client, t["id"], t["nom"], t["url_rss"], date_paris): t
            for t in THEMES
        }
        for futur in as_completed(futurs):
            theme = futurs[futur]
            try:
                res = futur.result()
                if res:
                    resultats_par_id[theme["id"]] = res
            except Exception as e:
                print(f"Erreur sur {theme['nom']} : {e}")

    # Conserver l'ordre éditorial défini dans THEMES
    briefings = [resultats_par_id[t["id"]] for t in THEMES if t["id"] in resultats_par_id]

    if not briefings:
        return

    with open("briefings.json", "w", encoding="utf-8") as f:
        json.dump(briefings, f, ensure_ascii=False, indent=2)

    barometre = generer_barometre_jour(client, briefings, date_paris)
    if barometre:
        with open("barometre.json", "w", encoding="utf-8") as f:
            json.dump(barometre, f, ensure_ascii=False, indent=2)

    historique = []
    if os.path.exists("historique.json"):
        try:
            with open("historique.json", "r", encoding="utf-8") as f:
                historique = json.load(f)
        except Exception:
            historique = []

    historique.extend(briefings)
    historique = historique[-140:]
    with open("historique.json", "w", encoding="utf-8") as f:
        json.dump(historique, f, ensure_ascii=False, indent=2)

    envoyer_emails_quotidiens(client, briefings, date_paris)
    print(f"Édition générée en {round(time.time() - debut, 1)} secondes.")

if __name__ == "__main__":
    main()