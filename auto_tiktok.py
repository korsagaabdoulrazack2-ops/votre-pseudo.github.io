import os
import re
import sys
import html
import json
import asyncio
import textwrap
import datetime
from io import BytesIO
import requests
import feedparser
import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageEnhance, ImageFilter
from moviepy.editor import VideoClip, AudioFileClip, CompositeAudioClip, concatenate_videoclips
from moviepy.audio.AudioClip import AudioArrayClip, concatenate_audioclips
from composio import Composio
from composio.core.models._files import FileUploadable

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FICHIER_HISTORIQUE = "historique.json"

IMAGES_SECOURS = [
    "https://upload" + ".wikimedia.org/wikipedia/commons/thumb/8/8e/Ouagadougou_Avenue_Kwame_Nkrumah.jpg/1280px-Ouagadougou_Avenue_Kwame_Nkrumah.jpg",
    "https://upload" + ".wikimedia.org/wikipedia/commons/thumb/3/31/Monument_des_H%C3%A9ros_Nationaux_%28Ouagadougou%29.jpg/1280px-Monument_des_H%C3%A9ros_Nationaux_%28Ouagadougou%29.jpg",
    "https://upload" + ".wikimedia.org/wikipedia/commons/thumb/2/29/Place_des_Nations_Unies_Ouagadougou.jpg/1280px-Place_des_Nations_Unies_Ouagadougou.jpg",
]

MOTS_CLES_FORTS = {
    "ouagadougou": 3, "bobo": 2, "étalons": 4, "etalons": 4, "football": 3,
    "can": 3, "fespaco": 4, "route": 3, "routes": 3, "pont": 2,
    "énergie": 3, "energie": 3, "sonabel": 4, "eau": 3, "onea": 4,
    "prix": 4, "carburant": 4, "salaire": 4, "emploi": 3, "jeunes": 3,
    "santé": 3, "sante": 3, "hôpital": 3, "hopital": 3, "école": 3, "ecole": 3,
    "université": 3, "universite": 3, "traoré": 3, "traore": 3, "aes": 3,
    "douanes": 3, "diaspora": 3, "sécurité": 3, "securite": 3, "record": 3,
}


def nettoyer_texte(texte):
    sans_balises = re.sub(r"<[^>]+>", " ", texte or "")
    propre = html.unescape(sans_balises)
    return re.sub(r"\s+", " ", propre).strip()


def charger_historique():
    if not os.path.exists(FICHIER_HISTORIQUE):
        return []
    try:
        with open(FICHIER_HISTORIQUE, "r", encoding="utf-8") as f:
            donnees = json.load(f)
            return donnees if isinstance(donnees, list) else []
    except Exception:
        return []


def sauver_historique(anciens, nouveaux_titres):
    cles_nouvelles = [t.lower()[:45] for t in nouveaux_titres]
    fusion = anciens + [c for c in cles_nouvelles if c not in anciens]
    with open(FICHIER_HISTORIQUE, "w", encoding="utf-8") as f:
        json.dump(fusion[-30:], f, ensure_ascii=False, indent=2)


def calculer_score_sujet(titre, resume):
    texte = f"{titre} {resume}".lower()
    score = sum(poids for mot, poids in MOTS_CLES_FORTS.items() if mot in texte)
    if 35 <= len(titre) <= 95:
        score += 2
    return score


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
    historique = charger_historique()
    candidats = []
    secours_candidats = []
    vus = set()

    for nom_source, url in sources:
        feed = feedparser.parse(url, agent=HEADERS["User-Agent"])
        for entry in feed.entries[:15]:
            titre = nettoyer_texte(entry.get("title", "")).split(" - ")[0].strip()
            cle = titre.lower()[:45]
            if len(titre) < 18 or cle in vus:
                continue
            vus.add(cle)
            resume = nettoyer_texte(entry.get("summary", "") or entry.get("description", ""))
            if resume.lower().startswith(titre.lower()[:25]):
                resume = resume[len(titre):].lstrip(" .:-")
            resume = resume[:180].rsplit(" ", 1)[0] if len(resume) > 180 else resume
            src = nom_source
            if hasattr(entry, "source") and hasattr(entry.source, "title"):
                src = entry.source.title
            fiche = {
                "titre": titre,
                "resume": resume,
                "source": src,
                "entry": entry,
                "score": calculer_score_sujet(titre, resume),
            }
            if cle in historique:
                secours_candidats.append(fiche)
            else:
                candidats.append(fiche)

    candidats.sort(key=lambda item: item["score"], reverse=True)
    secours_candidats.sort(key=lambda item: item["score"], reverse=True)
    pool = candidats + secours_candidats

    selection = []
    for idx, item in enumerate(pool[:limite]):
        img_url = extraire_image_url(item["entry"], idx)
        print(f"INFO {idx + 1} (score {item['score']}) image :", img_url)
        selection.append({
            "titre": item["titre"],
            "resume": item["resume"],
            "source": item["source"],
            "image_url": img_url,
        })

    if not selection:
        selection.append({
            "titre": "L'essentiel de l'actualite du jour au Burkina Faso",
            "resume": "Les faits marquants de la matinee a Ouagadougou et dans les regions.",
            "source": "Ouaga Infos",
            "image_url": IMAGES_SECOURS[0],
        })

    sauver_historique(historique, [s["titre"] for s in selection])
    return selection


