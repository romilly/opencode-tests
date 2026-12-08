import unittest

from hamcrest import assert_that, contains_string, has_key

from filing.filers import MockFiler
from fp2md.book.author import Author


class AuthorTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_filer = MockFiler('foo')
        self.author = Author(self.mock_filer, '')

    def test_files_chapters(self):
        contents = """
            <map>
                <node>
                    <node TEXT='Introduction'>
                        <node TEXT='About the author'/>
                    </node>
                    <node TEXT='Interesting stuff'/>
                </node>
            </map>"""
        self.author.visit(contents)
        self.assertEqual(5, len(self.mock_filer.contents()))
        contents = self.mock_filer.contents()['manuscript/010-Introduction.md']
        assert_that(contents, contains_string('# Introduction'))
        assert_that(contents, contains_string('## About the author'))
        contents = self.mock_filer.contents()['manuscript/020-Interesting-stuff.md']
        assert_that(contents, contains_string('# Interesting stuff'))

    def test_files_http_link(self):
        self.mock_filer.file('author.jpg', 'dummy jpeg file')
        contents = """
            <map>
                <node>
                    <node TEXT='Introduction'>
                        <node TEXT='Romilly' LINK='author.jpg'/>
                    </node>
                </node>
            </map>"""
        self.author.visit(contents)
        intro = self.mock_filer.contents()['manuscript/010-Introduction.md']
        assert_that(intro, contains_string('[Romilly](resources/images/author.jpg)'))
        assert_that(self.mock_filer.contents(), has_key('manuscript/resources/images/author.jpg'))
