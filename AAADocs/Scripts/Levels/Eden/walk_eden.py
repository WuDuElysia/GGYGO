"""@file walk_eden.py
@brief 只在本关的独立单机 PIE 用项目输入桥行走。读回角色和踏板，不移动场景对象。"""

import os
import sys
import time
import traceback
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_route import BEHIND, COUNT, FIRST_X, FIRST_Z, RISE, STRIDE, VISIBLE

from eden_level_mode import GARDEN, LEVEL

OUT = Path(os.environ['GGYGO_EDEN_OUTPUT'])
GS = ue.GameplayStatics
INPUT = ue.GGYGOPlayerInputBridgeLibrary


def inspect_moon(world, body):
    """确认角色蓝图已绑定本关主灯，并检查当前覆盖全场的后处理方法。"""
    from eden_lighting import KEY_LIGHT_TAG, lighting_methods

    moon, = GS.get_all_actors_with_tag(world, KEY_LIGHT_TAG)
    assert isinstance(moon, ue.DirectionalLight), moon
    render, = body.get_components_by_class(ue.GGYGOCharacterRenderComponent)
    assert render.get_editor_property('key_light') == moon and render.is_active(), render
    volume, = [v for v in GS.get_all_actors_of_class(world, ue.PostProcessVolume)
               if v.get_editor_property('unbound') and v.get_editor_property('enabled')]
    assert volume.get_editor_property('blend_weight') == 1, volume
    settings = volume.get_editor_property('settings')
    for key, value in lighting_methods().items():
        assert settings.get_editor_property('override_' + key), key
        assert settings.get_editor_property(key) == value, key
    ue.log(f'EDEN_MOON {render.get_path_name()} bound={moon.get_path_name()} methods={lighting_methods()}')


def inspect_wild_grass(mesh):
    """检查生产包及再次载入的简化模式和常规渲染回退。"""
    settings = mesh.get_editor_property("nanite_settings")
    area = settings.get_editor_property("shape_preservation")
    assert mesh.get_num_sections(0) == 1 and settings.get_editor_property("enabled")
    assert area == ue.NaniteShapePreservation.PRESERVE_AREA and settings.get_editor_property("position_precision") == 4
    assert settings.get_editor_property("fallback_target") == ue.NaniteFallbackTarget.PERCENT_TRIANGLES
    assert settings.get_editor_property("fallback_percent_triangles") == 1.
    ue.log(f"EDEN_WILD_GRADE {mesh.get_path_name()} shape={area} fallback=1.0")