def preparer_fond(image_url, index):
    photo = None
    if image_url:
        try:
            r = requests.get(image_url, headers=HEADERS, timeout=10)
            if r.ok and "image" in r.headers.get("Content-Type", ""):
                photo = Image.open(BytesIO(r.content)).convert("RGB")
        except Exception:
            photo = None

    if photo is not None:
        arriere = ImageOps.fit(photo, (1200, 2133), method=Image.Resampling.LANCZOS)
        arriere = arriere.filter(ImageFilter.GaussianBlur(radius=28))
        arriere = ImageEnhance.Brightness(arriere).enhance(0.42).convert("RGBA")

        carte_w = 1040
        ratio = carte_w / float(photo.width)
        carte_h = min(820, max(540, int(photo.height * ratio)))
        nette = ImageOps.fit(photo, (carte_w, carte_h), method=Image.Resampling.LANCZOS)

        masque = Image.new("L", (carte_w, carte_h), 0)
        ImageDraw.Draw(masque).rounded_rectangle([(0, 0), (carte_w, carte_h)], radius=34, fill=255)

        x_carte = (1200 - carte_w) // 2
        y_carte = 330 + (820 - carte_h) // 2
        draw_bg = ImageDraw.Draw(arriere)
        draw_bg.rounded_rectangle(
            [(x_carte - 4, y_carte - 4), (x_carte + carte_w + 4, y_carte + carte_h + 4)],
            radius=36,
            outline=(252, 209, 22, 170),
            width=4,
        )
        arriere.paste(nette, (x_carte, y_carte), masque)
        return arriere.convert("RGB")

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


def construire_calque_fixe(actu, numero, total, date_str):
    calque = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(calque)

    for y in range(0, 310, 2):
        alpha = int(195 * (1 - y / 310))
        draw.rectangle([(0, y), (1080, y + 2)], fill=(8, 10, 18, alpha))
    for y in range(960, 1920, 2):
        alpha = int(235 * ((y - 960) / 960))
        draw.rectangle([(0, y), (1080, y + 2)], fill=(8, 10, 18, alpha))

    draw.rectangle([(0, 0), (540, 14)], fill=(239, 43, 45, 255))
    draw.rectangle([(540, 0), (1080, 14)], fill=(0, 158, 73, 255))

    f_logo = ImageFont.truetype(FONT_BOLD, 44)
    f_badge = ImageFont.truetype(FONT_BOLD, 34)
    f_titre = ImageFont.truetype(FONT_BOLD, 46)
    f_bas = ImageFont.truetype(FONT_REG, 30)

    draw.text((60, 55), "OUAGA INFOS", fill=(255, 255, 255, 255), font=f_logo)
    draw.text((60, 112), f"EDITION DU {date_str}", fill=(220, 226, 238, 255), font=f_bas)

    draw.rounded_rectangle([(780, 55), (1020, 122)], radius=16, fill=(239, 43, 45, 255))
    draw.text((818, 69), f"INFO {numero}/{total}", fill=(255, 255, 255, 255), font=f_badge)

    titre_court = " ".join(actu["titre"].split()[:9])
    y_cursor = 1360
    for ligne in textwrap.wrap(titre_court, width=30)[:2]:
        draw.text((60, y_cursor), ligne, fill=(225, 232, 244, 255), font=f_titre)
        y_cursor += 58

    draw.text((60, 1565), f"Source : {actu['source']}", fill=(195, 205, 222, 255), font=f_bas)
    return calque


