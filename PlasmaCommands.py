import math
import os
import FreeCAD as App
import FreeCADGui as Gui
import Part
import Path
from pivy import coin

try:
    from PySide6 import QtCore, QtGui as _QtGui, QtWidgets as _QtWidgets
except ImportError:
    from PySide2 import QtCore, QtGui as _QtGui, QtWidgets as _QtWidgets


class _QtGuiCompat:
    def __getattr__(self, name):
        if hasattr(_QtWidgets, name):
            return getattr(_QtWidgets, name)
        return getattr(_QtGui, name)


QtGui = _QtGuiCompat()

RAZORCUT_45_PRESETS = {
    "Custom / Manual": None,
    "Mild Steel - 16 ga (1.5 mm)": {"amps": 32, "ipm": 165.0, "delay": 0.40, "kerf_in": 0.045},
    "Mild Steel - 14 ga (1.9 mm)": {"amps": 38, "ipm": 130.0, "delay": 0.40, "kerf_in": 0.048},
    "Mild Steel - 11 ga / 1/8 in (3.2 mm)": {"amps": 45, "ipm": 80.0, "delay": 0.40, "kerf_in": 0.052},
    "Mild Steel - 3/16 in (4.8 mm)": {"amps": 45, "ipm": 50.0, "delay": 0.60, "kerf_in": 0.055},
    "Mild Steel - 1/4 in (6.4 mm)": {"amps": 45, "ipm": 35.0, "delay": 0.80, "kerf_in": 0.058},
    "Mild Steel - 3/8 in (9.5 mm)": {"amps": 45, "ipm": 20.0, "delay": 1.20, "kerf_in": 0.062},
    "Mild Steel - 1/2 in (12.7 mm)": {"amps": 45, "ipm": 14.0, "delay": 1.50, "kerf_in": 0.065},
    "Stainless - 16 ga (1.5 mm)": {"amps": 32, "ipm": 155.0, "delay": 0.40, "kerf_in": 0.045},
    "Stainless - 14 ga (1.9 mm)": {"amps": 38, "ipm": 120.0, "delay": 0.40, "kerf_in": 0.048},
    "Stainless - 11 ga / 1/8 in (3.2 mm)": {"amps": 45, "ipm": 70.0, "delay": 0.40, "kerf_in": 0.052},
    "Stainless - 3/16 in (4.8 mm)": {"amps": 45, "ipm": 42.0, "delay": 0.60, "kerf_in": 0.056},
    "Stainless - 1/4 in (6.4 mm)": {"amps": 45, "ipm": 28.0, "delay": 0.80, "kerf_in": 0.060},
    "Aluminum - 16 ga (1.6 mm)": {"amps": 35, "ipm": 190.0, "delay": 0.40, "kerf_in": 0.048},
    "Aluminum - 1/8 in (3.2 mm)": {"amps": 45, "ipm": 105.0, "delay": 0.40, "kerf_in": 0.055},
    "Aluminum - 3/16 in (4.8 mm)": {"amps": 45, "ipm": 65.0, "delay": 0.50, "kerf_in": 0.058},
    "Aluminum - 1/4 in (6.4 mm)": {"amps": 45, "ipm": 42.0, "delay": 0.70, "kerf_in": 0.062},
    "Aluminum - 3/8 in (9.5 mm)": {"amps": 45, "ipm": 22.0, "delay": 1.10, "kerf_in": 0.066},
}

WORK_ZERO_MODES = [
    "Bottom-Left (Min X, Min Y)",
    "Bottom-Right (Max X, Min Y)",
    "Top-Left (Min X, Max Y)",
    "Top-Right (Max X, Max Y)",
    "Center (Mid X, Mid Y)",
    "Model Origin (0, 0)",
    "Picked 3D Point / Custom",
]


def compute_combined_bounds(path_objs):
    xmin, ymin = float("inf"), float("inf")
    xmax, ymax = float("-inf"), float("-inf")
    found = False
    for obj in path_objs:
        if not hasattr(obj, "Path"):
            continue
        for cmd in obj.Path.Commands:
            p = cmd.Parameters
            if "X" in p:
                xmin = min(xmin, p["X"])
                xmax = max(xmax, p["X"])
                found = True
            if "Y" in p:
                ymin = min(ymin, p["Y"])
                ymax = max(ymax, p["Y"])
                found = True
    return (xmin, ymin, xmax, ymax) if found else (0.0, 0.0, 0.0, 0.0)


def compute_work_zero_xy(bounds, mode_index, custom_xy=(0.0, 0.0)):
    xmin, ymin, xmax, ymax = bounds
    if mode_index == 0:
        return xmin, ymin
    elif mode_index == 1:
        return xmax, ymin
    elif mode_index == 2:
        return xmin, ymax
    elif mode_index == 3:
        return xmax, ymax
    elif mode_index == 4:
        return 0.5 * (xmin + xmax), 0.5 * (ymin + ymax)
    elif mode_index == 5:
        return 0.0, 0.0
    return custom_xy


def get_path_metrics(path_obj):
    xmin, ymin, xmax, ymax = compute_combined_bounds([path_obj])
    area = max(0.0, (xmax - xmin) * (ymax - ymin))
    start_xy = None
    end_xy = (0.0, 0.0)
    cx, cy = 0.0, 0.0
    for cmd in path_obj.Path.Commands:
        p = cmd.Parameters
        if "X" in p:
            cx = p["X"]
        if "Y" in p:
            cy = p["Y"]
        if cmd.Name in ("G0", "G00", "G1", "G01", "G2", "G02", "G3", "G03") and ("X" in p or "Y" in p):
            if start_xy is None:
                start_xy = (cx, cy)
            end_xy = (cx, cy)
    return {
        "bounds": (xmin, ymin, xmax, ymax),
        "area": area,
        "start_xy": start_xy if start_xy is not None else (0.0, 0.0),
        "end_xy": end_xy,
    }


def sort_path_objects(path_objs, work_zero_xy=(0.0, 0.0)):
    if len(path_objs) <= 1:
        return list(path_objs)
    meta = [dict(get_path_metrics(obj), obj=obj, depth=0) for obj in path_objs]
    for i, a in enumerate(meta):
        ax1, ay1, ax2, ay2 = a["bounds"]
        acx, acy = 0.5 * (ax1 + ax2), 0.5 * (ay1 + ay2)
        for j, b in enumerate(meta):
            if i != j:
                bx1, by1, bx2, by2 = b["bounds"]
                if b["area"] > a["area"] and (bx1 <= acx <= bx2) and (by1 <= acy <= by2):
                    a["depth"] += 1
    tiers = {}
    for m in meta:
        tiers.setdefault(m["depth"], []).append(m)
    ordered = []
    curr_x, curr_y = work_zero_xy
    for depth in sorted(tiers.keys(), reverse=True):
        rem = list(tiers[depth])
        while rem:
            best_i = min(range(len(rem)), key=lambda idx: math.hypot(rem[idx]["start_xy"][0] - curr_x, rem[idx]["start_xy"][1] - curr_y))
            chosen = rem.pop(best_i)
            ordered.append(chosen["obj"])
            curr_x, curr_y = chosen["end_xy"]
    return ordered