def inspect_surfaces(world=None):
    """冷载后核对实际材质槽、纹理依赖和 mip 设置，不导入或保存资产。"""
    from eden_blueprints import ROOT
    from eden_pcg import field_slots
    from eden_relief import CHANNELS, SCANS, TC
    from eden_soil_layers import TEXTURES

    if world:
        from eden_streaming import floor_parts

        terrain, soil, body, surfaces = floor_parts(world)
        assert surfaces and not body.is_visible()
    else:
        terrain = ue.load_asset(ROOT + '/Meshes/SM_Meadow')
        soil = ue.load_asset(ROOT + '/Materials/M_Eden_Turf')
    assert terrain and soil and terrain.get_material(0) is None
    textures = ue.MaterialEditingLibrary.get_material_used_textures(soil)
    assert {texture.get_name() for texture in textures} == set(TEXTURES)
    fill = ue.MaterialEditingLibrary.get_material_default_scalar_parameter_value(soil, 'GladeFill')
    assert 0 < fill <= .4, fill
    ue.log(f'EDEN_SURFACE Turf textures={len(textures)} GladeFill={fill:.3f}')
    shore = ue.MaterialEditingLibrary.get_material_default_scalar_parameter_value(soil, 'ShoreFill')
    bank = ue.load_asset(ROOT + '/Meshes/SM_Banks')
    layers = [bank.get_material(i) for i in range(len(bank.get_editor_property('static_materials')))]
    assert layers == [ue.load_asset(ROOT+'/Materials/M_Eden_Rock'), soil, ue.load_asset(ROOT+'/Materials/M_Eden_Rosette')]
    assert bank.get_editor_property('nanite_settings').get_editor_property('enabled')
    assert 0 < shore <= .4 and bank.get_num_sections(0) == 3
    grass = ue.load_asset(ROOT + '/Meshes/SM_WildGrass')
    inspect_wild_grass(grass)
    assert grass.get_material(0) == ue.load_asset(ROOT+'/Materials/M_Eden_Reeds')
    if world:
        actors = ue.GameplayStatics.get_all_actors_of_class(world, ue.StaticMeshActor)
        for mesh, materials in ((bank, layers), (grass, [grass.get_material(0)])):
            parts = [a.static_mesh_component for a in actors if a.static_mesh_component.get_editor_property('static_mesh') == mesh]
            assert len(parts) == 1 and parts[0].get_collision_enabled() == ue.CollisionEnabled.NO_COLLISION
            assert [parts[0].get_material(i) for i in range(len(materials))] == materials
    ue.log(f'EDEN_WETBANK Nanite ShoreFill={shore:.3f} layers={[mat.get_name() for mat in layers]}')

    field = ue.load_asset(ROOT + '/Materials/M_Eden_Silkgrass_Field')
    assert field and not ue.MaterialEditingLibrary.get_material_used_textures(field)
    tint = ue.MaterialEditingLibrary.get_material_default_vector_parameter_value(field, 'FieldTint')
    assert min(tint.r, tint.g, tint.b) > 0, tint
    ue.log(f'EDEN_FIELD_TINT {tint.r:.3f}/{tint.g:.3f}/{tint.b:.3f}')
    for key, meshes in {
        'Bark': ['Heartwood'],
        'Blossom': ['BlushingCrown', 'Wisteria'],
        'HighCanopy': ['CrownBranches', 'CrownBower'],
        'Rock': ['Banks', 'Flora/SM_Eden_RiverPebbles'],
        'Rosette': ['Rosettes'],
        'Silkgrass': ['Flora/SM_Eden_'+k for k in ('StarLily', 'MeadowRush', 'Silkgrass')],
    }.items():
        material = ue.load_asset(ROOT+'/Materials/M_Eden_'+key)
        for name in meshes:
            path = ROOT+'/Meshes/'+(name if '/' in name else 'SM_'+name)
            mesh = ue.load_asset(path)
            assert mesh and material and mesh.get_material(0) == material, (path, key)
            if name == "CrownBower":
                settings = mesh.get_editor_property("nanite_settings")
                assert settings.get_editor_property("enabled")
                assert settings.get_editor_property("shape_preservation") == ue.NaniteShapePreservation.PRESERVE_AREA
                ue.log(f"EDEN_BOWER_NANITE {path} PreserveArea")
            if key == 'Silkgrass':
                slots = field_slots(mesh, material, field)
                assert slots == [0, 1, 1], (path, slots)
                ue.log(f'EDEN_FIELD_SLOTS {name} {slots} {field.get_name()} textures=0')
        expected = {'T_EdenVenation': TC.TC_MASKS, 'T_EdenVenation_N': TC.TC_NORMALMAP}
        if key == 'Blossom':
            expected['T_EdenLamina'] = TC.TC_MASKS
        if key in ('Blossom', 'HighCanopy'):
            from eden_surfaces import CANOPY
            library = ue.MaterialEditingLibrary
            node = library.get_material_property_input_node(material, ue.MaterialProperty.MP_BASE_COLOR)
            assert CANOPY.strip() in node.get_editor_property('code').replace('\r\n', '\n'), key
            tint = library.get_material_default_vector_parameter_value(material, 'RibTint')
            assert min(tint.r, tint.g, tint.b) > 0, (key, tint)
        if key == 'HighCanopy':
            assert material.get_editor_property('blend_mode') == ue.BlendMode.BLEND_OPAQUE
            for usage in (ue.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, ue.MaterialUsage.MATUSAGE_NANITE):
                assert ue.MaterialEditingLibrary.has_material_usage(material, usage), (key, usage)
        if key in SCANS:
            expected = {f'T_Eden{SCANS[key]}_{suffix}': spec[0] for suffix, spec in CHANNELS.items()}
        if key == 'Bark':
            expected.update(T_EdenHeartwood_Age=TC.TC_MASKS, T_EdenHeartwood_N=TC.TC_NORMALMAP)
        textures = ue.MaterialEditingLibrary.get_material_used_textures(material)
        assert {t.get_name() for t in textures} == set(expected), (key, textures)
        for tex in textures:
            fmt = expected[tex.get_name()]
            size = 4096 if tex.get_name() in ('T_EdenHeartwood_N', 'T_EdenHeartwood_Age') else 2048
            assert tex.blueprint_get_size_x() == tex.blueprint_get_size_y() == size, tex.get_name()
            assert tex.get_editor_property('compression_settings') == fmt, tex.get_name()
            assert tex.get_editor_property('srgb') == (fmt == TC.TC_DEFAULT), tex.get_name()
            assert not tex.get_editor_property('never_stream'), tex.get_name()
            assert tex.get_editor_property('mip_gen_settings') != ue.TextureMipGenSettings.TMGS_NO_MIPMAPS, tex.get_name()
        ue.log('EDEN_SURFACE '+key+' '+str(list(expected)))


