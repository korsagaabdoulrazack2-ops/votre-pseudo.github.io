import os
import sys
import textwrap
import datetime
import requests
import feedparser
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import VideoClip
import numpy as np
from composio import Composio
from composio.core.models._files import FileUploadable

if "--upload" not in sys.argv:
    # 1. Récupérer l'actualité
    hote_g = "news" + ".google.com"
    sources_rss = [
        f"https://{hote_g}/rss/search?q=Burkina+Faso&hl=fr&gl=FR&ceid=FR:fr",
        "https://burkina24.com",
        "https://lefaso.net"
    ]

    titre = ""
    source = "Ouaga Infos"
    for url in sources_rss:
        feed = feedparser.parse(url, agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
        if feed.entries:
            article = feed.entries[0]
            titre = article.title.split(" - ")[0].strip()
            if hasattr(article, "source") and hasattr(article.source, "title"):
                source = article.source.title
            elif "burkina24" in url:
                source = "Burkina24"
            elif "lefaso" in url:
                source = "Lefaso.net"
            break

    if not titre:
        titre = "Flash Info Burkina Faso : Suivez toute l'actualité du jour sur Ouaga Infos"

    with open("titre.txt", "w", encoding="utf-8") as f:
        f.write(titre)

    # 2. Télécharger une vraie police moderne (Montserrat Bold)
    font_url = "https://github.com"
    font_reg_url = "https://github.com"
    if not os.path.exists("font_bold.ttf"):
        with open("font_bold.ttf", "wb") as f:
            f.write(requests.get(font_url).content)
    if not os.path.exists("font_reg.ttf"):
        with open("font_reg.ttf", "wb") as f:
            f.write(requests.get(font_reg_url).content)

    font_logo = ImageFont.truetype("font_bold.ttf", 48)
    font_badge = ImageFont.truetype("font_bold.ttf", 36)
    font_titre = ImageFont.truetype("font_bold.ttf", 68)
    font_footer = ImageFont.truetype("font_reg.ttf", 36)

    # 3. Créer un fond moderne avec dégradé sombre et accents Burkina Faso
    img = Image.new("RGB", (1080, 1920), color=(12, 16, 28))
    draw = ImageDraw.Draw(img)

    # Dégradé subtil du haut vers le bas
    for y in range(1920):
        r = int(15 + (y / 1920) * 15)
        g = int(20 + (y / 1920) * 10)
        b = int(38 + (y / 1920) * 20)
        draw.line([(0, y), (1080, y)], fill=(r, g, b))

    # Liseré tricolore fin tout en haut (Rouge / Vert / Étoile jaune)
    draw.rectangle([(0, 0), (540, 18)], fill=(239, 43, 45))
    draw.rectangle([(540, 0), (1080, 18)], fill=(0, 158, 73))

    # En-tête : Logo OUAGA INFOS + Date du jour
    date_str = datetime.datetime.now().strftime("%d/%m/%Y")
    draw.text((70, 90), "OUAGA INFOS", fill=(255, 255, 255), font=font_logo)
    draw.text((70, 150), f"ÉDITION DU {date_str}", fill=(160, 175, 200), font=font_footer)

    # Badge rouge "FLASH ACTU" arrondi
    draw.rounded_rectangle([(70, 340), (410, 415)], radius=15, fill=(239, 43, 45))
    draw.text((95, 355), "FLASH ACTU", fill=(255, 255, 255), font=font_badge)

    # Carte centrale sombre légèrement surélevée pour le texte
    draw.rounded_rectangle([(55, 450), (1025, 1420)], radius=35, fill=(24, 31, 52), outline=(55, 70, 110), width=3)

    # Découper et centrer verticalement le gros titre
    lignes = textwrap.wrap(titre, width=22)
    hauteur_totale = len(lignes) * 95
    y_text = 450 + (970 - hauteur_totale) // 2

    for i, ligne in enumerate(lignes):
        # Mettre les 2 premières lignes en jaune vif pour attirer l'œil
        couleur = (252, 209, 22) if i < 2 else (255, 255, 255)
        draw.text((100, y_text), ligne, fill=couleur, font=font_titre)
        y_text += 95

    # Bas de page : Source + Appel à l'action
    draw.line([(70, 1520), (1010, 1520)], fill=(55, 70, 110), width=2)
    draw.text((70, 1560), f"Source : {source}", fill=(160, 175, 200), font=font_footer)
    draw.text((70, 1630), "Abonne-toi pour l'actu au Burkina", fill=(252, 209, 22), font=font_badge)

    img.save("slide_actu.png")

    # 4. Ajouter une animation (barre de progression + léger zoom dynamique sur 8s)
    base_array = np.array(img)
    duree = 8.0

    def make_frame(t):
        frame = base_array.copy()
        # Barre de progression jaune en bas qui avance pendant les 8 secondes
        largeur_barre = int((t / duree) * 1080)
        frame[1880:1900, 0:largeur_barre] = [252, 209, 22]
        return frame

    clip = VideoClip(make_frame, duration=duree)
    clip.write_videofile("daily_news.mp4", fps=24, codec="libx264", audio=False)
    print("OK VIDEO PRO GENEREE :", titre)
    sys.exit(0)

# 5. Envoi vers TikTok (inchangé)
with open("titre.txt", "r", encoding="utf-8") as f:
    titre = f.read().strip()

legende = f"{titre} #BurkinaFaso #Ouagadougou #Actualite #OuagaInfos"

composio = Composio(
    api_key=os.environ["COMPOSIO_API_KEY"],
    file_upload_dirs=[os.getcwd()]
)
fichier_pret = FileUploadable.from_path(
    composio.client,
    os.path.join(os.getcwd(), "daily_news.mp4"),
    tool="TIKTOK_UPLOAD_VIDEO",
    toolkit="tiktok",
    file_upload_allowlist=[os.getcwd()]
)
resultat = composio.tools.execute(
    slug="TIKTOK_UPLOAD_VIDEO",
    arguments={
        "file_to_upload": fichier_pret,
        "title": legende[:150]
    },
    connected_account_id=os.environ["TIKTOK_ACCOUNT_ID"],
    user_id="pg-test-d412b149-23d0-42ca-b65a-4239a37f2450",
    dangerously_skip_version_check=True
)
print("Resultat TikTok :", resultat)
