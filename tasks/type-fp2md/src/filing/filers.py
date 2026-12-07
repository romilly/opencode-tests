from abc import ABC, abstractmethod
import os
import shutil
from os.path import normpath


class Filer(ABC):

    def __init__(self, target_directory: str):
        self.target_directory = target_directory

    @abstractmethod
    def file(self, file_name: str, text: str):
        pass

    @abstractmethod
    def copy_file(self, source_path: str, target_file_name: str):
        pass

    @abstractmethod
    def create_dirs(self, *local_paths):
        pass


class FSFiler(Filer):
    def __init__(self, target_directory: str):
        Filer.__init__(self, target_directory)

    def copy_file(self, source_path: str, target_file_name: str):
        target_path = normpath(self.target_file(target_file_name))
        source_path = normpath(source_path)
        if source_path == target_path: # pragma: no cover
            return
        shutil.copyfile(source_path, target_path)

    def create_dirs(self, *local_paths: str):
        for local_path in local_paths:
            os.makedirs(os.path.join(self.target_directory, local_path), exist_ok=True)

    def file(self, file_name: str, text: str):
        path = self.target_file(file_name)
        with open(path, 'w') as md:
            md.write(text)

    def target_file(self, file_name: str):
        path = os.path.join(self.target_directory, file_name)
        return path


class MockFiler(Filer):
    def create_dirs(self, *local_paths):
        pass

    def __init__(self, target_directory: str):
        Filer.__init__(self, target_directory)
        self._contents = {}

    def file(self, file_path: str, contents: str):
        self._contents[file_path] = contents

    def contents(self):
        return self._contents

    def copy_file(self, source_path: str, target_file_name: str):
        self._contents[target_file_name] = self._contents[source_path]