def inspect_crown(world):
    """独立实例逐簇核对与 Blender 共用的布局，单独的旧叶簇不得再次出现。"""
    import eden_canopy_instances

    branches = []
    for actor in GS.get_all_actors_of_class(world, ue.StaticMeshActor):
        mesh = actor.static_mesh_component.get_editor_property("static_mesh")
        if mesh:
            assert mesh.get_name() != "SM_CrownBower", actor.get_path_name()
            if mesh.get_name() == "SM_CrownBranches":
                branches.append(actor)
    host, = branches
    eden_canopy_instances.inspect(host)


def inspect_leaf_fall(world):
    """冷读关卡里的实际发射器、网格和叶材质，不创建替身。"""
    import json

    from eden_leaf_fall import ATLAS, CENTER, CROWN_SHADOW, EMITTER, LEAF_DISTANCE, LIBRARY, ROOT, SYSTEM, checked, crown_components

    system = ue.load_asset(SYSTEM)
    actors = [a for a in GS.get_all_actors_of_class(world, ue.NiagaraActor)
              if a.niagara_component.get_asset() == system]
    assert system and len(actors) == 1, (system, actors)
    assert (actors[0].get_actor_location() - ue.Vector(*CENTER)).length() < .1
    data = json.loads(checked(LIBRARY.authoring_get_emitter_data(system, EMITTER)).property_values)
    draw = json.loads(checked(LIBRARY.authoring_get_renderer_data(system, EMITTER, 0)).property_values)
    ue.log('EDEN_LEAF_READ ' + str((data['SimTarget'], data['bLocalSpace'], draw['SubImageSize'],
                                  draw['MaxCameraDistance'], draw['Meshes'][0]['mesh'])))
    assert data['SimTarget'] == 'GPUComputeSim' and not data['bLocalSpace']
    assert draw['SubImageSize'] == {'x': 2., 'y': 2.}
    assert draw['bEnableCameraDistanceCulling'] and draw['MaxCameraDistance'] == 11000.
    mesh = ue.load_asset(ROOT + '/Meshes/SM_EdenLeaf')
    assert draw['Meshes'][0]['mesh']['refPath'] == mesh.get_path_name()
    for key in ('Blossom', 'LeafFall'):
        mat = ue.load_asset(ROOT + '/Materials/M_Eden_' + key)
        assert mat.get_editor_property('blend_mode') == ue.BlendMode.BLEND_MASKED
        assert mat.get_editor_property('shading_model') == ue.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE
        assert mat.get_editor_property('two_sided')
        assert ATLAS in {t.get_name() for t in ue.MaterialEditingLibrary.get_material_used_textures(mat)}
    assert draw['OverrideMaterials'][0]['explicitMat']['refPath'] == mat.get_path_name() == mesh.get_material(0).get_path_name()
    crown = crown_components(world)
    for key, component in crown.items():
        assert component.get_editor_property('world_position_offset_disable_distance') == LEAF_DISTANCE[key]
        if key != 'Wisteria':
            assert component.get_editor_property('nanite_pixel_programmable_distance') == LEAF_DISTANCE[key]
        assert component.get_editor_property('shadow_cache_invalidation_behavior') == CROWN_SHADOW, key
    ue.log(f'EDEN_LEAF_LOD {LEAF_DISTANCE} shadow={CROWN_SHADOW}')


