from math import pi, sin, cos, hypot, atan2, radians
import re
import unicodedata
import gi

from .errors import OFDConversionError
from .resources import Fonts, Images, DrawParams, DrawParam

gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo
import cairo

SCALE_192 = 7.559
SCALE_128 = 5.039
COMMANDS = set("SMLQBAC")
COMMAND_RE = re.compile(r"([SMLQBAC])")
FLOAT_RE = re.compile(r"[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?")

font_map = PangoCairo.font_map_get_default()
print(
    [
        f.get_name()
        for f in font_map.list_families()
        if "song" in f.get_name().lower()
        or "cour" in f.get_name().lower()
        or "kai" in f.get_name().lower()
    ]
)


# https://github.com/Kozea/CairoSVG/blob/main/cairosvg/helpers.py#L95
def rotate(x, y, angle):
    """Rotate a point of an angle around the origin point."""
    return x * cos(angle) - y * sin(angle), y * cos(angle) + x * sin(angle)


def point_angle(cx, cy, px, py):
    """Return angle between x axis and point knowing given center."""
    return atan2(py - cy, px - cx)


def _tokenize_path(pathdef):
    for x in COMMAND_RE.split(pathdef):
        if x in COMMANDS:
            yield x
        for token in FLOAT_RE.findall(x):
            yield token


def _draw_AbbreviatedData(
    draw, boundary, path, fillColor=(128, 128, 128), lineWidth=2, scale=SCALE_192
):
    x_start = boundary[0]
    y_start = boundary[1]
    current_pos = (x_start, y_start)

    elements = list(_tokenize_path(path))
    elements.reverse()

    while elements:
        if elements[-1] in COMMANDS:
            command = elements.pop()
        else:
            raise Exception("操作符违法")

        if command == "M":
            x = scale * float(elements.pop())
            y = scale * float(elements.pop())
            pos = (x_start + x, y_start + y)
            current_pos = pos

        elif command == "L":
            x = scale * float(elements.pop())
            y = scale * float(elements.pop())
            pos = (x_start + x, y_start + y)
            draw.line(current_pos + pos, fill=fillColor, width=lineWidth)

        elif command == "B":
            pass


def _cairo_draw_path(draw, path):
    current_pos = (0, 0)

    elements = list(_tokenize_path(path))
    elements.reverse()

    command = None
    while elements:
        if elements[-1] in COMMANDS:
            command = elements.pop()
        else:
            raise Exception(f"操作符 {elements[-1]} 违法")

        if command == "M":
            x = float(elements.pop())
            y = float(elements.pop())
            draw.move_to(x, y)
            current_pos = (x, y)
        elif command == "L":
            x = float(elements.pop())
            y = float(elements.pop())
            draw.line_to(x, y)
            current_pos = (x, y)

        elif command == "B":
            x1 = float(elements.pop())
            y1 = float(elements.pop())
            x2 = float(elements.pop())
            y2 = float(elements.pop())
            x3 = float(elements.pop())
            y3 = float(elements.pop())
            draw.curve_to(x1, y1, x2, y2, x3, y3)
            current_pos = (x3, y3)
        elif command == "A":
            # rx ry x-axis-rotation large-arc-flag sweep-flag x y
            # A 1.875 1.875 90 0 1 0.125 2
            # GBT_33190-2016_电子文件存储与交换格式版式文档.pdf #9.3.5
            # https://github.com/Kozea/CairoSVG/blob/main/cairosvg/path.py#L209
            ellipse_x, ellipse_y, rotation_angle, large, sweep, x3, y3 = [
                elements.pop() for _ in range(7)
            ]
            rx, ry = float(ellipse_x), float(ellipse_y)
            rotation = radians(float(rotation_angle))
            large, sweep = int(large), int(sweep)
            x1, y1 = current_pos
            radius = rx
            radii_ratio = ry / rx
            x3, y3 = float(x3) - x1, float(y3) - y1

            xe, ye = rotate(x3, y3, -rotation)
            ye /= radii_ratio
            # Find the angle between the second point and the x axis
            angle = point_angle(0, 0, xe, ye)

            # Put the second point onto the x axis
            xe = hypot(xe, ye)
            ye = 0

            # Update the x radius if it is too small
            rx = max(rx, xe / 2)

            # Find one circle centre
            xc = xe / 2
            yc = (rx**2 - xc**2) ** 0.5

            # Choose between the two circles according to flags
            if not (large ^ sweep):
                yc = -yc

            # Define the arc sweep
            arc = cr.arc if sweep else cr.arc_negative

            # Put the second point and the center back to their positions
            xe, ye = rotate(xe, 0, angle)
            xc, yc = rotate(xc, yc, angle)

            # Find the drawing angles
            angle1 = point_angle(xc, yc, 0, 0)
            angle2 = point_angle(xc, yc, xe, ye)

            cr.save()
            cr.translate(x1, y1)
            cr.rotate(rotation)
            cr.scale(1, radii_ratio)
            arc(xc, yc, rx, angle1, angle2)
            cr.restore()
            current_pos = (current_pos[0] + x3, current_pos[1] + y3)
        elif command == "Q":
            x1 = float(elements.pop())
            y1 = float(elements.pop())
            x2 = float(elements.pop())
            y2 = float(elements.pop())
            draw.curve_to(x1, y1, x1, y1, x2, y2)
            current_pos = (x2, y2)
        elif command == "C":
            # OFD: C = 关闭路径 (closepath), NOT a cubic curve
            draw.close_path()


