"""Local, opt-in handoff to image providers on the web; no API or credentials."""
from i18n import tr, get_language
from math import gcd
from pathlib import Path

from PIL import Image, ImageOps

from app_config import normalize_artwork_size, DEFAULT_ARTWORK_SIZE

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
MAX_BYTES = 64 * 1024 * 1024
MAX_PIXELS = 32_000_000

# Fixed public destinations; authentication and image generation stay in the browser.
WEB_PROVIDERS = {
    "chatgpt": ("ChatGPT", "https://chatgpt.com/"),
    "gemini": ("Gemini", "https://gemini.google.com/app"),
}


def web_provider(provider):
    try:
        return WEB_PROVIDERS[provider]
    except (KeyError, TypeError):
        raise ValueError(tr('Provider web non supportato.')) from None


def wallpaper_prompt(game_name, size):
    """Build the image-editing prompt in the currently selected UI language."""
    size = normalize_artwork_size(size)
    if size is None:
        raise ValueError(tr('Risoluzione non valida.'))
    w, h = size
    divisor = gcd(w, h)
    values = {"game": game_name, "ratio_w": w // divisor, "ratio_h": h // divisor,
              "width": w, "height": h}
    orientation = 0 if w < h else 1 if w > h else 2
    orientations = {
        "it": ("verticale", "orizzontale", "quadrato"),
        "en": ("portrait", "landscape", "square"),
        "fr": ("portrait", "paysage", "carré"),
        "de": ("Hochformat", "Querformat", "Quadratformat"),
        "es": ("vertical", "horizontal", "cuadrado"),
        "pt-BR": ("vertical", "horizontal", "quadrado"),
        "zh-Hans": ("竖版", "横版", "方形"),
    }
    language = get_language()
    values["orientation"] = orientations.get(language, orientations["en"])[orientation]
    templates = {
        "it": "Trasforma l'immagine di riferimento che allego per {game} in uno sfondo {orientation} a schermo intero, rapporto {ratio_w}:{ratio_h}, risoluzione desiderata {width} × {height} pixel. Mantieni la composizione, lo stile, i colori, i dettagli e il titolo originali. Estendi soltanto dove necessario con una continuazione coerente dell'ambientazione, senza deformare i personaggi. Evita bordi, cornici, bande, sfocature, riflessi inventati, stacchi visibili, nuove scritte o loghi. Non rimuovere firme o crediti originali. Se l'immagine è pixel art, mantieni i contorni e la dimensione dei pixel. Restituisci soltanto l'immagine finale, senza mockup o cornici.",
        "en": "Transform the reference image I attach for {game} into a full-screen {orientation} wallpaper, aspect ratio {ratio_w}:{ratio_h}, target resolution {width} × {height} pixels. Preserve the original composition, style, colors, details, and title. Extend only where necessary with a coherent continuation of the existing setting, without distorting characters. Avoid borders, frames, bands, blur, invented reflections, visible seams, new text, or logos. Do not remove original signatures or credits. If the image is pixel art, preserve its edges and pixel size. Return only the finished image, without mockups or frames.",
        "fr": "Transforme l’image de référence que je joins pour {game} en un fond d’écran {orientation} plein écran, au format {ratio_w}:{ratio_h}, avec une résolution cible de {width} × {height} pixels. Préserve la composition, le style, les couleurs, les détails et le titre d’origine. Prolonge uniquement les zones nécessaires en continuant l’environnement de manière cohérente, sans déformer les personnages. Évite les bordures, cadres, bandes, flous, reflets inventés, raccords visibles, nouveaux textes ou logos. Ne supprime pas les signatures ni les crédits d’origine. Si l’image est en pixel art, conserve les contours et la taille des pixels. Retourne uniquement l’image finale, sans maquette ni cadre.",
        "de": "Wandle das beigefügte Referenzbild für {game} in ein bildschirmfüllendes {orientation}-Hintergrundbild um, mit dem Seitenverhältnis {ratio_w}:{ratio_h} und der Zielauflösung {width} × {height} Pixel. Behalte die ursprüngliche Komposition, den Stil, die Farben, Details und den Titel bei. Erweitere das Bild nur dort, wo es nötig ist, und führe die bestehende Umgebung stimmig fort, ohne Figuren zu verzerren. Vermeide Ränder, Rahmen, Balken, Unschärfe, erfundene Spiegelungen, sichtbare Übergänge, neue Texte oder Logos. Entferne keine ursprünglichen Signaturen oder Bildnachweise. Bewahre bei Pixelgrafik die Konturen und die Pixelgröße. Gib ausschließlich das fertige Bild ohne Mock-up oder Rahmen aus.",
        "es": "Convierte la imagen de referencia que adjunto para {game} en un fondo de pantalla {orientation} a pantalla completa, con relación de aspecto {ratio_w}:{ratio_h} y resolución objetivo de {width} × {height} píxeles. Conserva la composición, el estilo, los colores, los detalles y el título originales. Amplía solo donde sea necesario, continuando el entorno de forma coherente y sin deformar a los personajes. Evita bordes, marcos, bandas, desenfoques, reflejos inventados, uniones visibles, texto nuevo o logotipos. No elimines las firmas ni los créditos originales. Si la imagen es pixel art, conserva los contornos y el tamaño de los píxeles. Devuelve únicamente la imagen final, sin maquetas ni marcos.",
        "pt-BR": "Transforme a imagem de referência que estou anexando para {game} em um papel de parede {orientation} em tela cheia, com proporção {ratio_w}:{ratio_h} e resolução desejada de {width} × {height} pixels. Preserve a composição, o estilo, as cores, os detalhes e o título originais. Amplie somente onde for necessário, dando continuidade coerente ao ambiente, sem deformar os personagens. Evite bordas, molduras, faixas, desfoque, reflexos inventados, emendas visíveis, novos textos ou logotipos. Não remova assinaturas nem créditos originais. Se a imagem for pixel art, preserve os contornos e o tamanho dos pixels. Retorne somente a imagem final, sem mockups ou molduras.",
        "zh-Hans": "请将我为 {game} 附上的参考图片转换为全屏{orientation}壁纸，宽高比为 {ratio_w}:{ratio_h}，目标分辨率为 {width} × {height} 像素。保留原始构图、风格、色彩、细节和标题。仅在必要处扩展画面，并自然、连贯地延续原有场景，不要扭曲人物。避免添加边框、相框、色带、模糊效果、虚构的反光、明显的拼接痕迹、新文字或标志。不要删除原有签名或版权信息。如果图片是像素艺术，请保留原有轮廓和像素大小。只返回最终图片，不要添加模型展示图或边框。",
    }
    return templates.get(get_language(), templates["en"]).format(**values)


