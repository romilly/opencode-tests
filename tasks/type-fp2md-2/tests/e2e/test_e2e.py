import os
import shutil
from unittest import TestCase
from hamcrest import assert_that, contains_string, is_not
from convert import convert
from os.path import join, exists, isfile

# As an end-to-end test, this needs to muck about with the file system.:(
from filing.filers import FSFiler

DATA_DIRECTORY = 'tests/test-data'
TEST_DIRECTORY = join(DATA_DIRECTORY,'generated')
MANUSCRIPT =  join(TEST_DIRECTORY, 'manuscript')
IMAGES = join(MANUSCRIPT, 'resources', 'images')


def prepare_test_directories():
    if os.path.exists(TEST_DIRECTORY):  # pragma: no cover
        shutil.rmtree(TEST_DIRECTORY)


def contents_of_manuscript(file_name):
    path = join(MANUSCRIPT, file_name)
    with open(path) as file_to_read:
        return file_to_read.read()


def check_file_contains(chapter, *texts):
    md = contents_of_manuscript(chapter)
    for text in texts:
        assert_that(md, contains_string(text))


def check_file_excludes(chapter, *texts):
    md = contents_of_manuscript(chapter)
    for text in texts:
        assert_that(md, is_not(contains_string(text)))


def check_image(image_name):
    full_image_path = os.path.join(IMAGES, image_name)
    assert_that(exists(full_image_path) and isfile(full_image_path), 'file <%s> expected but does not exist' % image_name)


class ConverterTest(TestCase):
    def setUp(self) -> None:
        prepare_test_directories()

    def test_converts_simple_map(self):
        test_map = 'MyBook.mm'
        self.convert_test_map(test_map)
        check_file_contains('000-Cover.md', 'title: My Book')
        check_file_contains('010-Introduction.md',
                            '\n\n\\newpage\n\n\n# Introduction\n\n', 'This is a test book')
        check_file_contains('020-Chapter-One.md',
                            '\n\n\\newpage\n\n\n# Chapter One\n\nText for chapter one\n',
                            '# Author Guide')
        check_file_excludes('020-Chapter-One.md',"don't")
        check_file_contains('Book.txt', '010-Introduction.md', '020-Chapter-One.md','030-Chapter-Two.md')
        check_image('road_sign.png')

    def test_handles_code_spans(self):
        test_map = 'MyBookOfCode.mm'
        self.convert_test_map(test_map)
        check_file_contains('010-Chapter-1.md', 'python','# start here')
        check_file_contains('020-Chapter-2.md', 'python', '# that is all!')
        check_file_excludes('020-Chapter-2.md', '# start here')
        check_file_contains('030-Chapter-3.md', 'python', '# start here', 'class', 'Hello')
        check_file_excludes('030-Chapter-3.md', '# bye bye')
        check_file_contains('040-Chapter-4.md', 'python', 'greet', 'Hello')
        check_file_excludes('040-Chapter-4.md', 'class', '# start here', '# bye bye')

    def test_handles_real_map(self):
        test_map = 'BrainRules.mm'
        self.convert_test_map(test_map)


    @staticmethod
    def convert_test_map(test_map):
        source = join(DATA_DIRECTORY, 'source')
        fs_filer = FSFiler(TEST_DIRECTORY)
        convert(os.path.join(source, test_map), fs_filer)


