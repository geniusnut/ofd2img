import unittest

from core.surface import _decode_text, _delta_offsets, _parse_delta


class DeltaLayoutTest(unittest.TestCase):
    def test_trailing_return_does_not_move_last_character(self):
        name = "西安市浐灞生态区秦秦酒水便利店（个体工商户）"
        dx = _parse_delta("g 21 3.175 -66.675")
        dy = _parse_delta("g 21 0 3.1718")

        offsets = _delta_offsets(name, dx, 3.175)

        self.assertEqual(len(offsets), len(name))
        self.assertEqual(offsets[0], 0.0)
        self.assertAlmostEqual(offsets[-1], 21 * 3.175)
        self.assertEqual(_delta_offsets(name, dy, 0.0)[-1], 0.0)

    def test_other_invoice_name_keeps_character_order(self):
        name = "上海阑途信息技术有限公司"
        offsets = _delta_offsets(name, _parse_delta("g 11 3.175 -34.925"), 3.175)

        self.assertEqual(offsets[0], 0.0)
        self.assertAlmostEqual(offsets[-1], 11 * 3.175)

    def test_leading_offset_is_preserved(self):
        # The CESA invoice title stores one leading offset plus one gap for
        # each character instead of n-1 gaps plus a trailing value.
        title = "电子发票（"
        offsets = _delta_offsets(
            title, _parse_delta("13.33 26.66 26.66 26.66 26.66"), 26.66
        )

        expected = [13.33, 39.99, 66.65, 93.31, 119.97]
        for actual, wanted in zip(offsets, expected):
            self.assertAlmostEqual(actual, wanted)

    def test_mid_string_line_break(self):
        text = "买票请到12306 发货请到95306中国铁路祝您旅途愉快"
        dx = _parse_delta(
            "4.2333 4.2333 4.2333 4.2333 2.1167 2.1167 2.1167 2.1167 "
            "2.1167 2.1167 4.2333 4.2333 4.2333 4.2333 2.1167 2.1167 "
            "2.1167 2.1167 -47.6247 4.2333 4.2333 4.2333 4.2333 4.2333 "
            "4.2333 4.2333 4.2333 4.2333"
        )
        dy = _parse_delta("0 " * 18 + "4.2291 " + "0 " * 9)

        x_offsets = _delta_offsets(text, dx, 4.2333)
        y_offsets = _delta_offsets(text, dy, 0.0)

        self.assertAlmostEqual(x_offsets[19], 55.0334 - 47.6247)
        self.assertAlmostEqual(y_offsets[19], 4.2291)
        self.assertAlmostEqual(x_offsets[18], 55.0334)
        self.assertEqual(y_offsets[18], 0.0)

    def test_short_delta_repeats_last_value(self):
        offsets = _delta_offsets("2.88", _parse_delta("g 1 1.5875"), 3.175)
        expected = [0.0, 1.5875, 3.175, 4.7625]
        for actual, wanted in zip(offsets, expected):
            self.assertAlmostEqual(actual, wanted)

    def test_ofd_text_escapes(self):
        self.assertEqual(_decode_text("A\\0020B"), "A B")


if __name__ == "__main__":
    unittest.main()
