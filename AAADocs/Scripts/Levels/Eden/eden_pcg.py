"""@file eden_pcg.py
@brief 制作可在 UE 中直接调整的 PCG 图。点、密度、形态与实例化都保留为图上的数据。
"""

import csv
import math

import unreal as ue
from eden_blueprints import AS, ROOT, need
from eden_planting import INNER_LAYERS, LAYERS

GRAPH = ROOT + '/PCG/PCG_Eden_Garden'
INNER_MESHES = {name for layer in INNER_LAYERS for name in LAYERS[layer][-1]}
WIND_MESHES = INNER_MESHES | {'MeadowRush'}
WIND_STOP_CM = 2500
MATERIALS = {'Reed': 'Cattail', 'Stone': 'Rock', 'Fir': 'Conifer', 'Grass': 'Silkgrass', 'Sward': 'Silkgrass', 'Lilies': 'Silkgrass'}
POND_LAYERS = {"Waterlilies", "Pads"}
POND_MESHES = {name for layer in POND_LAYERS for name in LAYERS[layer][-1]}
MATERIALS.update({k: "WaterLily" for k in POND_LAYERS})
FLORA = {
    name: MATERIALS.get(key, 'Reeds')
    for key, (_, _, _, _, _, meshes) in LAYERS.items()
    for name in meshes
}


def read_candidates(source):
    """候选点按厘米存入资产。运行及打包均不读外部 CSV。"""
    rows = {kind: [] for kind in LAYERS}
    read_points(source / 'EdenMeadow.csv', rows)
    read_points(source / 'WaterPlants/WaterPlants.csv', rows)
    return rows


def read_points(path, rows):
    with path.open(encoding='utf8', newline='') as f:
        for row in csv.DictReader(f):
            need(row['Layer'] in LAYERS, '点表包含未知层 ' + row['Layer'])
            if row['Layer'] not in rows:
                continue
            x, y, z, density = (float(row[k]) for k in ('X', 'Y', 'Z', 'Density'))
            if row['Layer'] not in INNER_LAYERS:
                need(math.hypot(x - 6200, y) >= 4599.9, '外围候选点侵入战斗区')
            point = ue.PCGPoint()
            point.set_editor_property('transform', ue.Transform(location=[x, y, z]))
            point.set_editor_property('density', density)
            point.set_editor_property('seed', int(row['Seed']))
            rows[row['Layer']].append(point)


def make_node(graph, kind, title, x, y):
    node, settings = graph.add_node_of_type(kind)
    need(node and settings, title)
    node.set_node_position(x, y)
    node.set_editor_property('node_title', title)
    return node, settings


def mesh_option(mesh, weight, distance):
    option = ue.PCGMeshSelectorWeightedEntry()
    descriptor = option.get_editor_property('descriptor')
    descriptor.set_editor_property('static_mesh', mesh)
    if mesh.get_name().removeprefix('SM_Eden_') in WIND_MESHES:
        # 风动小叶以根部渐暗表现遮蔽。地面承担间接光和光追，避免密集弧叶参与光线求交。
        descriptor.set_editor_properties(dict(
            cast_shadow=False, visible_in_ray_tracing=False, affect_distance_field_lighting=False,
            world_position_offset_disable_distance=WIND_STOP_CM))
    if mesh.get_name().removeprefix('SM_Eden_') in POND_MESHES:
        descriptor.set_editor_properties(dict(
            cast_shadow=False, visible_in_ray_tracing=False, affect_distance_field_lighting=False,
            world_position_offset_disable_distance=1500))
    descriptor.set_editor_property('instance_end_cull_distance', distance)
    descriptor.set_editor_property('instance_start_cull_distance', int(distance * 0.78))
    descriptor.get_editor_property('body_instance').set_editor_property('collision_profile_name', 'NoCollision')
    option.set_editor_property('descriptor', descriptor)
    option.set_editor_property('weight', weight)
    return option


