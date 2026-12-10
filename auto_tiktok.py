import os
import sys
import textwrap
import feedparser
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import ImageClip
from composio import Composio
from composio.core.models._files import FileUploadable


if "--upload" not in sys.argv:
    hote = "news" + ".google.com"
    RSS_URL = f"https://{hote}/rss/search?q=Burkina+Faso&hl=fr&gl=FR&ceid=FR:fr"
    feed = feedparser.parse(RSS_URL)
    article = feed.entries[0]
    titre = article.title.split(" - ")[0]
    source = article.source.title if hasattr(article, "source") else "Actualites BF"

    with open("titre.txt", "w", encoding="utf-8") as f:
        f.write(titre)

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

    clip = ImageClip("slide_actu.png").set_duration(8)
    clip.write_videofile("daily_news.mp4", fps=24, codec="libx264", audio=False)
    print("OK VIDEO GENEREE")
    sys.exit(0)

with open("titre.txt", "r", encoding="utf-8") as f:
    titre = f.read().strip()

domaine_gh = "korsagaabdoulrazack2-ops" + ".github.io"
VIDEO_PUBLIC_URL = f"https://{domaine_gh}/votre-pseudo.github.io/daily_news.mp4"
legende = f"{titre} #BurkinaFaso #Ouagadougou #Actualite #OuagaInfos"

composio = Composio(
    api_key=os.environ["COMPOSIO_API_KEY"],
    file_upload_dirs=[os.getcwd()]
)
fichier_pret = FileUploadable.from_path(
    client=composio.client,
    path=os.path.join(os.getcwd(), "daily_news.mp4"),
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


