import os
import re
import json
import math
import asyncio
import tempfile
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from google import genai
from google.genai import types
from pydantic import BaseModel

class SceneVisuelle(BaseModel):
    narration: str
    titre_court: str
    chiffre_cle: str
    type_visuel: str

class PlanVideoComplet(BaseModel):
    titre_couverture: str
    description_post: str
    hashtags: str
    scenes: list[SceneVisuelle]

PALETTES = {
    "sante": {"bg1": (8, 42, 46), "bg2": (3, 14, 18), "acc": (16, 185, 129), "acc2": (56, 189, 248), "nom": "SANTÉ & BIOTECH"},
    "consommation": {"bg1": (44, 32, 20), "bg2": (12, 9, 6), "acc": (234, 179, 8), "acc2": (253, 224, 71), "nom": "LUXE & CONSO"},
    "tech_innovation": {"bg1": (24, 22, 62), "bg2": (7, 7, 22), "acc": (168, 85, 247), "acc2": (34, 211, 238), "nom": "TECH & IA"},
    "crypto": {"bg1": (46, 26, 12), "bg2": (12, 7, 4), "acc": (249, 115, 22), "acc2": (250, 204, 21), "nom": "CRYPTO & WEB3"},
    "energie": {"bg1": (14, 44, 28), "bg2": (5, 15, 10), "acc": (250, 204, 21), "acc2": (52, 211, 153), "nom": "ÉNERGIE & CLIMAT"},
    "immobilier": {"bg1": (36, 30, 24), "bg2": (11, 10, 8), "acc": (245, 158, 11), "acc2": (226, 232, 240), "nom": "IMMOBILIER"},
    "geopolitique": {"bg1": (48, 16, 26), "bg2": (14, 5, 9), "acc": (244, 63, 94), "acc2": (96, 165, 250), "nom": "GÉOPOLITIQUE"},
    "bourse": {"bg1": (14, 34, 52), "bg2": (5, 11, 18), "acc": (34, 197, 94), "acc2": (56, 189, 248), "nom": "BOURSE & MARCHÉS"},
    "economie": {"bg1": (18, 32, 54), "bg2": (6, 11, 20), "acc": (59, 130, 246), "acc2": (250, 204, 21), "nom": "ÉCONOMIE"},
    "industrie": {"bg1": (42, 26, 18), "bg2": (12, 8, 6), "acc": (249, 115, 22), "acc2": (148, 163, 184), "nom": "INDUSTRIE"}
}