def image_snapshot(folder):
    """Only direct, regular image files; don't read content or follow symlinks."""
    result = {}
    try:
        paths = list(Path(folder).iterdir())
    except OSError:
        return result
    for path in paths:
        if path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        try:
            if path.is_symlink() or not path.is_file():
                continue
            stat = path.stat()
            result[path] = (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
        except OSError:
            continue
    return result


class DownloadTracker:
    """Track new/changed downloads since a session begins, after two stable polls."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.baseline = image_snapshot(self.folder)
        self.previous = {}

    def poll(self):
        current = image_snapshot(self.folder)
        ready = [
            p for p, stamp in current.items()
            if stamp != self.baseline.get(p) and stamp == self.previous.get(p)
            and 0 < stamp[0] <= MAX_BYTES
        ]
        self.previous = current
        return sorted(ready, key=lambda p: (current[p][1], p.name), reverse=True)


def load_candidate(path, size=DEFAULT_ARTWORK_SIZE):
    path = Path(path)
    if path.suffix.lower() not in IMAGE_SUFFIXES or path.stat().st_size > MAX_BYTES:
        raise ValueError(tr("Seleziona un'immagine PNG, JPG, WebP o BMP di massimo 64 MB."))
    with Image.open(path) as source:
        if source.format not in {"PNG", "JPEG", "WEBP", "BMP"}:
            raise ValueError(tr('Formato immagine non supportato.'))
        if getattr(source, "n_frames", 1) != 1:
            raise ValueError(tr('Le immagini animate non sono supportate.'))
        if source.width * source.height > MAX_PIXELS or min(source.size) < 64:
            raise ValueError(tr('Dimensioni immagine non supportate (64 px – 32 megapixel).'))
        return prepare_candidate(ImageOps.exif_transpose(source), size)


def prepare_candidate(image, size=DEFAULT_ARTWORK_SIZE):
    if image.width * image.height > MAX_PIXELS or min(image.size) < 64:
        raise ValueError(tr('Dimensioni immagine non supportate (64 px – 32 megapixel).'))
    target = normalize_artwork_size(size)
    if target is None:
        raise ValueError(tr('Risoluzione non valida.'))
    w, h = target
    if w < h and image.width >= image.height:
        raise ValueError(tr("Serve un'immagine verticale."))
    if w > h and image.width <= image.height:
        raise ValueError(tr("Serve un'immagine orizzontale."))
    if "A" in image.getbands() or "transparency" in image.info:
        rgba = image.convert("RGBA")
        if rgba.getchannel("A").getextrema()[0] != 255:
            raise ValueError(tr("L'immagine contiene trasparenze: scarica uno sfondo completo."))
    return image.convert("RGB")


def fit_candidate(image, size):
    """The preview is exactly what will be saved: no blur, bars or stretching."""
    size = normalize_artwork_size(size)
    if size is None:
        raise ValueError(tr('Risoluzione non valida.'))
    image = prepare_candidate(image, size)
    return ImageOps.fit(image, size, Image.Resampling.LANCZOS)
