import FreeCAD as App
import FreeCADGui as Gui
import Part
import Path
from PySide import QtGui
from pivy import coin

RAZORCUT_45_PRESETS = {
    "Custom / Manual": None,
    "Mild Steel - 16 ga (1.5 mm)": {"amps": 32, "ipm": 165.0, "delay": 0.20, "kerf_in": 0.045},
    "Mild Steel - 14 ga (1.9 mm)": {"amps": 38, "ipm": 130.0, "delay": 0.30, "kerf_in": 0.048},
    "Mild Steel - 11 ga / 1/8 in (3.2 mm)": {"amps": 45, "ipm": 80.0, "delay": 0.40, "kerf_in": 0.052},
    "Mild Steel - 3/16 in (4.8 mm)": {"amps": 45, "ipm": 50.0, "delay": 0.60, "kerf_in": 0.055},
    "Mild Steel - 1/4 in (6.4 mm)": {"amps": 45, "ipm": 35.0, "delay": 0.80, "kerf_in": 0.058},
    "Mild Steel - 3/8 in (9.5 mm)": {"amps": 45, "ipm": 20.0, "delay": 1.20, "kerf_in": 0.062},
    "Mild Steel - 1/2 in (12.7 mm)": {"amps": 45, "ipm": 14.0, "delay": 1.50, "kerf_in": 0.065},
    "Stainless - 16 ga (1.5 mm)": {"amps": 32, "ipm": 155.0, "delay": 0.20, "kerf_in": 0.045},
    "Stainless - 14 ga (1.9 mm)": {"amps": 38, "ipm": 120.0, "delay": 0.30, "kerf_in": 0.048},
    "Stainless - 11 ga / 1/8 in (3.2 mm)": {"amps": 45, "ipm": 70.0, "delay": 0.40, "kerf_in": 0.052},
    "Stainless - 3/16 in (4.8 mm)": {"amps": 45, "ipm": 42.0, "delay": 0.60, "kerf_in": 0.056},
    "Stainless - 1/4 in (6.4 mm)": {"amps": 45, "ipm": 28.0, "delay": 0.80, "kerf_in": 0.060},
    "Aluminum - 16 ga (1.6 mm)": {"amps": 35, "ipm": 190.0, "delay": 0.20, "kerf_in": 0.048},
    "Aluminum - 1/8 in (3.2 mm)": {"amps": 45, "ipm": 105.0, "delay": 0.30, "kerf_in": 0.055},
    "Aluminum - 3/16 in (4.8 mm)": {"amps": 45, "ipm": 65.0, "delay": 0.50, "kerf_in": 0.058},
    "Aluminum - 1/4 in (6.4 mm)": {"amps": 45, "ipm": 42.0, "delay": 0.70, "kerf_in": 0.062},
    "Aluminum - 3/8 in (9.5 mm)": {"amps": 45, "ipm": 22.0, "delay": 1.10, "kerf_in": 0.066},
}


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

        # --- Material & Cut Settings ---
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

        # --- Per-Wire Selection Scope ---
        self.scope_combo = QtGui.QComboBox()
        self.scope_combo.addItems([
            "All Wires in Object",
            "Selected Wires / Edges Only",
        ])
        if self.selected_wires:
            self.scope_combo.setCurrentIndex(1)

        self.use_sel_wires_btn = QtGui.QPushButton("Use Currently Selected Edges/Wires")
        self.use_sel_wires_btn.clicked.connect(self.capture_selected_wires)

        self.wire_status_label = QtGui.QLabel()
        self.wire_status_label.setStyleSheet("color: #3399ff; font-weight: bold;")
        self.update_wire_label()

        # --- Waste Side & Cut Direction Controls ---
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

        # --- Live 3D Preview Toggles ---
        self.preview_chk = QtGui.QCheckBox("Show Live 3D Lead-In/Out & Direction Preview")
        self.preview_chk.setChecked(True)

        self.kerf_ribbon_chk = QtGui.QCheckBox("Show Shaded Kerf-Width Ribbon")
        self.kerf_ribbon_chk.setChecked(True)

        # --- Lead-In & Lead-Out Placement Controls ---
        self.pick_btn = QtGui.QPushButton("Use Selected 3D Vertex/Point(s)")
        self.pick_btn.clicked.connect(self.capture_selected_points)
        self.clear_pick_btn = QtGui.QPushButton("Clear Picked Point")
        self.clear_pick_btn.clicked.connect(self.clear_picked_points)

        self.pick_status_label = QtGui.QLabel()
        self.pick_status_label.setStyleSheet("color: #33aa33; font-weight: bold;")
        self.update_pick_label()

        self.start_pct_spin = QtGui.QSpinBox()
        self.start_pct_spin.setRange(0, 100)
        self.start_pct_spin.setValue(0)
        self.start_pct_spin.setSuffix(" %")

        self.lead_type_combo = QtGui.QComboBox()
        self.lead_type_combo.addItems(["Arc Lead-In", "Straight Lead-In"])

        self.lead_in_len_spin = QtGui.QDoubleSpinBox()
        self.lead_in_len_spin.setRange(0.0, 25.0)
        self.lead_in_len_spin.setDecimals(2)
        self.lead_in_len_spin.setValue(3.50)
        self.lead_in_len_spin.setSuffix(" mm")

        self.lead_in_angle_spin = QtGui.QDoubleSpinBox()
        self.lead_in_angle_spin.setRange(-85.0, 85.0)
        self.lead_in_angle_spin.setDecimals(0)
        self.lead_in_angle_spin.setValue(30.0)
        self.lead_in_angle_spin.setSuffix(" deg")

        self.lead_rad_spin = QtGui.QDoubleSpinBox()
        self.lead_rad_spin.setRange(0.5, 25.0)
        self.lead_rad_spin.setDecimals(2)
        self.lead_rad_spin.setValue(3.00)
        self.lead_rad_spin.setSuffix(" mm")

        self.lead_out_len_spin = QtGui.QDoubleSpinBox()
        self.lead_out_len_spin.setRange(0.0, 25.0)
        self.lead_out_len_spin.setDecimals(2)
        self.lead_out_len_spin.setValue(2.00)
        self.lead_out_len_spin.setSuffix(" mm")

        self.lead_out_angle_spin = QtGui.QDoubleSpinBox()
        self.lead_out_angle_spin.setRange(-85.0, 85.0)
        self.lead_out_angle_spin.setDecimals(0)
        self.lead_out_angle_spin.setValue(30.0)
        self.lead_out_angle_spin.setSuffix(" deg")

        self.overburn_spin = QtGui.QDoubleSpinBox()
        self.overburn_spin.setRange(0.0, 10.0)
        self.overburn_spin.setDecimals(2)
        self.overburn_spin.setValue(0.50)
        self.overburn_spin.setSuffix(" mm")

        # --- Small Hole & Torch Height Settings ---
        self.small_hole_spin = QtGui.QDoubleSpinBox()
        self.small_hole_spin.setRange(0.0, 100.0)
        self.small_hole_spin.setDecimals(1)
        self.small_hole_spin.setValue(15.0)
        self.small_hole_spin.setSuffix(" mm")

        self.small_hole_feed_pct = QtGui.QSpinBox()
        self.small_hole_feed_pct.setRange(20, 100)
        self.small_hole_feed_pct.setValue(60)
        self.small_hole_feed_pct.setSuffix(" %")

        self.pierce_h_spin = QtGui.QDoubleSpinBox()
        self.pierce_h_spin.setRange(0.5, 15.0)
        self.pierce_h_spin.setDecimals(2)
        self.pierce_h_spin.setValue(3.81)
        self.pierce_h_spin.setSuffix(" mm")

        self.cut_h_spin = QtGui.QDoubleSpinBox()
        self.cut_h_spin.setRange(0.2, 10.0)
        self.cut_h_spin.setDecimals(2)
        self.cut_h_spin.setValue(1.52)
        self.cut_h_spin.setSuffix(" mm")

        self.pierce_delay_spin = QtGui.QDoubleSpinBox()
        self.pierce_delay_spin.setRange(0.0, 5.0)
        self.pierce_delay_spin.setDecimals(2)
        self.pierce_delay_spin.setSuffix(" s")

        # --- Layout Rows ---
        layout.addRow("Razorcut 45 Material:", self.preset_combo)
        layout.addRow("", self.amps_label)
        layout.addRow("Kerf Width:", self.kerf_spin)
        layout.addRow("Cut Feed Rate:", self.feed_spin)
        layout.addRow("Geometry Scope:", self.scope_combo)
        layout.addRow("Wire Selection:", self.wire_status_label)
        layout.addRow("", self.use_sel_wires_btn)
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

        # --- Connect Live Preview Signals ---
        self.preset_combo.currentTextChanged.connect(self.on_preset_changed)
        self.kerf_spin.valueChanged.connect(self.update_preview)
        self.scope_combo.currentIndexChanged.connect(self.update_preview)
        self.waste_side_combo.currentIndexChanged.connect(self.update_preview)
        self.cut_dir_combo.currentIndexChanged.connect(self.update_preview)
        self.preview_chk.toggled.connect(self.update_preview)
        self.kerf_ribbon_chk.toggled.connect(self.update_preview)
        self.start_pct_spin.valueChanged.connect(self.update_preview)
        self.lead_type_combo.currentIndexChanged.connect(self.update_preview)
        self.lead_in_len_spin.valueChanged.connect(self.update_preview)
        self.lead_in_angle_spin.valueChanged.connect(self.update_preview)
        self.lead_rad_spin.valueChanged.connect(self.update_preview)
        self.lead_out_len_spin.valueChanged.connect(self.update_preview)
        self.lead_out_angle_spin.valueChanged.connect(self.update_preview)
        self.overburn_spin.valueChanged.connect(self.update_preview)

        prefs = App.ParamGet("User parameter:BaseApp/Preferences/Mod/CrossFirePlasma")
        last_preset = prefs.GetString("LastPreset", "Mild Steel - 11 ga / 1/8 in (3.2 mm)")
        idx = self.preset_combo.findText(last_preset)
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)
        self.on_preset_changed(self.preset_combo.currentText())
        self.update_preview()

    def update_wire_label(self):
        if self.selected_wires:
            self.wire_status_label.setText(f"{len(self.selected_wires)} Wire(s) Captured")
        else:
            self.wire_status_label.setText("All Object Wires (None Picked)")

    def capture_selected_wires(self):
        wires, target_obj = extract_selected_wires()
        if wires:
            if target_obj is not None:
                self.obj = target_obj
            self.selected_wires = wires
            self.scope_combo.setCurrentIndex(1)
            self.update_wire_label()
            self.update_preview()
            App.Console.PrintMessage(f"Captured {len(wires)} wire(s) from 3D selection.\n")
        else:
            App.Console.PrintWarning("Select one or more edges or wires in the 3D view first.\n")

    def update_pick_label(self):
        if self.picked_points:
            self.pick_status_label.setText(f"Locked to {len(self.picked_points)} Picked Vertex/Point(s)")
        else:
            self.pick_status_label.setText("Using Start Position % Slider")

    def capture_selected_points(self):
        pts = extract_selected_points()
        if pts:
            self.picked_points = pts
            self.update_pick_label()
            self.update_preview()
            App.Console.PrintMessage(f"Captured {len(pts)} start point(s) from 3D selection.\n")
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
        prefs = App.ParamGet("User parameter:BaseApp/Preferences/Mod/CrossFirePlasma")
        prefs.SetString("LastPreset", preset_name)
        self.update_preview()

    def clear_preview(self):
        if self.preview_root is not None and self.scene_graph is not None:
            try:
                self.scene_graph.removeChild(self.preview_root)
            except Exception:
                pass
        self.preview_root = None

    def _add_polyline_node(self, parent, points, rgb, line_width=3.0):
        if len(points) < 2:
            return
        sep = coin.SoSeparator()
        mat = coin.SoMaterial()
        mat.diffuseColor.setValue(rgb[0], rgb[1], rgb[2])
        style = coin.SoDrawStyle()
        style.lineWidth = line_width
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(points), [(p.x, p.y, p.z + 0.15) for p in points])
        line = coin.SoLineSet()
        line.numVertices.setValue(len(points))
        sep.addChild(mat)
        sep.addChild(style)
        sep.addChild(coords)
        sep.addChild(line)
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

            if t.Length > 1e-6:
                t.normalize()
            else:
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
        import math
        circle_pts = []
        steps = 20
        for i in range(steps + 1):
            ang = (2.0 * math.pi * i) / steps
            circle_pts.append(App.Vector(pt.x + radius * math.cos(ang), pt.y + radius * math.sin(ang), pt.z))
        self._add_polyline_node(parent, circle_pts, (0.1, 1.0, 0.2), line_width=3.0)

    def _add_direction_arrow(self, parent, pts, arrow_len=2.2):
        if len(pts) < 2:
            return
        mid_idx = max(0, (len(pts) // 2) - 1)
        p1 = pts[mid_idx]
        p2 = pts[min(mid_idx + 1, len(pts) - 1)]
        seg = p2 - p1
        if seg.Length < 1e-5:
            return
        seg.normalize()
        tip = (p1 + p2) * 0.5
        perp = App.Vector(-seg.y, seg.x, 0)
        wing1 = tip - (seg * arrow_len) + (perp * (arrow_len * 0.55))
        wing2 = tip - (seg * arrow_len) - (perp * (arrow_len * 0.55))
        self._add_polyline_node(parent, [wing1, tip, wing2], (0.1, 0.95, 1.0), line_width=3.5)

    def update_preview(self, *args):
        self.clear_preview()
        if not self.preview_chk.isChecked():
            return
        if not Gui.ActiveDocument or not Gui.ActiveDocument.ActiveView:
            return

        loops = self._compute_toolpath_loops()
        if not loops:
            return

        self.scene_graph = Gui.ActiveDocument.ActiveView.getSceneGraph()
        self.preview_root = coin.SoSeparator()
        kerf_w = self.kerf_spin.value()
        show_ribbon = self.kerf_ribbon_chk.isChecked()

        for loop in loops:
            if show_ribbon:
                if loop["lead_in"]:
                    self._add_kerf_ribbon_node(self.preview_root, loop["lead_in"], kerf_w, is_closed=False)
                if loop["contour"]:
                    self._add_kerf_ribbon_node(self.preview_root, loop["contour"], kerf_w, is_closed=loop["is_closed"])
                if loop["lead_out"]:
                    self._add_kerf_ribbon_node(self.preview_root, loop["lead_out"], kerf_w, is_closed=False)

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
        area2 = 0.0
        for i in range(len(pts) - 1):
            p1 = pts[i]
            p2 = pts[i + 1]
            area2 += (p1.x * p2.y) - (p2.x * p1.y)
        return 0.5 * area2

    def _compute_toolpath_loops(self):
        use_selected_only = (self.scope_combo.currentIndex() == 1 and len(self.selected_wires) > 0)
        wires = self.selected_wires if use_selected_only else self.obj.Shape.Wires
        if not wires:
            return []

        kerf_radius = self.kerf_spin.value() / 2.0
        feed_rate = self.feed_spin.value()
        lead_in_len = self.lead_in_len_spin.value()
        lead_in_angle = self.lead_in_angle_spin.value()
        lead_rad = self.lead_rad_spin.value()
        lead_out_len = self.lead_out_len_spin.value()
        lead_out_angle = self.lead_out_angle_spin.value()
        overburn = self.overburn_spin.value()
        use_arc_lead_in = (self.lead_type_combo.currentText() == "Arc Lead-In")

        waste_mode = self.waste_side_combo.currentIndex()
        dir_mode = self.cut_dir_combo.currentIndex()

        small_hole_dia = self.small_hole_spin.value()
        small_feed = feed_rate * (self.small_hole_feed_pct.value() / 100.0)

        all_object_wires = self.obj.Shape.Wires if hasattr(self.obj, "Shape") else wires

        wire_data = []
        for w in wires:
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
            wire_data.append({"wire": w, "area": area, "depth": depth, "is_hole": (depth % 2 == 1)})

        wire_data.sort(key=lambda item: (-item["depth"], item["area"]))

        computed_loops = []
        for item in wire_data:
            w = item["wire"]
            is_hole = item["is_hole"]
            bb = w.BoundBox
            is_small_hole = is_hole and (max(bb.XLength, bb.YLength) <= small_hole_dia)
            active_feed = small_feed if is_small_hole else feed_rate

            if waste_mode == 0:
                waste_inside = is_hole
                offset_dist = -kerf_radius if is_hole else kerf_radius
            elif waste_mode == 1:
                waste_inside = False
                offset_dist = kerf_radius
            elif waste_mode == 2:
                waste_inside = True
                offset_dist = -kerf_radius
            else:
                waste_inside = False
                offset_dist = 0.0

            try:
                if w.isClosed() and abs(offset_dist) > 0.001:
                    offset_shape = w.makeOffset2D(offset_dist, 0, False, False, True)
                    cut_wires = offset_shape.Wires if offset_shape.Wires else [w]
                else:
                    cut_wires = [w]
            except Exception:
                cut_wires = [w]

            for cw in cut_wires:
                pts = cw.discretize(Deflection=0.05)
                if len(pts) < 2:
                    continue

                if cw.isClosed() and len(pts) > 3:
                    signed_area = self._signed_area_xy(pts)
                    is_currently_ccw = signed_area > 0
                    if dir_mode == 0:
                        want_ccw = waste_inside
                        if is_currently_ccw != want_ccw:
                            pts = list(reversed(pts))
                    elif dir_mode == 1:
                        if is_currently_ccw:
                            pts = list(reversed(pts))
                    elif dir_mode == 2:
                        if not is_currently_ccw:
                            pts = list(reversed(pts))
                    elif dir_mode == 3:
                        pts = list(reversed(pts))
                elif not cw.isClosed() and dir_mode == 3:
                    pts = list(reversed(pts))

                if cw.isClosed() and len(pts) > 2:
                    shift = 0
                    matched_pick = False
                    if self.picked_points:
                        for p_vec in self.picked_points:
                            idx, dist = self._find_closest_point_index(pts, p_vec)
                            if dist <= max(kerf_radius * 4.0, 2.0):
                                shift = idx
                                matched_pick = True
                                break
                    if not matched_pick and self.start_pct_spin.value() > 0:
                        shift = int((self.start_pct_spin.value() / 100.0) * (len(pts) - 1))

                    if shift > 0:
                        pts = pts[shift:-1] + pts[:shift] + [pts[shift]]

                p_start = pts[0]
                p_next = pts[1]
                tangent = p_next - p_start
                if tangent.Length > 0:
                    tangent.normalize()
                else:
                    tangent = App.Vector(1, 0, 0)

                if cw.isClosed():
                    left_normal = App.Vector(-tangent.y, tangent.x, 0)
                    test_pt = p_start + (left_normal * 0.1)
                    try:
                        left_is_inside = Part.Face(cw).isInside(test_pt, 0.001, True)
                    except Exception:
                        left_is_inside = True

                    if waste_inside:
                        normal = left_normal if left_is_inside else (left_normal * -1.0)
                    else:
                        normal = (left_normal * -1.0) if left_is_inside else left_normal
                else:
                    right_normal = App.Vector(tangent.y, -tangent.x, 0)
                    normal = (right_normal * -1.0) if waste_inside else right_normal

                cross_z = (tangent.x * normal.y) - (tangent.y * normal.x)
                normal_is_left = cross_z > 0

                loop_info = {
                    "is_small_hole": is_small_hole,
                    "is_closed": cw.isClosed(),
                    "active_feed": active_feed,
                    "lead_in": [],
                    "lead_in_arc": None,
                    "contour": list(pts),
                    "lead_out": [],
                }

                if lead_in_len > 0.1:
                    in_rot_deg = -lead_in_angle if normal_is_left else lead_in_angle
                    in_rot = App.Rotation(App.Vector(0, 0, 1), in_rot_deg)
                    in_dir = in_rot.multVec(normal)
                    lead_in_start = p_start + (in_dir * lead_in_len)

                    if use_arc_lead_in:
                        arc_cmd = "G3" if normal_is_left else "G2"
                        mid = (lead_in_start + p_start) * 0.5
                        perp = App.Vector(-(p_start.y - lead_in_start.y), p_start.x - lead_in_start.x, 0)
                        if perp.Length > 0:
                            perp.normalize()
                        arc_bulge = min(lead_rad * 0.35, lead_in_len * 0.45)
                        center_pt = mid + (perp * (arc_bulge if normal_is_left else -arc_bulge))
                        center_offset = center_pt - lead_in_start
                        loop_info["lead_in_arc"] = {
                            "cmd": arc_cmd,
                            "start": lead_in_start,
                            "end": p_start,
                            "i": center_offset.x,
                            "j": center_offset.y,
                        }
                        arc_mid = mid - (perp * (arc_bulge * 0.5 if normal_is_left else -arc_bulge * 0.5))
                        loop_info["lead_in"] = [lead_in_start, arc_mid, p_start]
                    else:
                        loop_info["lead_in"] = [lead_in_start, p_start]

                p_exit = p_start
                if cw.isClosed() and overburn > 0.05:
                    p_exit = p_start + (tangent * overburn)
                    loop_info["contour"].append(p_exit)

                if lead_out_len > 0.1 and cw.isClosed():
                    out_rot_deg = lead_out_angle if normal_is_left else -lead_out_angle
                    out_rot = App.Rotation(App.Vector(0, 0, 1), out_rot_deg)
                    out_dir = out_rot.multVec(normal)
                    lead_out_end = p_exit + (out_dir * lead_out_len)
                    loop_info["lead_out"] = [p_exit, lead_out_end]

                computed_loops.append(loop_info)

        return computed_loops

    def generate_plasma_path(self):
        doc = App.ActiveDocument
        loops = self._compute_toolpath_loops()
        if not loops:
            App.Console.PrintError("No valid 2D wires/edges found to generate path.\n")
            return

        commands = [
            Path.Command(f"(PLASMA_PIERCE_H:{self.pierce_h_spin.value():.3f})"),
            Path.Command(f"(PLASMA_CUT_H:{self.cut_h_spin.value():.3f})"),
            Path.Command(f"(PLASMA_DELAY:{self.pierce_delay_spin.value():.3f})"),
            Path.Command("G0", {"Z": 10.0}),
        ]

        for loop in loops:
            active_feed = loop["active_feed"]
            commands.append(Path.Command("(THC_OFF)" if loop["is_small_hole"] else "(THC_ON)"))

            if loop["lead_in"]:
                p_in = loop["lead_in"][0]
                commands.append(Path.Command("G0", {"X": p_in.x, "Y": p_in.y}))
                commands.append(Path.Command("G1", {"Z": 0.0, "F": active_feed / 60.0}))

                if loop["lead_in_arc"] is not None:
                    arc = loop["lead_in_arc"]
                    commands.append(Path.Command(arc["cmd"], {
                        "X": arc["end"].x,
                        "Y": arc["end"].y,
                        "I": arc["i"],
                        "J": arc["j"],
                        "F": active_feed / 60.0,
                    }))
                else:
                    p_end = loop["lead_in"][-1]
                    commands.append(Path.Command("G1", {
                        "X": p_end.x,
                        "Y": p_end.y,
                        "F": active_feed / 60.0,
                    }))
            else:
                p0 = loop["contour"][0]
                commands.append(Path.Command("G0", {"X": p0.x, "Y": p0.y}))
                commands.append(Path.Command("G1", {"Z": 0.0, "F": active_feed / 60.0}))

            for pt in loop["contour"][1:]:
                commands.append(Path.Command("G1", {"X": pt.x, "Y": pt.y, "F": active_feed / 60.0}))

            if len(loop["lead_out"]) >= 2:
                p_out = loop["lead_out"][-1]
                commands.append(Path.Command("G1", {
                    "X": p_out.x,
                    "Y": p_out.y,
                    "F": active_feed / 60.0,
                }))

            commands.append(Path.Command("G0", {"Z": 10.0}))

        use_selected_only = (self.scope_combo.currentIndex() == 1 and len(self.selected_wires) > 0)
        suffix = "_Wire" if use_selected_only else ""
        plasma_feature = doc.addObject("Path::Feature", f"PlasmaCut_{self.obj.Name}{suffix}")
        plasma_feature.Path = Path.Path(commands)
        doc.recompute()
        App.Console.PrintMessage("CrossFire Plasma toolpath created.\n")


def extract_selected_points():
    pts = []
    for sel_ex in Gui.Selection.getSelectionEx():
        for sub in sel_ex.SubObjects:
            if hasattr(sub, "Point"):
                pts.append(sub.Point)
            elif hasattr(sub, "Vertexes") and len(sub.Vertexes) == 1:
                pts.append(sub.Vertexes[0].Point)
    return pts


def extract_selected_wires():
    wires = []
    target_obj = None
    for sel_ex in Gui.Selection.getSelectionEx():
        edges = []
        for sub in sel_ex.SubObjects:
            if isinstance(sub, Part.Wire):
                wires.append(sub)
                target_obj = sel_ex.Object
            elif isinstance(sub, Part.Edge):
                edges.append(sub)
                target_obj = sel_ex.Object
        if edges:
            sorted_groups = Part.sortEdges(edges)
            for grp in sorted_groups:
                try:
                    wires.append(Part.Wire(grp))
                except Exception:
                    for e in grp:
                        wires.append(Part.Wire([e]))
    return wires, target_obj


class CmdPlasmaCreateCut:
    def GetResources(self):
        return {
            "MenuText": "Create Plasma Toolpath",
            "ToolTip": "Generate 2D plasma cut path with custom lead-in/lead-out, waste side, and kerf preview",
        }

    def IsActive(self):
        return App.ActiveDocument is not None and len(Gui.Selection.getSelection()) > 0

    def Activated(self):
        sel = Gui.Selection.getSelection()
        if sel:
            picked_pts = extract_selected_points()
            picked_wires, wire_obj = extract_selected_wires()
            base_obj = wire_obj if wire_obj is not None else sel[0]
            Gui.Control.showDialog(
                PlasmaTaskPanel(base_obj, picked_points=picked_pts, selected_wires=picked_wires)
            )


class CmdPlasmaExportTap:
    def GetResources(self):
        return {
            "MenuText": "Export FireControl .tap",
            "ToolTip": "Export selected PlasmaCut path(s) to FireControl .tap",
        }

    def IsActive(self):
        sel = Gui.Selection.getSelection()
        return len(sel) > 0 and any(hasattr(o, "Path") for o in sel)

    def Activated(self):
        import FireControlPost
        sel = [o for o in Gui.Selection.getSelection() if hasattr(o, "Path")]
        if not sel:
            return
        default_name = f"{sel[0].Name}.tap" if len(sel) == 1 else "CrossFire_Combined.tap"
        filename, _ = QtGui.QFileDialog.getSaveFileName(
            None,
            "Save FireControl G-Code",
            default_name,
            "FireControl G-Code (*.tap);;All Files (*)",
        )
        if filename:
            FireControlPost.export(sel, filename)


Gui.addCommand("Plasma_CreateCut", CmdPlasmaCreateCut())
Gui.addCommand("Plasma_ExportTap", CmdPlasmaExportTap())
