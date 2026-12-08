import unittest
from hamcrest import assert_that, equal_to
from fp2md.wc import wc


class WcCase(unittest.TestCase):
    def test_wc_returns_word_count(self):
        assert_that(wc('tests/test-data/source/authoring.md'), equal_to(398))
        assert_that(wc('tests/no_such_file.md'), equal_to(0))
