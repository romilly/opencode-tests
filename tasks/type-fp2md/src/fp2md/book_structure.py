import os

from filing.filers import Filer


class BookStructure:
    MANUSCRIPT = 'manuscript'
    RESOURCES = 'resources'
    IMAGES = os.path.join(RESOURCES, 'images')
    CODE = os.path.join(RESOURCES, 'code')

    # def __init__(self, filer: Filer=None):
    #     # self.filer = filer
    #     pass

    def chapter_path(self, file_name: str):
        return os.path.join(self.MANUSCRIPT, file_name)

    def image_path(self, target_file_name):
        return os.path.join(self.MANUSCRIPT, self.IMAGES,target_file_name)

    def relative_image_location(self, link_text):
        return os.path.join(self.IMAGES,
                            os.path.basename(link_text))

    def dirs(self):
        return list(os.path.join(self.MANUSCRIPT, directory)
                    for directory in [self.RESOURCES, self.IMAGES, self.CODE])

    def sample_location(self):
        return self.chapter_path('Sample.txt')

    def book_location(self):
        return self.chapter_path('Book.txt')