def make_graph(source, meshes):
    if AS.does_asset_exist(GRAPH):
        graph = AS.load_asset(GRAPH)
        need(isinstance(graph, ue.PCGGraph) and len(graph.nodes) == 4 * len(LAYERS), '现有 PCG 图不匹配')
        return graph
    tools = ue.AssetToolsHelpers.get_asset_tools()
    graph = need(tools.create_asset('PCG_Eden_Garden', ROOT + '/PCG', ue.PCGGraph, ue.PCGGraphFactory()), GRAPH)
    return add_layers(graph, source, meshes, set(LAYERS))


def add_layers(graph, source, meshes, include):
    """只制作指定层，既有图中的其余节点和参数保持原位。"""
    data = read_candidates(source)
    for index, (key, (title, cutoff, small, large, distance, options)) in enumerate(LAYERS.items()):
        if key not in include:
            continue
        y = (index - 2) * 360
        points, creation = make_node(graph, ue.PCGCreatePointsSettings, title + ' · 地表候选点', 0, y)
        creation.set_editor_property('coordinate_space', ue.PCGCoordinateSpace.WORLD)
        creation.set_editor_property('cull_points_outside_volume', False)
        creation.set_editor_property('points_to_create', need(data[key], title + ' 无候选点'))
        filtered, mask = make_node(graph, ue.PCGDensityFilterSettings, title + ' · 密度', 370, y)
        mask.set_editor_property('lower_bound', cutoff)
        transformed, variation = make_node(graph, ue.PCGTransformPointsSettings, title + ' · 朝向与大小', 705, y)
        variation.set_editor_properties(
            dict(
                rotation_min=ue.Rotator(yaw=-180),
                rotation_max=ue.Rotator(yaw=180),
                scale_min=ue.Vector(small, small, small),
                scale_max=ue.Vector(large, large, large),
                uniform_scale=True,
                seed=1789 + index,
            )
        )
        spawner, settings = make_node(graph, ue.PCGStaticMeshSpawnerSettings, title + ' · 实例', 1080, y)
        selector = settings.get_editor_property('mesh_selector_parameters')
        entries = [mesh_option(meshes[k], score, distance) for k, score in options.items()]
        selector.set_editor_property('mesh_entries', entries)
        for left, right in ((points, filtered), (filtered, transformed), (transformed, spawner)):
            need(graph.add_edge(left, 'Out', right, 'In'), '无法连接 ' + title)
        ue.log('EDEN_GRAPH ' + key + ' points=' + str(len(data[key])))
    graph.get_input_node().set_node_position(-530, 0)
    graph.get_output_node().set_node_position(1560, 0)
    need(AS.save_loaded_asset(graph, False), 'PCG 图保存失败')
    return graph


def place_ecology(garden, graph):
    volume = garden.spawn(ue.PCGVolume, '庭院生态 · 植被与岸石', (6200, 0, 120), 'PCG')
    volume.set_actor_scale3d(ue.Vector(136, 136, 21))
    component = need(volume.get_component_by_class(ue.PCGComponent), 'PCG 组件')
    component.set_editor_property('generation_trigger', ue.PCGComponentGenerationTrigger.GENERATE_ON_LOAD)
    component.set_graph(graph)
    need(component.get_graph() == graph, 'PCG 组件未引用庭院生态图')