PT2MM = 25.4 / 72.0  # 0.3528mm per point


def _path_bbox(path):
    """Rough bbox of a path in local units (good enough for unit detection)."""
    tokens = list(_tokenize_path(path))
    xs, ys = [], []
    i = 0
    while i + 1 < len(tokens):
        t = tokens[i]
        if t in COMMANDS:
            i += 1
            continue
        try:
            xs.append(float(t))
            ys.append(float(tokens[i + 1]))
        except ValueError:
            i += 1
            continue
        i += 2
    if not xs:
        return 0.0, 0.0, 0.0, 0.0
    return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)


def _parse_delta(value):
    """Parse an OFD DeltaX/DeltaY array (supports the ``g n value`` syntax)."""
    if value is None:
        return None
    tokens = value.split()
    if not tokens:
        return None
    parsed = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token == "g":
            if i + 2 >= len(tokens):
                raise OFDConversionError(f"非法的 Delta 数组: {value!r}")
            count = int(tokens[i + 1])
            if count < 0:
                raise OFDConversionError(f"非法的 Delta 重复次数: {value!r}")
            parsed.extend([float(tokens[i + 2])] * count)
            i += 3
        else:
            parsed.append(float(token))
            i += 1
    return parsed


def _is_wide_char(char):
    return unicodedata.east_asian_width(char) in ("W", "F")


def _delta_offsets(text, delta, size=0.0):
    """Return the offset of each character from a single Delta array.

    In OFD each value is the offset between a character and the previous
    one, therefore the first character sits at offset 0. Some generators
    append an extra trailing value after the last character (usually the
    line-return, e.g. ``g 21 3.175 -66.675`` on a 22-character name); that
    value must not move the last character back to the line start.

    A few generators instead write one leading offset followed by one gap
    per character (length == number of characters). A wide first glyph
    whose first value is much smaller than its em size is treated as that
    leading offset.
    """
    n = len(text)
    if n == 0:
        return []
    if not delta:
        return [0.0] * n

    leading = False
    if n > 1 and len(delta) >= n and size > 0:
        expected = size if _is_wide_char(text[0]) else size / 2.0
        if 0 < delta[0] < expected * 0.75:
            leading = True

    if leading:
        offsets = [delta[0]]
        for idx in range(1, n):
            gap = delta[idx] if idx < len(delta) else delta[-1]
            offsets.append(offsets[-1] + gap)
        return offsets

    gaps = list(delta[: n - 1])
    if len(gaps) < n - 1 and gaps:
        gaps.extend([gaps[-1]] * (n - 1 - len(gaps)))
    offsets = [0.0]
    current = 0.0
    for gap in gaps:
        current += gap
        offsets.append(current)
    return offsets


_OFD_ESCAPE_RE = re.compile(r"\\([0-9A-Fa-f]{4})")


def _decode_text(text):
    """Decode the ``\\XXXX`` escapes allowed in OFD TextCode content."""
    if not text:
        return ""
    return _OFD_ESCAPE_RE.sub(lambda m: chr(int(m.group(1), 16)), text)


layer_draw: DrawParam = DrawParam()


def cairo_layer(node):
    global layer_draw
    layer_drawparam = node.attr.get("DrawParam", None)
    if layer_drawparam in DrawParams:
        layer_draw = DrawParams.get(layer_drawparam)
        print(layer_draw)
    else:
        layer_draw = DrawParam()


