"""timeparse.resolve: synthetic strings only.

Reference moment for most tests: Wednesday 2026-09-09 10:00 IST.
The current week runs Mon 2026-09-07 .. Sun 2026-09-13.
"""
import unittest
from datetime import date, datetime, timedelta, timezone

from coldstart import timeparse
from coldstart.timeparse import resolve

IST = timezone(timedelta(hours=5, minutes=30))
REF = datetime(2026, 9, 9, 10, 0, tzinfo=IST)


def d(m, day, y=2026):
    return date(y, m, day)


class Relative(unittest.TestCase):
    def check(self, text, expected, ref=REF):
        self.assertEqual(resolve(text, ref), expected, text)

    def test_today(self):
        for t in ("send it today", "Tonight pls", "aaj kar dena", "aj hi bhej do",
                  "by today EOD", "आज भेज दो", "আজ পাঠাবো"):
            self.check(t, d(9, 9))

    def test_tomorrow(self):
        for t in ("tomorrow", "by tmrw pls", "tmr morning", "kal bhej dunga", "kal pakka karungi",
                  "kal milte hai", "kl aa jana", "kal pathabo", "कल आऊंगा"):
            self.check(t, d(9, 10))

    def test_yesterday_and_past_kal(self):
        for t in ("yesterday", "kal bhej diya tha", "kal gaya tha market", "kal call kiya",
                  "kal hi ho gaya", "kal gelam okhane", "kal was crazy"):
            self.check(t, d(9, 8))

    def test_parso(self):
        self.check("parso aayega", d(9, 11))
        self.check("parson tak ho jayega", d(9, 11))
        self.check("parso aaya tha", d(9, 7))
        self.check("day after tomorrow", d(9, 11))
        self.check("porshu debo", d(9, 11))

    def test_kal_inside_other_words_ignored(self):
        self.check("kalakand lana", None)
        self.check("skal", None)

    def test_in_n_days(self):
        self.check("in 2 days", d(9, 11))
        self.check("3 din mein", d(9, 12))
        self.check("after 10 days", d(9, 19))

    def test_next_week_and_month(self):
        for t in ("next week", "agle hafte", "agle week tak", "next wk"):
            self.check(t, d(9, 14))   # Monday of next week
        self.check("next month", d(10, 1))
        self.check("end of month", d(9, 30))
        self.check("month end tak", d(9, 30))

    def test_weekend(self):
        self.check("this weekend", d(9, 12))
        self.check("over the weekend", d(9, 12))


class Weekdays(unittest.TestCase):
    def check(self, text, expected):
        self.assertEqual(resolve(text, REF), expected, text)

    def test_plain_weekday_is_next_occurrence(self):
        self.check("by friday", d(9, 11))
        self.check("Friday ko milte", d(9, 11))
        self.check("on monday", d(9, 14))
        self.check("thursday", d(9, 10))

    def test_same_weekday_means_next_week_unless_this(self):
        self.check("wednesday", d(9, 16))
        self.check("this wednesday", d(9, 9))

    def test_next_weekday(self):
        # "next X": the X of next week. Friday 11th is still this week, so next Friday is the 18th.
        self.check("next friday", d(9, 18))
        # Monday 14th is already next week.
        self.check("next monday", d(9, 14))

    def test_last_weekday(self):
        self.check("last friday", d(9, 4))

    def test_abbreviations_need_a_cue(self):
        self.check("by fri", d(9, 11))
        self.check("on thurs", d(9, 10))
        self.check("till sat", d(9, 12))
        self.check("sat down with them", None)
        self.check("sun was harsh", None)
        self.check("mon kharap", None)

    def test_hindi_weekdays(self):
        self.check("shukravar ko", d(9, 11))
        self.check("somvar tak", d(9, 14))


class AbsoluteDates(unittest.TestCase):
    def check(self, text, expected, ref=REF):
        self.assertEqual(resolve(text, ref), expected, text)

    def test_day_month_words(self):
        self.check("2nd sep", d(9, 2))
        self.check("27 sept", d(9, 27))
        self.check("by 27th September", d(9, 27))
        self.check("sep 27", d(9, 27))
        self.check("Oct 3rd ko", d(10, 3))
        self.check("3 oct 2027", d(10, 3, 2027))
        self.check("3 oct '27", d(10, 3, 2027))
        self.check("15 sep 10 baje", d(9, 15))
        self.check("15 sep 1500 dena", d(9, 15))
        self.check("15-june-2025", d(6, 15, 2025))
        self.check("june 15, 2025", d(6, 15, 2025))

    def test_numeric(self):
        self.check("15/09", d(9, 15))
        self.check("15/9", d(9, 15))
        self.check("5/09", d(9, 5))
        self.check("15/09/2026", d(9, 15))
        self.check("15/09/26", d(9, 15))
        self.check("15-09-2026", d(9, 15))
        self.check("15.09.2026", d(9, 15))

    def test_numeric_false_positives(self):
        for t in ("1/2 kg", "3/4 log aa rahe", "10.30 pe milte", "5-6 days", "10-12 people",
                  "31/02", "score 2/3", "rs 1500/-", "2nd one is better", "may be later"):
            self.check(t, None)

    def test_year_rollover(self):
        dec = datetime(2026, 12, 28, 12, 0, tzinfo=IST)
        self.check("2 jan", d(1, 2, 2027), dec)
        self.check("05/01", d(1, 5, 2027), dec)
        jan = datetime(2027, 1, 3, 12, 0, tzinfo=IST)
        self.check("28 dec", d(12, 28, 2026), jan)


class Interface(unittest.TestCase):
    def test_unix_ref_is_read_in_ist(self):
        # 2026-09-08 20:00 UTC is already 2026-09-09 01:30 IST.
        ts = int(datetime(2026, 9, 8, 20, 0, tzinfo=timezone.utc).timestamp())
        self.assertEqual(resolve("today", ts), d(9, 9))
        self.assertEqual(resolve("tomorrow", ts), d(9, 10))

    def test_naive_datetime_is_treated_as_ist(self):
        self.assertEqual(resolve("today", datetime(2026, 9, 9, 23, 0)), d(9, 9))

    def test_empty(self):
        self.assertIsNone(resolve("", REF))
        self.assertIsNone(resolve(None, REF))
        self.assertIsNone(resolve("ok thanks", REF))

    def test_first_expression_wins_and_all_are_listed(self):
        text = "did it yesterday, next one by friday"
        self.assertEqual(resolve(text, REF), d(9, 8))
        found = [x.date for x in timeparse.resolve_all(text, REF)]
        self.assertEqual(found, [d(9, 8), d(9, 11)])

    def test_day_after_tomorrow_not_read_as_tomorrow(self):
        self.assertEqual(len(timeparse.resolve_all("day after tomorrow", REF)), 1)


if __name__ == "__main__":
    unittest.main()