def add_work_zero_marker(parent, x, y, z=0.2, size=8.0):
    sep = coin.SoSeparator()
    mat = coin.SoMaterial()
    mat.diffuseColor.setValue(1.0, 0.2, 0.85)
    style = coin.SoDrawStyle()
    style.lineWidth = 3.0
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, 4, [(x - size, y, z), (x + size, y, z), (x, y - size, z), (x, y + size, z)])
    lines = coin.SoLineSet()
    lines.numVertices.setValues(0, 2, [2, 2])
    trans = coin.SoTranslation()
    trans.translation.setValue(x + 1.5, y + 1.5, z + 0.5)
    font = coin.SoFont()
    font.size = 15.0
    txt = coin.SoText2()
    txt.string = "WORK ZERO (0,0)"
    sep.addChild(mat)
    sep.addChild(style)
    sep.addChild(coords)
    sep.addChild(lines)
    sep.addChild(trans)
    sep.addChild(font)
    sep.addChild(txt)
    parent.addChild(sep)


def extract_selected_points():
    pts = []
    for sel in Gui.Selection.getSelectionEx():
        for sub in sel.SubObjects:
            if isinstance(sub, Part.Vertex):
                pts.append(sub.Point)
            elif hasattr(sub, "CenterOfMass"):
                pts.append(sub.CenterOfMass)
    return pts


def extract_selected_wires():
    wires = []
    target_obj = None
    for sel in Gui.Selection.getSelectionEx():
        target_obj = sel.Object
        edges = [s for s in sel.SubObjects if isinstance(s, Part.Edge)]
        if edges:
            for w in Part.sortEdges(edges):
                wires.append(Part.Wire(w))
        for s in sel.SubObjects:
            if isinstance(s, Part.Wire):
                wires.append(s)
            elif isinstance(s, Part.Face):
                wires.extend(s.Wires)
    return wires, target_obj


