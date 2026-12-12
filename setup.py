"""Inclou la configuració del repositori a la distribució sense duplicar-la al codi font."""

from setuptools import find_packages, setup

setup(
    packages=find_packages(include=["muscledecode", "muscledecode.*"]) + ["muscledecode._defaults"],
    package_dir={"muscledecode._defaults": "config"},
)
