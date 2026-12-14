import streamlit as st
import json
import subprocess
import sys
import os

# Configuration de la page
st.set_page_config(page_title="Veille IA — À la carte", page_icon="📡", layout="wide")

st.title("📡 Veille IA — Votre briefing matinal à la carte")
st.caption("Sélectionnez vos thématiques dans le menu à gauche pour personnaliser votre flux.")

# Injection automatique des Secrets Streamlit dans l'environnement
if "GEMINI_API_KEY" in st.secrets:
    os.environ["GEMINI_API_KEY"] = st.secrets["GEMINI_API_KEY"]

# Barre latérale : gestion des abonnements "à la carte" & actualisation
with st.sidebar:
    st.header("⚙️ Vos thèmes à la carte")
    themes_disponibles = {
        "bourse": "📈 Bourse & Marchés",
        "tech_ia": "🤖 Tech & Intelligence Artificielle",
        "crypto": "🪙 Crypto & Web3"
    }

    themes_choisis = []
    for cle, label in themes_disponibles.items():
        if st.checkbox(label, value=True):
            themes_choisis.append(cle)

    st.divider()
    if st.button("🔄 Actualiser les veilles maintenant", use_container_width=True):
        with st.spinner("Analyse des actualités en cours (environ 15s)..."):
            resultat = subprocess.run(
                [sys.executable, "moteur_veille.py"],
                capture_output=True,
                text=True
            )
        if resultat.returncode != 0:
            st.error(f"Erreur lors de la mise à jour :\n{resultat.stderr}")
        else:
            st.rerun()

# Lecture du fichier briefings.json
if not os.path.exists("briefings.json"):
    st.warning("Aucun briefing généré pour le moment. Clique sur 'Actualiser les veilles' à gauche.")
    st.stop()

with open("briefings.json", "r", encoding="utf-8") as f:
    briefings = json.load(f)

# Filtrage selon les choix de l'utilisateur
briefings_filtres = [b for b in briefings if b.get("theme_id") in themes_choisis]

if not briefings_filtres:
    st.info("Coche au moins un thème dans le menu à gauche pour afficher tes briefings.")
else:
    for b in briefings_filtres:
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

            st.warning(f"👀 **À surveiller :** {b['a_surveiller']}")

            # Préparation du texte exportable en Markdown
            points_texte = "\n".join([f"- {p}" for p in b["points_cles"]])
            contenu_export = (
                f"# {b['theme_nom']} — {b['titre_du_jour']}\n"
                f"Date : {b['date']} | Sources analysées : {b['nb_sources']}\n\n"
                f"**Tendance :** {b['humeur_marche']}\n\n"
                f"## Points clés à retenir\n{points_texte}\n\n"
                f"**À surveiller :** {b['a_surveiller']}\n"
            )

            st.download_button(
                label="📥 Télécharger ce briefing (.md)",
                data=contenu_export,
                file_name=f"briefing_{b['theme_id']}_{b['date'].replace('/', '-')}.md",
                mime="text/markdown",
                key=f"dl_{b['theme_id']}"
            )