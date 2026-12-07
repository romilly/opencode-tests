import os
from xml.etree.ElementTree import tostring
from html2text import html2text

from filing.filers import Filer
from fp2md.book.document import Document
from fp2md.book_structure import BookStructure


class ChapterWriter:
    def __init__(self, filer: Filer, map_directory: str):
        self.book_structure = BookStructure()
        self.filer = filer
        self.map_directory = map_directory
        self.current_document = None
        self.has_front_matter = False
        self.book_chapters = []
        self.sample_chapters = []
        self.filer.create_dirs(*self.book_structure.dirs())

    def append_text(self, text):
        self.current_document.append_text(text)

    def start_markdown_document(self, document: Document, is_in_book=True, is_in_sample=False):
        self.current_document = document
        if is_in_sample:
            self.sample_chapters.append(document.file_name())
        if is_in_book:
            self.book_chapters.append(document.file_name())

    def new_page(self):
        self.current_document.new_page()

    def list_chapters(self):
        self.filer.file(self.book_structure.book_location(), '\n'.join(self.book_chapters))
        self.filer.file(self.book_structure.sample_location(), '\n'.join(self.sample_chapters))

    def add_converted_html(self, html):
        if html is not None and len(html):
            self.current_document.append_text(convert_html2text(html))

    def add_image(self, link_text: str, directory: str, node_text: str, width):
        file_source = os.path.join(directory, link_text)
        self.filer.copy_file(file_source, self.book_structure.image_path(os.path.basename(link_text)))
        decoration = '{ width=%s }' % width if width else '{ width=75% }'
        self.current_document.append_image_link(node_text,
                                                self.book_structure.relative_image_location(link_text),
                                                decoration)

    def append_heading(self, text: str, depth: int):
        if text is not None:
            self.current_document.append_heading(text, depth)

    def append_code(self, code: str,  language: str):
        self.append_text('\n\n```%s\n' % language)
        self.append_text(code)
        self.append_text('\n```\n')

    def finish_document(self):
        self.filer.file(self.book_structure.chapter_path(self.current_document.file_name()),
                        self.current_document.contents())
        self.current_document.close()


def convert_html2text(element):
    return html2text(tostring(element).decode('utf-8'))