# 小型植物三档、林带四档，神树继续使用 Nanite，剔除距离由 PCG 各层决定。
# 各物种记录中、远景切换阈值和相对于近景的目标三角面比例。
FLORA_LODS = {
    'SilverFir': ((.90, None), (.55, None), (.32, None)),
    'BlueSpruce': ((.90, None), (.55, None), (.32, None)),
    'Silkgrass': ((0.300, None), (0.158, None)),
    'StarLily': ((0.238, None), (0.127, None)),
    'MeadowRush': ((0.207, 0.48), (0.116, 0.16)),
    'RoyalFern': ((0.115, 0.42), (0.040, 0.12)),
    'Cattail': ((0.710, None), (0.320, None)),  # 独立制作穗轴，禁用自动减面。
    'StarBell': ((0.098, 0.41), (0.037, 0.11)),
    'SunCup': ((0.098, 0.41), (0.037, 0.11)),
    'RiverPebbles': ((0.114, 0.50), (0.042, 0.18)),
    # 按实际 PCG 实例标色校准。远处不再承担近景花蕊、脉络和水波的开销。
    'WaterLily': ((.385, None), (.123, None)),
    'LilyPad': ((.255, None), (.083, None)),
}


def check_flora_lods(key, mesh, *, allow_previous=False):
    """验证阈值和每档实际渲染顶点数，避免只写入降面设置。"""
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    sizes = list(sm.get_lod_screen_sizes(mesh))
    targets = [1.0] + [size for size, _ in FLORA_LODS[key]]
    def matches(expected):
        return len(sizes) == len(expected) and all(abs(x-y) < 0.001 for x, y in zip(sizes, expected))

    # 只有定向制作时可迁移已知旧版。关卡验收始终按当前值检查。
    current = matches(targets)
    if not current:
        old = {'Silkgrass': (1., .162, .052), 'StarLily': (1., .125, .043), 'MeadowRush': (1., .092, .034),
               'WaterLily': (1., .170, .049), 'LilyPad': (1., .165, .054)}
        need(allow_previous and key in old and matches(old[key]), key + ' 屏占比错误 ' + str(sizes))
    vertices = [sm.get_number_verts(mesh, i) for i in range(len(sizes))]
    need(vertices[0] > vertices[1] > vertices[2] > 0, key + ' 顶点数 ' + str(vertices))
    triangles = [mesh.get_num_triangles(i) for i in range(len(sizes))]
    need(triangles[0] > triangles[1] > triangles[2] > 0, key + ' 三角面 ' + str(triangles))
    ue.log(f'EDEN_LOD {key} vertices={vertices} sizes={sizes} triangles={triangles}')
    return current


def plant_uv_data(mesh, index, kind, channels):
    """读取实际三角形角点。草叶、花瓣用辅助 UV 存线性颜色，针叶用它存透光和树种。"""
    data = ue.DynamicMesh()
    opts = ue.GeometryScriptCopyMeshFromAssetOptions(
        apply_build_settings=False, request_tangents=False, use_build_scale=False)
    lod = ue.GeometryScriptMeshReadLOD(lod_type=kind, lod_index=index)
    outcome = ue.GeometryScript_AssetUtils.copy_mesh_from_static_mesh_v2(mesh, data, opts, lod, False)
    need(outcome == (data, ue.GeometryScriptOutcomePins.SUCCESS), mesh.get_name() + " 读分档失败")
    query = ue.GeometryScript_MeshQueries
    values = []
    for channel in range(1, channels):
        u, v = [], []
        for face in range(data.get_triangle_count()):
            a, b, c, valid = query.get_triangle_u_vs(data, channel, face)
            need(valid, f"{mesh.get_name()} 缺少 UV{channel}")
            u.extend((a.x, b.x, c.x))
            v.extend((a.y, b.y, c.y))
        need(u, mesh.get_name() + " 分档为空")
        values.extend((sorted(u), sorted(v)))
    limits = [(round(c[0], 4), round(c[-1], 4)) for c in values]
    ue.log(f"EDEN_PLANT_UV {mesh.get_name()} lod={index} kind={kind} range={limits}")
    return values


