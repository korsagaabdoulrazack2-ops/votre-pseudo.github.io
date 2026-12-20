import os
import re
import sys
import html
import asyncio
import textwrap
import datetime
from io import BytesIO
import requests
import feedparser
import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageEnhance
from moviepy.editor import VideoClip, AudioFileClip, concatenate_videoclips
from composio import Composio
from composio.core.models._files import FileUploadable

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

IMAGES_SECOURS = [
    "https://upload" + ".wikimedia.org/wikipedia/commons/thumb/8/8e/Ouagadougou_Avenue_Kwame_Nkrumah.jpg/1280px-Ouagadougou_Avenue_Kwame_Nkrumah.jpg",
    "https://upload" + ".wikimedia.org/wikipedia/commons/thumb/3/31/Monument_des_H%C3%A9ros_Nationaux_%28Ouagadougou%29.jpg/1280px-Monument_des_H%C3%A9ros_Nationaux_%28Ouagadougou%29.jpg",
    "https://upload" + ".wikimedia.org/wikipedia/commons/thumb/2/29/Place_des_Nations_Unies_Ouagadougou.jpg/1280px-Place_des_Nations_Unies_Ouagadougou.jpg",
]

def nettoyer_texte(texte):
    sans_balises = re.sub(r"<[^>]+>", " ", texte or "")
    propre = html.unescape(sans_balises)
    return re.sub(r"\s+", " ", propre).strip()

def extraire_image_url(article, index=0):
    if hasattr(article, "media_content") and article.media_content:
        return article.media_content[0].get("url")
    if hasattr(article, "media_thumbnail") and article.media_thumbnail:
        return article.media_thumbnail[0].get("url")
    for lien in getattr(article, "links", []):
        if str(lien.get("type", "")).startswith("image/"):
            return lien.get("href")
    brut = getattr(article, "summary", "") or getattr(article, "description", "")
    match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', brut)
    if match:
        return match.group(1)

    lien_article = article.get("link")
    if lien_article:
        try:
            page = requests.get(lien_article, headers=HEADERS, timeout=8)
            if page.ok:
                og = re.search(
                    r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)["\']',
                    page.text,
                    re.IGNORECASE,
                )
                if not og:
                    og = re.search(
                        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\']',
                        page.text,
                        re.IGNORECASE,
                    )
                if og and og.group(1).startswith("http"):
                    return html.unescape(og.group(1))
        except Exception:
            pass

    return IMAGES_SECOURS[index % len(IMAGES_SECOURS)]

def recuperer_actus(limite=3):
    hote_g = "news" + ".google.com"
    sources = [
        ("Burkina24", "https://burkina24" + ".com/feed/"),
        ("Lefaso.net", "https://lefaso" + ".net/spip.php?page=backend"),
        ("Actualites BF", f"https://{hote_g}/rss/search?q=Burkina+Faso&hl=fr&gl=FR&ceid=FR:fr"),
    ]
    actus = []
    vus = set()
    for nom_source, url in sources:
        feed = feedparser.parse(url, agent=HEADERS["User-Agent"])
        for entry in feed.entries:
            titre = nettoyer_texte(entry.get("title", "")).split(" - ")[0].strip()
            cle = titre.lower()[:40]
            if len(titre) < 18 or cle in vus:
                continue
            vus.add(cle)
            resume = nettoyer_texte(entry.get("summary", "") or entry.get("description", ""))
            if resume.lower().startswith(titre.lower()[:25]):
                resume = resume[len(titre):].lstrip(" .:-")
            resume = resume[:190].rsplit(" ", 1)[0] if len(resume) > 190 else resume
            src = nom_source
            if hasattr(entry, "source") and hasattr(entry.source, "title"):
                src = entry.source.title
            img_url = extraire_image_url(entry, len(actus))
            print(f"INFO {len(actus) + 1} image :", img_url)
            actus.append({
                "titre": titre,
                "resume": resume,
                "source": src,
                "image_url": img_url,
            })
            if len(actus) >= limite:
                return actus
    if not actus:
        actus.append({
            "titre": "L'essentiel de l'actualite du jour au Burkina Faso",
            "resume": "Retrouvez les faits marquants de la matinee a Ouagadougou et dans les regions.",
            "source": "Ouaga Infos",
            "image_url": IMAGES_SECOURS[0],
        })
    return actus

def preparer_fond(image_url, index):
    if image_url:
        try:
            r = requests.get(image_url, headers=HEADERS, timeout=10)
            if r.ok and "image" in r.headers.get("Content-Type", ""):
                photo = Image.open(BytesIO(r.content)).convert("RGB")
                photo = ImageOps.fit(photo, (1200, 2133), method=Image.Resampling.LANCZOS)
                return ImageEnhance.Brightness(photo).enhance(0.72)
        except Exception:
            pass

    palettes = [
        ((18, 28, 48), (110, 24, 34)),
        ((14, 38, 32), (24, 48, 72)),
        ((32, 22, 46), (115, 36, 28)),
    ]
    c1, c2 = palettes[index % len(palettes)]
    fond = Image.new("RGB", (1200, 2133), c1)
    draw = ImageDraw.Draw(fond)
    for y in range(0, 2133, 3):
        ratio = y / 2133
        couleur = tuple(int(c1[i] * (1 - ratio) + c2[i] * ratio) for i in range(3))
        draw.line([(0, y), (1200, y)], fill=couleur, width=3)
    return fond

