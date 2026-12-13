import re

from app.version import APP_VERSION


def test_app_version_uses_major_minor_patch_format():
    assert re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", APP_VERSION)
