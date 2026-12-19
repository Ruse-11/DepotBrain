import unittest

from counting.detector import merge_duplicates, tile_spans
from counting.geometry import Detection, region_of_interest


class RegionTests(unittest.TestCase):
    def test_region_leaves_room_for_bodies_above_the_zone(self):
        zone = [(0.25, 0.5), (0.75, 0.5), (0.75, 0.9), (0.25, 0.9)]
        self.assertEqual(region_of_interest([zone], (1000, 1000)), (210, 300, 790, 920))

    def test_region_stays_inside_the_picture(self):
        zone = [(0, 0), (1, 0), (1, 1), (0, 1)]
        self.assertEqual(region_of_interest([zone], (640, 480)), (0, 0, 640, 480))
        self.assertEqual(region_of_interest(None, (640, 480)), (0, 0, 640, 480))


class TileTests(unittest.TestCase):
    def test_pieces_overlap_and_cover_the_whole_span(self):
        spans = tile_spans(100, 2100, 800)
        self.assertEqual((spans[0][0], spans[-1][1]), (100, 2100))
        for (_, end), (start, _) in zip(spans, spans[1:]):
            self.assertLess(start, end)

    def test_short_span_is_one_piece(self):
        self.assertEqual(tile_spans(0, 300, 384), [(0, 300)])

    def test_same_person_from_two_pieces_is_counted_once(self):
        whole = Detection(100, 100, 200, 400, 0.9)
        again = Detection(104, 102, 203, 396, 0.6)
        part = Detection(110, 105, 190, 220, 0.5)  # head and chest only
        neighbour = Detection(180, 100, 280, 400, 0.7)
        kept = merge_duplicates([part, again, neighbour, whole], 0.5, 0.9)
        self.assertEqual(kept, [whole, neighbour])


if __name__ == "__main__":
    unittest.main()
