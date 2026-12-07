import os
import re
from abc import ABC

from lxml.etree import Element

from fp2md.book.chapter_writer import ChapterWriter
from fp2md.book.document import Cover, Chapter
from fp2md.helpers import read
from fp2md.node_handlers import NodeHandler


class BookHandler(NodeHandler, ABC):
    def __init__(self, writer: ChapterWriter):
        self.writer = writer

    @classmethod
    def build(cls, writer: ChapterWriter, *handler_classes):
        handlers = [handler_class(writer) for handler_class in handler_classes]
        return handlers

    def convert_html_in(self, node: Element):
        html = node.find('richcontent')
        self.writer.add_converted_html(html)

    def get_attribute(self, node: Element, name: str):
        attributes = node.xpath('attribute[@NAME="%s"]' % name)
        if len(attributes) == 0:
            return None
        return attributes[0].get('VALUE')

    def icons_in(self, node):
        result = []
        icons = node.findall('icon')
        if len(icons):
            for icon in icons:
                result.append(icon.get('BUILTIN'))
        return result



class RootHandler(BookHandler):
    def finish_converting(self, node: Element, depth: int):
        self.writer.list_chapters()

    def can_handle(self, node: Element, depth: int):
        return depth == 0

    def start_converting(self, node: Element, depth):
        title = node.get('TEXT')
        title = title.replace('\n', ' ') if title else ''
        cover = Cover(title, 'Romilly Cocking')
        self.writer.start_markdown_document(cover, False, False)
        self.writer.finish_document()


class ChapterHandler(BookHandler):
    def __init__(self, writer: ChapterWriter):
        BookHandler.__init__(self, writer)
        self.chapter_number = 1

    def finish_converting(self, node: Element, depth: int):
        self.writer.finish_document()

    def start_converting(self, node: Element, depth: int):
        icons = self.icons_in(node)
        is_in_sample = 'button_ok' in icons
        is_in_book = 'button_cancel' not in icons
        chapter = Chapter(node.get('TEXT'), self.chapter_number)
        self.writer.start_markdown_document(chapter, is_in_book, is_in_sample)
        self.convert_html_in(node)
        self.chapter_number += 1

    def can_handle(self, node: Element, depth):
        return depth == 1


class TopicHandler(BookHandler):
    LANGUAGES = {
        'sh': 'bash',
        'c': 'c',
        'py': 'python',
    }

    def start_converting(self, node: Element, depth: int):
        if 'broken-line' in self.icons_in(node):
            self.new_page()
        if 'image' not in self.icons_in(node):
            self.writer.append_heading(node.get('TEXT'), depth)
        self.convert_html_in(node)
        self.handle_link(node)

    def can_handle(self, node: Element, depth: int):
        return depth > 1

    def handle_link(self, node):
        link_text = node.get('LINK')
        if link_text is None or link_text.startswith('http'):
            return # TODO: handle web links
        _, extension = os.path.splitext(link_text)
        extension = extension[1:]
        if extension in ['jpg','jpeg','png','gif','svg']:
            self.writer.add_image(link_text,
                                  self.writer.map_directory,
                                  node.get('TEXT'),
                                  self.get_attribute(node, 'width'))
            return
        if extension in self.LANGUAGES:
            language = self.LANGUAGES[extension]
            code = self.get_code_span(node)
            self.writer.append_code(code, language)
        if extension == 'md':
            self.writer.append_text(self.read_from_map_link(node))
        return

    def finish_converting(self, node: Element, depth: int):
        pass

    def new_page(self):
        self.writer.new_page()

    def read_from_map_link(self, node: Element):
        link_text = node.get('LINK')
        file_source = os.path.join(self.writer.map_directory, link_text)
        text = read(file_source)
        return text

    def get_code_span(self, node: Element):
        code = self.read_from_map_link(node)
        start_text = self.get_attribute(node, 'start')
        end_text = self.get_attribute(node, 'end')
        if start_text is None and end_text is None: # we want it all!
            return code
        code_lines = code.split('\n')
        start_re = re.compile(start_text or '') # '' matches anything
        end_re = re.compile(end_text or '$^') # '$^' can't ever match!
        start_line = 0
        end_line = len(code_lines)
        for line_number, line in enumerate(code_lines):
            if start_re.search(line):
                start_line = line_number
                break
        for line_number, line in enumerate(code_lines):
            if line_number > start_line and end_re.search(line):
                end_line = line_number + 1
                break
        return '\n'.join(code_lines[start_line:end_line])


