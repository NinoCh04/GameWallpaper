"""Monitoraggio degli sfondi, indipendente dall'interfaccia grafica."""
from i18n import tr
from pathlib import Path


class WallpaperSession:
    def __init__(self, detector, engine, base_dir):
        self.detector = detector
        self.engine = engine
        self.base_dir = Path(base_dir)
        self.current_game = None
        self.current_wallpaper = None
        self.original_wallpaper = None
        self.last_running = []

    def tick(self, associations):
        running = self.detector.detect_games()
        self.last_running = running
        if self.engine is None:
            return tr("Motore degli sfondi non disponibile. Apri le impostazioni.")
        candidates = []
        unsupported = []

        for game in running:
            appid = str(game["appid"])
            configured = associations.get(appid)
            if configured:
                path = (self.base_dir / configured).resolve()
                if path.is_file():
                    if self.engine.supports_wallpaper(path):
                        candidates.append((game, path))
                    else:
                        unsupported.append(game["name"])

        # Non cambiare gioco se quello già gestito è ancora attivo.
        candidates.sort(key=lambda pair: (
            str(pair[0]["appid"]) != self.current_game,
            str(pair[0]["appid"]),
        ))

        if not candidates:
            self.restore()
            if unsupported:
                return tr("Sfondo non supportato dal motore selezionato: {v0}", v0=", ".join(unsupported))
            if running:
                names = ", ".join(game["name"] for game in running)
                return tr('Gioco rilevato: {v0} — nessuno sfondo valido associato', v0=names)
            return tr('In attesa di un gioco...')

        game, wallpaper = candidates[0]
        appid = str(game["appid"])

        overlay = getattr(self.engine, "uses_overlay", False) is True
        if (appid == self.current_game and wallpaper == self.current_wallpaper
                and (not overlay or self.engine.is_active())):
            return tr('In esecuzione: {v0}', v0=game['name'])

        if self.original_wallpaper is None:
            original = self.engine.get_wallpaper()
            if not original or (not overlay and not Path(original).is_file()):
                return tr('Impossibile recuperare lo sfondo originale')
            self.original_wallpaper = original

        self.engine.set_wallpaper(wallpaper)
        self.current_game = appid
        self.current_wallpaper = wallpaper
        return tr('In esecuzione: {v0}', v0=game['name'])

    def restore(self):
        if self.original_wallpaper is not None:
            self.engine.restore_wallpaper(self.original_wallpaper)
            self.original_wallpaper = None
            self.current_game = None
            self.current_wallpaper = None
