import sys
import types
import unittest
from unittest.mock import MagicMock

for mod_name in ("cairocffi", "cssselect2", "defusedxml", "fontTools", "fontTools.ttLib", "PIL", "PIL.Image"):
    if mod_name not in sys.modules:
        sys.modules[mod_name] = types.ModuleType(mod_name)
if not hasattr(sys.modules["defusedxml"], "ElementTree"):
    sys.modules["defusedxml"].ElementTree = MagicMock()

if "core.surface" not in sys.modules:
    surf_stub = types.ModuleType("core.surface")
    surf_stub.cairo = MagicMock()
    for fn in ("cairo_image", "cairo_layer", "cairo_path", "cairo_text"):
        setattr(surf_stub, fn, MagicMock())
    sys.modules["core.surface"] = surf_stub

if "core.resources" not in sys.modules:
    res_stub = types.ModuleType("core.resources")
    for name in ("DrawParams", "Fonts", "MultiMedias", "Images"):
        setattr(res_stub, name, {})
    for fn in ("res_add_drawparams", "res_add_font", "res_add_multimedia"):
        setattr(res_stub, fn, MagicMock())
    sys.modules["core.resources"] = res_stub

from core.document import OFDDocument, OFDPage, Surface


class TestNoneNodeHandling(unittest.TestCase):
    def test_cairo_draw_ignores_none_node(self):
        page = MagicMock()
        surface = Surface(page, "test")
        cr = MagicMock()
        surface.cairo_draw(cr, None)
        cr.save.assert_not_called()

    def test_cairo_draw_ignores_none_child_node(self):
        page = MagicMock()
        surface = Surface(page, "test")
        cr = MagicMock()
        parent = types.SimpleNamespace(tag="Content", attr={}, children=[None])
        surface.cairo_draw(cr, parent)

    def test_parse_res_node_ignores_none_node(self):
        doc = OFDDocument.__new__(OFDDocument)
        doc._zf = MagicMock()
        doc._parse_res_node(None)

    def test_ofd_page_accepts_none_page_node(self):
        parent = types.SimpleNamespace(name="Doc_0", physical_box=[0.0, 0.0, 210.0, 297.0])
        page = OFDPage(parent, "Page_0", "1", None, None)
        self.assertIsNone(page.page_node)
        self.assertEqual(page.physical_box, [0.0, 0.0, 210.0, 297.0])


if __name__ == "__main__":
    unittest.main()
