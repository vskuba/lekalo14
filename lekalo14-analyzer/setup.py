"""Build the analyzer wheel: the tests stay in the folder, not in the wheel."""
from setuptools import setup
from setuptools.command.build_py import build_py as _build_py


class build_py(_build_py):
    """The wheel carries no test files."""

    def find_package_modules(self, package, package_dir):
        """All modules of the package except the tests."""
        return [(name, file, path) for name, file, path in
                super().find_package_modules(package, package_dir)
                if not file.endswith('_test') and file != 'conftest']


setup(cmdclass={'build_py': build_py})
