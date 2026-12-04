"""Gera o ícone e o logo provisório (usado na compilação, se não existirem em assets/)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).resolve().parent.parent / "assets"
AZUL = (31, 56, 100, 255)


def fonte(tamanho, negrito=True):
    nomes = (["arialbd.ttf", "DejaVuSans-Bold.ttf"] if negrito else ["arial.ttf", "DejaVuSans.ttf"])
    for n in nomes:
        for base in ("C:/Windows/Fonts/", "/usr/share/fonts/truetype/dejavu/", ""):
            try:
                return ImageFont.truetype(base + n, tamanho)
            except OSError:
                pass
    return ImageFont.load_default()


def main():
    ASSETS.mkdir(exist_ok=True)
    ico = ASSETS / "icone.ico"
    if not ico.exists():
        im = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, 255, 255], radius=40, fill=AZUL)
        d.text((128, 128), "VRI", font=fonte(96), fill="white", anchor="mm")
        im.save(ico, sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
        im.save(ASSETS / "icone.png")
    logo = ASSETS / "logo_placeholder.png"
    if not logo.exists():
        im = Image.new("RGBA", (360, 120), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, 359, 119], radius=18, fill=AZUL)
        d.text((180, 52), "VRI", font=fonte(72), fill="white", anchor="mm")
        d.text((180, 102), "substitua por assets/logo_vri.png", font=fonte(14, False), fill=(200, 210, 230), anchor="mm")
        im.save(logo)
    print("ícones ok:", sorted(p.name for p in ASSETS.iterdir()))


if __name__ == "__main__":
    main()
