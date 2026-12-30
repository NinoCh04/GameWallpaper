"""Build the original GameWallpaper icon at Windows shell sizes."""
from pathlib import Path
from PIL import Image, ImageDraw


def make_icon():
    # Render at 4x resolution for crisp curves and diagonals.
    scale = 4
    image = Image.new("RGBA", (256 * scale, 256 * scale))
    draw = ImageDraw.Draw(image)

    def rounded(box, radius, fill):
        draw.rounded_rectangle(tuple(v * scale for v in box), radius * scale, fill=fill)

    def polygon(points, fill):
        draw.polygon([(x * scale, y * scale) for x, y in points], fill=fill)

    rounded((5, 5, 251, 251), 51, "#101c30")
    # Stacked portrait frames: a library of wallpapers, not two monitors.
    rounded((88, 30, 218, 210), 21, "#374e78")
    rounded((65, 43, 195, 223), 21, "#4468aa")
    rounded((39, 58, 173, 238), 22, "#f2faff")
    artwork = Image.new("RGBA", image.size)
    art = ImageDraw.Draw(artwork)
    x0, y0, x1, y1 = 50, 69, 162, 227
    for y in range(y0 * scale, y1 * scale + 1):
        t = (y / scale - y0) / (y1 - y0)
        color = tuple(round(a + (b-a)*t) for a,b in zip((30, 83, 169), (41, 214, 185)))
        art.line((x0*scale, y, x1*scale, y), fill=(*color,255))
    art.ellipse((118*scale, 83*scale, 147*scale, 112*scale), fill="#ffdb85")
    art.polygon([(x*scale,y*scale) for x,y in [(47,185),(83,133),(110,164),(139,124),(166,155),(166,228),(47,228)]], fill="#154e71")
    art.polygon([(x*scale,y*scale) for x,y in [(47,204),(99,171),(124,189),(166,161),(166,228),(47,228)]], fill="#112e49")
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).rounded_rectangle((x0*scale,y0*scale,x1*scale,y1*scale), 13*scale, fill=255)
    image.paste(artwork, (0,0), mask)
    return image.resize((256,256), Image.Resampling.LANCZOS)


def main():
    target = Path(__file__).parent / "assets-generated" / "gamewallpaper.ico"
    target.parent.mkdir(exist_ok=True)
    make_icon().save(target, sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
    print(target)


if __name__ == "__main__":
    main()
