import platform
import gi
import os

from PIL import Image as PILImage

from .errors import OFDConversionError

gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import PangoCairo
import cairo
from subprocess import Popen, PIPE


Fonts = {}
MultiMedias = {}
Images = {}
DrawParams = {}
font_map = PangoCairo.font_map_get_default()
Cairo_Font_Family_Names = [f.get_name() for f in font_map.list_families()]
# print(Cairo_Font_Family_Names)
print(
    [
        f.get_name()
        for f in font_map.list_families()
        if "sun" in f.get_name().lower()
        or "cour" in f.get_name().lower()
        or "kai" in f.get_name().lower()
    ]
)

OFD_FONT_MAP = {
    "楷体": ["KaiTi", "Kai"],
    "KaiTi": ["KaiTi", "Kai"],
    "宋体": ["SimSun", "FangSong", "STSong"],
    "Courier New": ["Courier New", "Courier"],
}


class ResNotFoundException(Exception):
    """
    资源文件找不到
    """

    pass


class Font(object):
    ID = ""
    FontName = ""
    FamilyName = ""

    def __init__(self, attr):
        self.ID = attr["ID"] if "ID" in attr else ""
        self.FontName = attr["FontName"] if "FontName" in attr else ""
        self.FamilyName = attr["FamilyName"] if "FamilyName" in attr else ""

    def get_font_family(self):
        # fixme: 印章的Font只有FontName， 沒有FamilyName
        if self.FontName in OFD_FONT_MAP:
            candidates = OFD_FONT_MAP[self.FontName]
            for c in candidates:
                if c in Cairo_Font_Family_Names:
                    return c
            raise ResNotFoundException(f"OFD字体文件[{self.FontName}] 找不到")
        return self.FontName

    def __repr__(self):
        return f"ID:{self.ID}, FontName:{self.FontName} FamilyName:{self.FamilyName}, System:{self.get_font_family()}"


class MultiMedia(object):
    def __init__(self, node):
        self.ID = node.attr["ID"]
        self.Type = node.attr["Type"]
        self.location = node["MediaFile"].text
        self.location.strip("/")

    @staticmethod
    def parse_from_node(node):
        pass


class Image(MultiMedia):
    def __init__(self, node, _zf):
        super().__init__(node)
        self.png_location = None
        self.Format = node.attr["Format"] if "Format" in node.attr else ""
        suffix = self.location.split(".")[-1]
        # Normalize location for matching (remove leading slash if present)
        location_variants = [self.location]
        if self.location.startswith("/"):
            location_variants.append(self.location[1:])
        if not self.location.startswith("/"):
            location_variants.append("/" + self.location)

        def find_in_zip(zf, name_variants):
            for loc in zf.namelist():
                for variant in name_variants:
                    if variant in loc:
                        return loc
            return None

        if suffix == "jb2":
            jb2_path = find_in_zip(_zf, location_variants)
            if not jb2_path:
                raise FileNotFoundError(
                    f"JBIG2 image resource not found in OFD: {self.location}"
                )

            tmp_folder = os.path.basename(_zf.filename).replace(".ofd", "")
            x_path = _zf.extract(jb2_path, tmp_folder)
            png_path = x_path.replace(".jb2", ".png")
            if platform.system() == "Windows":
                proc = Popen(["./bin/jbig2dec", "-o", png_path, x_path], stdout=PIPE)
            else:
                proc = Popen(["jbig2dec", "-o", png_path, x_path], stdout=PIPE)
            proc.wait()
            if proc.returncode != 0 or not os.path.exists(png_path):
                raise OFDConversionError(
                    f"JBIG2 图片资源 {self.location} 解码失败"
                )
            self.png_location = png_path
        elif suffix in ("png", "jpg", "jpeg"):
            png_path = find_in_zip(_zf, location_variants)
            if not png_path:
                raise FileNotFoundError(
                    f"PNG image resource not found in OFD: {self.location}"
                )
            tmp_folder = os.path.basename(_zf.filename).replace(".ofd", "")
            x_path = _zf.extract(png_path, tmp_folder)
            # Normalize to PNG. Some generators name a PNG file with a .jpg
            # suffix (and real JPEG resources also need decoding first).
            try:
                with PILImage.open(x_path) as img:
                    rgba = img.convert("RGBA")
                out_path = os.path.splitext(x_path)[0] + ".png"
                rgba.save(out_path, format="PNG")
            except Exception as e:
                raise OFDConversionError(
                    f"图片资源 {self.location} 解码失败: {e}"
                ) from e
            self.png_location = out_path

    def get_cairo_surface(self):
        if self.png_location:
            return cairo.ImageSurface.create_from_png(self.png_location)
        return None

    def __repr__(self):
        return f"Image ID:{self.ID}, Format:{self.Format}"


class DrawParam(object):
    def __init__(self, node=None):
        self.ID = node.attr.get("ID", None) if node else None
        self.line_width = float(node.attr.get("LineWidth", 0.25)) if node else 0.25

        self.stroke_color = (
            next(
                iter(
                    [
                        [float(i) / 256.0 for i in child.attr["Value"].split(" ")]
                        for child in node.children
                        if child.tag == "StrokeColor" and "Value" in child.attr
                    ]
                ),
                [0, 0, 0],
            )
            if node
            else [0, 0, 0]
        )
        self.fill_color = (
            next(
                iter(
                    [
                        [float(i) / 256.0 for i in child.attr["Value"].split(" ")]
                        for child in node.children
                        if child.tag == "FillColor" and "Value" in child.attr
                    ]
                ),
                [0, 0, 0],
            )
            if node
            else [0, 0, 0]
        )
        # print(self)

    def __repr__(self):
        return f"ID[{self.ID}], line_width: {self.line_width}, stroke{self.stroke_color}, fill{self.fill_color}"


def res_add_font(node, _zf):
    Fonts[node.attr["ID"]] = Font(node.attr)


def res_add_multimedia(node, _zf):
    if node.attr["Type"] == "Image":
        # print("Adding Image Resource:", node.attr["ID"])
        image = Image(node, _zf)
        Images[node.attr["ID"]] = image


def res_add_drawparams(node, _zf):
    # First pass: add all DrawParams without considering Relative
    for draw_param in node.children:
        DrawParams[draw_param.attr["ID"]] = DrawParam(draw_param)

    # Second pass: apply Relative inheritance
    for draw_param in node.children:
        param_id = draw_param.attr["ID"]
        if "Relative" in draw_param.attr:
            relative_id = draw_param.attr["Relative"]
            if relative_id in DrawParams:
                # Get the base DrawParam
                base_param = DrawParams[relative_id]
                current_param = DrawParams[param_id]

                # Inherit properties from base if not explicitly set in current
                if current_param.line_width == 0.25 and base_param.line_width != 0.25:
                    current_param.line_width = base_param.line_width
                if current_param.stroke_color == [
                    0,
                    0,
                    0,
                ] and base_param.stroke_color != [0, 0, 0]:
                    current_param.stroke_color = base_param.stroke_color
                if current_param.fill_color == [0, 0, 0] and base_param.fill_color != [
                    0,
                    0,
                    0,
                ]:
                    current_param.fill_color = base_param.fill_color
