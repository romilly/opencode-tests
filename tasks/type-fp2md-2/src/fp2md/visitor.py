from abc import ABC, abstractmethod
from lxml import etree
from lxml.etree import Element


class MapVisitor(ABC):

    def visit(self, map_contents):
        fm = etree.XML(map_contents)
        root = fm.find('node')
        self.visit_node(root)

    def visit_node(self, node: Element, depth: int = 0):
        self.start_converting(node, depth)
        for child in node.findall('node'):
            self.visit_node(child, depth+1)
        self.finish_converting(node, depth)

    @abstractmethod
    def start_converting(self, node: Element, depth: int):
        pass

    @abstractmethod
    def finish_converting(self, node: Element, depth: int):
        pass