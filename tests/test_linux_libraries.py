"""Synthetic launcher data only; no external clients, network or real game files."""
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from discovery_context import DiscoveryContext
from game_detector import GameDetector
from game_libraries import DISCOVERY_STORES, available_stores, epic_id, valid_game_id
from linux_libraries import executable, yaml_file


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux filesystem fixtures")
class LinuxLauncherTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.config = self.home / "custom-config"
        self.data = self.home / "custom-data"
        self.context = DiscoveryContext(platform="linux", environment={
            "HOME": str(self.home), "XDG_DATA_HOME": str(self.data),
            "XDG_CONFIG_HOME": str(self.config)})
        self.heroic = self.config / "heroic"
        self.flat_heroic = self.home / ".var/app/com.heroicgameslauncher.hgl/config/heroic"
        self.flat_lutris = self.home / ".var/app/net.lutris.Lutris/data/lutris"
        self.flat_bottles = self.home / ".var/app/com.usebottles.bottles/data/bottles/bottles"

    def file(self, path, text=""):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path.resolve()

    def dump(self, path, data):
        return self.file(path, json.dumps(data))

    def pe(self, name, filename="Game.exe"):
        return self.file(self.home / "Games" / name / filename)

    def preferences(self, *enabled):
        return {store: {"auto_detect": store in enabled} for store in DISCOVERY_STORES}

    def detector(self, *enabled, **kw):
        return GameDetector(context=self.context, preferences=self.preferences(*enabled), **kw)

    def digest(self, path):
        return hashlib.sha256(path.read_bytes()).digest()

    def heroic_epic(self, root, entries):
        return self.dump(root / "legendaryConfig/legendary/installed.json", entries)

    def test_epic_native_flatpak_legendary_and_existing_ids(self):
        one, two, three = (self.pe(name) for name in ("First", "Second", "Third"))
        records = {"first": {"app_name": "first", "title": "First", "install_path": str(one.parent),
                             "executable": one.name},
                   "dlc": {"title": "Addon", "install_path": str(one.parent), "is_dlc": True},
                   "missing": {"title": "Missing", "install_path": str(self.home / "missing")}}
        path = self.heroic_epic(self.heroic, records)
        self.heroic_epic(self.flat_heroic, {
            "first": records["first"],
            "second": {"title": "Second", "install_path": str(two.parent), "executable": two.name}})
        self.dump(self.config / "legendary/installed.json", {
            "third": {"title": "Third", "install_path": str(three.parent), "executable": three.name}})
        original = self.digest(path)
        # A credentials file must never be opened by discovery.
        self.file(self.heroic / "legendaryConfig/legendary/user.json", "not a game manifest")
        with patch("game_detector.uninstall_records") as registry:
            detector = self.detector("epic")
            registry.assert_not_called()
        self.assertEqual({g["appid"] for g in detector.games}, {epic_id(x) for x in ("first", "second", "third")})
        self.assertEqual(next(r for r in detector.discovery_reports if r.store == "epic").duplicates, 1)
        self.assertEqual(self.digest(path), original)
        process = Mock(info={"name": "Game.exe", "exe": str(two)})
        with patch("game_detector.psutil.process_iter", return_value=[process]):
            self.assertEqual([g["name"] for g in detector.detect_games()], ["Second"])

    def test_epic_bootstrap_handoff_to_mapped_game(self):
        from types import SimpleNamespace
        bootstrap = self.pe("Adventure", "Bootstrap.exe")
        actual = self.pe("Adventure", "Adventure.exe")
        crash = self.pe("Adventure", "UnityCrashHandler64.exe")
        self.heroic_epic(self.heroic, {"one": {"title": "Adventure",
            "install_path": str(bootstrap.parent), "executable": bootstrap.name}})
        detector = self.detector("epic")
        def running(path):
            process = Mock(info={"name": path.name, "exe": "/opt/proton/wine64-preloader"})
            process.cmdline.return_value = ["X:/Games/Adventure/" + path.name]
            process.memory_maps.return_value = [SimpleNamespace(path=str(path), perms="r--p")]
            return process
        with patch("game_detector.psutil.process_iter", return_value=[running(actual)]):
            self.assertEqual([g["name"] for g in detector.detect_games()], ["Adventure"])
        with patch("game_detector.psutil.process_iter", return_value=[running(crash)]):
            self.assertEqual(detector.detect_games(), [])
        with patch("game_detector.psutil.process_iter", return_value=[
            Mock(info={"name": actual.name, "exe": str(actual)})]):
            self.assertEqual(detector.detect_games(), [])
        self.heroic_epic(self.heroic, {
            "one": {"title": "Adventure", "install_path": str(bootstrap.parent), "executable": bootstrap.name},
            "two": {"title": "Other", "install_path": str(bootstrap.parent), "executable": self.pe("Adventure", "Other.exe").name}})
        detector = self.detector("epic")
        with patch("game_detector.psutil.process_iter", return_value=[running(actual)]):
            self.assertEqual(detector.detect_games(), [])

    def test_heroic_gog_amazon_flatpak_titles_and_no_dlc(self):
        gog, amazon = self.pe("GogFolder"), self.pe("AmazonFolder")
        self.dump(self.flat_heroic / "gog_store/installed.json", {"installed": [
            {"appName": "123", "install_path": str(gog.parent)},
            {"appName": "124", "install_path": str(gog.parent), "is_dlc": True}]})
        self.dump(self.flat_heroic / "store_cache/gog_library.json",
                  {"games": [{"app_name": "123", "title": "GOG Game"}]})
        self.dump(self.flat_heroic / "nile_config/nile/installed.json", [
            {"id": "amzn-one", "path": str(amazon.parent)}])
        self.dump(self.flat_heroic / "nile_config/nile/library.json", [
            {"id": "amzn-one", "product": {"title": "Amazon Game"}}])
        detector = self.detector("gog", "amazon")
        self.assertEqual({g["name"] for g in detector.games}, {"GOG Game", "Amazon Game"})
        self.assertEqual({g["store"] for g in detector.games}, {"gog", "amazon"})
        self.assertTrue(all(valid_game_id(g["appid"]) for g in detector.games))
        self.assertIn("gog-123", {g["appid"] for g in detector.games})
        # The declared dedicated game directory can be used if the manifest
        # does not supply an executable (common in GOG and Nile).
        with patch("game_detector.psutil.process_iter", return_value=[
            Mock(info={"name": "Game.exe", "exe": str(gog)})]):
            self.assertEqual([g["name"] for g in detector.detect_games()], ["GOG Game"])

    def test_broad_prefix_helper_and_disabled_metadata_not_accepted(self):
        game = self.pe("Real")
        prefix = self.home / "prefix"
        (prefix / "drive_c").mkdir(parents=True)
        helper = self.pe("Client", "EpicGamesLauncher.exe")
        self.heroic_epic(self.heroic, {
            "prefix": {"title": "Prefix", "install_path": str(prefix)},
            "library": {"title": "Library", "install_path": str(game.parent.parent)},
            "home": {"title": "Home", "install_path": str(self.home)},
            "helper": {"title": "Launcher", "install_path": str(helper.parent), "executable": helper.name},
            "real": {"title": "Real", "install_path": str(game.parent), "executable": game.name}})
        self.assertEqual([g["name"] for g in self.detector("epic").games], ["Real"])
        self.assertEqual(self.detector().games, [])
        # Explicit metadata folder still works with automatic discovery off.
        settings = self.preferences()
        settings["epic"]["additional_paths"] = [str(self.heroic)]
        self.assertEqual([g["name"] for g in GameDetector(context=self.context, preferences=settings).games], ["Real"])

    def test_malformed_and_oversized_manifest_isolated(self):
        self.file(self.heroic / "legendaryConfig/legendary/installed.json", "{ broken json")
        game = self.pe("Valid")
        self.heroic_epic(self.flat_heroic, {"real": {"title": "Valid", "install_path": str(game.parent)}})
        self.assertEqual([g["name"] for g in self.detector("epic").games], ["Valid"])
        self.context.max_manifest_bytes = 16
        self.assertEqual(self.detector("epic").games, [])

    def create_lutris(self, root, records):
        root.mkdir(parents=True, exist_ok=True)
        database = root / "pga.db"
        with sqlite3.connect(database) as conn:
            conn.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, name TEXT, runner TEXT, installed INTEGER, directory TEXT, executable TEXT, configpath TEXT, slug TEXT)")
            conn.executemany("INSERT INTO games VALUES (?, ?, ?, ?, ?, ?, ?, ?)", records)
        return database

    def test_lutris_native_flatpak_exact_executables_and_uninstalled(self):
        alpha, beta = self.pe("Shared", "Alpha.exe"), self.pe("Shared", "Beta.exe")
        native = self.data / "lutris"
        db = self.create_lutris(native, [
            (1, "Alpha", "wine", 1, str(alpha.parent), str(alpha), "alpha", "alpha"),
            (2, "Beta", "wine", 1, str(beta.parent), str(beta), "beta", "beta"),
            (3, "Offline", "wine", 0, str(alpha.parent), str(alpha), "offline", "offline"),
            (4, "Steam launcher", "steam", 1, str(alpha.parent), str(alpha), "steam", "steam")])
        gamma = self.pe("Gamma")
        self.create_lutris(self.flat_lutris, [(1, "Gamma", "wine", 1, str(gamma.parent), str(gamma), "gamma", "gamma")])
        before = self.digest(db)
        detector = self.detector("lutris")
        self.assertEqual({g["name"] for g in detector.games}, {"Alpha", "Beta", "Gamma"})
        self.assertEqual(self.digest(db), before)
        with patch("game_detector.psutil.process_iter", return_value=[Mock(info={"name": "Alpha.exe", "exe": str(alpha)})]):
            self.assertEqual([g["name"] for g in detector.detect_games()], ["Alpha"])
        self.assertTrue(all(valid_game_id(g["appid"]) for g in detector.games))

    def test_lutris_deduplicates_an_epic_registration(self):
        path = self.pe("Same")
        self.heroic_epic(self.heroic, {"same": {"title": "Same", "install_path": str(path.parent)}})
        self.create_lutris(self.data / "lutris", [(1, "Same", "wine", 1, str(path.parent), str(path), "same", "same")])
        games = self.detector("epic", "lutris").games
        self.assertEqual([(g["name"], g["store"]) for g in games], [("Same", "epic")])

    def test_lutris_rejects_database_views(self):
        root = self.data / "lutris"
        root.mkdir(parents=True)
        with sqlite3.connect(root / "pga.db") as db:
            db.execute("CREATE VIEW games AS SELECT 1 AS id")
        detector = self.detector("lutris")
        self.assertEqual(detector.games, [])
        self.assertEqual(next(r for r in detector.discovery_reports if r.store == "lutris").status, "partial")

    def require_yaml(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("Linux-only YAML dependency not installed")
        return yaml

    def test_lutris_yaml_wine_prefix_and_path_traversal(self):
        yaml = self.require_yaml()
        prefix = self.home / "Games/OldGame"
        path = self.file(prefix / "drive_c/Games/Old/Old.exe")
        self.create_lutris(self.data / "lutris", [
            (1, "Old", "wine", 1, str(prefix), None, "old", "old"),
            (2, "Unsafe", "wine", 1, str(prefix), None, "../old", "unsafe")])
        self.file(self.config / "lutris/games/old.yml",
                  yaml.safe_dump({"game": {"prefix": str(prefix), "exe": r"C:\Games\Old\Old.exe"}}))
        games = self.detector("lutris").games
        self.assertEqual([(g["name"], g["executable"]) for g in games], [("Old", path)])
        self.assertIsNone(executable(r"D:\Games\Old.exe", self.context, prefix=prefix))

    def test_bottles_gaming_explicit_programs_only(self):
        yaml = self.require_yaml()
        gaming = self.flat_bottles / "GamingBottle"
        path = self.file(gaming / "drive_c/Games/Real/Real.exe")
        launcher = self.file(gaming / "drive_c/Clients/UbisoftConnect.exe")
        self.file(gaming / "drive_c/Games/Unregistered.exe")
        app_bottle = self.flat_bottles / "OfficeBottle"
        office = self.file(app_bottle / "drive_c/Office.exe")
        self.file(gaming / "bottle.yml", yaml.safe_dump({
            "Environment": "Gaming", "External_Programs": {
                "uid-one": {"name": "Real", "path": r"C:\Games\Real\Real.exe"},
                "uid-client": {"name": "Client", "path": str(launcher)}}}))
        self.file(app_bottle / "bottle.yml", yaml.safe_dump({
            "Environment": "Application", "External_Programs": {
                "uid-office": {"name": "Office", "path": str(office)}}}))
        games = self.detector("bottles").games
        self.assertEqual([(g["name"], g["executable"]) for g in games], [("Real", path)])
        self.assertTrue(valid_game_id(games[0]["appid"]))

    def test_yaml_rejects_unsafe_tags_and_aliases(self):
        self.require_yaml()
        for raw in ("!!python/object/apply:os.system ['not executed']", "a: &a [*a]",
                    "a: " + "[" * 40 + "1" + "]" * 40):
            file = self.file(self.home / "bad.yml", raw)
            self.assertIsNone(yaml_file(file, self.context))

    def ea_fixture(self, prefix, name="Test Game", guid="{12345678-0000-0000-0000-000000000001}",
                   publisher="Independent Studio", manifest=True, helper=False):
        root = prefix / "drive_c/Program Files/EA Games" / name
        exe = self.file(root / ("EADesktop.exe" if helper else "Game.exe"))
        if manifest:
            self.file(root / "__Installer/installerdata.xml",
                      '<game><contentIDs><contentID>1007718</contentID></contentIDs>'
                      '<metadata><localeInfo><title>Test</title></localeInfo></metadata></game>')
        win = "C:\\Program Files\\EA Games\\" + name
        def escaped(value):
            return value.replace("\\", "\\\\").replace('"', '\\"')
        vals = {"DisplayName": name, "DisplayIcon": '"' + win + "\\" + exe.name + '"',
                "InstallLocation": win + "\\", "Publisher": publisher,
                "UninstallString": 'C:\\Program Files (x86)\\Common Files\\EAInstaller\\Game\\Cleanup.exe'}
        section = r"Software\\Wow6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + guid
        record = "[" + section + "] 123\n" + "".join(
            '"' + k + '"="' + escaped(v) + '"\n' for k, v in vals.items())
        return exe, record

    def test_ea_native_lutris_prefix_and_wine_process(self):
        prefix = self.home / "Games/ea-app"
        game, record = self.ea_fixture(prefix)
        post = self.file(game.parent / "POST/en_US/Game.exe")
        client = self.file(prefix / "drive_c/Program Files/EA Desktop/EADesktop.exe")
        reg = self.file(prefix / "system.reg", "WINE REGISTRY Version 2\n" + record)
        self.create_lutris(self.data / "lutris", [
            (1, "EA app", "wine", 1, str(prefix), str(client), "ea-app", "ea-app"),
            (2, "Test Game", "wine", 1, str(game.parent), str(game), "test-game", "test-game")])
        before = self.digest(reg)
        detector = self.detector("ea", "lutris")
        self.assertEqual([(g["name"], g["store"], g["executable"]) for g in detector.games],
                         [("Test Game", "ea", game)])
        self.assertEqual(self.digest(reg), before)
        self.assertEqual(self.detector().games, [])
        with patch("game_detector.psutil.process_iter", return_value=[
            Mock(info={"name": "Game.exe", "exe": str(game)})]):
            self.assertEqual([g["name"] for g in detector.detect_games()], ["Test Game"])
        with patch("game_detector.psutil.process_iter", return_value=[
            Mock(info={"name": "wine64-preloader", "exe": "/usr/bin/wine64-preloader"})]), \
                patch("game_detector.process_executables", return_value=(post,)):
            self.assertEqual([g["name"] for g in detector.detect_games()], ["Test Game"])

    def test_ea_explicit_prefix_rejects_missing_marker_and_client(self):
        prefix = self.home / "custom/pfx"
        game, record = self.ea_fixture(prefix, "Valid")
        _, missing = self.ea_fixture(prefix, "Missing", "{2}", manifest=False)
        _, client = self.ea_fixture(prefix, "Client", "{3}", helper=True)
        invalid, xml = self.ea_fixture(prefix, "Invalid XML", "{4}")
        self.file(invalid.parent / "__Installer/installerdata.xml",
                  '<!DOCTYPE game [<!ENTITY x SYSTEM "file:///etc/passwd">]><game>&x;</game>')
        self.file(prefix / "system.reg", record + missing + client + xml)
        prefs = self.preferences()
        prefs["ea"]["additional_paths"] = [str(prefix.parent)]
        games = GameDetector(context=self.context, preferences=prefs).games
        self.assertEqual([(g["name"], g["executable"]) for g in games], [("Valid", game)])

    def ubisoft_fixture(self, prefix, game_id="16382", name="Example Game", marker=True):
        launcher = prefix / "drive_c/Program Files (x86)/Ubisoft/Ubisoft Game Launcher"
        root = launcher / "games" / name
        game = self.file(root / (name + ".exe"))
        icon = self.file(launcher / "data/game.ico")
        client = self.file(launcher / "upc.exe")
        if marker:
            self.file(root / "uplay_install.manifest", "binary metadata")
        win = "C:/Program Files (x86)/Ubisoft/Ubisoft Game Launcher"
        path = win + "/games/" + name + "/"
        uninstall = (r"Software\\Wow6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Uplay Install " + game_id)
        installed = r"Software\\Wow6432Node\\Ubisoft\\Launcher\\Installs\\" + game_id
        text = (f'[{uninstall}] 123\n"DisplayName"="{name}"\n'
                f'"InstallLocation"="{path}"\n"Publisher"="Ubisoft"\n'
                f'"DisplayIcon"="{win}/data/game.ico"\n'
                f'[{installed}] 123\n"InstallDir"="{path}"\n')
        return game, icon, client, text

    def test_ubisoft_auto_discovery_and_wine_process(self):
        prefix = self.home / "Games/ubisoft-connect"
        game, icon, client, record = self.ubisoft_fixture(prefix)
        second, _, _, second_record = self.ubisoft_fixture(prefix, "42", "Another Game")
        crash = self.file(game.parent / "UnityCrashHandler64.exe")
        nested = self.file(game.parent / "bin64/Runtime.exe")
        reg = self.file(prefix / "system.reg", "WINE REGISTRY Version 2\n" + record + second_record)
        self.create_lutris(self.data / "lutris", [
            (1, "Ubisoft Connect", "wine", 1, str(prefix), str(client), "ubi", "ubi"),
            (2, "Example Game", "wine", 1, str(game.parent), str(game), "game", "game")])
        before = self.digest(reg)
        detector = self.detector("ubisoft", "lutris")
        self.assertEqual({g["appid"] for g in detector.games}, {"ubisoft-16382", "ubisoft-42"})
        found = next(g for g in detector.games if g["appid"] == "ubisoft-16382")
        self.assertEqual(set(found["executables"]), {game, nested})
        self.assertEqual(found["local_icons"], (icon,))
        self.assertNotIn("local_artwork", found)
        self.assertEqual(self.digest(reg), before)
        self.assertEqual(self.detector().games, [])
        report = next(r for r in detector.discovery_reports if r.store == "ubisoft")
        self.assertEqual(report.sources, {"wine_ubisoft_registry": 2})
        for path, expected in ((game, ["Example Game"]), (nested, ["Example Game"]),
                               (second, ["Another Game"]), (client, []), (crash, [])):
            with patch("game_detector.psutil.process_iter", return_value=[
                Mock(info={"name": "wine64-preloader", "exe": "/usr/bin/wine64-preloader"})]), \
                    patch("game_detector.process_executables", return_value=(path,)):
                self.assertEqual([g["name"] for g in detector.detect_games()], expected)

    def test_ubisoft_selected_prefix_rejects_missing_or_conflicting_metadata(self):
        prefix = self.home / "custom/pfx"
        game, _, _, valid = self.ubisoft_fixture(prefix, "1", "Valid")
        _, _, _, missing = self.ubisoft_fixture(prefix, "2", "Missing", marker=False)
        _, _, _, conflict = self.ubisoft_fixture(prefix, "3", "Conflict")
        conflict += r"[Software\\Ubisoft\\Launcher\\Installs\\3]" + '\n"InstallDir"="C:/missing"\n'
        helper, _, _, helper_record = self.ubisoft_fixture(prefix, "4", "Helper")
        helper.unlink()
        self.file(helper.parent / "upc.exe")
        self.file(prefix / "system.reg", valid + missing + conflict + helper_record)
        prefs = self.preferences()
        prefs["ubisoft"]["additional_paths"] = [str(prefix.parent)]
        games = GameDetector(context=self.context, preferences=prefs).games
        self.assertEqual([(g["appid"], g["executable"]) for g in games], [("ubisoft-1", game)])

    def bnet_build_fixture(self, root, product="testgame"):
        return self.file(root / ".build.info",
                         "Branch!STRING:0|Active!DEC:1|Build Key!HEX:16|Product!STRING:0\n"
                         f"us|1|{'a' * 32}|{product}\n")

    def bnet_uninstall(self, name, location, uid, icon="", publisher="Blizzard Entertainment"):
        section = r"Software\\Wow6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + name
        command = f'"C:\\ProgramData\\Battle.net\\Agent\\Blizzard Uninstaller.exe" --lang=enUS --uid={uid}'
        values = {"DisplayName": name, "InstallLocation": location, "Publisher": publisher,
                  "UninstallString": command, "DisplayIcon": icon}
        def escape(value):
            return value.replace("\\", "\\\\").replace('"', '\\"')
        return f"[{section}] 123\n" + "".join(f'"{key}"="{escape(value)}"\n' for key, value in values.items())

    def test_bnet_registry_external_drive_and_nested_runtime(self):
        prefix = self.home / "Games/battlenet"
        client = self.file(prefix / "drive_c/Program Files (x86)/Battle.net/Battle.net.exe")
        external = self.home / "OtherDisk"
        root = external / "Strategy Game"
        runtime = self.file(root / "Versions/Base12345/Strategy.exe")
        switcher = self.file(root / "Support/StrategySwitcher.exe")
        crash = self.file(root / "CrashReporter.exe")
        icon = self.file(root / "game.ico")
        self.bnet_build_fixture(root, "strategy")
        (prefix / "dosdevices").mkdir()
        (prefix / "dosdevices/d:").symlink_to(external, target_is_directory=True)
        registry = self.file(prefix / "system.reg", self.bnet_uninstall(
            "Strategy Game", r"D:\Strategy Game", "strategy_engb", r"D:\Strategy Game\game.ico"))
        # Lutris may store a directory inside the C drive rather than the prefix.
        self.create_lutris(self.data / "lutris", [
            (1, "Battle.net", "wine", 1, str(client.parent), str(client), "battlenet", "battlenet"),
            (2, "Strategy Game", "wine", 1, str(root), str(runtime), "strategy", "strategy")])
        before = self.digest(registry)
        detector = self.detector("bnet", "lutris")
        expected = "bnet-" + hashlib.sha256(b"strategy_engb").hexdigest()[:32]
        self.assertEqual([(g["appid"], g["executable"]) for g in detector.games], [(expected, runtime)])
        self.assertEqual(detector.games[0]["local_icons"], (icon,))
        self.assertEqual(self.digest(registry), before)
        report = next(r for r in detector.discovery_reports if r.store == "bnet")
        self.assertEqual(report.sources, {"wine_bnet_registry": 1})
        deeper = self.file(root / "Runtime/special/Actual.exe")
        self.assertNotIn(deeper, detector.games[0].get("executables", (runtime,)))
        for path, names in ((runtime, ["Strategy Game"]), (deeper, ["Strategy Game"]),
                            (switcher, []), (client, []), (crash, [])):
            with patch("game_detector.psutil.process_iter", return_value=[
                Mock(info={"name": "wine64-preloader", "exe": "/usr/bin/wine64-preloader"})]), \
                    patch("game_detector.process_executables", return_value=(path,)):
                self.assertEqual([g["name"] for g in detector.detect_games()], names)

    def test_bnet_standard_folder_fallback_and_disabled_auto_detection(self):
        prefix = self.home / "Games/battlenet"
        client = self.file(prefix / "drive_c/Program Files (x86)/Battle.net/Battle.net.exe")
        self.file(prefix / "system.reg", "WINE REGISTRY Version 2\n")
        root = prefix / "drive_c/Program Files (x86)/Card Game"
        runtime = self.file(root / "CardGame.exe")
        self.bnet_build_fixture(root, "cardgame")
        self.create_lutris(self.data / "lutris", [
            (1, "Battle.net", "wine", 1, str(prefix), str(client), "battlenet", "battlenet")])
        self.assertEqual([(g["source"], g["executable"]) for g in self.detector("bnet").games],
                         [("blizzard_build", runtime)])
        self.assertEqual(self.detector().games, [])
        prefs = self.preferences()
        prefs["bnet"]["additional_paths"] = [str(root)]
        self.assertEqual([g["executable"] for g in GameDetector(context=self.context, preferences=prefs).games], [runtime])

    def test_bnet_rejects_ambiguous_stale_client_and_invalid_records(self):
        prefix = self.home / "custom/pfx"
        base = prefix / "drive_c/Program Files (x86)"
        def row(name, uid, root=None, marker=True):
            root = root or base / name
            self.file(root / "Game.exe")
            if marker:
                self.bnet_build_fixture(root)
            path = "C:/Program Files (x86)/" + root.name
            return self.bnet_uninstall(name, path, uid)
        valid = row("Valid", "valid")
        stale = row("Stale", "stale", marker=False)
        corrupt = row("Corrupt", "corrupt")
        self.file(base / "Corrupt/.build.info", "not a manifest")
        ambiguous = row("First", "first", root=base / "Shared")
        ambiguous += row("Second", "second", root=base / "Shared")
        client = row("Battle.net", "bna")
        helper = row("Helper", "helper")
        (base / "Helper/Game.exe").unlink()
        self.file(base / "Helper/Agent.exe")
        self.file(prefix / "system.reg", valid + stale + corrupt + ambiguous + client + helper)
        prefs = self.preferences()
        prefs["bnet"]["additional_paths"] = [str(prefix.parent)]
        detector = GameDetector(context=self.context, preferences=prefs)
        self.assertEqual([g["name"] for g in detector.games], ["Valid"])

    def test_bnet_marker_symlink_and_inactive_build_rejected(self):
        root = self.home / "Games/Marked"
        self.file(root / "Game.exe")
        outside = self.bnet_build_fixture(self.home / "Outside")
        (root / ".build.info").symlink_to(outside)
        inactive = self.home / "Games/Inactive"
        self.file(inactive / "Game.exe")
        marker = self.bnet_build_fixture(inactive)
        marker.write_text(marker.read_text().replace("us|1|", "us|0|"))
        prefs = self.preferences()
        prefs["bnet"]["additional_paths"] = [str(root.parent)]
        self.assertEqual(GameDetector(context=self.context, preferences=prefs).games, [])

    def test_platform_ui_stores_are_distinct(self):
        self.assertEqual(set(available_stores(False)),
                         {"steam", "epic", "gog", "ubisoft", "ea", "bnet", "xbox"})
        self.assertEqual(set(available_stores(True)),
                         {"steam", "epic", "gog", "amazon", "ea", "ubisoft", "bnet", "lutris", "bottles"})


if __name__ == "__main__":
    unittest.main()
