"""text cleaning, mentions and media placeholders: synthetic strings only."""
import unittest

from coldstart import text


class Clean(unittest.TestCase):
    def test_zero_width_only_name_becomes_empty(self):
        self.assertEqual(text.clean("‎"), "")
        self.assertEqual(text.clean("​⁠ ﻿"), "")

    def test_strips_invisible_characters(self):
        self.assertEqual(text.clean("Hi​ there⁠"), "Hi there")
        self.assertEqual(text.clean("⁨Name⁩ here"), "Name here")
        self.assertEqual(text.clean("soft­hyphen"), "softhyphen")

    def test_nfkc(self):
        self.assertEqual(text.clean("Ｆｕｌｌ"), "Full")   # full-width letters
        self.assertEqual(text.clean("ﬁle"), "file")                    # ligature

    def test_whitespace_collapsed(self):
        self.assertEqual(text.clean("  a \n\n b\t c  "), "a b c")

    def test_fold_is_lowercase_clean(self):
        self.assertEqual(text.fold("Pls  SEND​ it"), "pls send it")

    def test_non_latin_kept(self):
        self.assertEqual(text.clean("कल  भेज दो"), "कल भेज दो")
        self.assertEqual(text.clean(None), "")


class Mentions(unittest.TestCase):
    def test_digit_handles(self):
        self.assertEqual(text.mentions("hey @919812345678 pls check"), ["919812345678"])
        self.assertEqual(text.mentions("@12345678901234, @98765432109876!"),
                         ["12345678901234", "98765432109876"])

    def test_invisible_wrappers(self):
        self.assertEqual(text.mentions("⁨@919812345678⁩ see"), ["919812345678"])
        self.assertEqual(text.mentions("@⁠919812345678"), ["919812345678"])

    def test_not_mentions(self):
        self.assertEqual(text.mentions("mail me at abc@123456789.com"), [])
        self.assertEqual(text.mentions("@12 short"), [])
        self.assertEqual(text.mentions("price @ 500"), [])
        self.assertEqual(text.mentions(""), [])


class Media(unittest.TestCase):
    def test_placeholders(self):
        self.assertEqual(text.media_placeholder("[photo]"), "photo")
        self.assertEqual(text.media_placeholder(" [Video] "), "video")
        self.assertEqual(text.media_placeholder("[document]"), "document")

    def test_not_placeholders(self):
        self.assertIsNone(text.media_placeholder("[photo] see this"))
        self.assertIsNone(text.media_placeholder("photo"))
        self.assertIsNone(text.media_placeholder(""))


if __name__ == "__main__":
    unittest.main()
