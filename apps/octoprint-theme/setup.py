# Packaging of the OctoPrint plugin "Mnemosyneum Theme" (see octoprint_mnemosyneum_theme/__init__.py).
from setuptools import setup

setup(
    name="OctoPrint-MnemosyneumTheme",
    version="1.0.3",
    description="OctoPrint in the look of the Mnemosyneum dashboard",
    packages=["octoprint_mnemosyneum_theme"],
    package_data={"octoprint_mnemosyneum_theme": ["static/css/*.css"]},
    include_package_data=True,
    entry_points={"octoprint.plugin": ["mnemosyneum_theme = octoprint_mnemosyneum_theme"]},
    python_requires=">=3,<4",
)
