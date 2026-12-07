from logzero import logger
from lxml.etree import Element

from filing.filers import Filer
from fp2md.book.book_handlers import BookHandler, RootHandler, ChapterHandler, TopicHandler
from fp2md.book.chapter_writer import ChapterWriter
from fp2md.visitor import MapVisitor


class Author(MapVisitor):
    def __init__(self, filer: Filer, map_directory):
        MapVisitor.__init__(self)
        writer = ChapterWriter(filer, map_directory)
        self.at_first_chapter = True
        self.has_front_matter = False
        self.handlers = BookHandler.build(writer, RootHandler, ChapterHandler, TopicHandler)

    def start_converting(self, node: Element, depth):
        logger.debug('converting %s' % node)
        for handler in self.handlers:
            if handler.can_handle(node, depth):
                handler.start_converting(node, depth)
                return
        raise ValueError('cannot handle node %s depth:%d' % (node.get('TEXT'), depth)) # pragma: no cover

    def finish_converting(self, node: Element, depth):
        for handler in self.handlers:
            if handler.can_handle(node, depth):
                handler.finish_converting(node, depth)
                return
        raise ValueError('cannot handle node %s depth:%d' % (node.get('TEXT'), depth)) # pragma: no cover