def inspect_ecology(world):
    """逐层确认本场景实际生成的实例。只允许无碰撞的低草和百合进入战斗圈。"""
    from collections import Counter

    from build_eden import NANITE
    from eden_pcg import FLORA, INNER_MESHES, WIND_MESHES, WIND_STOP_CM
    from eden_waterplants import COUNTS

    volumes = GS.get_all_actors_of_class(world, ue.PCGVolume)
    assert len(volumes) == 1, ('PCG Volume', len(volumes))
    pcg = volumes[0].get_component_by_class(ue.PCGComponent)
    graph = pcg.get_graph()
    assert graph and graph.get_name() == 'PCG_Eden_Garden'
    instances = Counter()
    pads = []
    for component in volumes[0].get_components_by_class(ue.InstancedStaticMeshComponent):
        mesh = component.get_editor_property('static_mesh')
        if not mesh:
            continue
        name = mesh.get_name().removeprefix('SM_Eden_')
        count = component.get_instance_count()
        instances[name] += count
        if name in WIND_MESHES:
            assert component.get_editor_property('world_position_offset_disable_distance') == WIND_STOP_CM, name
            assert component.get_collision_enabled() == ue.CollisionEnabled.NO_COLLISION, name
            scales = []
            for index in range(count):
                scale = component.get_instance_transform(index, world_space=True).scale3d
                scales.append(max(abs(scale.x), abs(scale.y), abs(scale.z)))
            assert component.get_material(1) == mesh.get_material(1), name
            if scales:
                scales.sort()
                ue.log(f'EDEN_LOD_BOUNDS {name} {component.get_class().get_name()} count={count} '
                       f'boxRadius={mesh.get_bounds().box_extent.length():.2f}cm '
                       f'scale={scales[0]:.3f}/{scales[count // 2]:.3f}/{scales[-1]:.3f} '
                       f'cull={component.get_editor_property("instance_end_cull_distance")}cm')
            for flag in ('cast_shadow', 'visible_in_ray_tracing', 'affect_distance_field_lighting'):
                assert not component.get_editor_property(flag), (name, flag)
        if name in COUNTS:
            assert component.get_collision_enabled() == ue.CollisionEnabled.NO_COLLISION, name
            assert component.get_editor_property("world_position_offset_disable_distance") == 1500, name
            ue.log(f'EDEN_FLOATING {name} cull={component.get_editor_property("instance_end_cull_distance")}')
        if name in INNER_MESHES:
            continue
        for i in range(count):
            transform = component.get_instance_transform(i, world_space=True)
            pos = transform.translation
            assert (pos.x - 6200) ** 2 + pos.y**2 >= 4599**2, (name, pos)
            if name in COUNTS:
                assert abs(pos.z+16) < .05, (name, pos)
                if OUT.name.startswith("Pond_"):
                    # 使用 PCG 完成旋转与缩放后的世界变换烘焙水面接触，不能用原候选点代替。
                    q = transform.rotation
                    scale = transform.scale3d
                    assert abs(q.x)+abs(q.y) < .001 and abs(scale.x-scale.y) < .001
                    pads.append(f"{name},{pos.x:.3f},{pos.y:.3f},{scale.x:.6f},{q.z:.7f},{q.w:.7f}")
    ue.log('EDEN_PCG ' + str(dict(instances)))
    for name, expected in COUNTS.items():
        assert instances[name] == expected, (name, instances[name], expected)
    if pads:
        (OUT / "floating.csv").write_text("Plant,X,Y,Scale,Qz,Qw\n"+"\n".join(sorted(pads))+"\n", encoding="utf8")
    if not all(instances[name] > 0 for name in FLORA):
        ue.log_error('PCG 层不完整 ' + str(instances))
    mesh_names = []
    for key in sorted(NANITE):
        prefix = 'Flora/SM_Eden_' if key in FLORA else 'SM_'
        mesh = ue.load_asset('/Game/Map/Eden/Meshes/' + prefix + key)
        assert mesh and mesh.get_editor_property('nanite_settings').get_editor_property('enabled'), key
        mesh_names.append(key)
    ue.log('EDEN_NANITE ' + str(mesh_names))
    return all(instances[name] > 0 for name in FLORA)


