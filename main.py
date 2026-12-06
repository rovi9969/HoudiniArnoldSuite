import os
import re

import hou
import glob

try:
    from PySide2 import QtWidgets, QtCore, QtGui
except ImportError:
    from PySide6 import QtWidgets, QtCore, QtGui


class ArnoldLightingSuite(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(ArnoldLightingSuite, self).__init__(parent)
        self.setWindowTitle("Arnold Lighting & Pipeline Suite")
        self.setMinimumWidth(380)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)

        # Cache last selected node path to prevent idle-tick hammering
        self._last_selected_path = None

        # Main Layout
        root_layout = QtWidgets.QVBoxLayout(self)
        root_layout.setSpacing(12)
        root_layout.setContentsMargins(12, 12, 12, 12)

        # ---------------------------------------------------------
        # 1. ROP Trigger to Render View
        # ---------------------------------------------------------
        rop_box = QtWidgets.QGroupBox("1. Render View Trigger")
        rop_layout = QtWidgets.QVBoxLayout(rop_box)

        self.render_btn = QtWidgets.QPushButton("Render Selected ROP in RenderView")
        self.render_btn.setStyleSheet("font-weight: bold; padding: 7px; background-color: #2e6f40; color: white;")
        self.render_btn.clicked.connect(lambda: self.selected_node_render(kill_render=True, start_render=True))
        self.render_btn.setToolTip("1. Active on one Render-View\n2. Select one Arnold ROP.")

        rop_layout.addWidget(self.render_btn)
        root_layout.addWidget(rop_box)

        # ---------------------------------------------------------
        # 2. Shot ROP Tools
        # ---------------------------------------------------------
        shot_res_box = QtWidgets.QGroupBox("2. Shot ROP Tools")
        shot_res_layout = QtWidgets.QVBoxLayout(shot_res_box)

        self.btn_list_shots = QtWidgets.QPushButton("List Shots")
        self.btn_list_shots.clicked.connect(self.on_analyse_shots)
        shot_res_layout.addWidget(self.btn_list_shots)

        shot_form = QtWidgets.QFormLayout()

        # Row 1: Shots
        self.combo_shots = QtWidgets.QComboBox()
        self.combo_shots.setPlaceholderText("Click 'List Shots' first...")
        shot_form.addRow("Shots:", self.combo_shots)

        # Row 2: Render Fraction
        self.combo_res = QtWidgets.QComboBox()
        self.combo_res.addItems(["1", "0.75", "0.66", "0.5", "0.33", "0.25"])
        self.btn_set_shot_res = QtWidgets.QPushButton("Set")
        self.btn_set_shot_res.setFixedWidth(55)
        self.btn_set_shot_res.clicked.connect(self.on_set_shot_resolution)

        shot_resh_layout = QtWidgets.QHBoxLayout()
        shot_resh_layout.addWidget(self.combo_res, 1)  # stretch=1 fills space up to Set
        shot_resh_layout.addWidget(self.btn_set_shot_res)
        shot_form.addRow("Render Fraction:", shot_resh_layout)

        # Row 3: Camera
        self.cam_path_edit = QtWidgets.QLineEdit()
        self.cam_path_edit.setPlaceholderText("/obj/cam1")
        self.cam_btn_browse = QtWidgets.QPushButton("...")
        self.cam_btn_browse.setFixedWidth(28)
        self.cam_btn_browse.clicked.connect(self.on_cam_browse)
        self.cam_set_btn = QtWidgets.QPushButton("Set")
        self.cam_set_btn.setFixedWidth(55)
        self.cam_set_btn.clicked.connect(self.on_set_shot_camera)

        shot_cam_layout = QtWidgets.QHBoxLayout()
        shot_cam_layout.addWidget(self.cam_path_edit, 1)
        shot_cam_layout.addWidget(self.cam_btn_browse)
        shot_cam_layout.addWidget(self.cam_set_btn)
        shot_form.addRow("Camera:", shot_cam_layout)

        shot_res_layout.addLayout(shot_form)
        root_layout.addWidget(shot_res_box)
        # ---------------------------------------------------------
        # Specular / Highlight Placer (Commented out for now)
        # ---------------------------------------------------------
        spec_box = QtWidgets.QGroupBox("Specular / Highlight Placer")
        spec_layout = QtWidgets.QVBoxLayout(spec_box)

        dist_layout = QtWidgets.QHBoxLayout()
        dist_label = QtWidgets.QLabel("Offset Distance:")
        self.dist_spin = QtWidgets.QDoubleSpinBox()
        self.dist_spin.setRange(0.1, 1000.0)
        self.dist_spin.setValue(5.0)
        self.dist_spin.setSingleStep(0.5)
        dist_layout.addWidget(dist_label)
        dist_layout.addWidget(self.dist_spin)

        self.spec_btn = QtWidgets.QPushButton("Click Surface to Place Specular")
        self.spec_btn.clicked.connect(self.run_specular_placer)

        # spec_layout.addLayout(dist_layout)
        # spec_layout.addWidget(self.spec_btn)
        # root_layout.addWidget(spec_box)

        # ---------------------------------------------------------
        # 3. Arnold Light: Light Group & AOV Switcher
        # ---------------------------------------------------------
        aov_box = QtWidgets.QGroupBox("3. Arnold Light - Light Group & AOV")
        aov_layout = QtWidgets.QVBoxLayout(aov_box)

        self.light_info_label = QtWidgets.QLabel("Active Light: None")
        self.light_info_label.setStyleSheet("color: #aaa; font-style: italic;")

        self.switch_aov_btn = QtWidgets.QPushButton("Switch RenderView to Light's AOV")
        self.switch_aov_btn.clicked.connect(self.run_switch_light_aov)

        self.auto_aov_chk = QtWidgets.QCheckBox("Auto-switch AOV on viewport selection")
        self.auto_aov_chk.setChecked(False)

        aov_layout.addWidget(self.light_info_label)
        aov_layout.addWidget(self.switch_aov_btn)
        aov_layout.addWidget(self.auto_aov_chk)
        root_layout.addWidget(aov_box)

        # ---------------------------------------------------------
        # 4. HDA Tools: Dependencies & Version Upgrade
        # ---------------------------------------------------------
        hda_box = QtWidgets.QGroupBox("4. HDA Tools (Selected Asset)")
        hda_layout = QtWidgets.QVBoxLayout(hda_box)

        # HDA Selection Status
        self.hda_status_label = QtWidgets.QLabel("Target HDA: None selected")
        self.hda_status_label.setStyleSheet("font-weight: bold;")
        hda_layout.addWidget(self.hda_status_label)

        # Version Update Section
        update_row = QtWidgets.QHBoxLayout()
        self.hda_update_btn = QtWidgets.QPushButton("Update HDA to Latest")
        self.hda_update_btn.clicked.connect(self.run_update_selected_hda)
        update_row.addWidget(self.hda_update_btn)
        hda_layout.addLayout(update_row)

        # Dependency Paths Section
        hda_layout.addWidget(QtWidgets.QLabel("HDA Dependency Paths:"))
        path_row = QtWidgets.QHBoxLayout()
        self.paths_to_abs_btn = QtWidgets.QPushButton("Copy HDA dependencies")
        self.paths_to_abs_btn.clicked.connect(lambda: self.run_convert_hda_paths(to_absolute=True))

        # self.paths_to_token_btn = QtWidgets.QPushButton("Make $HIP Token")
        # self.paths_to_token_btn.clicked.connect(lambda: self.run_convert_hda_paths(to_absolute=False))

        path_row.addWidget(self.paths_to_abs_btn)
        # path_row.addWidget(self.paths_to_token_btn)
        hda_layout.addLayout(path_row)

        root_layout.addWidget(hda_box)
        root_layout.addStretch()

        # Auto-populate available shots on launch
        self.on_analyse_shots(silent=True)

        # Wire node selection watcher
        self.update_active_selection()
        hou.ui.addEventLoopCallback(self.selection_event_pump)

    def closeEvent(self, event):
        hou.ui.removeEventLoopCallback(self.selection_event_pump)
        hou.session._arnold_lighting_suite = None
        super(ArnoldLightingSuite, self).closeEvent(event)

    # -------------------------------------------------------------
    # Selection Event Throttling (Fix #3)
    # -------------------------------------------------------------
    def selection_event_pump(self):
        nodes = hou.selectedNodes()
        current_path = nodes[0].path() if nodes else None

        # Guard: Only update UI when the selection actually shifts
        if current_path != self._last_selected_path:
            self._last_selected_path = current_path
            self.update_active_selection()

    def update_active_selection(self):
        nodes = hou.selectedNodes()
        if not nodes:
            self.light_info_label.setText("Active Light: None")
            self.hda_status_label.setText("Target HDA: None selected")
            return

        active = nodes[0]

        # Update Light section
        if active.type().name() in ["arnold_light", "geo"]:
            lg_parm = active.parm("ar_light_group")
            group_name = lg_parm.eval() if lg_parm else "None"
            self.light_info_label.setText(f"Active Light: {active.name()} [Group: {group_name}]")
            if self.auto_aov_chk.isChecked():
                self.run_switch_light_aov()
        else:
            self.light_info_label.setText("Active Light: None (non-light selected)")

        # Update HDA section
        hda_def = active.type().definition()
        if hda_def:
            self.hda_status_label.setText(f"Target HDA: {active.name()} ({active.type().name()})")
        else:
            self.hda_status_label.setText(f"Target Node: {active.name()} (Not an HDA)")

    # -------------------------------------------------------------
    # Logic: 1. ROP Render Methods (Fix #4)
    # -------------------------------------------------------------
    @staticmethod
    def _get_selected_rop_node():
        selected_nodes = hou.selectedNodes()

        if not selected_nodes:
            hou.ui.displayMessage("No node selected. Select a ROP node first.", severity=hou.severityType.Warning)
            return None

        if len(selected_nodes) != 1:
            hou.ui.displayMessage("Please select only one node in the scene!", severity=hou.severityType.Warning)
            return None

        node = selected_nodes[0]

        # Check instance instead of strict type equality
        if not (isinstance(node, hou.RopNode) or hasattr(node, "render")):
            hou.ui.displayMessage(f"Node '{node.name()}' is not a ROP node.", severity=hou.severityType.Warning)
            return None

        return node

    def selected_node_render(self, kill_render=True, start_render=True):
        target_rop_node = self._get_selected_rop_node()
        if not target_rop_node:
            return

        cur_desktop = hou.ui.curDesktop()
        # Grabs strictly the visible, top-level tab in each pane of this desktop
        cur_tabs = cur_desktop.currentPaneTabs()
        render_viewers = [x for x in cur_tabs if x.type() == hou.paneTabType.IPRViewer]

        if not render_viewers:
            hou.ui.displayMessage(
                "Render View is not visible in your current layout!",
                severity=hou.severityType.Warning
            )
            return

        if len(render_viewers) > 1:
            hou.ui.displayMessage(
                "More than one Render View is currently visible on screen.",
                severity=hou.severityType.Warning
            )
            return

        # Guaranteed exactly one visible Render View tab
        render_viewer = render_viewers[0]

        # Handle ongoing render process
        if render_viewer.isRendering() or render_viewer.isActive():
            if kill_render:
                render_viewer.killRender()
            else:
                return

        # Assign ROP and trigger
        render_viewer.setRopNode(target_rop_node)

        if start_render:
            render_viewer.startRender()
            hou.ui.setStatusMessage(f"Render View started with: {target_rop_node.path()}")

    # -------------------------------------------------------------
    # Logic: 2. Arnold ROP Resolution Setter
    # -------------------------------------------------------------
    @staticmethod
    def _get_arnold_rops():
        all_nodes = hou.node("/").allSubChildren()
        return [n for n in all_nodes if n.type().name() == "arnold"]

    def _get_unique_shot_numbers_arnold(self):
        arnold_rop_nodes = self._get_arnold_rops()
        shots = set()

        for rop in arnold_rop_nodes:
            shot_parm = rop.parm("shotlist")
            if shot_parm:
                val = str(shot_parm.eval()).strip()
                if val:
                    shots.add(val)

        return sorted(shots)

    def on_analyse_shots(self, silent=False):
        unique_shots = self._get_unique_shot_numbers_arnold()
        self.combo_shots.clear()
        self.combo_shots.addItems(unique_shots)

        if not silent:
            if unique_shots:
                hou.ui.setStatusMessage(f"Found {len(unique_shots)} shot(s).")
            else:
                _, custom_shot_numbers = hou.ui.readInput(
                    message="Enter a custom shot number. No 'shotlist' parameter was found on the Arnold ROPs. "
                            "If the specified shot is not found, an error will occur when executing the Set button.",
                    buttons=("Ok",),
                    default_choice=0,
                    close_choice=-1,
                    title="Shot Number Input"
                )
                if custom_shot_numbers:
                    if " " in custom_shot_numbers or "," in custom_shot_numbers:
                        # Splits on one or more spaces or commas
                        unique_shots = re.split(r"[,\s]+", custom_shot_numbers.strip())
                    else:
                        unique_shots = [custom_shot_numbers]

                    self.combo_shots.clear()
                    self.combo_shots.addItems(unique_shots)
                else:
                    hou.ui.setStatusMessage(
                        "No Arnold ROPs with a 'shotlist' parameter found.",
                        severity=hou.severityType.Warning
                    )

    def _get_shot_arnold_rops(self, shot_num, deep_include=False):
        arnold_rop_nodes = self._get_arnold_rops()
        shot_rop_list = []

        for rop in arnold_rop_nodes:
            shot_parm = rop.parm("shotlist")

            if shot_parm:
                if str(shot_parm.eval()).strip() != shot_num:
                    continue
            else:
                if shot_num not in rop.name():
                    continue

            if not deep_include and "deep" in rop.path().lower():
                continue

            shot_rop_list.append(rop)

        return shot_rop_list

    def on_set_shot_resolution(self):
        selected_shot = self.combo_shots.currentText()
        selected_res = self.combo_res.currentText()
        selected_res_index = self.combo_res.currentIndex()
        RESOLUTION_MAP = {
            "1": "specific",
            "0.75": "0.75",
            "0.66": "0.6666666",
            "0.5": "0.5",
            "0.33": "0.3333333",
            "0.25": "0.25",
        }

        if not selected_shot:
            hou.ui.displayMessage("No shot selected. Click 'List Shots' first.", severity=hou.severityType.Warning)
            return

        shot_list_rops = self._get_shot_arnold_rops(selected_shot, deep_include=False)
        if not shot_list_rops:
            hou.ui.displayMessage(
                f"No matching Arnold ROPs found for shot '{selected_shot}'.",
                severity=hou.severityType.Warning
            )
            return

        updated_count = 0
        with hou.undos.group(f"Set Shot {selected_shot} Resolution to {selected_res}"):
            for shot_rop in shot_list_rops:
                frac_parm = shot_rop.parm("render_fraction")
                if frac_parm and not frac_parm.isLocked():
                    frac_parm.set(selected_res_index)
                    updated_count += 1
                else:
                    override_parm = shot_rop.parm("override_camerares")
                    if override_parm and not override_parm.isLocked():
                        try:
                            override_parm.deleteAllkeyframes()
                        except:
                            pass
                        frac_parm = shot_rop.parm("res_fraction")
                        override_parm.set(1)
                        # print(selected_res, type(selected_res), selected_res_index)
                        value = RESOLUTION_MAP.get(selected_res)
                        frac_parm.set(value)
                        if value == "specific":
                            try:
                                override_parm.deleteAllkeyframes()
                            except:
                                pass
                            override_parm.set(0)

        hou.ui.setStatusMessage(
            f"Shot '{selected_shot}': set render_fraction to {selected_res} on {updated_count} ROP(s)."
        )

    def on_cam_browse(self):
        # Temporarily drop Always-On-Top so Houdini's node picker opens in front
        self.setWindowFlag(QtCore.Qt.WindowStaysOnTopHint, False)
        self.show()
        try:
            selected_camera = hou.ui.selectNode(node_type_filter=hou.nodeTypeFilter.ObjCamera)
        finally:
            self.setWindowFlag(QtCore.Qt.WindowStaysOnTopHint, True)
            self.show()
            self.raise_()

        if not selected_camera:
            return
        self.cam_path_edit.setText(selected_camera)

    # def on_cam_browse(self):
    #     selected_camera = hou.ui.selectNode(node_type_filter=hou.nodeTypeFilter.ObjCamera)
    #     if not selected_camera:
    #         return
    #     self.cam_path_edit.setText(selected_camera)

    def on_set_shot_camera(self):
        selected_shot = self.combo_shots.currentText()
        camera_path = self.cam_path_edit.text()

        if not camera_path.strip() and not selected_shot:
            return

        shot_list_rops = self._get_shot_arnold_rops(selected_shot, deep_include=False)
        if not shot_list_rops:
            hou.ui.displayMessage(
                f"No matching Arnold ROPs found for shot '{selected_shot}'.",
                severity=hou.severityType.Warning
            )
            return

        updated_count = 0
        with hou.undos.group(f"Set Shot {camera_path}"):
            for shot_rop in shot_list_rops:
                cam_parm = shot_rop.parm("camera")
                if cam_parm and not cam_parm.isLocked():
                    cam_parm.set(camera_path)
                    updated_count += 1

        hou.ui.setStatusMessage(
            f"Shot '{selected_shot}': set camera path {camera_path} on {updated_count} ROP(s)."
        )

    # -------------------------------------------------------------
    # Logic: Specular Placer
    # -------------------------------------------------------------
    def run_specular_placer(self):
        nodes = hou.selectedNodes()
        if not nodes or nodes[0].type().name() not in ["arnold_light", "geo"]:
            hou.ui.displayMessage("Select an Arnold Light first.", severity=hou.severityType.Warning)
            return

        light_node = nodes[0]
        viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
        if not viewer:
            return

        viewport = viewer.curViewport()
        cam = viewport.camera()
        cam_eye = cam.worldTransform().extractTranslates() if cam else viewport.viewTransform().inverted().extractTranslates()

        try:
            geometry, selection = viewer.selectGeometry(
                prompt="Click surface to place highlight. Hit Enter to confirm.",
                allow_obj_sel=False,
                geometry_types=[hou.geometryType.Primitives, hou.geometryType.Points]
            )
        except hou.OperationCancelled:
            return

        geo = geometry.geometry()
        pts = selection.points(geo)
        prims = selection.prims(geo)

        if pts:
            hit_pos = pts[0].position()
            hit_normal = pts[0].attribValue("N") if geo.findPointAttrib("N") else hou.Vector3(0, 1, 0)
        elif prims:
            hit_pos = prims[0].boundingBox().center()
            hit_normal = prims[0].normal()
        else:
            return

        sop = geometry.sopNode()
        if sop and isinstance(sop.creator() or sop.parent(), hou.ObjNode):
            obj_world = (sop.creator() or sop.parent()).worldTransform()
            hit_pos = hit_pos * obj_world
            hit_normal = (hou.Vector4(hit_normal[0], hit_normal[1], hit_normal[2], 0.0) * obj_world)
            hit_normal = hou.Vector3(hit_normal[0], hit_normal[1], hit_normal[2]).normalized()

        view_vec = (cam_eye - hit_pos).normalized()
        dot_vn = view_vec.dot(hit_normal)
        if dot_vn < 0:
            hit_normal = -hit_normal
            dot_vn = -dot_vn

        reflect_vec = (2.0 * dot_vn * hit_normal - view_vec).normalized()
        light_pos = hit_pos + (reflect_vec * self.dist_spin.value())

        up_vec = hou.Vector3(0, 1, 0)
        if abs((hit_pos - light_pos).normalized().dot(up_vec)) > 0.99:
            up_vec = hou.Vector3(1, 0, 0)

        with hou.undos.group("Place Specular Light"):
            light_node.setWorldTransform(hou.Matrix4.lookAt(light_pos, hit_pos, up_vec))

    # -------------------------------------------------------------
    # Logic: 3. Arnold Light Group Switcher
    # -------------------------------------------------------------
    def run_switch_light_aov(self):
        nodes = hou.selectedNodes()
        if not nodes:
            return

        light_node = nodes[0]
        lg_parm = light_node.parm("ar_aov")  # ar_light_group
        if not lg_parm:
            return

        group_name = lg_parm.eval().strip()
        if not group_name:
            group_name = "default"

        cur_desktop = hou.ui.curDesktop()
        cur_tabs = cur_desktop.currentPaneTabs()
        render_viewers = [x for x in cur_tabs if x.type() == hou.paneTabType.IPRViewer]

        if not render_viewers:
            hou.ui.displayMessage(
                "Render View is not visible in your current layout!",
                severity=hou.severityType.Warning
            )
            return

        if len(render_viewers) > 1:
            hou.ui.displayMessage(
                "More than one Render View is currently visible on screen.",
                severity=hou.severityType.Warning
            )
            return

        for name in hou.hscript('imgviewls -r'):
            hou.hscript(f'imgview -p RGBA_{group_name} 0 ' + name)

    # -------------------------------------------------------------
    # Logic: 4A. Update HDA to Latest Definition (Fix #1 & #2)
    # -------------------------------------------------------------
    @staticmethod
    def _get_definitions(container, hdas_definitions, hdas, container_node_type="subnet"):
        for child_node in container.children():
            child_node_type = child_node.type()
            definition = child_node_type.definition()
            if definition:
                hdas.append(child_node)
                hdas_definitions.append(definition)
            else:
                if child_node_type.name() == container_node_type:
                    ArnoldLightingSuite._get_definitions(child_node, hdas_definitions, hdas, container_node_type)
        return len(hdas), hdas_definitions, hdas

    def run_update_selected_hda(self):
        nodes = hou.selectedNodes()
        if not nodes:
            hou.ui.displayMessage("Select at least one HDA node or Subnet.", severity=hou.severityType.Warning)
            return

        container_node_type = "subnet"
        hdas_definitions = []
        hdas = []

        # Collect target HDAs and their definitions
        for node in nodes:
            node_type = node.type().name()
            if node_type == container_node_type:
                self._get_definitions(node, hdas_definitions, hdas, container_node_type)
            else:
                definition = node.type().definition()
                if definition:
                    hdas.append(node)
                    hdas_definitions.append(definition)

        if not hdas:
            hou.ui.displayMessage("No digital assets found in current selection.", severity=hou.severityType.Warning)
            return

        updated_count = 0
        with hou.undos.group("Batch Update HDAs"):
            # Fix #2: Pair each node directly with its definition
            for target_node, hda_definition in zip(hdas, hdas_definitions):
                current_coll_version = hda_definition.nodeTypeName()
                current_hda_file_path = hda_definition.libraryFilePath()

                if "::" not in current_coll_version:
                    hou.ui.displayMessage("No digital assets with version found.",
                                          severity=hou.severityType.Warning)
                    return

                current_version_num = float(current_coll_version.split("::")[-1])
                current_version_num = int(current_version_num)
                current_version_num = f"{current_version_num:03}"  # Output: '001'
                # Fix #1: Rename variable to avoid overwriting built-in dir()
                file_base_name = current_coll_version.split("::")[0]
                hda_folder, file_name = os.path.split(current_hda_file_path)

                raw_dir, current_version = os.path.split(hda_folder)

                if current_version_num not in current_version:
                    raw_dir = hda_folder
                    no_version_folder = True
                else:
                    no_version_folder = False

                # print(hda_folder, file_name, current_version, 'not included')
                if not os.path.isdir(raw_dir):
                    continue

                def _get_version_number(version_string):
                    match_version = re.search(r'\d+', version_string)
                    return int(match_version.group()) if match_version else 0

                if no_version_folder == True:
                    all_versions = [x for x in os.listdir(raw_dir) if os.path.isfile(os.path.join(raw_dir, x)) ]
                    all_versions = [x for x in all_versions if file_base_name in x.lower()]
                    # all_versions = [x.split(file_base_name)[-1] for x in all_versions]
                    all_versions.sort(key=_get_version_number, reverse=True)
                    latest_version = all_versions[0]

                    latest_only_version_num = ''.join([x for x in latest_version if x.isdigit()])
                    current_only_version_num = ''.join([x for x in file_name if x.isdigit()])

                    if not latest_only_version_num or not current_only_version_num:
                        continue

                    latest_only_version_num = str(int(latest_only_version_num))
                    current_only_version_num = str(int(current_only_version_num))

                    latest_hda_file_path = current_hda_file_path.replace(file_name, latest_version)
                    latest_coll_version = current_coll_version.replace(current_only_version_num, latest_only_version_num)

                    if current_only_version_num != latest_only_version_num and os.path.isfile(latest_hda_file_path):
                        hou.hda.installFile(latest_hda_file_path)
                        target_node.changeNodeType(latest_coll_version, keep_network_contents=False)
                        updated_count += 1

                else:
                    all_versions = [x for x in os.listdir(raw_dir) if os.path.isdir(os.path.join(raw_dir, x))]
                    all_versions.sort(key=_get_version_number, reverse=True)
                    latest_version = all_versions[0]

                    latest_only_version_num = ''.join([x for x in latest_version if x.isdigit()])
                    current_only_version_num = ''.join([x for x in current_version if x.isdigit()])

                    if not latest_only_version_num or not current_only_version_num:
                        continue

                    latest_only_version_num = str(int(latest_only_version_num))
                    current_only_version_num = str(int(current_only_version_num))

                    latest_hda_file_path = current_hda_file_path.replace(current_version, latest_version)
                    latest_coll_version = current_coll_version.replace(current_only_version_num, latest_only_version_num)

                    if current_only_version_num != latest_only_version_num and os.path.isfile(latest_hda_file_path):
                        hou.hda.installFile(latest_hda_file_path)
                        target_node.changeNodeType(latest_coll_version, keep_network_contents=False)
                        updated_count += 1

        hou.ui.displayMessage(f"Update complete. {updated_count} HDA(s) upgraded.")

    # -------------------------------------------------------------
    # Logic: 4B. Dependency Paths from Selected HDA (Fix #5)
    # -------------------------------------------------------------
    def run_convert_hda_paths(self, to_absolute=True):
        nodes = hou.selectedNodes()
        if not nodes:
            hou.ui.displayMessage("Select an HDA or Subnet to inspect paths.", severity=hou.severityType.Warning)
            return []

        root_node = nodes[0]
        hip_dir = os.path.normpath(hou.text.expandString("$HIP")).replace("\\", "/")
        dependency_list = []

        # Native recursive scanner: catches locked HDAs, shaders, textures, and caches
        for parm, raw_path in root_node.fileReferences(recurse=True):
            if not raw_path:
                continue

            # Skip internal operator references (e.g., op:/obj/...)
            if raw_path.startswith("op:"):
                continue

            # Expand variables ($HIP, $JOB, $F4, etc.) to get actual disk path
            expanded_path = parm.eval() if parm else hou.text.expandString(raw_path)
            norm_abs_path = os.path.normpath(expanded_path).replace("\\", "/")

            if to_absolute:
                formatted_path = norm_abs_path
            else:
                # Tokenize back to $HIP if it resides inside the current HIP directory
                if norm_abs_path.startswith(hip_dir):
                    formatted_path = norm_abs_path.replace(hip_dir, "$HIP", 1)
                else:
                    formatted_path = raw_path

            # Check existence (handle UDIM / frame sequence wildcards cleanly)
            check_path = re.sub(r"<UDIM>|%\d*d|\$F\d*", "*", norm_abs_path)
            file_exists = os.path.exists(norm_abs_path) or bool(glob.glob(check_path))

            entry = {
                "node_path": parm.node().path() if parm else root_node.path(),
                "parm_name": parm.name() if parm else "unknown",
                "parm_path": parm.path() if parm else "",
                "raw_path": raw_path,
                "formatted_path": formatted_path,
                "exists": file_exists,
            }
            dependency_list.append(entry)

        # Print clean summary to Python Shell / Console
        print(f"\n--- Dependencies for {root_node.path()} ({len(dependency_list)} found) ---")
        for item in dependency_list:
            status = "OK" if item["exists"] else "MISSING"
            print(f"[{status}] {item['parm_path']} -> {item['formatted_path']}")

        abs_formatted_paths = [item["formatted_path"] for item in dependency_list]
        unique_dirs = sorted({
            os.path.dirname(path)
            for path in abs_formatted_paths
        })

        try:
            from PySide2.QtWidgets import QApplication
        except ImportError:
            from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText("\n".join(unique_dirs))

        return dependency_list

    @staticmethod
    def build_dependency_manifest(root_node, to_absolute=True):
        hip_dir = os.path.normpath(hou.text.expandString("$HIP")).replace("\\", "/")
        hda_def = root_node.type().definition()

        manifest = {
            "asset_name": root_node.name(),
            "asset_path": root_node.path(),
            "hda_version": hda_def.nodeTypeName() if hda_def else "N/A",
            "summary": {
                "total_refs": 0,
                "valid_count": 0,
                "missing_count": 0,
            },
            "dependencies": []
        }

        for parm, raw_path in root_node.fileReferences(recurse=True):
            if not raw_path or raw_path.startswith("op:"):
                continue

            expanded_path = parm.eval() if parm else hou.text.expandString(raw_path)
            norm_abs_path = os.path.normpath(expanded_path).replace("\\", "/")

            if to_absolute:
                display_path = norm_abs_path
            else:
                display_path = norm_abs_path.replace(hip_dir, "$HIP", 1) if norm_abs_path.startswith(
                    hip_dir) else raw_path

            # Resolve UDIM / sequence wildcards to count actual files on disk
            glob_pattern = re.sub(r"<UDIM>|%\d*d|\$F\d*", "*", norm_abs_path)
            matched_files = glob.glob(glob_pattern)
            exists = os.path.exists(norm_abs_path) or bool(matched_files)

            manifest["summary"]["total_refs"] += 1
            if exists:
                manifest["summary"]["valid_count"] += 1
            else:
                manifest["summary"]["missing_count"] += 1

            manifest["dependencies"].append({
                "node_path": parm.node().path() if parm else root_node.path(),
                "parm_name": parm.name() if parm else "unknown",
                "parm_path": parm.path() if parm else "",
                "raw_path": raw_path,
                "display_path": display_path,
                "absolute_path": norm_abs_path,
                "exists": exists,
                "matched_files_count": len(matched_files) if matched_files else (1 if exists else 0),
            })

        return manifest


def show_arnold_lighting_suite():
    old_dialog = getattr(hou.session, "_arnold_lighting_suite", None)
    if old_dialog is not None:
        try:
            old_dialog.close()
        except Exception:
            pass

    dialog = ArnoldLightingSuite(parent=hou.qt.mainWindow())
    hou.session._arnold_lighting_suite = dialog
    dialog.show()


show_arnold_lighting_suite()
