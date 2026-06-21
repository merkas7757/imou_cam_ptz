"""Pytest configuration: make the bundled ``imouapi`` library importable.

The integration's top-level ``custom_components/imou_cam_ptz/__init__.py``
imports Home Assistant, which we don't want to require for unit tests. By
putting the package directory on ``sys.path``, ``imouapi`` imports as a
standalone package (its ``__init__.py`` is empty, so there are no side effects).
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_IMOU_PKG = os.path.join(_HERE, os.pardir, "custom_components", "imou_cam_ptz")
sys.path.insert(0, os.path.abspath(_IMOU_PKG))