class Walk:
    def __init__(self):
        self.editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
        self.levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
        self.started = time.monotonic()
        self.stage = 'Load'
        self.input_ready_logged = False
        self.keys = {}
        for key in ('W', 'S'):
            self.keys[key] = ue.Key()
            assert self.keys[key].import_text(key)
        self.held = None
        self.shots = {}
        self.steps = []
        self.garden_state = None
        self.samples = 0
        self.parted = self.recovered = False
        self.breeze = ue.load_asset('/Game/Map/Eden/Materials/MPC_EdenBreeze')
        assert self.breeze
        self.progress = ue.load_asset('/Game/Map/Eden/Materials/MPC_EdenAscent')
        self.handle = ue.register_slate_post_tick_callback(self.tick)

    def input_context(self, world):
        pc = GS.get_player_controller(world, 0)
        if not pc or not pc.get_controlled_pawn():
            return None
        lib = ue.get_default_object(ue.load_class(None, '/Script/Engine.SubsystemBlueprintLibrary'))
        sub = lib.call_method(
            'GetLocalPlayerSubSystemFromPlayerController',
            args=(pc, ue.EnhancedInputLocalPlayerSubsystem.static_class()),
        )
        if not sub:
            return None
        lp = sub.get_outer()
        status, controller, body, inputs, comp, user, device, error = INPUT.read_local_player_input_assembly(
            world, lp
        )
        if status != ue.GGYGOPlayerInputAssemblyStatus.READY:
            return None
        assert pc == controller and body == pc.get_controlled_pawn()
        if not self.input_ready_logged:
            # 先记正式玩家的输入装配就绪，避免把截图等待算成加载。
            ue.log(f'EDEN_INPUT_READY pawn={body.get_class().get_path_name()} worldSeconds={GS.get_time_seconds(world):.3f}')
            self.input_ready_logged = True
        return world, lp, pc, body, inputs, comp, device

    def hold(self, ctx, name):
        if self.held == name:
            return
        if self.held:
            result = INPUT.submit_digital_key_event(*ctx, self.keys[self.held], False)
            assert result is not None and not result[-1], str(result)
        self.held = None
        if name:
            result = INPUT.submit_digital_key_event(*ctx, self.keys[name], True)
            assert result is not None and not result[-1], str(result)
            self.held = name

    def mark(self, ctx, stage):
        self.stage = stage
        self.last = GS.get_time_seconds(ctx[0])
        ue.log('EDEN_ROUTE ' + stage + ' ' + str(ctx[3].get_actor_location()) + ' t=' + str(self.last))
        req = ue.GGYGOViewportReadbackLibrary.begin_game_viewport_readback_to_file(
            ctx[0], str(OUT / (stage + '.png')), 0
        )
        assert req, stage
        self.shots[stage] = req

    def sample_grass(self, world, location):
        """在跑动和停稳后分别核对脚下定位、身后的弯折拖尾与归位。"""
        moving = self.stage == 'Entrance' and 3500 < location.x < 5900
        settled = self.stage == 'Arena' and GS.get_time_seconds(world) - self.last > 2.45
        if not (moving or settled):
            return
        get = ue.MaterialLibrary.get_vector_parameter_value
        args = (world, self.breeze) if 'world_context_object' in get.__doc__ else (self.breeze,)
        center, wake = (get(*args, key) for key in ('Footprint', 'Wake'))
        lag = center.r - wake.r
        err = ((location.x-center.r)**2 + (location.y-center.g)**2 + (location.z-center.b)**2)**.5
        if moving and lag > 30 and err < 45:
            self.parted = True
        if settled:
            assert self.parted and abs(lag) < 2 and err < 3, (self.parted, lag, err)
            self.recovered = True
        ue.log(f'EDEN_BREEZE {self.stage} delta={lag:.2f} error={err:.2f}')

    def sample(self, world, location):
        if not self.steps:
            cls = ue.load_class(None, '/Game/Map/Eden/Blueprints/BP_EdenStep.BP_EdenStep_C')
            self.steps = GS.get_all_actors_of_class(world, cls)
        assert len(self.steps) == VISIBLE
        indices = []
        for obj in self.steps:
            p = obj.get_actor_location()
            idx = round((p.x - FIRST_X) / STRIDE)
            assert 0 <= idx < COUNT and abs(p.z - FIRST_Z - idx * RISE) < 0.1, (idx, p)
            assert abs(p.x - FIRST_X - idx * STRIDE) < 0.1 and abs(p.y) < 0.1
            indices.append(idx)
        low = min(indices)
        assert sorted(indices) == list(range(low, low + VISIBLE)), indices
        current = round((location.x - FIRST_X) / STRIDE)
        stream = GS.get_streaming_level(world, GARDEN)
        assert stream, '星庭缺少庭园子关卡'
        visible = stream.is_level_visible()
        state = (stream.is_level_loaded(), visible)
        if self.garden_state != state:
            ue.log(f'EDEN_GARDEN_STREAM loaded={state[0]} visible={visible} step={current} t={GS.get_time_seconds(world):.3f}')
            self.garden_state = state
        if current >= 78:
            assert visible, '已接近白光传送或进入庭园，景物尚未可见'
        if 0 <= current < COUNT:
            assert current in indices
            expected = max(0, min(COUNT - VISIBLE, current - BEHIND))
            # 判断逻辑与角色移动可能相隔一次 Tick，稳定后必须回到正确窗口。
            if self.stage in ('Pause', 'ReverseStop') and GS.get_time_seconds(world) - self.last > 0.5:
                assert low == expected, (low, expected)
        if self.samples % 5 == 0:
            self.sample_grass(world, location)
        if self.samples % 30 == 0:
            pc = GS.get_player_pawn(world, 0)
            v = pc.get_velocity()
            near = min(self.steps, key=lambda item: abs(item.get_actor_location().x - location.x))
            mode = pc.get_component_by_class(ue.CharacterMovementComponent).get_editor_property('movement_mode')
            progress = (
                ue.MaterialLibrary.get_scalar_parameter_value(world, self.progress, 'Progress')
                if 'world_context_object' in ue.MaterialLibrary.get_scalar_parameter_value.__doc__
                else ue.MaterialLibrary.get_scalar_parameter_value(self.progress, 'Progress')
            )
            ue.log(
                f'EDEN_MOTION {self.stage} t={GS.get_time_seconds(world):.3f} x={location.x:.2f} z={location.z:.2f} vx={v.x:.1f} vz={v.z:.1f} base_vx={near.get_velocity().x:.2f} step={current} Progress={progress:.2f} {mode}'
            )
            if location.x < FIRST_X - 100:
                raise RuntimeError('角色脱离起点 ' + str(location))
        self.samples += 1
        return current

    def begin_play(self, world):
        self.levels.editor_request_begin_play()

    def review_arena(self, ctx):
        self.mark(ctx, 'ToShore')

    def update(self):
        if self.stage == 'Quit':
            if not self.editor.get_game_world():
                ue.unregister_slate_post_tick_callback(self.handle)
                ue.SystemLibrary.quit_editor()
            return
        if time.monotonic() - self.started > 225:
            raise RuntimeError('试走超时 ' + self.stage)
        if self.stage == 'Load':
            world = self.editor.get_editor_world()
            if not world:
                return
            if world.get_outermost().get_name() != LEVEL:
                if 'Untitled' not in world.get_name():
                    raise RuntimeError('非本次空白世界，拒绝切换 ' + world.get_path_name())
                if not self.levels.load_level(LEVEL):
                    raise RuntimeError('星庭加载失败')
                return
            for command in ('Slate.bAllowThrottling 0', 't.MaxFPS 60', 'Editor.AsyncAssetCompilationFinishAll'):
                ue.SystemLibrary.execute_console_command(world, command)
            inspect_surfaces(world)
            inspect_crown(world)
            inspect_leaf_fall(world)
            from eden_pcg import FLORA_LODS, check_flora_lods
            from eden_reeds import MESH, inspect as inspect_reeds
            from eden_waterplants import POND_MESHES, inspect as inspect_aquatic

            inspect_reeds(ue.load_asset(MESH))
            import eden_conifers
            for key in FLORA_LODS:
                if key == 'Cattail':
                    continue
                mesh = ue.load_asset('/Game/Map/Eden/Meshes/Flora/SM_Eden_' + key)
                if key in eden_conifers.KEYS:
                    eden_conifers.inspect(key, mesh)
                elif key in POND_MESHES:
                    inspect_aquatic(key, mesh)
                else:
                    check_flora_lods(key, mesh)
            self.stage = 'Start'
            self.begin_play(world)
            return
        world = self.editor.get_game_world()
        if not world:
            return
        for label, ticket in list(self.shots.items()):
            r = ticket.read_result()
            if r.status == ue.GGYGOViewportReadbackStatus.COMPLETE:
                assert r.file_write_complete and r.file_readback_verified, label
                ticket.release()
                del self.shots[label]
            elif r.status in (ue.GGYGOViewportReadbackStatus.FAILED, ue.GGYGOViewportReadbackStatus.CANCELLED):
                raise RuntimeError(str(r.error))
        ctx = self.input_context(world)
        if not ctx:
            return
        t = GS.get_time_seconds(world)
        p = ctx[3].get_actor_location()
        if self.stage == 'Start':
            # 等正式画面稳定后再按键，首帧截取时镜头已经对正阶梯。
            ctx[2].set_control_rotation(ue.Rotator(pitch=2, yaw=0, roll=0))
            if t < 20:
                return
            assert abs(p.x - FIRST_X) < 200 and abs(p.z - FIRST_Z - 90) < 90, p
            from eden_level_mode import GAME_MODE

            mode = GS.get_game_mode(world)
            assert mode and mode.get_class().get_path_name() == GAME_MODE, mode
            ue.log('EDEN_GAME_MODE ' + mode.get_class().get_path_name())
            inspect_moon(world, ctx[3])
            self.mark(ctx, 'Ascent')
        pitch = 2 if p.x < -9000 else (17 if p.x > 4300 else 9)
        yaw = 0
        if self.stage in ('ToShore', 'Bank', 'Waterline'):
            pitch = -7
            yaw = 90 if self.stage == 'ToShore' else 62
        ctx[2].set_control_rotation(ue.Rotator(pitch=pitch, yaw=yaw, roll=0))
        step = self.sample(world, p)
        dt = t - self.last
        if self.stage == 'Ascent':
            # 起点截图在个别冷启动中超过 0.7 秒，读回完成再出发，避免混进预载计时。
            if dt > 0.7 and 'Ascent' not in self.shots:
                self.hold(ctx, 'W')
            if step >= 39:
                self.hold(ctx, None)
                self.mark(ctx, 'Pause')
        elif self.stage == 'Pause' and dt > 0.85:
            self.hold(ctx, 'S')
            self.mark(ctx, 'Back')
        elif self.stage == 'Back' and step <= 22:
            self.hold(ctx, None)
            self.mark(ctx, 'ReverseStop')
        elif self.stage == 'ReverseStop' and dt > 0.85:
            self.hold(ctx, 'W')
            self.mark(ctx, 'Climb')
        elif self.stage == 'Climb' and step >= 78:
            self.mark(ctx, 'Summit')
        elif self.stage == 'Summit' and 90 <= step < COUNT:
            from eden_residency import population_ready

            assert population_ready(world), '抵达光门前庭园植被仍未生成'
            ue.log(f'EDEN_GATE_PLANTS step={step} game={t:.3f}')
            self.mark(ctx, 'Gate')
        elif self.stage in ('Summit', 'Gate') and p.x > -9000:
            self.hold(ctx, None)
            assert abs(p.x) < 160 and abs(p.y) < 100 and 0 < p.z < 180, p
            self.mark(ctx, 'White')
        elif self.stage == 'White' and dt > 1.8:
            assert abs(p.z - 90) < 55, p
            self.mark(ctx, 'Garden')
        elif self.stage == 'Garden' and dt > 1.35:
            self.mark(ctx, 'Entrance')
        elif self.stage == 'Entrance' and dt > 0.8:
            self.hold(ctx, 'W')
            if p.x >= 6100:
                self.hold(ctx, None)
                self.mark(ctx, 'Arena')
        elif self.stage == 'Arena' and dt > 3 and not self.shots:
            assert self.recovered, '未采到草甸交互归位'
            self.mark(ctx, 'Grove')
        elif self.stage == 'Grove' and dt > 1 and not self.shots:
            self.mark(ctx, 'Canopy')
        elif self.stage == 'Canopy' and dt > 1 and not self.shots:
            assert 6100 <= p.x <= 7300 and abs(p.z - 90) < 55, p
            assert inspect_ecology(world), 'PCG 实例缺失'
            self.review_arena(ctx)
        elif self.stage == 'ToShore' and dt > 1.0:
            self.hold(ctx, 'W')
            if p.y > 4510:
                self.hold(ctx, None)
                self.mark(ctx, 'Bank')
        elif self.stage == 'Bank' and dt > 2.5:
            assert 4510 <= p.y < 5200 and abs(p.z - 90) < 60, p
            self.mark(ctx, 'Waterline')
        elif self.stage == 'Waterline' and dt > 1 and not self.shots:
            ue.log('EDEN_WALK_OK samples=' + str(self.samples))
            self.finish()

    def finish(self):
        self.stage = 'Quit'
        if self.editor.get_game_world():
            self.levels.editor_request_end_play()

    def tick(self, delta):
        try:
            self.update()
        except Exception:
            ue.log_error(traceback.format_exc())
            self.finish()


if __name__ == '__main__':
    eden_walk = Walk()