def dessiner_karaoke(draw, mots, t, font_k):
    if not mots:
        return
    idx_actif = 0
    for i, m in enumerate(mots):
        if t >= m["debut"]:
            idx_actif = i
        else:
            break

    bloc = (idx_actif // 4) * 4
    groupe = mots[bloc:bloc + 4]
    largeurs = []
    espace = 22
    for m in groupe:
        boite = draw.textbbox((0, 0), m["texte"], font=font_k)
        largeurs.append(boite[2] - boite[0])

    largeur_totale = sum(largeurs) + espace * (len(groupe) - 1)
    x = max(50, (1080 - largeur_totale) // 2)
    y = 1150

    draw.rounded_rectangle(
        [(max(36, x - 28), y - 20), (min(1044, x + largeur_totale + 28), y + 86)],
        radius=20,
        fill=(10, 12, 20, 205),
    )

    for j, m in enumerate(groupe):
        est_actif = (bloc + j) == idx_actif
        couleur = (252, 209, 22, 255) if est_actif else (255, 255, 255, 255)
        draw.text((x, y), m["texte"], fill=couleur, font=font_k, stroke_width=3, stroke_fill=(0, 0, 0, 255))
        x += largeurs[j] + espace


async def synthetiser_voix_et_mots(texte, chemin_audio):
    communicate = edge_tts.Communicate(texte, "fr-FR-HenriNeural", rate="+10%")
    mots = []
    with open(chemin_audio, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                debut = chunk["offset"] / 10_000_000.0
                duree_mot = chunk["duration"] / 10_000_000.0
                mots.append({
                    "texte": chunk["text"].upper(),
                    "debut": debut,
                    "fin": debut + duree_mot,
                })
    return mots


def creer_bip_transition():
    sr = 44100
    duree_bip = 0.14
    t = np.linspace(0, duree_bip, int(sr * duree_bip), endpoint=False)
    onde = 0.12 * np.sin(2 * np.pi * (520 + 280 * t / duree_bip) * t) * np.exp(-15 * t)
    stereo = np.column_stack([onde, onde])
    return AudioArrayClip(stereo, fps=sr)


def creer_segment(actu, numero, total, date_str, idx):
    if numero == 1:
        narration = f"Trois infos qui bougent au Burkina ce matin, et la derniere fait reagir. Un : {actu['titre']}."
    else:
        narration = f"Info {numero} : {actu['titre']}."
    if actu["resume"]:
        narration += f" {actu['resume']}."
    if numero == total:
        narration += " Et toi, qu'en penses-tu ? Dis-le en commentaire et abonne-toi a Ouaga Infos."

    decalage_voix = 0.18
    chemin_audio = f"voix_{idx}.mp3"
    mots_bruts = asyncio.run(synthetiser_voix_et_mots(narration, chemin_audio))
    voix_clip = AudioFileClip(chemin_audio)
    duree = max(5.2, voix_clip.duration + 0.65)

    if mots_bruts:
        mots = [
            {
                "texte": m["texte"],
                "debut": m["debut"] + decalage_voix,
                "fin": m["fin"] + decalage_voix,
            }
            for m in mots_bruts
        ]
    else:
        liste = [w.upper() for w in narration.split()]
        pas = max(0.18, (duree - 0.55) / max(1, len(liste)))
        mots = [
            {
                "texte": w,
                "debut": decalage_voix + i * pas,
                "fin": decalage_voix + (i + 1) * pas,
            }
            for i, w in enumerate(liste)
        ]

    audio_seg = CompositeAudioClip(
        [creer_bip_transition(), voix_clip.set_start(decalage_voix)]
    ).set_duration(duree)
    fond = preparer_fond(actu["image_url"], idx)
    calque = construire_calque_fixe(actu, numero, total, date_str)
    font_k = ImageFont.truetype(FONT_BOLD, 56)
    fw, fh = fond.size

    def make_frame(t):
        progression = min(1.0, t / duree)
        zoom = 1.0 + 0.05 * progression
        cw = int(1080 / zoom)
        ch = int(1920 / zoom)
        x0 = (fw - cw) // 2
        y0 = (fh - ch) // 2
        recadre = fond.crop((x0, y0, x0 + cw, y0 + ch)).resize((1080, 1920), Image.Resampling.BILINEAR)
        compose = Image.alpha_composite(recadre.convert("RGBA"), calque)
        draw_k = ImageDraw.Draw(compose)
        dessiner_karaoke(draw_k, mots, t, font_k)
        frame = np.array(compose.convert("RGB"))
        largeur = min(1080, int(((numero - 1 + progression) / total) * 1080))
        frame[1635:1647, 0:largeur] = [252, 209, 22]
        return frame

    segment = VideoClip(make_frame, duration=duree).set_audio(audio_seg)
    return segment.fadein(0.2).fadeout(0.2)


if "--upload" not in sys.argv:
    actus = recuperer_actus(limite=3)
    date_str = datetime.datetime.now().strftime("%d/%m/%Y")
    segments = [
        creer_segment(actu, i + 1, len(actus), date_str, i)
        for i, actu in enumerate(actus)
    ]
    video_finale = concatenate_videoclips(segments, method="compose")

    if os.path.exists("fond_jt.mp3"):
        musique = AudioFileClip("fond_jt.mp3").volumex(0.09)
        if musique.duration < video_finale.duration:
            repetitions = int(video_finale.duration // musique.duration) + 1
            musique = concatenate_audioclips([musique] * repetitions)
        musique = musique.subclip(0, video_finale.duration)
        audio_final = CompositeAudioClip([video_finale.audio, musique]).set_duration(video_finale.duration)
        video_finale = video_finale.set_audio(audio_final)

    video_finale.write_videofile(
        "daily_news.mp4",
        fps=24,
        codec="libx264",
        audio_codec="aac",
        ffmpeg_params=["-pix_fmt", "yuv420p"],
    )
    with open("titre.txt", "w", encoding="utf-8") as f:
        f.write(actus[0]["titre"])
    print("LEGENDE COMPLETE :")
    print(
        f"3 infos Burkina du jour : {actus[0]['titre']} | "
        f"Laquelle te marque le plus ? #BurkinaFaso #Ouagadougou #OuagaInfos #ActualiteBF"
    )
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
