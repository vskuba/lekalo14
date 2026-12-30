"""Build the analyzer wheel: the tests stay in the folder, not in the wheel."""
import os

from setuptools import setup
from setuptools.command.build_py import build_py as _build_py

TEST_SUFFIXES = ('_test.py', '_test.go', '_test.js', '_test.php')


def is_test(name):
    """Whether a file of the package is a test of Python, Go, JavaScript or PHP."""
    base = os.path.basename(name)
    return base == 'conftest.py' or base.endswith(TEST_SUFFIXES)


class build_py(_build_py):
    """The wheel carries no test files."""

    def find_package_modules(self, package, package_dir):
        """All modules of the package except the tests."""
        return [(name, module, path) for name, module, path in
                super().find_package_modules(package, package_dir)
                if not is_test(module + '.py')]

    def exclude_data_files(self, package, src_dir, files):
        """All data files of the package except the tests."""
        return [path for path in super().exclude_data_files(package, src_dir, files)
                if not is_test(path)]


setup(cmdclass={'build_py': build_py})
