import os
import sys
import textwrap
import feedparser
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import ImageClip
from composio import ComposioToolSet, Action

# 1. Récupérer la dernière actualité du Burkina Faso
domaine_news = "https://google.com"
RSS_URL = f"https://{domaine_news}/rss/search?q=Burkina+Faso+Ouagadougou&hl=fr&gl=BF&ceid=BF:fr"
feed = feedparser.parse(RSS_URL)

if not feed.entries:
    raise Exception("Aucune actualité trouvée ce matin.")

article = feed.entries[0]
titre = article.title.split(" - ")[0]
source = article.source.title if hasattr(article, "source") else "Actualités BF"

# 2. Générer l'image verticale TikTok (1080x1920)
img = Image.new("RGB", (1080, 1920), color=(18, 24, 38))
draw = ImageDraw.Draw(img)

draw.rectangle([(0, 0), (1080, 220)], fill=(200, 30, 45))
font_header = ImageFont.load_default(size=65)
font_titre = ImageFont.load_default(size=58)
font_footer = ImageFont.load_default(size=42)

draw.text((80, 75), "OUAGA INFOS - FLASH ACTU", fill=(255, 255, 255), font=font_header)

lignes = textwrap.wrap(titre, width=28)
y_text = 550
for ligne in lignes:
    draw.text((80, y_text), ligne, fill=(255, 255, 255), font=font_titre)
    y_text += 90

draw.text((80, 1650), f"Source : {source}", fill=(180, 190, 210), font=font_footer)
img.save("slide_actu.png")

# 3. Convertir l'image en vidéo MP4 de 8 secondes
clip = ImageClip("slide_actu.png").set_duration(8)
clip.write_videofile("daily_news.mp4", fps=24, codec="libx264", audio=False)
print("Vidéo daily_news.mp4 générée avec succès !")

# 4. Envoyer sur TikTok uniquement si l'argument "--upload" est passé
if "--upload" in sys.argv:
    domaine_gh = "korsagaabdoulrazack2-ops.github.io"
    VIDEO_PUBLIC_URL = f"https://{domaine_gh}/votre-pseudo.github.io/daily_news.mp4"
    legende = f"{titre} #BurkinaFaso #Ouagadougou #Actualite #OuagaInfos"

    toolset = ComposioToolSet(api_key=os.environ["COMPOSIO_API_KEY"])
    resultat = toolset.execute_action(
        action=Action.TIKTOK_UPLOAD_VIDEO,
        params={
            "video_url": VIDEO_PUBLIC_URL,
            "title": legende[:150]
        },
        connected_account_id=os.environ["TIKTOK_ACCOUNT_ID"]
    )
    print("Résultat TikTok :", resultat)
