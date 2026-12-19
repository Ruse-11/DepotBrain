import unittest

from counting.dwell import DwellFilter
from counting.geometry import Detection, filter_to_zone, point_in_polygon

SQUARE = [(0, 0), (100, 0), (100, 100), (0, 100)]


def person(x, feet_y, height=80):
    return Detection(x - 15, feet_y - height, x + 15, feet_y, 0.9)


class ZoneTests(unittest.TestCase):
    def test_point_in_polygon(self):
        self.assertTrue(point_in_polygon((50, 50), SQUARE))
        self.assertFalse(point_in_polygon((150, 50), SQUARE))

    def test_concave_polygon(self):
        l_shape = [(0, 0), (100, 0), (100, 40), (40, 40), (40, 100), (0, 100)]
        self.assertTrue(point_in_polygon((20, 80), l_shape))
        self.assertFalse(point_in_polygon((80, 80), l_shape))

    def keep(self, people, ignore=(), anchor="feet", size=(200, 200)):
        return filter_to_zone(people, [SQUARE], list(ignore), size, anchor)

    def test_only_people_standing_in_the_zone_are_kept(self):
        inside, outside = person(50, 90), person(150, 90)
        self.assertEqual(self.keep([inside, outside]), [inside])

    def test_anchor_changes_who_is_inside(self):
        # Feet below the zone, middle of the body inside it.
        det = person(50, 120)
        self.assertEqual(self.keep([det], anchor="feet"), [])
        self.assertEqual(self.keep([det], anchor="center"), [det])

    def test_feet_out_of_view_counts_if_the_zone_reaches_the_bottom_edge(self):
        # The picture is 100 high, so this box ends exactly on its bottom edge.
        cut_off = person(50, 100)
        self.assertEqual(self.keep([cut_off], size=(100, 100)), [cut_off])

    def test_poster_is_ignored_but_person_in_front_of_it_is_not(self):
        poster_area = [(20, 0), (80, 0), (80, 60), (20, 60)]
        on_poster = Detection(30, 10, 60, 55, 0.9)
        in_front = Detection(30, 10, 60, 99, 0.9)
        kept = self.keep([on_poster, in_front], ignore=[poster_area])
        self.assertEqual(kept, [in_front])


class DwellTests(unittest.TestCase):
    def run_samples(self, samples, **settings):
        """Samples are 5 seconds apart; returns the count after each one."""
        dwell = DwellFilter(**settings)
        return [dwell.update(people, i * 5.0) for i, people in enumerate(samples)]

    def test_waiting_person_counts_after_ten_seconds(self):
        standing = [(50, 90, 80)]
        self.assertEqual(self.run_samples([standing] * 4), [0, 0, 1, 1])

    def test_small_movement_is_still_the_same_person(self):
        samples = [[(50, 90, 80)], [(65, 92, 80)], [(55, 88, 80)]]
        self.assertEqual(self.run_samples(samples)[-1], 1)

    def test_walker_is_never_counted(self):
        samples = [[(50 + 200 * i, 90, 80)] for i in range(5)]
        self.assertEqual(self.run_samples(samples), [0] * 5)

    def test_one_missed_detection_does_not_drop_the_person(self):
        here = [(50, 90, 80)]
        self.assertEqual(self.run_samples([here, here, here, [], here])[3:], [1, 1])

    def test_missed_sample_before_confirmation_still_confirms(self):
        here = [(50, 90, 80)]
        self.assertEqual(self.run_samples([here, [], here, here])[-1], 1)

    def test_person_who_boards_is_dropped(self):
        here = [(50, 90, 80)]
        counts = self.run_samples([here] * 3 + [[]] * 3)
        self.assertEqual(counts[-1], 0)

    def test_two_neighbours_are_counted_separately(self):
        pair = [(50, 90, 80), (90, 90, 80)]
        self.assertEqual(self.run_samples([pair] * 3)[-1], 2)

    def test_dwell_allows_slightly_early_samples(self):
        dwell = DwellFilter()
        for now in (0.0, 4.9, 9.8):
            count = dwell.update([(50, 90, 80)], now)
        self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
