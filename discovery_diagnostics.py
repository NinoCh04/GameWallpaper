"""Small, path-free discovery summaries for one adapter invocation."""
from collections import Counter
from dataclasses import dataclass, field

SOURCE_CODES = frozenset({
    "steam_manifest", "epic_manifest", "gog_manifest", "registry", "uninstall_registry",
    "selected_folder", "ea_installer", "blizzard_build", "xbox_gdk", "xbox_appx",
    "manual_executable", "legendary_manifest", "heroic_gog_manifest",
    "heroic_amazon_manifest", "lutris_database", "bottles_program",
    "wine_ea_installer", "wine_ubisoft_registry", "wine_bnet_registry",
})


@dataclass
class DiscoveryReport:
    store: str
    automatic: bool | None = None
    accepted: int = 0
    records_read: int | None = None
    duplicates: int = 0
    sources: Counter = field(default_factory=Counter)
    skipped: Counter = field(default_factory=Counter)
    warnings: Counter = field(default_factory=Counter)
    status: str = "ok"

    def accept(self, game):
        self.accepted += 1
        source = game.get("source")
        self.sources[source if isinstance(source, str) and source in SOURCE_CODES else "unspecified"] += 1

    def warn(self, reason):
        self.warnings[reason] += 1

    def skip(self, reason):
        self.skipped[reason] += 1

    @staticmethod
    def _counts(counter):
        return ",".join(f"{key}:{value}" for key, value in sorted(counter.items())) or "-"

    def log_summary(self, logger):
        # Only adapter identifiers and fixed reason/source codes; never exception
        # messages, user paths, registry values, game names or command output.
        logger.info(
            "Discovery %s status=%s automatic=%s accepted=%d duplicates=%d records_read=%s sources=%s skipped=%s warnings=%s",
            self.store, self.status, self.automatic, self.accepted, self.duplicates, self.records_read,
            self._counts(self.sources), self._counts(self.skipped), self._counts(self.warnings),
        )
