import string
from abc import ABC, abstractmethod
from datetime import datetime

from markdown_builder.document import MarkdownDocument

TABLE = str.maketrans('', '', string.punctuation)


class Document(ABC):
    def __init__(self):
        self.document = MarkdownDocument()

    def append_text(self, text):
        self.document.append_text(text)

    def append_heading(self, text, depth):
        self.document.append_heading(text+'\n', 1+depth)

    def append_image_link(self,node_text, location, decoration):
        self.document.append_image_link(node_text, location, decoration)

    def close(self):
        self.document.close()

    def contents(self):
        return self.document.contents()

    def new_page(self):
        self.document.new_page()

    @abstractmethod
    def file_name(self):
        pass


class Cover(Document):
    def __init__(self, title, author):
        Document.__init__(self)
        rendered = datetime.now().strftime('%A %d %B - %I:%M:%S %p')
        self.append_text('---\n')
        self.append_text('fontfamily: FiraSans\n')
        self.append_text('fontfamilyoptions: sfdefault\n')
        self.append_text("title: %s\n" % title)
        self.append_text("author: %s\n" % author)
        self.append_text("date: %s\n" % rendered)
        self.append_text('---\n')

    def file_name(self):
        return '000-Cover.md'


class Chapter(Document):
    def __init__(self, title: str, chapter_number: int):
        Document.__init__(self)
        self.title = title
        self.chapter_number = chapter_number
        self.new_page()
        self.append_heading(title, 0)

    def file_name(self):
        name = self.title.translate(TABLE).replace(' ', '-')
        return '%02d0-%s.md' % (self.chapter_number, name)


