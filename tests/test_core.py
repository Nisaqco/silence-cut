import unittest

from silence_cut.core import (apply_drops, apply_end, apply_pauses, parse_silences,
                              speech_segments, total)

LOG = """
[silencedetect @ 0x1] silence_start: 0
[silencedetect @ 0x1] silence_end: 1.2 | silence_duration: 1.2
[silencedetect @ 0x1] silence_start: 4.0
[silencedetect @ 0x1] silence_end: 5.0 | silence_duration: 1.0
[silencedetect @ 0x1] silence_start: 9.5
"""


class CoreTests(unittest.TestCase):
    def test_parse_silences_closes_trailing_silence(self):
        self.assertEqual(parse_silences(LOG, 10.0), [(0.0, 1.2), (4.0, 5.0), (9.5, 10.0)])

    def test_speech_segments_pad_and_invert(self):
        segs = speech_segments(parse_silences(LOG, 10.0), 10.0, pad=0.1)
        self.assertEqual([[round(a, 2), round(b, 2)] for a, b in segs], [[1.1, 4.1], [4.9, 9.6]])
        self.assertAlmostEqual(total(segs), 7.7)

    def test_close_segments_merge(self):
        segs = speech_segments([(2.0, 2.1)], 5.0, pad=0.1)
        self.assertEqual(segs, [[0.0, 5.0]])

    def test_tiny_segments_dropped(self):
        segs = speech_segments([(0.0, 1.0), (1.1, 5.0)], 5.0, pad=0.0, min_seg=0.25)
        self.assertEqual(segs, [])

    def test_drop_removes_inner_range(self):
        self.assertEqual(apply_drops([[0.0, 10.0]], [(3.0, 5.0)]), [[0.0, 3.0], [5.0, 10.0]])
        self.assertEqual(apply_drops([[3.1, 4.9]], [(3.0, 5.0)]), [])

    def test_end_trims(self):
        self.assertEqual(apply_end([[0.0, 4.0], [5.0, 9.0]], 6.0), [[0.0, 4.0], [5.0, 6.0]])
        self.assertEqual(apply_end([[0.0, 4.0]], None), [[0.0, 4.0]])

    def test_pause_kept_before_word(self):
        segs = apply_pauses([[0.0, 2.0], [3.0, 5.0]], [3.0])
        self.assertEqual(segs, [[0.0, 2.0], [2.5, 5.0]])


if __name__ == "__main__":
    unittest.main()