def check_plant_uv(mesh, index):
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    channels = sm.get_num_uv_channels(mesh, index)
    need(channels >= 2, mesh.get_name() + " 缺少植被数据")
    src = plant_uv_data(mesh, index, ue.GeometryScriptLODType.SOURCE_MODEL, channels)
    gpu = plant_uv_data(mesh, index, ue.GeometryScriptLODType.RENDER_DATA, channels)
    # 导入允许重排三角形。分通道比较所有角点的取值分布，允许半精度渲染缓冲的量化误差。
    for source, rendered in zip(src, gpu):
        need(len(source) == len(rendered), mesh.get_name() + " 渲染角点数变化")
        error = max(abs(a-b)/max(1., abs(a)) for a, b in zip(source, rendered))
        need(error <= 1./1024, f"{mesh.get_name()} 第 {index} 档植被 UV 偏差 {error}")


def preserve_plant_uv(mesh, index):
    """只处理使用 UV1 的独立植被分档。UE 的 ImportLOD 会另开自动光照 UV，和主模型设置无关。"""
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    settings = sm.get_lod_build_settings(mesh, index)
    enabled = settings.get_editor_property("generate_lightmap_u_vs")
    ue.log(f"EDEN_PLANT_LIGHTMAP {mesh.get_name()} lod={index} auto={enabled}")
    if enabled:
        plant_uv_data(mesh, index, ue.GeometryScriptLODType.RENDER_DATA, sm.get_num_uv_channels(mesh, index))
        mesh.modify()
        settings.set_editor_property("generate_lightmap_u_vs", False)
        sm.set_lod_build_settings(mesh, index, settings)
    check_plant_uv(mesh, index)
    return enabled


def import_plant_lod(mesh, index, source):
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    need(sm.import_lod(mesh, index, str(source)) == index, f"{source} 第 {index} 档导入失败")
    preserve_plant_uv(mesh, index)


def make_flora_lods(key, mesh):
    """仅为尚无额外 LOD 的植被原型创建降面层级，已有层级只读检查。"""
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    need(all(ratio for _, ratio in FLORA_LODS[key]), key + ' 应导入独立制作的层级')
    if sm.get_lod_count(mesh) == 1:
        entries = []
        for size, ratio in ((1.0, 1.0), *FLORA_LODS[key]):
            entry = ue.StaticMeshReductionSettings()
            entry.set_editor_properties(dict(percent_triangles=ratio, screen_size=size))
            entries.append(entry)
        opts = ue.StaticMeshReductionOptions()
        opts.set_editor_properties(dict(auto_compute_lod_screen_size=False, reduction_settings=entries))
        need(sm.set_lods(mesh, opts) == len(entries), '无法建立 LOD ' + key)
    check_flora_lods(key, mesh)


def field_slots(mesh, near, field):
    """限制到单截面的三个草花原型，允许从旧版单槽定向升级。"""
    name = mesh.get_name()
    need(name.removeprefix('SM_Eden_') in WIND_MESHES, name)
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    need(sm.get_lod_count(mesh) == 3 and all(mesh.get_num_sections(i) == 1 for i in range(3)),
         name + ' 层级或截面冲突')
    count = len(mesh.get_editor_property('static_materials'))
    need(count in (1, 2) and near and mesh.get_material(0) == near, name + ' 近景材质冲突')
    if count == 2:
        need(field and mesh.get_material(1) == field, name + ' 草甸材质槽已占用')
    slots = [sm.get_lod_material_slot(mesh, i, 0) for i in range(3)]
    need(slots[0] == 0 and all(0 <= i < count for i in slots), name + ' 截面冲突 ' + str(slots))
    return slots


def bind_field_material(mesh, near, field):
    slots = field_slots(mesh, near, field)
    if slots == [0, 1, 1]:
        return False
    mesh.modify()
    if len(mesh.get_editor_property('static_materials')) == 1:
        mesh.add_material(field)
        need(mesh.get_material(1) == field, mesh.get_name() + ' 无法新增材质槽')
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    for lod in (1, 2):
        if slots[lod] == 0:
            sm.set_lod_material_slot(mesh, 1, lod, 0)
    need(field_slots(mesh, near, field) == [0, 1, 1], mesh.get_name() + ' 写入层级失败')
    return True