def construire_calque_texte(actu, numero, total, date_str):
    calque = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(calque)

    for y in range(0, 360, 2):
        alpha = int(190 * (1 - y / 360))
        draw.rectangle([(0, y), (1080, y + 2)], fill=(8, 10, 18, alpha))
    for y in range(820, 1920, 2):
        alpha = int(235 * ((y - 820) / 1100))
        draw.rectangle([(0, y), (1080, y + 2)], fill=(8, 10, 18, alpha))

    draw.rectangle([(0, 0), (540, 14)], fill=(239, 43, 45, 255))
    draw.rectangle([(540, 0), (1080, 14)], fill=(0, 158, 73, 255))

    f_logo = ImageFont.truetype(FONT_BOLD, 44)
    f_badge = ImageFont.truetype(FONT_BOLD, 34)
    f_titre = ImageFont.truetype(FONT_BOLD, 56)
    f_resume = ImageFont.truetype(FONT_REG, 36)
    f_bas = ImageFont.truetype(FONT_REG, 30)

    draw.text((60, 55), "OUAGA INFOS", fill=(255, 255, 255, 255), font=f_logo)
    draw.text((60, 112), f"JOURNAL DU {date_str}", fill=(220, 226, 238, 255), font=f_bas)

    draw.rounded_rectangle([(780, 55), (1020, 122)], radius=16, fill=(239, 43, 45, 255))
    draw.text((818, 69), f"INFO {numero}/{total}", fill=(255, 255, 255, 255), font=f_badge)

    lignes_titre = textwrap.wrap(actu["titre"], width=26)[:4]
    y_cursor = 1040
    for i, ligne in enumerate(lignes_titre):
        couleur = (252, 209, 22, 255) if i < 2 else (255, 255, 255, 255)
        draw.text((60, y_cursor), ligne, fill=couleur, font=f_titre)
        y_cursor += 72

    if actu["resume"]:
        y_cursor += 18
        for ligne in textwrap.wrap(actu["resume"], width=40)[:3]:
            draw.text((60, y_cursor), ligne, fill=(235, 238, 245, 255), font=f_resume)
            y_cursor += 48

    draw.text((60, 1585), f"Source : {actu['source']}", fill=(195, 205, 222, 255), font=f_bas)
    return calque

async def synthetiser_voix(texte, chemin):
    voix = edge_tts.Communicate(texte, "fr-FR-HenriNeural", rate="+8%")
    await voix.save(chemin)

def creer_segment(actu, numero, total, date_str, idx):
    if numero == 1:
        narration = f"Voici l'essentiel de l'actu au Burkina ce matin. Premier point : {actu['titre']}."
    else:
        narration = f"Info numero {numero} : {actu['titre']}."
    if actu["resume"]:
        narration += f" {actu['resume']}."
    if numero == total:
        narration += " Et toi, qu'en penses-tu ? Dis-le en commentaire et abonne-toi a Ouaga Infos."

    chemin_audio = f"voix_{idx}.mp3"
    asyncio.run(synthetiser_voix(narration, chemin_audio))
    audio = AudioFileClip(chemin_audio)
    duree = max(5.0, audio.duration + 0.45)

    fond = preparer_fond(actu["image_url"], idx)
    calque = construire_calque_texte(actu, numero, total, date_str)
    fw, fh = fond.size

    def make_frame(t):
        progression = min(1.0, t / duree)
        zoom = 1.0 + 0.08 * progression
        cw = int(1080 / zoom)
        ch = int(1920 / zoom)
        x0 = (fw - cw) // 2
        y0 = (fh - ch) // 2
        recadre = fond.crop((x0, y0, x0 + cw, y0 + ch)).resize((1080, 1920), Image.Resampling.BILINEAR)
        compose = Image.alpha_composite(recadre.convert("RGBA"), calque).convert("RGB")
        frame = np.array(compose)
        largeur = min(1080, int(((numero - 1 + progression) / total) * 1080))
        frame[1640:1652, 0:largeur] = [252, 209, 22]
        return frame

    return VideoClip(make_frame, duration=duree).set_audio(audio)

if "--upload" not in sys.argv:
    actus = recuperer_actus(limite=3)
    date_str = datetime.datetime.now().strftime("%d/%m/%Y")
    segments = [
        creer_segment(actu, i + 1, len(actus), date_str, i)
        for i, actu in enumerate(actus)
    ]
    video_finale = concatenate_videoclips(segments, method="compose")
    video_finale.write_videofile(
        "daily_news.mp4",
        fps=24,
        codec="libx264",
        audio_codec="aac",
        ffmpeg_params=["-pix_fmt", "yuv420p"],
    )
    with open("titre.txt", "w", encoding="utf-8") as f:
        f.write(actus[0]["titre"])
    print("OK JOURNAL VIDEO GENERE :", len(actus), "infos")
    sys.exit(0)

with open("titre.txt", "r", encoding="utf-8") as f:
    titre = f.read().strip()

legende = f"3 infos Burkina du jour : {titre} #BurkinaFaso #Ouagadougou #Actualite #OuagaInfos"

composio = Composio(
    api_key=os.environ["COMPOSIO_API_KEY"],
    file_upload_dirs=[os.getcwd()],
)
fichier_pret = FileUploadable.from_path(
composio.client,
os.path.join(os.getcwd(), "daily_news.mp4"),
tool="TIKTOK_UPLOAD_VIDEO",
toolkit="tiktok",
file_upload_allowlist=[os.getcwd()],
)
resultat = composio.tools.execute(
slug="TIKTOK_UPLOAD_VIDEO",
arguments={
"file_to_upload": fichier_pret,
"title": legende[:150],
},
connected_account_id=os.environ["TIKTOK_ACCOUNT_ID"],
user_id="pg-test-d412b149-23d0-42ca-b65a-4239a37f2450",
dangerously_skip_version_check=True,
)
print("Resultat TikTok :", resultat)