class PlasmaTaskPanel:
    def __init__(self, target_obj, picked_points=None, selected_wires=None):
        self.obj = target_obj
        self.picked_points = picked_points if picked_points else []
        self.selected_wires = selected_wires if selected_wires else []
        self.preview_root = None
        self.scene_graph = None

        self.form = QtGui.QWidget()
        self.form.setWindowTitle("CrossFire Plasma Cut Setup (Razorcut 45)")
        layout = QtGui.QFormLayout(self.form)

        self.preset_combo = QtGui.QComboBox()
        self.preset_combo.addItems(list(RAZORCUT_45_PRESETS.keys()))
        self.amps_label = QtGui.QLabel("Set Razorcut 45 Dial: --")
        self.amps_label.setStyleSheet("font-weight: bold; color: #ff9900;")

        self.kerf_spin = QtGui.QDoubleSpinBox()
        self.kerf_spin.setRange(0.1, 10.0)
        self.kerf_spin.setDecimals(2)
        self.kerf_spin.setSuffix(" mm")

        self.feed_spin = QtGui.QDoubleSpinBox()
        self.feed_spin.setRange(50.0, 15000.0)
        self.feed_spin.setDecimals(0)
        self.feed_spin.setSuffix(" mm/min")

        self.work_zero_combo = QtGui.QComboBox()
        self.work_zero_combo.addItems(WORK_ZERO_MODES)

        self.custom_zero_x = QtGui.QDoubleSpinBox()
        self.custom_zero_x.setRange(-10000.0, 10000.0)
        self.custom_zero_x.setDecimals(2)
        self.custom_zero_x.setSuffix(" mm")

        self.custom_zero_y = QtGui.QDoubleSpinBox()
        self.custom_zero_y.setRange(-10000.0, 10000.0)
        self.custom_zero_y.setDecimals(2)
        self.custom_zero_y.setSuffix(" mm")

        self.pick_zero_btn = QtGui.QPushButton("Set Work Zero from Selected 3D Point")
        self.pick_zero_btn.clicked.connect(self.capture_work_zero_point)

        self.scope_combo = QtGui.QComboBox()
        self.scope_combo.addItems(["All Wires in Object", "Selected Wires / Edges Only"])
        if self.selected_wires:
            self.scope_combo.setCurrentIndex(1)

        self.use_sel_wires_btn = QtGui.QPushButton("Use Currently Selected Edges/Wires")
        self.use_sel_wires_btn.clicked.connect(self.capture_selected_wires)

        self.wire_status_label = QtGui.QLabel()
        self.wire_status_label.setStyleSheet("color: #3399ff; font-weight: bold;")
        self.update_wire_label()

        self.cut_order_combo = QtGui.QComboBox()
        self.cut_order_combo.addItems([
            "Inside-to-Outside + Nearest Neighbor",
            "Inside-to-Outside (Smallest Area First)",
            "Selection / Object Wire Order",
        ])

        self.waste_side_combo = QtGui.QComboBox()
        self.waste_side_combo.addItems([
            "Auto (Outside Perimeter / Inside Holes)",
            "Outside / Right (Waste on Outside)",
            "Inside / Left (Waste on Inside)",
            "On Line (No Kerf Offset)",
        ])

        self.cut_dir_combo = QtGui.QComboBox()
        self.cut_dir_combo.addItems([
            "Auto (CW Outside / CCW Holes)",
            "Clockwise (CW)",
            "Counter-Clockwise (CCW)",
            "Reverse Path Direction",
        ])

        self.preview_chk = QtGui.QCheckBox("Show Live 3D Lead-In/Out, Cut Order & Work Zero")
        self.preview_chk.setChecked(True)
        self.kerf_ribbon_chk = QtGui.QCheckBox("Show Shaded Kerf-Width Ribbon")
        self.kerf_ribbon_chk.setChecked(True)

        self.pick_btn = QtGui.QPushButton("Use Selected 3D Vertex/Point(s)")
        self.pick_btn.clicked.connect(self.capture_selected_points)
        self.clear_pick_btn = QtGui.QPushButton("Clear Picked Point")
        self.clear_pick_btn.clicked.connect(self.clear_picked_points)

        self.pick_status_label = QtGui.QLabel()
        self.pick_status_label.setStyleSheet("color: #33aa33; font-weight: bold;")
        self.update_pick_label()

        self.start_pct_spin = QtGui.QSpinBox()
        self.start_pct_spin.setRange(0, 100)
        self.start_pct_spin.setSuffix(" %")

        self.lead_type_combo = QtGui.QComboBox()
        self.lead_type_combo.addItems(["Arc Lead-In", "Straight Lead-In"])

        self.lead_in_len_spin = QtGui.QDoubleSpinBox()
        self.lead_in_len_spin.setRange(0.0, 25.0)
        self.lead_in_len_spin.setValue(3.50)
        self.lead_in_len_spin.setSuffix(" mm")

        self.lead_in_angle_spin = QtGui.QDoubleSpinBox()
        self.lead_in_angle_spin.setRange(-85.0, 85.0)
        self.lead_in_angle_spin.setValue(30.0)
        self.lead_in_angle_spin.setSuffix(" deg")

        self.lead_rad_spin = QtGui.QDoubleSpinBox()
        self.lead_rad_spin.setRange(0.5, 25.0)
        self.lead_rad_spin.setValue(3.00)
        self.lead_rad_spin.setSuffix(" mm")

        self.lead_out_len_spin = QtGui.QDoubleSpinBox()
        self.lead_out_len_spin.setRange(0.0, 25.0)
        self.lead_out_len_spin.setValue(2.00)
        self.lead_out_len_spin.setSuffix(" mm")

        self.lead_out_angle_spin = QtGui.QDoubleSpinBox()
        self.lead_out_angle_spin.setRange(-85.0, 85.0)
        self.lead_out_angle_spin.setValue(30.0)
        self.lead_out_angle_spin.setSuffix(" deg")

        self.overburn_spin = QtGui.QDoubleSpinBox()
        self.overburn_spin.setRange(0.0, 10.0)
        self.overburn_spin.setValue(0.50)
        self.overburn_spin.setSuffix(" mm")

        self.small_hole_spin = QtGui.QDoubleSpinBox()
        self.small_hole_spin.setRange(0.0, 100.0)
        self.small_hole_spin.setValue(15.0)
        self.small_hole_spin.setSuffix(" mm")

        self.small_hole_feed_pct = QtGui.QSpinBox()
        self.small_hole_feed_pct.setRange(20, 100)
        self.small_hole_feed_pct.setValue(60)
        self.small_hole_feed_pct.setSuffix(" %")

        self.pierce_h_spin = QtGui.QDoubleSpinBox()
        self.pierce_h_spin.setRange(0.5, 15.0)
        self.pierce_h_spin.setValue(3.81)
        self.pierce_h_spin.setSuffix(" mm")

        self.cut_h_spin = QtGui.QDoubleSpinBox()
        self.cut_h_spin.setRange(0.2, 10.0)
        self.cut_h_spin.setValue(1.52)
        self.cut_h_spin.setSuffix(" mm")

        self.pierce_delay_spin = QtGui.QDoubleSpinBox()
        self.pierce_delay_spin.setRange(0.0, 5.0)
        self.pierce_delay_spin.setSuffix(" s")
        layout.addRow("Razorcut 45 Material:", self.preset_combo)
        layout.addRow("", self.amps_label)
        layout.addRow("Kerf Width:", self.kerf_spin)
        layout.addRow("Cut Feed Rate:", self.feed_spin)
        layout.addRow("Work Zero Origin:", self.work_zero_combo)
        layout.addRow("Custom Zero X:", self.custom_zero_x)
        layout.addRow("Custom Zero Y:", self.custom_zero_y)
        layout.addRow("", self.pick_zero_btn)
        layout.addRow("Geometry Scope:", self.scope_combo)
        layout.addRow("Wire Selection:", self.wire_status_label)
        layout.addRow("", self.use_sel_wires_btn)
        layout.addRow("Loop Cut Order:", self.cut_order_combo)
        layout.addRow("Waste / Lead Side:", self.waste_side_combo)
        layout.addRow("Cut Direction:", self.cut_dir_combo)
        layout.addRow("", self.preview_chk)
        layout.addRow("", self.kerf_ribbon_chk)
        layout.addRow("Start Point Mode:", self.pick_status_label)
        layout.addRow("", self.pick_btn)
        layout.addRow("", self.clear_pick_btn)
        layout.addRow("Fallback Start Position:", self.start_pct_spin)
        layout.addRow("Lead-In Style:", self.lead_type_combo)
        layout.addRow("Lead-In Length:", self.lead_in_len_spin)
        layout.addRow("Lead-In Angle:", self.lead_in_angle_spin)
        layout.addRow("Arc Lead Radius:", self.lead_rad_spin)
        layout.addRow("Lead-Out Length:", self.lead_out_len_spin)
        layout.addRow("Lead-Out Angle:", self.lead_out_angle_spin)
        layout.addRow("Overburn / Overlap:", self.overburn_spin)
        layout.addRow("Small-Hole THC Off Below:", self.small_hole_spin)
        layout.addRow("Small-Hole Feed Rate:", self.small_hole_feed_pct)
        layout.addRow("Pierce Height (IHS):", self.pierce_h_spin)
        layout.addRow("Cut Height:", self.cut_h_spin)
        layout.addRow("Pierce Delay:", self.pierce_delay_spin)

        for sig in (
            self.kerf_spin.valueChanged, self.custom_zero_x.valueChanged,
            self.custom_zero_y.valueChanged, self.start_pct_spin.valueChanged,
            self.lead_in_len_spin.valueChanged, self.lead_in_angle_spin.valueChanged,
            self.lead_rad_spin.valueChanged, self.lead_out_len_spin.valueChanged,
            self.lead_out_angle_spin.valueChanged, self.overburn_spin.valueChanged,
            self.work_zero_combo.currentIndexChanged, self.scope_combo.currentIndexChanged,
            self.cut_order_combo.currentIndexChanged, self.waste_side_combo.currentIndexChanged,
            self.cut_dir_combo.currentIndexChanged, self.lead_type_combo.currentIndexChanged,
            self.preview_chk.toggled, self.kerf_ribbon_chk.toggled,
        ):
            sig.connect(self.update_preview)
        self.preset_combo.currentTextChanged.connect(self.on_preset_changed)

        prefs = App.ParamGet("User parameter:BaseApp/Preferences/Mod/CrossFirePlasma")
        idx = self.preset_combo.findText(prefs.GetString("LastPreset", "Mild Steel - 11 ga / 1/8 in (3.2 mm)"))
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)
        self.work_zero_combo.setCurrentIndex(prefs.GetInt("LastWorkZeroMode", 0))
        self.on_preset_changed(self.preset_combo.currentText())
        self.update_preview()

    def get_work_zero_xy(self):
        bb = self.obj.Shape.BoundBox
        return compute_work_zero_xy(
            (bb.XMin, bb.YMin, bb.XMax, bb.YMax),
            self.work_zero_combo.currentIndex(),
            (self.custom_zero_x.value(), self.custom_zero_y.value()),
        )

    def capture_work_zero_point(self):
        pts = extract_selected_points()
        if pts:
            self.custom_zero_x.setValue(pts[0].x)
            self.custom_zero_y.setValue(pts[0].y)
            self.work_zero_combo.setCurrentIndex(6)
            self.update_preview()
        else:
            App.Console.PrintWarning("Select a vertex or point in the 3D view first.\n")

    def update_wire_label(self):
        self.wire_status_label.setText(
            f"{len(self.selected_wires)} Wire(s) Captured" if self.selected_wires else "All Object Wires (None Picked)"
        )

    def capture_selected_wires(self):
        wires, target_obj = extract_selected_wires()
        if wires:
            if target_obj is not None:
                self.obj = target_obj
            self.selected_wires = wires
            self.scope_combo.setCurrentIndex(1)
            self.update_wire_label()
            self.update_preview()
        else:
            App.Console.PrintWarning("Select one or more edges or wires in the 3D view first.\n")

    def update_pick_label(self):
        self.pick_status_label.setText(
            f"Locked to {len(self.picked_points)} Picked Point(s)" if self.picked_points else "Using Start Position % Slider"
        )

    def capture_selected_points(self):
        pts = extract_selected_points()
        if pts:
            self.picked_points = pts
            self.update_pick_label()
            self.update_preview()
        else:
            App.Console.PrintWarning("Select a vertex/point on the geometry in the 3D view first.\n")

    def clear_picked_points(self):
        self.picked_points = []
        self.update_pick_label()
        self.update_preview()

    def on_preset_changed(self, preset_name):
        data = RAZORCUT_45_PRESETS.get(preset_name)
        if not data:
            self.amps_label.setText("Set Razorcut 45 Dial: Manual")
            return
        self.kerf_spin.setValue(round(data["kerf_in"] * 25.4, 2))
        self.feed_spin.setValue(round(data["ipm"] * 25.4, 0))
        self.pierce_delay_spin.setValue(data["delay"])
        self.pierce_h_spin.setValue(3.81)
        self.cut_h_spin.setValue(1.52)
        self.amps_label.setText(f"Set Razorcut 45 Dial: {data['amps']} A ({data['ipm']:.0f} IPM)")
        App.ParamGet("User parameter:BaseApp/Preferences/Mod/CrossFirePlasma").SetString("LastPreset", preset_name)
        self.update_preview()
    def clear_preview(self):
        if self.preview_root is not None and self.scene_graph is not None:
            try:
                self.scene_graph.removeChild(self.preview_root)
            except Exception:
                pass
        self.preview_root = None

    def _add_polyline_node(self, parent, points, rgb, line_width=3.0, dashed=False, z_offset=0.15):
        if len(points) < 2:
            return
        sep = coin.SoSeparator()
        mat = coin.SoMaterial()
        mat.diffuseColor.setValue(rgb[0], rgb[1], rgb[2])
        style = coin.SoDrawStyle()
        style.lineWidth = line_width
        if dashed:
            style.linePattern = 0x0F0F
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(points), [(p.x, p.y, p.z + z_offset) for p in points])
        line = coin.SoLineSet()
        line.numVertices.setValue(len(points))
        sep.addChild(mat)
        sep.addChild(style)
        sep.addChild(coords)
        sep.addChild(line)
        parent.addChild(sep)

    def _add_order_label(self, parent, pt, index_num):
        sep = coin.SoSeparator()
        trans = coin.SoTranslation()
        trans.translation.setValue(pt.x, pt.y, pt.z + 0.6)
        mat = coin.SoMaterial()
        mat.diffuseColor.setValue(1.0, 1.0, 0.2)
        font = coin.SoFont()
        font.size = 16.0
        txt = coin.SoText2()
        txt.string = f" #{index_num}"
        sep.addChild(trans)
        sep.addChild(mat)
        sep.addChild(font)
        sep.addChild(txt)
        parent.addChild(sep)

    def _add_kerf_ribbon_node(self, parent, points, kerf_width, is_closed=False):
        if len(points) < 2 or kerf_width <= 0.01:
            return
        half_w = kerf_width * 0.5
        n_pts = len(points)
        strip_verts = []
        z_lift = 0.08
        for i in range(n_pts):
            curr = points[i]
            if i == 0:
                t = (points[1] - points[0]) if not is_closed else (points[1] - points[-2])
            elif i == n_pts - 1:
                t = (points[-1] - points[-2]) if not is_closed else (points[1] - points[-2])
            else:
                t1 = points[i] - points[i - 1]
                t2 = points[i + 1] - points[i]
                if t1.Length > 0:
                    t1.normalize()
                if t2.Length > 0:
                    t2.normalize()
                t = t1 + t2
            t.normalize() if t.Length > 1e-6 else None
            if t.Length <= 1e-6:
                t = App.Vector(1, 0, 0)
            perp = App.Vector(-t.y, t.x, 0)
            p_left = curr + (perp * half_w)
            p_right = curr - (perp * half_w)
            strip_verts.append((p_left.x, p_left.y, curr.z + z_lift))
            strip_verts.append((p_right.x, p_right.y, curr.z + z_lift))
        sep = coin.SoSeparator()
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
        hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
        mat = coin.SoMaterial()
        mat.diffuseColor.setValue(1.0, 0.72, 0.15)
        mat.transparency.setValue(0.55)
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(strip_verts), strip_verts)
        strip = coin.SoTriangleStripSet()
        strip.numVertices.setValue(len(strip_verts))
        sep.addChild(hints)
        sep.addChild(mat)
        sep.addChild(coords)
        sep.addChild(strip)
        parent.addChild(sep)

    def _add_pierce_marker(self, parent, pt, radius=0.8):
        circle_pts = [
            App.Vector(pt.x + radius * math.cos(2.0 * math.pi * i / 20), pt.y + radius * math.sin(2.0 * math.pi * i / 20), pt.z)
            for i in range(21)
        ]
        self._add_polyline_node(parent, circle_pts, (0.1, 1.0, 0.2), line_width=3.0)

    def _add_direction_arrow(self, parent, pts, arrow_len=2.2):
        if len(pts) < 2:
            return
        mid_idx = max(0, (len(pts) // 2) - 1)
        p1, p2 = pts[mid_idx], pts[min(mid_idx + 1, len(pts) - 1)]
        seg = p2 - p1
        if seg.Length < 1e-5:
            return
        seg.normalize()
        tip = (p1 + p2) * 0.5
        perp = App.Vector(-seg.y, seg.x, 0)
        self._add_polyline_node(
            parent,
            [tip - (seg * arrow_len) + (perp * arrow_len * 0.55), tip, tip - (seg * arrow_len) - (perp * arrow_len * 0.55)],
            (0.1, 0.95, 1.0),
            line_width=3.5,
        )

    def update_preview(self, *args):
        self.clear_preview()
        if not self.preview_chk.isChecked() or not Gui.ActiveDocument or not Gui.ActiveDocument.ActiveView:
            return
        loops = self._compute_toolpath_loops()
        if not loops:
            return
        self.scene_graph = Gui.ActiveDocument.ActiveView.getSceneGraph()
        self.preview_root = coin.SoSeparator()
        zx, zy = self.get_work_zero_xy()
        add_work_zero_marker(self.preview_root, zx, zy)
        kerf_w = self.kerf_spin.value()
        show_ribbon = self.kerf_ribbon_chk.isChecked()
        prev_exit = App.Vector(zx, zy, 0.0)
        for idx, loop in enumerate(loops, start=1):
            pierce_pt = loop["lead_in"][0] if loop["lead_in"] else loop["contour"][0]
            exit_pt = loop["lead_out"][-1] if loop["lead_out"] else loop["contour"][-1]
            self._add_polyline_node(self.preview_root, [prev_exit, pierce_pt], (1.0, 0.85, 0.15), line_width=1.5, dashed=True, z_offset=0.25)
            self._add_order_label(self.preview_root, pierce_pt, idx)
            if show_ribbon:
                if loop["lead_in"]:
                    self._add_kerf_ribbon_node(self.preview_root, loop["lead_in"], kerf_w, False)
                if loop["contour"]:
                    self._add_kerf_ribbon_node(self.preview_root, loop["contour"], kerf_w, loop["is_closed"])
                if loop["lead_out"]:
                    self._add_kerf_ribbon_node(self.preview_root, loop["lead_out"], kerf_w, False)
            if loop["lead_in"]:
                self._add_pierce_marker(self.preview_root, loop["lead_in"][0], radius=max(0.6, kerf_w * 0.6))
                self._add_polyline_node(self.preview_root, loop["lead_in"], (0.1, 1.0, 0.2), line_width=3.5)
            elif loop["contour"]:
                self._add_pierce_marker(self.preview_root, loop["contour"][0], radius=max(0.6, kerf_w * 0.6))
            if loop["contour"]:
                self._add_polyline_node(self.preview_root, loop["contour"], (0.1, 0.9, 1.0), line_width=2.5)
                self._add_direction_arrow(self.preview_root, loop["contour"], arrow_len=max(1.8, kerf_w * 1.5))
            if loop["lead_out"]:
                self._add_polyline_node(self.preview_root, loop["lead_out"], (1.0, 0.35, 0.1), line_width=3.5)
            prev_exit = exit_pt
        self.scene_graph.addChild(self.preview_root)

    def accept(self):
        self.clear_preview()
        self.generate_plasma_path()
        Gui.Control.closeDialog()
        return True

    def reject(self):
        self.clear_preview()
        Gui.Control.closeDialog()
        return True
    def _find_closest_point_index(self, pts, target_vec):
        best_idx = 0
        best_dist = float("inf")
        search_pts = pts[:-1] if len(pts) > 2 else pts
        for i, p in enumerate(search_pts):
            d = (App.Vector(p.x, p.y, 0) - App.Vector(target_vec.x, target_vec.y, 0)).Length
            if d < best_dist:
                best_dist = d
                best_idx = i
        return best_idx, best_dist

    def _signed_area_xy(self, pts):
        return 0.5 * sum((pts[i].x * pts[i + 1].y) - (pts[i + 1].x * pts[i].y) for i in range(len(pts) - 1))

    def _compute_toolpath_loops(self):
        use_selected_only = (self.scope_combo.currentIndex() == 1 and len(self.selected_wires) > 0)
        wires = self.selected_wires if use_selected_only else self.obj.Shape.Wires
        if not wires:
            return []

        kerf_radius = self.kerf_spin.value() / 2.0
        feed_rate = self.feed_spin.value()
        lead_in_len = self.lead_in_len_spin.value()
        lead_in_angle = math.radians(self.lead_in_angle_spin.value())
        lead_rad = self.lead_rad_spin.value()
        lead_out_len = self.lead_out_len_spin.value()
        lead_out_angle = math.radians(self.lead_out_angle_spin.value())
        overburn = self.overburn_spin.value()
        use_arc_lead_in = (self.lead_type_combo.currentText() == "Arc Lead-In")
        order_mode = self.cut_order_combo.currentIndex()
        waste_mode = self.waste_side_combo.currentIndex()
        dir_mode = self.cut_dir_combo.currentIndex()
        small_hole_dia = self.small_hole_spin.value()
        small_feed = feed_rate * (self.small_hole_feed_pct.value() / 100.0)
        zx, zy = self.get_work_zero_xy()

        all_object_wires = self.obj.Shape.Wires if hasattr(self.obj, "Shape") else wires
        wire_data = []
        for idx, w in enumerate(wires):
            bb = w.BoundBox
            area = abs(Part.Face(w).Area) if w.isClosed() else 0.0
            center = bb.Center
            depth = 0
            for other in all_object_wires:
                if w.isSame(other) or not other.isClosed():
                    continue
                try:
                    if Part.Face(other).isInside(center, 0.01, True):
                        depth += 1
                except Exception:
                    pass
            wire_data.append({
                "orig_idx": idx, "wire": w, "area": area, "depth": depth,
                "is_hole": (depth % 2 == 1), "center": (center.x, center.y),
            })

        if order_mode == 1:
            wire_data.sort(key=lambda item: (-item["depth"], item["area"]))
        elif order_mode == 0:
            tiers = {}
            for item in wire_data:
                tiers.setdefault(item["depth"], []).append(item)
            sorted_wd = []
            cx, cy = zx, zy
            for d in sorted(tiers.keys(), reverse=True):
                rem = list(tiers[d])
                while rem:
                    best_i = min(range(len(rem)), key=lambda i: math.hypot(rem[i]["center"][0] - cx, rem[i]["center"][1] - cy))
                    chosen = rem.pop(best_i)
                    sorted_wd.append(chosen)
                    cx, cy = chosen["center"]
            wire_data = sorted_wd

        loops = []
        for item in wire_data:
            w, is_closed, is_hole = item["wire"], item["wire"].isClosed(), item["is_hole"]
            offset_dist = (-kerf_radius if is_hole else kerf_radius) if waste_mode == 0 else (
                kerf_radius if waste_mode == 1 else (-kerf_radius if waste_mode == 2 else 0.0)
            )
            cut_wire = w
            if abs(offset_dist) > 1e-4 and is_closed:
                try:
                    cut_wire = w.makeOffset2D(offset_dist, 0, False, False, False)
                except Exception:
                    cut_wire = w

            pts = cut_wire.discretize(Deflection=0.05)
            if len(pts) < 2:
                continue

            if is_closed:
                s_area = self._signed_area_xy(pts)
                want_ccw = is_hole if dir_mode == 0 else (dir_mode == 2)
                if dir_mode == 3 or (dir_mode in (0, 1, 2) and ((want_ccw and s_area < 0) or (not want_ccw and s_area > 0))):
                    pts.reverse()

            start_idx = 0
            if self.picked_points:
                start_idx = min(
                    (self._find_closest_point_index(pts, pk) for pk in self.picked_points),
                    key=lambda pair: pair[1],
                )[0]
            elif len(pts) > 2:
                start_idx = int((self.start_pct_spin.value() / 100.0) * (len(pts) - 1)) % (len(pts) - 1)

            if is_closed and start_idx > 0:
                ring = pts[:-1]
                pts = ring[start_idx:] + ring[:start_idx] + [ring[start_idx]]

            if is_closed and overburn > 0.01 and len(pts) > 2:
                acc = 0.0
                for k in range(len(pts) - 1):
                    seg = pts[k + 1] - pts[k]
                    seg_l = seg.Length
                    if seg_l < 1e-6:
                        continue
                    if acc + seg_l >= overburn:
                        pts.append(pts[k] + seg * ((overburn - acc) / seg_l))
                        break
                    pts.append(pts[k + 1])
                    acc += seg_l

            t_in = pts[1] - pts[0]
            t_in.normalize() if t_in.Length > 1e-6 else None
            if t_in.Length <= 1e-6:
                t_in = App.Vector(1, 0, 0)
            s_area_now = self._signed_area_xy(pts) if is_closed else 1.0
            left_n = App.Vector(-t_in.y, t_in.x, 0)
            outward_n = -left_n if s_area_now > 0 else left_n
            waste_n = -outward_n if (waste_mode == 2 or (waste_mode == 0 and is_hole)) else outward_n

            lead_in_pts = []
            if lead_in_len > 0.05:
                dir_in = (waste_n * math.cos(lead_in_angle)) - (t_in * math.sin(lead_in_angle))
                dir_in.normalize()
                p_pierce = pts[0] + dir_in * lead_in_len
                if use_arc_lead_in:
                    mid = (p_pierce + pts[0]) * 0.5 + (waste_n * min(lead_rad * 0.25, lead_in_len * 0.35))
                    lead_in_pts = [p_pierce, mid, pts[0]]
                else:
                    lead_in_pts = [p_pierce, pts[0]]

            t_out = pts[-1] - pts[-2]
            t_out.normalize() if t_out.Length > 1e-6 else None
            if t_out.Length <= 1e-6:
                t_out = t_in
            left_out = App.Vector(-t_out.y, t_out.x, 0)
            outward_out = -left_out if s_area_now > 0 else left_out
            waste_out = -outward_out if (waste_mode == 2 or (waste_mode == 0 and is_hole)) else outward_out

            lead_out_pts = []
            if lead_out_len > 0.05:
                dir_out = (waste_out * math.cos(lead_out_angle)) + (t_out * math.sin(lead_out_angle))
                dir_out.normalize()
                lead_out_pts = [pts[-1], pts[-1] + dir_out * lead_out_len]

            bb_cut = cut_wire.BoundBox
            is_small_hole = is_closed and is_hole and (max(bb_cut.XLength, bb_cut.YLength) <= small_hole_dia)
            loops.append({
                "lead_in": lead_in_pts, "contour": pts, "lead_out": lead_out_pts,
                "is_closed": is_closed, "feed": small_feed if is_small_hole else feed_rate,
                "thc_on": not is_small_hole,
            })
        return loops

    def generate_plasma_path(self):
        loops = self._compute_toolpath_loops()
        if not loops:
            App.Console.PrintError("No valid wires found to generate plasma toolpath.\n")
            return
        doc = App.ActiveDocument
        zx, zy = self.get_work_zero_xy()
        App.ParamGet("User parameter:BaseApp/Preferences/Mod/CrossFirePlasma").SetInt("LastWorkZeroMode", self.work_zero_combo.currentIndex())
        cmds = [
            Path.Command(f"(PLASMA_PIERCE_H:{self.pierce_h_spin.value():.3f})"),
            Path.Command(f"(PLASMA_CUT_H:{self.cut_h_spin.value():.3f})"),
            Path.Command(f"(PLASMA_DELAY:{self.pierce_delay_spin.value():.3f})"),
            Path.Command(f"(WORK_ZERO:{zx:.4f},{zy:.4f})"),
            Path.Command("G0", {"Z": 25.4}),
        ]
        for loop in loops:
            full_pts = (loop["lead_in"] + loop["contour"][1:]) if loop["lead_in"] else list(loop["contour"])
            if loop["lead_out"]:
                full_pts.extend(loop["lead_out"][1:])
            if len(full_pts) < 2:
                continue
            feed_mm_s = loop["feed"] / 60.0
            cmds.append(Path.Command("(THC_ON)" if loop["thc_on"] else "(THC_OFF)"))
            cmds.append(Path.Command("G0", {"X": full_pts[0].x, "Y": full_pts[0].y}))
            cmds.append(Path.Command("G1", {"Z": 0.0, "F": feed_mm_s}))
            for p in full_pts[1:]:
                cmds.append(Path.Command("G1", {"X": p.x, "Y": p.y, "F": feed_mm_s}))
            cmds.append(Path.Command("G0", {"Z": 25.4}))
        path_obj = doc.addObject("Path::Feature", f"PlasmaCut_{self.obj.Name}")
        path_obj.Path = Path.Path(cmds)
        doc.recompute()
        App.Console.PrintMessage(f"Generated {path_obj.Label} with {len(loops)} cut loop(s).\n")
class CutPreviewDialog(QtGui.QDialog):
    """Interactive 3D toolpath simulator with Work Zero datum and step/play scrubber."""
    def __init__(self, path_objs, work_zero_xy=(0.0, 0.0), parent=None):
        super().__init__(parent)
        self.setWindowTitle("CrossFire Plasma Cut Preview")
        self.path_objs = path_objs
        self.work_zero_xy = work_zero_xy
        self.segments = []
        self.preview_root = None
        self.scene_graph = Gui.ActiveDocument.ActiveView.getSceneGraph() if (Gui.ActiveDocument and Gui.ActiveDocument.ActiveView) else None

        self._build_segments()

        layout = QtGui.QVBoxLayout(self)
        self.info_label = QtGui.QLabel()
        self.info_label.setStyleSheet("font-weight: bold;")
        layout.addWidget(self.info_label)

        self.slider = QtGui.QSlider(QtCore.Qt.Horizontal)
        self.slider.setRange(0, max(1, len(self.segments)))
        self.slider.setValue(len(self.segments))
        self.slider.valueChanged.connect(self._render_step)
        layout.addWidget(self.slider)

        ctrl = QtGui.QHBoxLayout()
        self.play_btn = QtGui.QPushButton("Play")
        self.play_btn.clicked.connect(self._toggle_play)
        self.speed_combo = QtGui.QComboBox()
        self.speed_combo.addItems(["1x Speed", "3x Speed", "10x Speed"])
        close_btn = QtGui.QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        ctrl.addWidget(self.play_btn)
        ctrl.addWidget(self.speed_combo)
        ctrl.addWidget(close_btn)
        layout.addLayout(ctrl)

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._on_tick)
        self._render_step(self.slider.value())

    def _build_segments(self):
        cx, cy = self.work_zero_xy
        torch_on = False
        for obj in self.path_objs:
            if not hasattr(obj, "Path"):
                continue
            for cmd in obj.Path.Commands:
                name = cmd.Name.strip()
                p = cmd.Parameters
                if name in ("G1", "G01") and "Z" in p and p["Z"] <= 0.0:
                    torch_on = True
                elif name in ("G0", "G00") and "Z" in p and p["Z"] > 0.05:
                    torch_on = False
                elif name in ("G0", "G00", "G1", "G01") and ("X" in p or "Y" in p):
                    nx = p.get("X", cx)
                    ny = p.get("Y", cy)
                    if math.hypot(nx - cx, ny - cy) > 1e-5:
                        is_cut = torch_on and name in ("G1", "G01")
                        self.segments.append(((cx, cy), (nx, ny), is_cut, obj.Label))
                        cx, cy = nx, ny

    def _toggle_play(self):
        if self.timer.isActive():
            self.timer.stop()
            self.play_btn.setText("Play")
        else:
            if self.slider.value() >= len(self.segments):
                self.slider.setValue(0)
            self.timer.start(35)
            self.play_btn.setText("Pause")

    def _on_tick(self):
        step = [1, 3, 10][self.speed_combo.currentIndex()]
        nxt = min(len(self.segments), self.slider.value() + step)
        self.slider.setValue(nxt)
        if nxt >= len(self.segments):
            self.timer.stop()
            self.play_btn.setText("Play")

    def _clear_scene(self):
        if self.preview_root is not None and self.scene_graph is not None:
            try:
                self.scene_graph.removeChild(self.preview_root)
            except Exception:
                pass
        self.preview_root = None

    def _render_step(self, count):
        self._clear_scene()
        total = len(self.segments)
        zx, zy = self.work_zero_xy
        if count > 0 and total > 0:
            _, (tx, ty), is_cut, label = self.segments[min(count - 1, total - 1)]
            rel_x_in = (tx - zx) / 25.4
            rel_y_in = (ty - zy) / 25.4
            state = "CUTTING (M3)" if is_cut else "RAPID (G0)"
            self.info_label.setText(
                f"Step {count}/{total} | {label} | {state} | X={rel_x_in:.3f}\" Y={rel_y_in:.3f}\""
            )
        else:
            self.info_label.setText(f"Step 0/{total} | At Work Zero (0.000\", 0.000\")")

        if not self.scene_graph:
            return
        self.preview_root = coin.SoSeparator()
        add_work_zero_marker(self.preview_root, zx, zy)

        for idx, (p1, p2, is_cut, _) in enumerate(self.segments[:count]):
            sep = coin.SoSeparator()
            mat = coin.SoMaterial()
            mat.diffuseColor.setValue((0.1, 0.95, 1.0) if is_cut else (1.0, 0.85, 0.15))
            style = coin.SoDrawStyle()
            style.lineWidth = 3.0 if is_cut else 1.5
            if not is_cut:
                style.linePattern = 0x0F0F
            coords = coin.SoCoordinate3()
            coords.point.setValues(0, 2, [(p1[0], p1[1], 0.35), (p2[0], p2[1], 0.35)])
            line = coin.SoLineSet()
            line.numVertices.setValue(2)
            sep.addChild(mat)
            sep.addChild(style)
            sep.addChild(coords)
            sep.addChild(line)
            self.preview_root.addChild(sep)

        # Torch head marker
        tx, ty = self.segments[count - 1][1] if (count > 0 and total > 0) else (zx, zy)
        torch_sep = coin.SoSeparator()
        t_mat = coin.SoMaterial()
        t_mat.diffuseColor.setValue(1.0, 0.25, 0.1)
        t_trans = coin.SoTranslation()
        t_trans.translation.setValue(tx, ty, 0.6)
        sphere = coin.SoSphere()
        sphere.radius = 1.6
        torch_sep.addChild(t_mat)
        torch_sep.addChild(t_trans)
        torch_sep.addChild(sphere)
        self.preview_root.addChild(torch_sep)
        self.scene_graph.addChild(self.preview_root)

    def closeEvent(self, event):
        self.timer.stop()
        self._clear_scene()
        super().closeEvent(event)

    def accept(self):
        self.timer.stop()
        self._clear_scene()
        super().accept()

    def reject(self):
        self.timer.stop()
        self._clear_scene()
        super().reject()
class ExportFireControlDialog(QtGui.QDialog):
    """Manage Cut Order, Work Zero Location, Cut Preview, and .tap Export."""
    def __init__(self, path_objs, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export FireControl .tap — Cut Order & Work Zero")
        self.resize(440, 380)
        self.path_objs = list(path_objs)

        layout = QtGui.QVBoxLayout(self)

        # --- Work Zero Controls ---
        wz_group = QtGui.QGroupBox("Work Zero Location (Program Origin 0,0)")
        wz_form = QtGui.QFormLayout(wz_group)
        self.wz_combo = QtGui.QComboBox()
        self.wz_combo.addItems(WORK_ZERO_MODES)
        self.wz_x = QtGui.QDoubleSpinBox()
        self.wz_x.setRange(-10000.0, 10000.0)
        self.wz_x.setSuffix(" mm")
        self.wz_y = QtGui.QDoubleSpinBox()
        self.wz_y.setRange(-10000.0, 10000.0)
        self.wz_y.setSuffix(" mm")
        self.wz_summary = QtGui.QLabel()
        self.wz_summary.setStyleSheet("color: #3399ff; font-weight: bold;")
        wz_form.addRow("Origin Preset:", self.wz_combo)
        wz_form.addRow("Custom Zero X:", self.wz_x)
        wz_form.addRow("Custom Zero Y:", self.wz_y)
        wz_form.addRow("Resolved Zero:", self.wz_summary)
        layout.addWidget(wz_group)

        # --- Cut Order Controls ---
        co_group = QtGui.QGroupBox("Toolpath Cut Order (Top Cuts First)")
        co_layout = QtGui.QVBoxLayout(co_group)
        self.list_widget = QtGui.QListWidget()
        co_layout.addWidget(self.list_widget)

        order_btns = QtGui.QHBoxLayout()
        auto_btn = QtGui.QPushButton("Auto Sort (Inside-Out + Nearest)")
        up_btn = QtGui.QPushButton("Move Up")
        down_btn = QtGui.QPushButton("Move Down")
        auto_btn.clicked.connect(self._auto_sort)
        up_btn.clicked.connect(self._move_up)
        down_btn.clicked.connect(self._move_down)
        order_btns.addWidget(auto_btn)
        order_btns.addWidget(up_btn)
        order_btns.addWidget(down_btn)
        co_layout.addLayout(order_btns)
        layout.addWidget(co_group)

        # --- Action Buttons ---
        act_layout = QtGui.QHBoxLayout()
        preview_btn = QtGui.QPushButton("Cut Preview...")
        export_btn = QtGui.QPushButton("Export .tap...")
        export_btn.setDefault(True)
        cancel_btn = QtGui.QPushButton("Cancel")
        preview_btn.clicked.connect(self._open_preview)
        export_btn.clicked.connect(self._do_export)
        cancel_btn.clicked.connect(self.reject)
        act_layout.addWidget(preview_btn)
        act_layout.addWidget(export_btn)
        act_layout.addWidget(cancel_btn)
        layout.addLayout(act_layout)

        self.wz_combo.currentIndexChanged.connect(self._update_wz_label)
        self.wz_x.valueChanged.connect(self._update_wz_label)
        self.wz_y.valueChanged.connect(self._update_wz_label)

        prefs = App.ParamGet("User parameter:BaseApp/Preferences/Mod/CrossFirePlasma")
        self.wz_combo.setCurrentIndex(prefs.GetInt("LastWorkZeroMode", 0))
        self._auto_sort()
        self._update_wz_label()

    def _resolved_work_zero(self):
        bounds = compute_combined_bounds(self.path_objs)
        return compute_work_zero_xy(bounds, self.wz_combo.currentIndex(), (self.wz_x.value(), self.wz_y.value()))

    def _update_wz_label(self):
        zx, zy = self._resolved_work_zero()
        self.wz_summary.setText(f"X = {zx:.2f} mm ({zx/25.4:.3f}\"),  Y = {zy:.2f} mm ({zy/25.4:.3f}\")")

    def _refresh_list(self):
        self.list_widget.clear()
        for idx, obj in enumerate(self.path_objs, start=1):
            item = QtGui.QListWidgetItem(f"{idx}. {obj.Label}")
            item.setData(QtCore.Qt.UserRole, obj)
            self.list_widget.addItem(item)

    def _auto_sort(self):
        zx, zy = self._resolved_work_zero()
        self.path_objs = sort_path_objects(self.path_objs, (zx, zy))
        self._refresh_list()

    def _move_up(self):
        row = self.list_widget.currentRow()
        if row > 0:
            self.path_objs[row - 1], self.path_objs[row] = self.path_objs[row], self.path_objs[row - 1]
            self._refresh_list()
            self.list_widget.setCurrentRow(row - 1)

    def _move_down(self):
        row = self.list_widget.currentRow()
        if 0 <= row < len(self.path_objs) - 1:
            self.path_objs[row + 1], self.path_objs[row] = self.path_objs[row], self.path_objs[row + 1]
            self._refresh_list()
            self.list_widget.setCurrentRow(row + 1)

    def _open_preview(self):
        zx, zy = self._resolved_work_zero()
        dlg = CutPreviewDialog(self.path_objs, (zx, zy), self)
        dlg.exec_()

    def _do_export(self):
        import importlib.util
        try:
            import FireControlPost
        except ImportError:
            post_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "FireControlPost.py")
            spec = importlib.util.spec_from_file_location("FireControlPost", post_path)
            FireControlPost = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(FireControlPost)

        zx, zy = self._resolved_work_zero()
        App.ParamGet("User parameter:BaseApp/Preferences/Mod/CrossFirePlasma").SetInt("LastWorkZeroMode", self.wz_combo.currentIndex())
        fname, _ = QtGui.QFileDialog.getSaveFileName(self, "Save FireControl G-Code", "", "FireControl TAP (*.tap)")
        if not fname:
            return
        if not fname.lower().endswith(".tap"):
            fname += ".tap"
        FireControlPost.export(self.path_objs, fname, argstring=f"WORK_ZERO:{zx:.4f},{zy:.4f}")
        self.accept()

def _collect_plasma_paths():
    sel = [o for o in Gui.Selection.getSelection() if hasattr(o, "Path")]
    if sel:
        return sel
    if App.ActiveDocument:
        return [o for o in App.ActiveDocument.Objects if hasattr(o, "Path") and o.Name.startswith("PlasmaCut_")]
    return []


class CmdCreatePlasmaPath:
    def GetResources(self):
        icon_path = os.path.join(os.path.dirname(__file__), "plasma_icon.svg")
        return {
            "Pixmap": icon_path,
            "MenuText": "Create Plasma Toolpath",
            "ToolTip": "Configure Razorcut 45 settings, Work Zero, Cut Order & Lead-In/Out",
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        wires, target_obj = extract_selected_wires()
        pts = extract_selected_points()
        if target_obj is None:
            sel = Gui.Selection.getSelection()
            if sel and hasattr(sel[0], "Shape"):
                target_obj = sel[0]
        if target_obj is None:
            App.Console.PrintError("Select a 2D Sketch, Face, Wire, or Part object first.\n")
            return
        Gui.Control.showDialog(PlasmaTaskPanel(target_obj, picked_points=pts, selected_wires=wires))


class CmdCutPreview:
    def GetResources(self):
        return {
            "MenuText": "Cut Preview",
            "ToolTip": "Simulate plasma torch path, rapids, and cut order from Work Zero",
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        paths = _collect_plasma_paths()
        if not paths:
            App.Console.PrintError("No PlasmaCut toolpaths found in selection or document.\n")
            return
        bounds = compute_combined_bounds(paths)
        mode = App.ParamGet("User parameter:BaseApp/Preferences/Mod/CrossFirePlasma").GetInt("LastWorkZeroMode", 0)
        zx, zy = compute_work_zero_xy(bounds, mode)
        ordered = sort_path_objects(paths, (zx, zy))
        CutPreviewDialog(ordered, (zx, zy), Gui.getMainWindow()).exec_()


class CmdExportFireControlTap:
    def GetResources(self):
        return {
            "MenuText": "Export FireControl .tap",
            "ToolTip": "Set Cut Order, Work Zero, Preview, and export FireControl .tap G-code",
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        paths = _collect_plasma_paths()
        if not paths:
            App.Console.PrintError("No PlasmaCut toolpaths found to export.\n")
            return
        ExportFireControlDialog(paths, Gui.getMainWindow()).exec_()

Gui.addCommand("Plasma_CreateCut", CmdCreatePlasmaPath())
Gui.addCommand("Plasma_CutPreview", CmdCutPreview())
Gui.addCommand("Plasma_ExportTap", CmdExportFireControlTap())

