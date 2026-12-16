import os
import json
import asyncio
import tempfile
import subprocess
import urllib.parse
import requests
from concurrent.futures import ThreadPoolExecutor
from google import genai
from google.genai import types
from pydantic import BaseModel

class SceneVisuelle(BaseModel):
    narration: str
    prompt_image_en: str
    titre_court: str

class PlanVideoComplet(BaseModel):
    titre_couverture: str
    description_post: str
    hashtags: str
    scenes: list[SceneVisuelle]

DIRECTIONS_VISUELLES = {
    "sante": "editorial medical 3D illustration, clean futuristic biotech laboratory, emerald green and crisp white lighting, cinema 4D octane render, vertical 9:16, no text",
    "consommation": "luxury editorial 3D still life, haute couture gold and black marble aesthetic, dramatic studio rim lighting, architectural digest style, vertical 9:16, no text",
    "tech_innovation": "futuristic AI microchip and glowing neural light waves, deep indigo and electric cyan, sleek dark mode 3D render, vertical 9:16, no text",
    "crypto": "sleek metallic golden digital vault and luminous blockchain nodes, dark obsidian background, volumetric lighting, vertical 9:16, no text",
    "energie": "clean renewable energy turbines and glowing golden power grid at dusk, cinematic 3D editorial art, vertical 9:16, no text",
    "immobilier": "modern architectural glass and stone building miniature isometric 3D render, warm amber sunset light, vertical 9:16, no text",
    "geopolitique": "dramatic illuminated 3D world globe with glowing trade routes, dark navy and crimson editorial news aesthetic, vertical 9:16, no text",
    "bourse": "sleek dark financial trading floor hologram with glowing emerald upward light beams, cinematic 3D render, vertical 9:16, no text",
    "economie": "minimalist 3D architectural columns and glowing golden coins balance, institutional dark slate background, vertical 9:16, no text",
    "industrie": "high-tech automated robotics assembly line with warm orange sparks, dramatic industrial 3D render, vertical 9:16, no text"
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
                    temperature=0.4
                )
            )
            if resp.text:
                return resp.text
        except Exception as e:
            derniere_err = e
            continue
    raise derniere_err

def _generer_scenario_4_scenes(briefing: dict, cle_theme: str) -> dict:
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    style_visuel = DIRECTIONS_VISUELLES.get(cle_theme, DIRECTIONS_VISUELLES["economie"])
    resume = briefing.get("humeur_marche") or briefing.get("synthese_executive", "")
    faits = briefing.get("points_cles") or briefing.get("signaux_operationnels", [])

    prompt = (
        "Tu es réalisateur de vidéos d'actualité virales (format vertical 9:16, 35 à 45 secondes max).\n"
        "Découpe cette actualité en EXACTEMENT 4 scènes percutantes (95 à 115 mots au total) :\n"
        "- Scène 1 : Hook choc immédiat (1 phrase courte qui capte l'attention).\n"
        "- Scène 2 : Le chiffre clé et la mécanique précise.\n"
        "- Scène 3 : L'impact concret pour les entreprises ou les particuliers.\n"
        "- Scène 4 : Ce qu'il faut surveiller demain + rendez-vous à 7h sur Briefing Matinal.\n\n"
        "Règles strictes :\n"
        "1. 'narration' : français oral ultra-naturel, fluide, rythmé, avec de vraies virgules et points.\n"
        "2. 'prompt_image_en' : description en ANGLAIS d'une illustration éditoriale 3D spectaculaire illustrant précisément la scène, SANS AUCUN TEXTE NI LETTRE dans l'image, dans le style : "
        f"'{style_visuel}'.\n"
        "3. 'titre_court' : 2 à 3 mots en MAJUSCULES résumant la scène.\n\n"
        f"Titre : {briefing.get('titre_du_jour', '')}\n"
        f"Synthèse : {resume}\n"
        f"Points clés : {' '.join(faits)}\n"
        f"Analyse : {briefing.get('analyse_approfondie', '')}"
    )

    texte_json = _appeler_gemini_auto(client, prompt, PlanVideoComplet)
    return json.loads(texte_json)

def _telecharger_illustration_ia(args: tuple) -> str:
    idx, prompt_en, chemin_jpg = args
    prompt_propre = f"{prompt_en}, vertical 9:16 aspect ratio, ultra detailed, no text, no watermark, no letters"
    url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt_propre)}?width=720&height=1280&nologo=true&seed={100 + idx}"
    try:
        r = requests.get(url, timeout=12)
        if r.status_code == 200 and len(r.content) > 5000:
            with open(chemin_jpg, "wb") as f:
                f.write(r.content)
            return chemin_jpg
    except Exception:
        pass

    from PIL import Image
    import numpy as np
    arr = np.zeros((1280, 720, 3), dtype=np.uint8)
    arr[:, :, 0] = 14
    arr[:, :, 1] = 20
    arr[:, :, 2] = 35
    Image.fromarray(arr).save(chemin_jpg, quality=90)
    return chemin_jpg

async def _tts_scene_avec_timings(texte: str, chemin_mp3: str, voix: str) -> list[dict]:
    import edge_tts
    communicate = edge_tts.Communicate(texte, voice=voix, rate="+4%")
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

async def _generer_tous_audios(taches: list[tuple[str, str]], voix: str):
    return await asyncio.gather(*[_tts_scene_avec_timings(t, p, voix) for t, p in taches])

def _formater_temps_ass(sec: float) -> str:
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"

