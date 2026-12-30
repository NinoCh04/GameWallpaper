import unittest
from workshop import WorkshopItem
from workshop_filters import WorkshopFilters, resolution_of, motion_of, fit_tier, progressive_filter, diverse_candidates


def item(*tags):
    return WorkshopItem("1", "Candidate", "", "", tags, 0)


class WorkshopFilterTests(unittest.TestCase):
    def test_portrait_dimensions_and_4k(self):
        for tag in ("Portrait 1080 x 1920", "Portrait 1440 x 2560", "2160 × 3840"):
            self.assertTrue(WorkshopFilters().matches(item(tag)))
        self.assertFalse(WorkshopFilters().matches(item("3840 x 2160")))
        self.assertFalse(WorkshopFilters().matches(item("Portrait 720 x 1280")))

    def test_ratio_filter(self):
        self.assertFalse(WorkshopFilters().matches(item("1080 x 1350")))
        self.assertTrue(WorkshopFilters(ratio_9_16=False).matches(item("1080 x 1350")))
        self.assertFalse(WorkshopFilters().matches(item("1080 x 1900")))
        self.assertTrue(WorkshopFilters(orientation="landscape", ratio_9_16=False).matches(item("1920 x 1080")))

    def test_target_ratio_works_for_landscape_ultrawide_and_square(self):
        for size, orientation in [((1920, 1080), "landscape"), ((3440, 1440), "landscape"),
                                  ((5120, 1440), "landscape"), ((1080, 1080), "square")]:
            with self.subTest(size=size):
                w, h = size
                exact = item(f"{w} x {h}")
                options = WorkshopFilters(orientation=orientation, target_size=size)
                self.assertTrue(options.matches(exact))
                self.assertFalse(options.matches(item("1080 x 1920")))
                self.assertEqual(fit_tier(exact, size), 0)
                self.assertEqual(progressive_filter([item("1080 x 1920"), exact], target_size=size)[0], exact)

    def test_dynamic_and_unknown(self):
        dynamic = item("Dynamic resolution")
        unknown = item("Other resolution")
        self.assertTrue(WorkshopFilters().matches(dynamic))
        self.assertFalse(WorkshopFilters(include_dynamic=False).matches(dynamic))
        self.assertFalse(WorkshopFilters().matches(unknown))
        self.assertTrue(WorkshopFilters(include_unknown=True).matches(unknown))
        self.assertEqual(resolution_of(item("1080 x 1920", "1920 x 1080")).kind, "unknown")

    def test_motion_conservative(self):
        self.assertEqual(motion_of(item("Scene")), "unknown")
        self.assertEqual(motion_of(item("Video")), "animated")
        self.assertEqual(motion_of(item("Scene", "Static")), "static")
        self.assertEqual(motion_of(item("Scene", "Static", "Animated")), "unknown")
        self.assertFalse(WorkshopFilters(motion="animated").matches(item("Scene", "Portrait 1080 x 1920")))
        self.assertTrue(WorkshopFilters(motion="video").matches(item("Video", "Portrait 1080 x 1920")))

    def test_order_and_type(self):
        unknown = item("Other resolution", "Scene")
        dynamic = item("Dynamic resolution", "Video")
        known = item("Portrait 1080 x 1920", "Video")
        options = WorkshopFilters(include_unknown=True)
        self.assertEqual(options.filter([unknown, dynamic, known]), [known, dynamic, unknown])
        self.assertEqual(WorkshopFilters(motion="video", include_unknown=True).filter([unknown, dynamic, known]), [known, dynamic])


    def test_progressive_keeps_all_tiers_in_order(self):
        rows = [item("Portrait 1080 x 1920"), item("1080 x 1350"),
                item("Dynamic resolution"), item("Other resolution"),
                item("3840 x 2160"), item("1920 x 1080")]
        self.assertEqual([fit_tier(row) for row in rows], list(range(6)))
        self.assertEqual(progressive_filter(reversed(rows)), rows)
        self.assertEqual(WorkshopFilters(include_dynamic=False).filter(rows), rows[:1])

    def test_progressive_still_respects_type(self):
        rows = [item("1920 x 1080", "Scene"), item("Other resolution", "Video")]
        self.assertEqual(progressive_filter(rows, motion="video"), rows[1:])

    def test_diverse_candidates_do_not_exhaust_one_tier_first(self):
        ideal1 = item("1080 x 1920")
        ideal2 = item("1440 x 2560")
        fallback = item("Other resolution")
        self.assertEqual(list(diverse_candidates([ideal1, ideal2, fallback])),
                         [ideal1, fallback, ideal2])


if __name__ == "__main__":
    unittest.main()
