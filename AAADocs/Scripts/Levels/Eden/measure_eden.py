"""@file measure_eden.py
@brief 独立 PIE 走到战斗区后做固定镜头对照。只调整本进程渲染参数与临时对象，不保存关卡。
"""

import json
import struct
import sys
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_capture import (
    CANOPY_PANS,
    SHORE_PANS,
    FORESHORE_SHOTS,
    FORESHORE_PANS,
    FORESHORE_FRAMES,
    CROWN_MODES,
    CROWN_SHOTS,
    ENVIRONMENT_MODES,
    ENVIRONMENT_SHOTS,
    FIELD_SHOTS,
    FOREST_SHOTS,
    FOREST_MODES,
    FIR_RANGES,
    REED_RANGES,
    LILY_RANGES,
    BOTANY_MODES,
    BOTANY_SHOTS,
    DETAIL_MODES,
    DETAIL_SHOTS,
    DIAGNOSTICS,
    FRAMES,
    MODES,
    GAME_MODES,
    GAME_SHOTS,
    ROUTE_SECTIONS,
    SHOTS,
    SHADOW_MODES,
    SHADOW_SHOTS,
    BANK_SHOTS,
    POND_SHOTS,
    POND_MODES,
    PACING_MODES,
    QUEUE_MODES,
    QUEUE_TESTS,
    TIMING_MODES,
)
from eden_pcg import WIND_MESHES, WIND_STOP_CM
from walk_eden import GS, OUT, Walk


def command(world, text):
    ue.SystemLibrary.execute_console_command(world, text)


def setting(world, name, value):
    command(world, f"{name} {value}")
    actual = ue.SystemLibrary.get_console_variable_int_value(name)
    assert actual == value, (name, actual, value)


def diagnose(world, body, grass, mode):
    """分开测角色深度捕获和盖地草，按实际组件确认，没有接管蓝图或保存角色。"""
    (render,) = body.get_components_by_class(ue.GGYGOCharacterRenderComponent)
    info = render.get_editor_property("shadow_settings")
    if mode == "Entry":
        ue.log("EDEN_SHADOW " + info.export_text())
        for actor in GS.get_all_actors_of_class(world, ue.StaticMeshActor):
            c = actor.static_mesh_component
            mesh = c.get_editor_property("static_mesh")
            if mesh and mesh.get_name() == "SM_Meadow" and c.is_visible():
                ue.log(f"EDEN_FLOOR {c.get_material(0).get_path_name()} {actor.get_actor_scale3d()}")
    if mode in ("Trace", "Restored"):
        switch = ue.GGYGOCharacterShadowMode
        info.set_editor_property("mode", switch.CHARACTER_TRACE if mode == "Trace" else switch.DEPTH_CAPTURES)
        render.set_editor_property("shadow_settings", info)
    if mode == "NoGrass":
        for component in grass:
            component.set_visibility(False)
    if mode == "NoAO":
        setting(world, "r.AmbientOcclusionLevels", 0)
        setting(world, "r.DistanceFieldAO", 0)
    if mode == "Unlit":
        command(world, "ShowFlag.Lighting 0")
    if mode == "Exit":
        command(world, "ShowFlag.Lighting 2")
        for component in grass:
            component.set_visibility(True)


def inspect_landmarks():
    """独立重载后，从正式网格的材质输出反查实际着色代码。"""
    from eden_blueprints import ROOT
    from eden_relief import BARK
    from eden_surfaces import RIDGE

    ed = ue.MaterialEditingLibrary
    mp = ue.MaterialProperty
    for mesh, key, prop, source in (
        ("Heartwood", "Bark", mp.MP_BASE_COLOR, BARK),
        ("Spires", "Mist", mp.MP_EMISSIVE_COLOR, RIDGE),
    ):
        mat = ue.load_asset(f"{ROOT}/Meshes/SM_{mesh}").get_material(0)
        assert mat == ue.load_asset(f"{ROOT}/Materials/M_Eden_{key}"), mesh
        node = ed.get_material_property_input_node(mat, prop)
        if key == "Mist":
            from build_eden import check_massifs

            atlas, = ed.get_material_used_textures(mat)
            check_massifs(atlas)
            terrain = ue.load_asset(f"{ROOT}/Meshes/SM_Spires")
            assert terrain.get_editor_property("nanite_settings").get_editor_property("enabled")
            assert terrain.get_num_sections(0) == 1
            assert ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem).get_num_uv_channels(terrain, 0) == 1
            assert isinstance(node, ue.MaterialExpressionMultiply), node
            (node,) = [pin for pin in ed.get_inputs_for_material_expression(mat, node) if pin]
        assert isinstance(node, ue.MaterialExpressionCustom), node
        assert source.strip() in node.get_editor_property("code").replace("\r\n", "\n"), key
        ue.log(f"EDEN_LANDMARK {mesh} {mat.get_path_name()} {prop}")