def cairo_path(cr: cairo.Context, node):
    # First, check if the node has a DrawParam attribute
    draw_param = layer_draw
    if "DrawParam" in node.attr:
        draw_param_id = node.attr["DrawParam"]
        if draw_param_id in DrawParams:
            draw_param = DrawParams[draw_param_id]
            # print(f"Found DrawParam {draw_param_id}: {draw_param}")
        else:
            print(
                f"DrawParam {draw_param_id} not found in DrawParams. Available: {list(DrawParams.keys())}"
            )

    # print(f"Using draw_param: {draw_param}")
    # print(f"  - line_width: {draw_param.line_width}")
    # print(f"  - stroke_color: {draw_param.stroke_color}")
    # print(f"  - fill_color: {draw_param.fill_color}")

    lineWidth = draw_param.line_width if draw_param.line_width else 0.5
    lineWidth = float(node.attr["LineWidth"]) if "LineWidth" in node.attr else lineWidth
    boundary = [float(i) for i in node.attr["Boundary"].split(" ")]
    ctm = None
    if "CTM" in node.attr:
        ctm = [float(i) for i in node.attr["CTM"].split(" ")]
    fillColor = draw_param.fill_color
    has_explicit_fill_color = "FillColor" in node and "Value" in node["FillColor"].attr
    if has_explicit_fill_color:
        fillColor = [
            float(i) / 256.0 for i in node["FillColor"].attr["Value"].split(" ")
        ]
    using_fill_color = node.attr.get("Fill", "false").lower() == "true"
    using_stroke = node.attr.get("Stroke", "false").lower() == "true"
    # If Fill is true but there's no explicit FillColor, prefer stroking when a LineWidth is set
    if using_fill_color and not has_explicit_fill_color:
        if "LineWidth" in node.attr:
            using_fill_color = False
            # ensure stroke will be used (stroke color from DrawParam may be default black)
            using_stroke = True
    strokeColor = draw_param.stroke_color
    if "StrokeColor" in node and "Value" in node["StrokeColor"].attr:
        strokeColor = [
            float(i) / 256.0 for i in node["StrokeColor"].attr["Value"].split(" ")
        ]
    # print(
    #     f"draw path boundary: {boundary}, using_fill: {using_fill_color},fillColor: {fillColor}, lineWidth: {lineWidth}, strokeColor: {strokeColor}, using_stroke: {using_stroke}, node: {node.attr}, drawparam: {draw_param}"
    # )
    cr.save()
    # OFD geometry: page_point = CTM x path_coord + boundary_origin
    if ctm:
        m = cairo.Matrix(
            ctm[0],
            ctm[1],
            ctm[2],
            ctm[3],
            ctm[4] + boundary[0],
            ctm[5] + boundary[1],
        )
        # pycairo: A.multiply(B) == "apply A first, then B"
        # -> we need "apply m (local->page mm) first, then S (mm->device px)"
        cr.set_matrix(m.multiply(cr.get_matrix()))
    else:
        cr.translate(boundary[0], boundary[1])
        # Some generators emit no-CTM paths in POINTS instead of mm (e.g. the
        # CESA air-ticket grid: Boundary is mm but path len is ~2.83x larger).
        # Detect via bbox overflow and scale down; Boundary stays in mm.
        px, py, pw, ph = _path_bbox(node["AbbreviatedData"].text or "")
        tol = 2 * lineWidth
        overflow = pw > boundary[2] + tol or ph > boundary[3] + tol
        fits = (
            pw * PT2MM <= boundary[2] + tol and ph * PT2MM <= boundary[3] + tol
        )
        if overflow and fits:
            # ponytail: assumes uniform pt-based coords; per-axis units would
            # need a smarter fit
            cr.scale(PT2MM, PT2MM)

    AbbreviatedData = node["AbbreviatedData"].text
    cr.set_line_width(lineWidth)
    _cairo_draw_path(cr, AbbreviatedData)

    # Fill if needed
    if using_fill_color:
        cr.set_source_rgba(*fillColor)
        cr.fill_preserve()

    # Stroke when requested, when the object carries an explicit StrokeColor,
    # or when the path is a pure line (no fill at all) - generators omit
    # Stroke="true" and rely on the default stroked rendering
    explicit_stroke_color = "StrokeColor" in node and "Value" in node["StrokeColor"].attr
    if using_stroke or explicit_stroke_color or not using_fill_color:
        cr.set_source_rgba(*strokeColor)
        cr.stroke()
    else:
        cr.new_path()  # Clear the path if no stroke
    cr.restore()