def _appeler_gemini_auto(client, prompt: str, schema):
    detectes = []
    try:
        for m in client.models.list():
            nom = getattr(m, "name", "").replace("models/", "")
            methodes = getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None) or []
            if "gemini" in nom.lower() and "flash" in nom.lower() and "image" not in nom.lower() and "audio" not in nom.lower():
                if not methodes or "generateContent" in methodes:
                    detectes.append(nom)
    except Exception:
        pass
    detectes.sort(reverse=True)
    candidats = list(dict.fromkeys(detectes + ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"]))
    derniere_err = None
    for mod in candidats:
        try:
            resp = client.models.generate_content(
                model=mod,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.35
                )
            )
            if resp.text:
                return resp.text
        except Exception as e:
            derniere_err = e
    raise derniere_err

def _generer_scenario_4_scenes(briefing: dict, pal: dict) -> dict:
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    resume = briefing.get("humeur_marche") or briefing.get("synthese_executive", "")
    faits = briefing.get("points_cles") or briefing.get("signaux_operationnels", [])

    prompt = (
        f"Tu es journaliste vidéo vertical ({pal['nom']}). Découpe cette actualité en EXACTEMENT 4 scènes courtes (100 à 120 mots max au total) :\n"
        "- Scène 1 : Accroche immédiate.\n"
        "- Scène 2 : Le chiffre clé et la cause.\n"
        "- Scène 3 : L'impact concret.\n"
        "- Scène 4 : Ce qu'il faut surveiller demain + rendez-vous à 7h sur Briefing Matinal.\n\n"
        "Règles :\n"
        "- 'narration' : français oral fluide, naturel, phrases courtes.\n"
        "- 'titre_court' : 2 à 3 mots en MAJUSCULES résumant la scène.\n"
        "- 'chiffre_cle' : le chiffre ou mot fort de la scène (8 caractères MAX, ex: '-1,1 %', '7 000 PTS', 'ALERTE', 'DEMAIN').\n"
        "- 'type_visuel' : OBLIGATOIREMENT 4 valeurs différentes parmi : 'courbe_baisse', 'barres', 'jauge', 'radar'.\n\n"
        f"Titre : {briefing.get('titre_du_jour', '')}\n"
        f"Synthèse : {resume}\n"
        f"Faits : {' '.join(faits)}"
    )
    return json.loads(_appeler_gemini_auto(client, prompt, PlanVideoComplet))

async def _tts_scene(texte: str, chemin_mp3: str, voix: str) -> list[dict]:
    import edge_tts
    communicate = edge_tts.Communicate(texte, voice=voix, rate="+3%")
    timings = []
    with open(chemin_mp3, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                t0 = chunk["offset"] / 10_000_000.0
                dur = max(0.08, chunk["duration"] / 10_000_000.0)
                mot = chunk["text"].strip()
                if mot:
                    timings.append({"mot": mot, "debut": t0, "fin": t0 + dur})
    return timings

async def _tts_parallele(taches: list[tuple[str, str]], voix: str):
    return await asyncio.gather(*[_tts_scene(t, p, voix) for t, p in taches])

def _charger_polices():
    for fp in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"]:
        if os.path.exists(fp):
            return (
                ImageFont.truetype(fp, 28),   # badge
                ImageFont.truetype(fp, 48),   # titre scene
                ImageFont.truetype(fp, 96),   # chiffre geant
                ImageFont.truetype(fp, 66),   # sous-titres
            )
    d = ImageFont.load_default()
    return (d, d, d, d)

def _creer_fond_scene(W: int, H: int, pal: dict, idx_scene: int) -> Image.Image:
    y, x = np.ogrid[:H, :W]
    cx = W * (0.35 + 0.1 * idx_scene)
    cy = H * 0.42
    dist = np.clip(np.sqrt(((x - cx) / (W * 0.8)) ** 2 + ((y - cy) / (H * 0.65)) ** 2), 0.0, 1.0)[..., None]
    c1 = np.array(pal["bg1"], dtype=np.float32)
    c2 = np.array(pal["bg2"], dtype=np.float32)
    acc = np.array(pal["acc"], dtype=np.float32)
    halo = np.exp(-(((x - cx) / 280.0) ** 2 + ((y - cy) / 250.0) ** 2) * 1.4)[..., None]
    arr = np.clip(c1 * (1.0 - dist) + c2 * dist + acc * 0.22 * halo, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(img)
    # Grille architecturale subtile
    for gx in range(60, W, 120):
        draw.line([(gx, 180), (gx, 820)], fill=(255, 255, 255, 18), width=1)
    for gy in range(200, 820, 120):
        draw.line([(40, gy), (W - 40, gy)], fill=(255, 255, 255, 18), width=1)
    return img

def _dessiner_visuel_scene(draw, pal: dict, sc: dict, prog: float, t_abs: float):
    W = 720
    cx, cy = W // 2, 500
    acc = pal["acc"]
    acc2 = pal["acc2"]
    vis = (sc.get("type_visuel") or "barres").lower()

    if "courbe" in vis:
        pts = [(110, 360), (240, 430), (360, 410), (490, 560), (610, 640)]
        nb = max(2, int(len(pts) * min(1.0, prog * 1.6)))
        draw.line(pts[:nb], fill=(244, 63, 94), width=14, joint="curve")
        px, py = pts[:nb][-1]
        draw.ellipse([px - 20, py - 20, px + 20, py + 20], fill=(255, 255, 255), outline=(244, 63, 94), width=6)
    elif "jauge" in vis:
        R = 175
        draw.ellipse([cx - R, cy - R, cx + R, cy + R], outline=(40, 52, 72), width=26)
        ang = -90 + int(270 * min(1.0, prog * 1.5))
        draw.arc([cx - R, cy - R, cx + R, cy + R], start=-90, end=ang, fill=acc, width=26)
    elif "radar" in vis:
        for r in [80, 145, 210]:
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=acc2, width=3)
        ang = t_abs * 3.2
        draw.line([(cx, cy), (int(cx + 210 * math.cos(ang)), int(cy + 210 * math.sin(ang)))], fill=acc, width=7)
    else:
        vals = [0.45, 0.72, 0.55, 0.95]
        for i, v in enumerate(vals):
            bx = 165 + i * 130
            h = int(280 * v * min(1.0, prog * 1.8))
            draw.rounded_rectangle([bx - 36, 680 - max(16, h), bx + 36, 680], radius=14, fill=acc if i == 3 else acc2)

def produire_video_express_hd(briefing: dict, cle_theme: str, voix: str = "fr-FR-VivienneMultilingualNeural") -> dict:
    import imageio_ffmpeg
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    pal = PALETTES.get(cle_theme, PALETTES["economie"])
    plan = _generer_scenario_4_scenes(briefing, pal)
    scenes = plan.get("scenes", [])[:4]
    fonts = _charger_polices()
    f_badge, f_titre, f_chiffre, f_sub = fonts
    W, H = 720, 1280

    with tempfile.TemporaryDirectory() as tmpdir:
        taches_aud = [(sc.get("narration", ""), os.path.join(tmpdir, f"a_{i}.mp3")) for i, sc in enumerate(scenes)]
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            timings_all = loop.run_until_complete(_tts_parallele(taches_aud, voix))
        finally:
            loop.close()

        from moviepy.editor import AudioFileClip
        fps = 12
        frame_idx = 0
        duree_totale = 0.0
        clips_aud_ffmpeg = []

        for s_idx, sc in enumerate(scenes):
            aud_path = taches_aud[s_idx][1]
            ca = AudioFileClip(aud_path)
            dur = max(2.2, ca.duration + 0.1)
            ca.close()
            duree_totale += dur
            clips_aud_ffmpeg.append(aud_path)

            fond = _creer_fond_scene(W, H, pal, s_idx)
            timings = timings_all[s_idx]
            mots_fallback = sc.get("narration", "").split()
            nb_frames = int(dur * fps)

            # Regroupement sous-titres par 3 mots
            groupes = []
            for k in range(0, len(timings), 3):
                groupes.append(timings[k:k + 3])

            for f_i in range(nb_frames):
                t_loc = f_i / fps
                prog = t_loc / dur
                img = fond.copy()
                draw = ImageDraw.Draw(img)

                # Badge thème en haut
                badge = f"{pal['nom']} • {s_idx + 1}/4"
                draw.rounded_rectangle([160, 58, 560, 108], radius=24, fill=(10, 15, 25), outline=pal["acc"], width=3)
                draw.text((W // 2, 83), badge, font=f_badge, fill=pal["acc"], anchor="mm")

                # Titre scène
                titre = sc.get("titre_court", "").upper()[:24]
                draw.text((W // 2, 165), titre, font=f_titre, fill=(255, 255, 255), stroke_width=5, stroke_fill=(0, 0, 0), anchor="mm")

                # Cadre central + graphique animé
                draw.rounded_rectangle([44, 225, W - 44, 775], radius=28, fill=(10, 14, 24), outline=pal["acc2"], width=3)
                _dessiner_visuel_scene(draw, pal, sc, prog, duree_totale - dur + t_loc)

                # Chiffre clé géant
                ch = sc.get("chiffre_cle", "").upper()[:10]
                if ch:
                    draw.text((W // 2, 500), ch, font=f_chiffre, fill=pal["acc"], stroke_width=7, stroke_fill=(0, 0, 0), anchor="mm")

                # Sous-titres géants garantis visibles
                chunk_mots = []
                actif_idx = 0
                if groupes:
                    grp_cur = groupes[-1]
                    for g in groupes:
                        if t_loc <= g[-1]["fin"] + 0.12:
                            grp_cur = g
                            break
                    chunk_mots = [x["mot"].upper() for x in grp_cur]
                    for idx_g, x in enumerate(grp_cur):
                        if t_loc >= x["debut"]:
                            actif_idx = idx_g
                elif mots_fallback:
                    pos_m = min(len(mots_fallback) - 1, int(prog * len(mots_fallback)))
                    g_i = pos_m // 3
                    chunk_mots = [m.upper() for m in mots_fallback[g_i * 3 : (g_i + 1) * 3]]
                    actif_idx = pos_m % 3

                if chunk_mots:
                    draw.rounded_rectangle([36, 860, W - 36, 1080], radius=26, fill=(8, 12, 22), outline=pal["acc"], width=4)
                    ligne_txt = " ".join(chunk_mots)
                    # Découpe sur 2 lignes si > 14 caractères
                    if len(ligne_txt) > 14 and len(chunk_mots) >= 2:
                        lignes = [" ".join(chunk_mots[:2]), " ".join(chunk_mots[2:])]
                    else:
                        lignes = [ligne_txt]

                    y_start = 970 if len(lignes) == 1 else 930
                    for li, l_str in enumerate(lignes):
                        draw.text(
                            (W // 2, y_start + li * 82),
                            l_str,
                            font=f_sub,
                            fill=pal["acc"] if li == 0 else (255, 255, 255),
                            stroke_width=5,
                            stroke_fill=(0, 0, 0),
                            anchor="mm"
                        )

                img.save(os.path.join(tmpdir, f"f_{frame_idx:05d}.jpg"), quality=88)
                frame_idx += 1

        # Concaténation audio FFmpeg
        list_aud = os.path.join(tmpdir, "aud.txt")
        with open(list_aud, "w", encoding="utf-8") as fa:
            for ap in clips_aud_ffmpeg:
                fa.write(f"file '{ap.replace(chr(92), '/')}'\n")
        full_aud = os.path.join(tmpdir, "full.mp3")
        subprocess.run([ffmpeg_exe, "-y", "-f", "concat", "-safe", "0", "-i", list_aud, "-c", "copy", full_aud],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        # Encodage vidéo ultra-rapide FFmpeg
        out_mp4 = os.path.join(tmpdir, "out.mp4")
        subprocess.run([
            ffmpeg_exe, "-y",
            "-framerate", str(fps),
            "-i", os.path.join(tmpdir, "f_%05d.jpg"),
            "-i", full_aud,
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-shortest", out_mp4
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        with open(out_mp4, "rb") as f_bin:
            mp4_bytes = f_bin.read()

    return {
        "mp4_bytes": mp4_bytes,
        "duree": round(duree_totale, 1),
        "script_data": plan
    }
