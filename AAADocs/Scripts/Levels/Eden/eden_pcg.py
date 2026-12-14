"""制作可在 UE 中直接调整的 PCG 图。点、密度、形态与实例化都保留为图上的数据。"""

import csv
import math

import unreal as ue
from eden_blueprints import AS, ROOT, need

GRAPH = ROOT + '/PCG/PCG_Eden_Garden'
# 层名、最小密度、随机缩放、最远绘制距离（厘米）、网格权重。
LAYERS = {
    'Grass': ('低草', 0.32, 0.72, 1.22, 4600, {'MeadowRush': 1}),
    'Reed': ('水岸香蒲', 0.32, 0.75, 1.30, 13400, {'Cattail': 1}),
    'Fern': ('林下蕨类', 0.32, 0.67, 1.19, 10500, {'RoyalFern': 1}),
    'Stone': ('浅滩石群', 0.32, 0.54, 1.46, 10800, {'RiverPebbles': 1}),
    'Bloom': ('星花与金盏', 0.32, 0.69, 1.17, 8400, {'StarBell': 1, 'SunCup': 1}),
    'Fir': ('山麓冷杉与云杉', 0.32, 0.57, 1.42, 36000, {'SilverFir': 4, 'BlueSpruce': 5}),
    'Sward': ('风拂草甸', 0.32, 0.76, 1.24, 4860, {'Silkgrass': 1}),
    'Lilies': ('星辉百合', 0.32, 0.81, 1.28, 7100, {'StarLily': 1}),
}
INNER_LAYERS = {'Sward', 'Lilies'}
INNER_MESHES = {name for layer in INNER_LAYERS for name in LAYERS[layer][-1]}
WIND_MESHES = INNER_MESHES | {'MeadowRush'}
MATERIALS = {'Stone': 'Rock', 'Fir': 'Conifer', 'Grass': 'Silkgrass', 'Sward': 'Silkgrass', 'Lilies': 'Silkgrass'}
FLORA = {
    name: MATERIALS.get(key, 'Reeds')
    for key, (_, _, _, _, _, meshes) in LAYERS.items()
    for name in meshes
}


def read_candidates(source):
    """候选点按厘米存入资产。运行及打包均不读外部 CSV。"""
    rows = {kind: [] for kind in LAYERS}
    with (source / 'EdenPlanting.csv').open(encoding='utf8', newline='') as f:
        for row in csv.DictReader(f):
            x, y, z, density = (float(row[k]) for k in ('X', 'Y', 'Z', 'Density'))
            if row['Layer'] not in INNER_LAYERS:
                need(math.hypot(x - 6200, y) >= 4599.9, '外围候选点侵入战斗区')
            point = ue.PCGPoint()
            point.set_editor_property('transform', ue.Transform(location=[x, y, z]))
            point.set_editor_property('density', density)
            point.set_editor_property('seed', int(row['Seed']))
            rows[row['Layer']].append(point)
    return rows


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
            cast_shadow=False, visible_in_ray_tracing=False, affect_distance_field_lighting=False))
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


# 小型 PCG 植物使用按屏占比选择的三档网格。树木保留 Nanite，剔除距离仍由 PCG 各层决定。
# 各物种记录中、远景切换阈值和相对于近景的目标三角面比例。
FLORA_LODS = {
    'Silkgrass': ((0.162, 0.2), (0.052, 0.077)),
    'StarLily': ((0.125, 0.168), (0.043, 0.063)),
    'MeadowRush': ((0.092, 0.48), (0.034, 0.16)),
    'RoyalFern': ((0.115, 0.42), (0.040, 0.12)),
    'Cattail': ((0.116, 0.44), (0.036, 0.12)),
    'StarBell': ((0.098, 0.41), (0.037, 0.11)),
    'SunCup': ((0.098, 0.41), (0.037, 0.11)),
    'RiverPebbles': ((0.114, 0.50), (0.042, 0.18)),
}


def check_flora_lods(key, mesh):
    """验证阈值和每档实际渲染顶点数，避免只写入降面设置。"""
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    sizes = list(sm.get_lod_screen_sizes(mesh))
    targets = [1.0] + [size for size, _ in FLORA_LODS[key]]
    need(len(sizes) == len(targets) and all(abs(x-y) < 0.001 for x, y in zip(sizes, targets)),
         key + ' 屏占比错误 ' + str(sizes))
    vertices = [sm.get_number_verts(mesh, i) for i in range(len(sizes))]
    need(vertices[0] > vertices[1] > vertices[2] > 0, key + ' 顶点数 ' + str(vertices))
    triangles = [mesh.get_num_triangles(i) for i in range(len(sizes))]
    need(triangles[0] > triangles[1] > triangles[2] > 0, key + ' 三角面 ' + str(triangles))
    ue.log(f'EDEN_LOD {key} vertices={vertices} sizes={sizes} triangles={triangles}')


def make_flora_lods(key, mesh):
    """仅为尚无额外 LOD 的植被原型创建降面层级，已有层级只读检查。"""
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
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