def mark_plants(world, lilies):
    """本次内存标色，不保存。浮叶的中远共用同一材质，远档临时使用另一无位移材质区分。"""
    from eden_reeds import MATERIALS, ROOT

    materials = MATERIALS
    if lilies:
        from eden_waterplants import MATERIALS as flowers, POND_MESHES
        materials = (*flowers, MATERIALS[2])
        sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
        far = ue.load_asset(ROOT+"/Materials/M_Eden_"+materials[2])
        for key in sorted(POND_MESHES):
            mesh = ue.load_asset(ROOT+"/Meshes/Flora/SM_Eden_"+key)
            assert [sm.get_lod_material_slot(mesh, i, 0) for i in range(3)] == [0, 1, 1]
            mesh.add_material(far)
            sm.set_lod_material_slot(mesh, 2, 2, 0)
            assert mesh.get_material(sm.get_lod_material_slot(mesh, 2, 0)) == far

    ed = ue.MaterialEditingLibrary
    palette = ((3., 0., 0.), (0., 3., 0.), (3., 0., 1.9))
    for key, color in zip(materials, palette):
        mat = ue.load_asset(ROOT + "/Materials/M_Eden_" + key)
        mark = ed.create_material_expression(mat, ue.MaterialExpressionConstant3Vector, -280, 710)
        mark.set_editor_property("constant", ue.LinearColor(*color, 1.))
        assert ed.connect_material_property(mark, "", ue.MaterialProperty.MP_EMISSIVE_COLOR)
        assert not ed.recompile_material(mat)
    command(world, "Editor.AsyncAssetCompilationFinishAll")


FIR_SAMPLES = {
    # 实例编号、世界位置、缩放、树冠中段高度。与正式机位共用同一片 PCG 林带。
    "BlueSpruce": (82, (6451.05,10052.48,51.55), 1.18891, 382.),
    "SilverFir": (310, (4460.,9813.38,-31.84), 1.36605, 535.),
}


def mark_firs(world):
    """只在两株指定树木的树心附近替换自发光，其它林木不标色。"""
    from eden_conifers import MATERIAL

    ed = ue.MaterialEditingLibrary
    mat = ue.load_asset(MATERIAL)
    data = ed.create_material_expression(mat, ue.MaterialExpressionTextureCoordinate, -1060, 770)
    data.set_editor_property("coordinate_index", 1)
    pos = ed.create_material_expression(mat, ue.MaterialExpressionWorldPosition, -1060, 940)
    mark = ed.create_material_expression(mat, ue.MaterialExpressionCustom, -360, 765)
    inputs = []
    for name in ("Data", "World"):
        slot = ue.CustomInput()
        slot.set_editor_property("input_name", name)
        inputs.append(slot)
    radius = " || ".join(f"distance(World.xy,float2({p[0]},{p[1]}))<215."
                         for _, p, _, _ in FIR_SAMPLES.values())
    code = f"if(!({radius})) return float3(0.,0.,0.);\n" + """
    return Data.y<1.5?float3(3.,0.,0.):Data.y<3.5?float3(0.,3.,0.):
           Data.y<5.5?float3(3.,0.,1.9):float3(0.,.07,4.);"""
    mark.set_editor_properties(dict(code=code, inputs=inputs, output_type=ue.CustomMaterialOutputType.CMOT_FLOAT3))
    assert ed.connect_material_expressions(data, "", mark, "Data")
    assert ed.connect_material_expressions(pos, "", mark, "World")
    assert ed.connect_material_property(mark, "", ue.MaterialProperty.MP_EMISSIVE_COLOR)
    assert not ed.recompile_material(mat)
    command(world, "Editor.AsyncAssetCompilationFinishAll")


def fir_distances(world, views):
    volume, = GS.get_all_actors_of_class(world, ue.PCGVolume)
    for key, (index, origin, scale, height) in FIR_SAMPLES.items():
        trees, = [c for c in volume.get_components_by_class(ue.InstancedStaticMeshComponent)
                  if c.get_editor_property("static_mesh")
                  and c.get_editor_property("static_mesh").get_name() == "SM_Eden_"+key]
        assert trees.get_editor_property("use_gpu_lod_selection")
        item = trees.get_instance_transform(index, world_space=True)
        assert (item.translation-ue.Vector(*origin)).length()<.05 and abs(item.scale3d.z-scale)<.0001
        target = item.translation + ue.Vector(0.,0.,height*scale)
        ue.log(f"EDEN_FIR_TARGET {key} id={index} scale={scale} center={target}")
        for name, meters in FIR_RANGES.items():
            if not name.startswith(key):
                continue
            pos = target - ue.Vector(0.,100.*meters,0.)
            views[name] = ((pos.x,pos.y,pos.z), (0.,90.), 65.)
            cam, = GS.get_all_actors_of_class_with_tag(world, ue.CameraActor, "EdenView_" + name)
            cam.set_actor_location_and_rotation(pos, ue.Rotator(pitch=0., yaw=90., roll=0.), False, True)