def _generer_fichier_sous_titres_ass(blocs_scenes: list[dict], chemin_ass: str):
    entete = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
WrapStyle: 1

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Kara,DejaVu Sans,64,&H00FFFFFF,&H0000D7FF,&H00000000,&H99000000,-1,0,0,0,100,100,0,0,1,5,2,2,45,45,190,1
Style: Titre,DejaVu Sans,42,&H0000D7FF,&H00FFFFFF,&H00000000,&HAA000000,-1,0,0,0,100,100,0,0,3,3,0,8,40,40,75,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lignes = [entete]
    for bloc in blocs_scenes:
        t_start = bloc["debut_global"]
        t_end = bloc["fin_global"]
        titre = bloc["titre_court"].upper()
        if titre:
            lignes.append(
                f"Dialogue: 1,{_formater_temps_ass(t_start)},{_formater_temps_ass(t_end)},Titre,,0,0,0,,{titre}\n"
            )

        timings = bloc["timings"]
        if not timings:
            continue

        for i in range(0, len(timings), 3):
            groupe = timings[i:i + 3]
            g_debut = t_start + groupe[0]["debut"]
            g_fin = t_start + (timings[i + 3]["debut"] if i + 3 < len(timings) else groupe[-1]["fin"] + 0.15)
            g_fin = min(t_end, max(g_debut + 0.25, g_fin))

            morceaux = []
            for m_item in groupe:
                cs = max(8, int((m_item["fin"] - m_item["debut"]) * 100))
                mot_clean = m_item["mot"].upper().replace("{", "").replace("}", "")
                morceaux.append(f"{{\\k{cs}}}{mot_clean}")
            texte_kara = " ".join(morceaux)
            lignes.append(
                f"Dialogue: 0,{_formater_temps_ass(g_debut)},{_formater_temps_ass(g_fin)},Kara,,0,0,0,,{texte_kara}\n"
            )

    with open(chemin_ass, "w", encoding="utf-8") as f:
        f.writelines(lignes)

def produire_video_express_hd(briefing: dict, cle_theme: str, voix: str = "fr-FR-VivienneMultilingualNeural") -> dict:
    import imageio_ffmpeg
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    plan = _generer_scenario_4_scenes(briefing, cle_theme)
    scenes = plan.get("scenes", [])[:4]
    if not scenes:
        raise ValueError("Impossible de structurer les scènes vidéo.")

    with tempfile.TemporaryDirectory() as tmpdir:
        taches_img = []
        taches_aud = []
        for idx, sc in enumerate(scenes):
            img_path = os.path.join(tmpdir, f"img_{idx}.jpg")
            aud_path = os.path.join(tmpdir, f"aud_{idx}.mp3")
            taches_img.append((idx, sc.get("prompt_image_en", ""), img_path))
            taches_aud.append((sc.get("narration", ""), aud_path))

        with ThreadPoolExecutor(max_workers=4) as pool:
            futur_images = list(pool.map(_telecharger_illustration_ia, taches_img))

        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            liste_timings = loop.run_until_complete(_generer_tous_audios(taches_aud, voix))
        finally:
            loop.close()

        from moviepy.editor import AudioFileClip
        blocs = []
        t_cur = 0.0
        for idx, sc in enumerate(scenes):
            aud_p = taches_aud[idx][1]
            clip_a = AudioFileClip(aud_p)
            dur = round(clip_a.duration + 0.12, 2)
            clip_a.close()
            blocs.append({
                "img": futur_images[idx],
                "aud": aud_p,
                "duree": dur,
                "debut_global": t_cur,
                "fin_global": t_cur + dur,
                "timings": liste_timings[idx],
                "titre_court": sc.get("titre_court", "")
            })
            t_cur += dur

        chemin_ass = os.path.join(tmpdir, "subs.ass")
        _generer_fichier_sous_titres_ass(blocs, chemin_ass)

        segments_mp4 = []
        for idx, b in enumerate(blocs):
            seg_out = os.path.join(tmpdir, f"seg_{idx}.mp4")
            nb_frames = max(24, int(b["duree"] * 24))
            vf_zoom = (
                f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"zoompan=z='min(zoom+0.0012,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={nb_frames}:s=720x1280:fps=24"
            )
            cmd_seg = [
                ffmpeg_exe, "-y",
                "-loop", "1", "-i", b["img"],
                "-i", b["aud"],
                "-vf", vf_zoom,
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k",
                "-shortest", seg_out
            ]
            subprocess.run(cmd_seg, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            segments_mp4.append(seg_out)

        liste_txt = os.path.join(tmpdir, "concat.txt")
        with open(liste_txt, "w", encoding="utf-8") as f_list:
            for seg in segments_mp4:
                f_list.write(f"file '{seg.replace(chr(92), '/')}'\n")

        video_brute = os.path.join(tmpdir, "raw.mp4")
        subprocess.run(
            [ffmpeg_exe, "-y", "-f", "concat", "-safe", "0", "-i", liste_txt, "-c", "copy", video_brute],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
        )

        video_finale = os.path.join(tmpdir, "final.mp4")
        ass_escaped = chemin_ass.replace("\\", "/").replace(":", "\\:")
        subprocess.run(
            [
                ffmpeg_exe, "-y", "-i", video_brute,
                "-vf", f"ass='{ass_escaped}'",
                "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "copy",
                video_finale
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
        )

        with open(video_finale, "rb") as f_out:
            mp4_bytes = f_out.read()

    return {
        "mp4_bytes": mp4_bytes,
        "duree": round(t_cur, 1),
        "script_data": plan
    }