def cairo_text(cr: cairo.Context, node):
    boundary = [float(i) for i in node.attr["Boundary"].split(" ")]
    ctm = None
    if "CTM" in node.attr:
        ctm = [float(i) for i in node.attr["CTM"].split(" ")]
    font_id = node.attr["Font"]
    font_family = get_font_from_id(font_id).get_font_family()
    font_size = float(node.attr["Size"]) / 1.3
    fillColor = layer_draw.fill_color
    if "FillColor" in node and "Value" in node["FillColor"].attr:
        fillColor = [
            float(i) / 255.0 for i in node["FillColor"].attr["Value"].split(" ")
        ]

    strokeColor = layer_draw.stroke_color
    if "StrokeColor" in node and "Value" in node["StrokeColor"].attr:
        strokeColor = [
            float(i) / 255.0 for i in node["StrokeColor"].attr["Value"].split(" ")
        ]

    text_codes = node.get("TextCode")
    if text_codes is None:
        return
    if not isinstance(text_codes, list):
        text_codes = [text_codes]

    size = float(node.attr.get("Size", 0) or 0)
    # X/Y of later TextCode elements default to the previous one.
    last_x, last_y = 0.0, 0.0
    for TextCode in text_codes:
        text = _decode_text(TextCode.text)
        if not text:  # empty placeholder TextCode, nothing to draw
            continue

        X = float(TextCode.attr["X"]) if "X" in TextCode.attr else last_x
        Y = float(TextCode.attr["Y"]) if "Y" in TextCode.attr else last_y
        last_x, last_y = X, Y

        # Delta values are inter-character offsets. Do not reorder or
        # re-concatenate the text, and keep the original line breaks encoded
        # by negative DeltaX / positive DeltaY in the arrays.
        offsets_x = _delta_offsets(
            text, _parse_delta(TextCode.attr.get("DeltaX")), size
        )
        offsets_y = _delta_offsets(
            text, _parse_delta(TextCode.attr.get("DeltaY")), 0.0
        )

        for offset_x, offset_y, rune in zip(offsets_x, offsets_y, text):
            if rune == "¤":
                # OFD placeholder: occupies a character position but has no
                # glyph of its own.
                continue
            cr.save()
            # Create Pango context and layout
            font_map = PangoCairo.font_map_get_default()
            pango_context = font_map.create_context()
            layout = Pango.Layout.new(pango_context)
            layout.set_text(rune, -1)
            desc = Pango.FontDescription.from_string(f"{font_family} {font_size}")
            layout.set_font_description(desc)

            cr.move_to(boundary[0], boundary[1])
            if ctm:
                matrix = cr.get_matrix().multiply(cairo.Matrix(*ctm))
                cr.set_matrix(matrix)
            cr.rel_move_to(X + offset_x, Y + offset_y)

            cr.set_source_rgb(*fillColor)
            PangoCairo.show_layout_line(cr, layout.get_line(0))
            cr.restore()


def cairo_image(cr: cairo.Context, node):
    # print("")
    resource_id = node.attr["ResourceID"]
    boundary = [float(i) for i in node.attr["Boundary"].split(" ")]
    ctm = None
    if "CTM" in node.attr:
        ctm = [float(i) for i in node.attr["CTM"].split(" ")]
    img_surface = get_res_image(resource_id).get_cairo_surface()
    if img_surface is None:
        raise OFDConversionError(f"图片资源 {resource_id} 不存在或无法解码")
    cr.save()
    x, y = boundary[0], boundary[1]
    width = cr.get_matrix().xx * boundary[2]
    height = cr.get_matrix().yy * boundary[3]
    # print(f"cairo image width: {width}, height: {height}")
    # print(f"cairo image ctm: {ctm}, boundary:{boundary}")
    if ctm:
        x, y = ctm[4] + boundary[0], ctm[5] + boundary[1]
        width = cr.get_matrix().xx * ctm[0]
        height = cr.get_matrix().yy * ctm[3]
    # print('cairo image ctm:', ctm)  # ctm用不到
    x, y = cr.get_matrix().transform_point(x, y)

    # 画图片是fillparent，自己重新计算缩放matrix， 同时缩放基础点x，y
    matrix = cairo.Matrix(
        width / img_surface.get_width(), 0, 0, height / img_surface.get_height(), 0, 0
    )
    cr.identity_matrix()
    cr.set_matrix(matrix)
    matrix.invert()
    x, y = matrix.transform_point(x, y)
    # x, y = cr.get_matrix().invert().transform_point(x, y)
    # print(x, y)
    cr.set_source_surface(img_surface, x, y)
    cr.paint()
    cr.restore()


def get_font_from_id(font_id):
    return Fonts.get(font_id)


def get_res_image(res_id):
    return Images.get(res_id)