def reed_distances(world, views):
    """从正式池岸选一丛与其它植株分离的香蒲。同一真实实例由近至远取样。"""
    volume, = GS.get_all_actors_of_class(world, ue.PCGVolume)
    reeds, = [c for c in volume.get_components_by_class(ue.InstancedStaticMeshComponent)
              if c.get_editor_property("static_mesh") and c.get_editor_property("static_mesh").get_name() == "SM_Eden_Cattail"]
    assert reeds.get_instance_count() == 966 and reeds.get_editor_property("use_gpu_lod_selection")
    plants = [reeds.get_instance_transform(i, world_space=True) for i in range(reeds.get_instance_count())]
    positions = [x.translation for x in plants]
    choices = [i for i, p in enumerate(positions)
               if 4800 < p.x < 8200 and 4400 < p.y < 5900 and p.z > -35]
    index = max(choices, key=lambda i: min((p-positions[i]).length() for j, p in enumerate(positions) if j != i))
    scale = plants[index].scale3d.z
    target = positions[index] + ue.Vector(0., 0., 70.*scale)
    ue.log(f"EDEN_REED_TARGET id={index} origin={positions[index]} scale={scale:.4f} focus={target}")
    for name, meters in REED_RANGES.items():
        pos = target + ue.Vector(0., 86.60254*meters, 50.*meters)
        views[name] = ((pos.x, pos.y, pos.z), (-30., -90.), 65.)
        cam, = GS.get_all_actors_of_class_with_tag(world, ue.CameraActor, "EdenView_" + name)
        cam.set_actor_location_and_rotation(pos, ue.Rotator(pitch=-30., yaw=-90., roll=0.), False, True)


def lily_distances(world, views):
    """同一池中按落点选花和邻距足够大的浮叶，由水面上方向下观察。"""
    from eden_waterplants import COUNTS

    volume, = GS.get_all_actors_of_class(world, ue.PCGVolume)
    anchors = {}
    for c in volume.get_components_by_class(ue.InstancedStaticMeshComponent):
        mesh = c.get_editor_property("static_mesh")
        if mesh and mesh.get_name().removeprefix("SM_Eden_") in COUNTS:
            key = mesh.get_name().removeprefix("SM_Eden_")
            assert c.get_instance_count() == COUNTS[key] and c.get_editor_property("use_gpu_lod_selection")
            for i in range(COUNTS[key]):
                anchors[key, i] = c.get_instance_transform(i, world_space=True)
    for key in COUNTS:
        choices = [(k, i) for (k, i), point in anchors.items() if k == key and point.translation.y > 4800]
        if key == "WaterLily":
            target = min(choices, key=lambda j: (anchors[j].translation-ue.Vector(6305, 5237, -16)).length())
            assert (anchors[target].translation-ue.Vector(6305, 5237, -16)).length() < 1
        else:
            target = max(choices, key=lambda j: min((anchors[j].translation-t.translation).length()
                                                    for k, t in anchors.items() if k != j))
        origin = anchors[target].translation
        ue.log(f"EDEN_LILY_TARGET {key} id={target[1]} origin={origin} scale={anchors[target].scale3d.z:.4f}")
        for name, meters in LILY_RANGES.items():
            if not name.startswith(key):
                continue
            pos = origin+ue.Vector(0., 60.*meters, 80.*meters)
            views[name] = ((pos.x, pos.y, pos.z), (-53.130102, -90.), 65.)
            cam, = GS.get_all_actors_of_class_with_tag(world, ue.CameraActor, "EdenView_"+name)
            cam.set_actor_location_and_rotation(pos, ue.Rotator(pitch=-53.130102, yaw=-90., roll=0.), False, True)


class Measure(Walk):
    def begin_play(self, world):
        self.offscreen = "-renderoffscreen" in ue.SystemLibrary.get_command_line().lower().split()
        self.present_frames = 0
        # EditorRequestBeginPlay 固定使用活动面板，会忽略浮窗尺寸。显式请求独立的游戏视口。
        settings = ue.get_default_object(ue.load_class(None, "/Script/UnrealEd.LevelEditorPlaySettings"))
        # 本机 5.9 离屏浮窗的实际读回比指定客户区多两行，仍以 PNG 的 1080 行为准。
        expected = dict(
            PlayNetMode="PIE_Standalone", PlayNumberOfClients=1, NewWindowWidth=1920, NewWindowHeight=1078
        )
        ue.ToolsetLibrary.set_object_properties(settings, json.dumps(expected))
        actual = json.loads(ue.ToolsetLibrary.get_object_properties(settings, list(expected)))
        assert actual == expected, actual
        self.levels.editor_set_viewport_realtime(False)
        for name, value in (
            ("t.MaxFPS", 0),
            ("r.VSync", 0),
            ("r.DynamicRes.OperationMode", 0),
            ("r.ScreenPercentage", 100),
        ):
            setting(world, name, value)
        actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
        self.shadow_test = OUT.name.startswith("Shadows_")
        self.views = self.camera_views()
        for label, (position, angles, fov) in self.views.items():
            actor = actors.spawn_actor_from_class(
                ue.CameraActor, ue.Vector(*position), ue.Rotator(pitch=angles[0], yaw=angles[1], roll=0)
            )
            actor.set_editor_property("tags", ["EdenView_" + label])
            camera = actor.get_component_by_class(ue.CameraComponent)
            camera.set_constraint_aspect_ratio(False)
            camera.set_field_of_view(fov)
        options = dict(playMode="PlayMode_InEditorFloating", warmupSeconds=0.0)
        self.request = ue.ToolsetRegistry.execute_tool(
            "EditorToolset.EditorAppToolset", "StartPIE", json.dumps(dict(options=options))
        )
        assert self.request
        ue.log("EDEN_MEASURE_START " + str(actual))

    def camera_views(self):
        if OUT.name.startswith("FirView_"):
            mark_firs(self.editor.get_editor_world())
            return {k: ((6380, 5080, 144), (0., 90.), 65.) for k in FIR_RANGES}
        if OUT.name.startswith(("ReedView_", "LilyView_")):
            lilies = OUT.name.startswith("LilyView_")
            mark_plants(self.editor.get_editor_world(), lilies)
            return {k: ((6380, 5080, 144), (-30., -90.), 65.) for k in (LILY_RANGES if lilies else REED_RANGES)}
        if OUT.name.startswith("FieldView_"):
            from eden_blueprints import ROOT

            # 此独立实例只检验着色覆盖，不保存任何包。保留原顶点位移、剔除和所有几何层级。
            field = ue.load_asset(ROOT + "/Materials/M_Eden_Silkgrass_Field")
            far_only = "-EdenFarOnly" in ue.SystemLibrary.get_command_line().split()
            if far_only:
                # 只隔离 LOD2 时，临时让 LOD1 回到同样带风动的近景槽。屏占比、剔除和实例数不变。
                sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
                for key in sorted(WIND_MESHES):
                    mesh = ue.load_asset(f"{ROOT}/Meshes/Flora/SM_Eden_{key}")
                    sm.set_lod_material_slot(mesh, 0, 1, 0)
                    assert [sm.get_lod_material_slot(mesh, lod, 0) for lod in range(3)] == [0, 0, 1]
            ue.log(f"EDEN_FIELD_DIAGNOSTIC far_only={far_only}")
            ed = ue.MaterialEditingLibrary
            mark = ed.create_material_expression(field, ue.MaterialExpressionConstant3Vector, -260, 680)
            mark.set_editor_property("constant", ue.LinearColor(3., .0, 1.8, 1.))
            assert ed.connect_material_property(mark, "", ue.MaterialProperty.MP_EMISSIVE_COLOR)
            assert not ed.recompile_material(field)
            command(self.editor.get_editor_world(), "Editor.AsyncAssetCompilationFinishAll")
            return FIELD_SHOTS
        if OUT.name.startswith(("Pond_", "Route_", "Forest_")):
            from eden_blueprints import ROOT
            from eden_water import inspect_water

            mat = ue.load_asset(f"{ROOT}/Meshes/SM_Springs").get_material(0)
            assert mat == ue.load_asset(f"{ROOT}/Materials/M_Eden_Water")
            inspect_water(mat)
            self.pond_motion = "-EdenPondMotion" in ue.SystemLibrary.get_command_line().split()
            if OUT.name.startswith("Route_"):
                self.sections = set()
                self.moving = None
                self.canopy_motion = "-EdenCanopyMotion" in ue.SystemLibrary.get_command_line().split()
                route = dict(GAME_SHOTS, Passage=((8900, -7550, 370), (-17, 83), 78))
                if self.canopy_motion:
                    route["Roots"] = CROWN_SHOTS["Roots"]
                return route
            if OUT.name.startswith("Forest_"):
                if self.pond_motion:
                    return dict(FOREST_SHOTS, Lily=POND_SHOTS["Lily"], Mirror=POND_SHOTS["Mirror"])
                return FOREST_SHOTS
            self.shore_pan = "-EdenShorePan" in ue.SystemLibrary.get_command_line().split()
            self.foreshore_pan = "-EdenForeshorePan" in ue.SystemLibrary.get_command_line().split()
            if self.foreshore_pan:
                return dict(POND_SHOTS, **FORESHORE_SHOTS)
            return dict(POND_SHOTS, **BANK_SHOTS) if self.pond_motion or self.shore_pan else POND_SHOTS
        if OUT.name.startswith("Botany_"):
            return BOTANY_SHOTS
        if OUT.name.startswith("Detail_"):
            inspect_landmarks()
            return DETAIL_SHOTS
        if OUT.name.startswith("CrownCost_"):
            return CROWN_SHOTS
        if OUT.name.startswith("Environment_"):
            return ENVIRONMENT_SHOTS
        return SHADOW_SHOTS if self.shadow_test else SHOTS

    def sample(self, world, location):
        step = super().sample(world, location)
        if not OUT.name.startswith("Route_"):
            return step
        if self.moving and self.stage != self.moving:
            raise RuntimeError(f"{self.moving} 采集时意外进入 {self.stage}")
        if self.stage not in ROUTE_SECTIONS or self.stage in self.sections:
            return step
        axis, start, end = ROUTE_SECTIONS[self.stage]
        position = getattr(location, axis.lower())
        if not self.moving and position >= start:
            assert not self.shots and self.held == "W", self.stage
            self.moving = self.stage
            ue.log(f"EDEN_SECTION {self.stage} begin {location}")
            command(world, f"CsvProfile startfile={OUT.name}_Move_{self.stage}.csv")
            command(world, "CsvProfile START")
        elif self.moving and position >= end:
            command(world, "CsvProfile STOP")
            ue.log(f"EDEN_SECTION {self.stage} end {location}")
            self.sections.add(self.stage)
            self.moving = None
        return step

    def review_arena(self, ctx):
        self.stage = "Measure"
        self.step = self.survey(ctx)

    def update(self):
        super().update()
        if self.stage == "Start" and self.input_ready_logged and self.present_frames < 13:
            # 只取开场热身期。后续登阶、战斗和固定镜位都关闭事件日志。
            world = self.editor.get_game_world()
            if self.present_frames == 0:
                ue.log(f"EDEN_PRESENT offscreen={self.offscreen}")
                command(world, "D3D12.LogViewportEvents 1")
            elif self.present_frames == 12:
                command(world, "D3D12.LogViewportEvents 0")
            self.present_frames += 1
        if self.stage == "Ascent" and self.present_frames < 13:
            raise RuntimeError("登阶前 D3D12 提交核对未完成")
        if self.stage == "Measure":
            next(self.step)

    def record_water(self, world, pc):
        """性能采样结束后再连续读回。限制到 24 fps，逐帧记录游戏时间，禁止把读回耗时混进 CSV。"""
        setting(world, "t.MaxFPS", 24)
        views = ("East", "Confluence", "Lily", "Mirror")
        if OUT.name.startswith("Forest_"):
            views = ("Lily", "Shore", "Mirror", "Ridge")
        if OUT.name.startswith("Route_"):
            views = ("Shore", "Shallows", "Mirror", "Lagoon")
        for name in views:
            (actor,) = GS.get_all_actors_of_class_with_tag(world, ue.CameraActor, "EdenView_" + name)
            pc.set_view_target_with_blend(actor, 0.0)
            for _ in range(48):
                yield
            start = GS.get_time_seconds(world)
            for i in range(48):
                tag = f"Water_{name}_{i:03d}"
                ticket = ue.GGYGOViewportReadbackLibrary.begin_game_viewport_readback_to_file(
                    world, str(OUT / (tag + ".png")), 6 * 1024 * 1024
                )
                assert ticket, tag
                self.shots[tag] = ticket
                ue.log(f"EDEN_WATER_FRAME {tag} {GS.get_time_seconds(world)-start:.5f}")
                yield
            while self.shots:
                yield
        setting(world, "t.MaxFPS", 0)
        ue.log("EDEN_POND_MOTION_OK")

    def record_motion(self, world, pc, label, pans, count):
        """性能采样后横移或拉远实拍，逐帧核实相机实际轨迹。镜头都在独立测试世界中。"""
        botany = label == "Botany"
        setting(world, "t.MaxFPS", 24)
        camera = GS.get_player_camera_manager(world, 0)
        for name, span in pans.items():
            (actor,) = GS.get_all_actors_of_class_with_tag(world, ue.CameraActor, "EdenView_" + name)
            start, _, fov = self.views[name]
            pc.set_view_target_with_blend(actor, 0.)
            for _ in range(48):
                yield
            origin = ue.Vector(*start)
            assert (camera.get_camera_location() - origin).length() < 1
            assert abs(camera.get_fov_angle() - fov) < .01
            begin = GS.get_time_seconds(world)
            travel = (ue.Vector(*self.views["Flowers2500"][0]) - origin) if botany else ue.Vector(0, span, 0)
            for i in range(count):
                fraction = i / (count - 1)
                position = origin + travel * (fraction * fraction * (3. - 2.*fraction))
                actor.set_actor_location(position, False, False)
                yield
                actual = camera.get_camera_location()
                assert (actual - position).length() < 1, (name, i, actual, position)
                tag = f"{label}_{name}_{i:03d}"
                ticket = ue.GGYGOViewportReadbackLibrary.begin_game_viewport_readback_to_file(
                    world, str(OUT / (tag + ".png")), 6 * 1024 * 1024
                )
                assert ticket, tag
                self.shots[tag] = ticket
                axis = f"x={actual.x:.3f} z={actual.z:.3f}" if botany else f"y={actual.y:.3f}"
                ue.log(f"EDEN_{label.upper()}_FRAME {tag} {GS.get_time_seconds(world)-begin:.5f} {axis}")
            while self.shots:
                yield
        setting(world, "t.MaxFPS", 0)
        ue.log(f"EDEN_{label.upper()}_MOTION_OK")

    def survey(self, ctx):
        world, _, pc, body = ctx[:4]
        while self.shots:
            yield
        with (OUT / "Canopy.png").open("rb") as frame:
            frame.seek(16)
            size = struct.unpack(">II", frame.read(8))
        ue.log(f"EDEN_VIEWPORT {size}")
        assert size == (1920, 1080), size
        grass = []
        for volume in GS.get_all_actors_of_class(world, ue.PCGVolume):
            for component in volume.get_components_by_class(ue.InstancedStaticMeshComponent):
                mesh = component.get_editor_property("static_mesh")
                if mesh and mesh.get_name().removeprefix("SM_Eden_") in WIND_MESHES:
                    grass.append(component)
        assert {
            component.get_editor_property("static_mesh").get_name().removeprefix("SM_Eden_")
            for component in grass
        } == WIND_MESHES
        for component in grass:
            ue.log(
                "EDEN_WIND "
                + str(
                    (
                        component.get_editor_property("static_mesh").get_name(),
                        component.get_editor_property("world_position_offset_disable_distance"),
                        component.get_instance_count(),
                    )
                )
            )
        if OUT.name.startswith("Forest_"):
            volume, = GS.get_all_actors_of_class(world, ue.PCGVolume)
            rows = []
            for c in volume.get_components_by_class(ue.InstancedStaticMeshComponent):
                mesh = c.get_editor_property("static_mesh")
                if not mesh or mesh.get_name() not in ("SM_Eden_SilverFir", "SM_Eden_BlueSpruce"):
                    continue
                key = mesh.get_name().removeprefix("SM_Eden_")
                ue.log(f"EDEN_FOREST {key} instances={c.get_instance_count()} "
                       f"gpu={c.get_editor_property('use_gpu_lod_selection')} "
                       f"cull={c.get_editor_property('instance_end_cull_distance')}")
                for i in range(c.get_instance_count()):
                    item = c.get_instance_transform(i, world_space=True)
                    v = item.translation
                    rows.append(f"{key},{i},{v.x:.2f},{v.y:.2f},{v.z:.2f},{item.scale3d.z:.5f},{item.rotation.z:.6f}")
            assert len(rows) == 1058, len(rows)
            (OUT/"trees.csv").write_text("Kind,Id,X,Y,Z,Scale,Qz\n"+"\n".join(sorted(rows))+"\n", encoding="utf8")
        if OUT.name.startswith(("FieldView_", "ReedView_", "LilyView_", "FirView_")):
            if OUT.name.startswith("FirView_"):
                fir_distances(world, self.views)
            if OUT.name.startswith("LilyView_"):
                lily_distances(world, self.views)
            if OUT.name.startswith("ReedView_"):
                reed_distances(world, self.views)
            command(world, "r.InstancedStaticMeshes.GpuLod")
            command(world, "r.StaticMeshLODDistanceScale")
            for c in grass:
                selected = c.get_editor_property("use_gpu_lod_selection")
                ue.log(f"EDEN_FIELD_GPU {c.get_name()} selection={selected}")
                assert selected, c.get_name()
            for name in self.views:
                (actor,) = GS.get_all_actors_of_class_with_tag(world, ue.CameraActor, "EdenView_" + name)
                pc.set_view_target_with_blend(actor, 0.0)
                for _ in range(120):
                    yield
                view = GS.get_player_camera_manager(world, 0)
                position, angles, fov = self.views[name]
                assert (view.get_camera_location() - ue.Vector(*position)).length() < 1
                assert abs(view.get_camera_rotation().pitch - angles[0]) < .01
                assert abs(view.get_camera_rotation().yaw - angles[1]) < .01
                assert abs(view.get_fov_angle() - fov) < .01
                tag = "Field_" + name
                self.shots[tag] = ue.GGYGOViewportReadbackLibrary.begin_game_viewport_readback_to_file(
                    world, str(OUT / (tag + ".png")), 0
                )
                while self.shots:
                    yield
            ue.log("EDEN_FIELD_VIEW_OK")
            pc.set_view_target_with_blend(body, 0.0)
            self.mark(ctx, "ToShore")
            yield
            return
        diagnostics = OUT.name.startswith("Diagnose_")
        if diagnostics:
            ao = {
                k: ue.SystemLibrary.get_console_variable_int_value(k)
                for k in ("r.AmbientOcclusionLevels", "r.DistanceFieldAO")
            }
        modes = DIAGNOSTICS if diagnostics else MODES
        environment = None
        if OUT.name.startswith(("Environment_", "CrownCost_")):
            from eden_environment import Environment

            environment = Environment(world, grass)
            modes = CROWN_MODES if OUT.name.startswith("CrownCost_") else ENVIRONMENT_MODES
        if OUT.name.startswith("Forest_"):
            modes = FOREST_MODES
        if OUT.name.startswith("Detail_"):
            modes = DETAIL_MODES
        if OUT.name.startswith("Botany_"):
            modes = BOTANY_MODES
        if OUT.name.startswith("Pond_"):
            modes = POND_MODES
        if OUT.name.startswith("Route_"):
            modes = GAME_MODES
        queue_test = OUT.name.startswith("Queue_")
        if queue_test:
            modes = QUEUE_MODES
            original = {
                key: ue.SystemLibrary.get_console_variable_int_value(key)
                for options in QUEUE_TESTS.values() for key in options
            }
            ue.log("EDEN_QUEUE_INITIAL " + str(original))
        pacing = OUT.name.startswith("Pacing_")
        if pacing:
            modes = PACING_MODES
            sync = ue.SystemLibrary.get_console_variable_int_value("r.GTSyncType")
            assert sync == 0, sync
        if OUT.name.startswith("Timing_"):
            modes = TIMING_MODES
        if self.shadow_test:
            modes = SHADOW_MODES
            assert (
                ue.SystemLibrary.get_console_variable_int_value("r.SceneCapture.AllowRenderInMainRenderer") == 1
            )
            originals = list(body.get_components_by_class(ue.SceneCaptureComponent2D))
            assert len(originals) == 5
            for capture in originals:
                assert not capture.get_editor_property("render_in_main_renderer")
                ue.log(f"EDEN_CAPTURE {capture.get_name()} {capture.get_editor_property('capture_source')}")
        for mode, names in modes.items():
            if environment:
                environment.apply(mode)
            if queue_test:
                settings = original | QUEUE_TESTS[mode.removesuffix("Back")]
                for key, value in settings.items():
                    if ue.SystemLibrary.get_console_variable_int_value(key) != value:
                        setting(world, key, value)
                ue.log(f"EDEN_QUEUE {mode} {settings}")
            if pacing:
                setting(world, "r.GTSyncType", 1 if mode == "RHI" else sync)
                setting(world, "t.MaxFPS", 60 if mode == "Capped" else 0)
                command(world, "r.GTSyncType")
            if self.shadow_test and mode != "Separate":
                for capture in originals:
                    capture.set_editor_property("render_in_main_renderer", mode == "Shared")
            if diagnostics:
                diagnose(world, body, grass, mode)
                if mode == "Exit":
                    for key, value in ao.items():
                        setting(world, key, value)
            # Level 和 Revisit 完全沿用正式设置，后两个只在本进程中对照草花顶点摆动。
            if mode == "FullWind":
                for component in grass:
                    component.set_world_position_offset_disable_distance(0)
                    assert component.get_editor_property("world_position_offset_disable_distance") == 0
            if mode == "Still":
                for component in grass:
                    component.set_evaluate_world_position_offset(False)
                    assert not component.get_editor_property("evaluate_world_position_offset")
            for name in (
                "r.DynamicGlobalIlluminationMethod",
                "r.ReflectionMethod",
                "r.ScreenPercentage",
                "r.DynamicRes.OperationMode",
                "r.VSync",
                "t.MaxFPS",
                "r.AntiAliasingMethod",
            ):
                command(world, name)
            for name in names:
                position, _, fov = self.views[name]
                tag = mode + "_" + name
                (actor,) = GS.get_all_actors_of_class_with_tag(world, ue.CameraActor, "EdenView_" + name)
                pc.set_view_target_with_blend(actor, 0.0)
                start = GS.get_time_seconds(world)
                while GS.get_time_seconds(world) - start < 2.0:
                    yield
                captures = body.get_components_by_class(ue.SceneCaptureComponent2D)
                ue.log(f"EDEN_DEPTH {tag} count={len(captures)}")
                if diagnostics:
                    assert len(captures) == (0 if mode == "Trace" else 5), tag
                if self.shadow_test:
                    assert list(captures) == originals, tag
                    for capture in captures:
                        assert capture.get_editor_property("render_in_main_renderer") == (mode == "Shared"), tag
                view = GS.get_player_camera_manager(world, 0)
                assert (view.get_camera_location() - ue.Vector(*position)).length() < 1, tag
                assert abs(view.get_fov_angle() - fov) < 0.01, tag
                ue.log(
                    f"EDEN_SHOT {tag} {view.get_camera_location()} {view.get_camera_rotation()} fov={view.get_fov_angle()}"
                )
                self.shots[tag] = ue.GGYGOViewportReadbackLibrary.begin_game_viewport_readback_to_file(
                    world, str(OUT / (tag + ".png")), 0
                )
                while self.shots:
                    yield
                if name == "Meadow":
                    command(world, "InvestigateTexture T_EdenSod_BC")
                    command(world, "InvestigateTexture T_EdenVenation")
                if name == "Bough":
                    command(world, "InvestigateTexture T_EdenVenation")
                if OUT.name.startswith("Detail_") and name in ("Arena", "Bough", "Bark"):
                    command(world, "InvestigateTexture T_EdenHeartwood")
                    command(world, "InvestigateTexture T_EdenWillow")
                if OUT.name.startswith("Detail_") and name in ("Ridge", "Shore"):
                    command(world, "InvestigateTexture T_EdenGneiss")
                    command(world, "InvestigateTexture T_EdenMassifs")
                for _ in range(30):
                    yield
                # 读回和内存查询在测量区间外。每个镜头单独写 UE 内置 CSV，避免将 Slate Tick 算作 GPU 耗时。
                if mode == "Threads":
                    path = (OUT / "Bough.utrace").as_posix()
                    command(world, f'Trace.File "{path}" cpu,frame,gpu,bookmark')
                    for _ in range(12):
                        yield
                command(world, f"CsvProfile startfile={OUT.name}_{tag}.csv")
                command(world, f"CsvProfile frames={FRAMES}")
                for _ in range(FRAMES + 35):
                    yield
                if mode == "Threads":
                    command(world, "Trace.Stop")
                assert (view.get_camera_location() - ue.Vector(*position)).length() < 1, tag
            if environment:
                environment.verify(mode)
        if environment:
            # 复测末组是两组件 AUTO 基线，恢复关卡本身的策略后再还给玩家视角。
            environment.apply("Initial")
        for component in grass:
            component.set_evaluate_world_position_offset(True)
            component.set_world_position_offset_disable_distance(WIND_STOP_CM)
        if OUT.name.startswith("Route_"):
            # 南池交界补一次读回。位于全部计时段以外，沿池心线观察两侧水色与倒影。
            name = "Passage"
            (actor,) = GS.get_all_actors_of_class_with_tag(world, ue.CameraActor, "EdenView_" + name)
            pc.set_view_target_with_blend(actor, 0.0)
            for _ in range(120):
                yield
            assert (view.get_camera_location() - ue.Vector(*self.views[name][0])).length() < 1
            self.shots[name] = ue.GGYGOViewportReadbackLibrary.begin_game_viewport_readback_to_file(
                world, str(OUT / (name + ".png")), 0
            )
            while self.shots:
                yield
        ue.log("EDEN_MEASURE_OK")
        if OUT.name.startswith(("Pond_", "Route_", "Forest_")) and self.pond_motion:
            yield from self.record_water(world, pc)
        if OUT.name.startswith("Pond_") and self.shore_pan:
            yield from self.record_motion(world, pc, "Shore", SHORE_PANS, 96)
        if OUT.name.startswith("Pond_") and self.foreshore_pan:
            yield from self.record_motion(world, pc, "Foreshore", FORESHORE_PANS, FORESHORE_FRAMES)
        if OUT.name.startswith("Route_") and self.canopy_motion:
            yield from self.record_motion(world, pc, "Canopy", CANOPY_PANS, 60)
        if OUT.name.startswith("Botany_") and "-EdenBotanyMotion" in ue.SystemLibrary.get_command_line().split():
            yield from self.record_motion(world, pc, "Botany", {"Flowers0088": None}, 120)
        pc.set_view_target_with_blend(body, 0.0)
        self.mark(ctx, "ToShore")
        yield


if __name__ == "__main__":
    eden_measure = Measure()
