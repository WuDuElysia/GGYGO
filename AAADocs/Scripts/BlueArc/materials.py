"""生成蓝火横斩的曲面与材质，仅允许更新本工具署名的素材。"""
import runpy
from pathlib import Path
import unreal as ue
from zzz_fx_material_ue import configure_native_custom

FX = runpy.run_path(str(Path(__file__).resolve().parent / "asset_set.py"))["FX"]
TAG = 'GGYGO.BlueArc'
ASSETS = ue.EditorAssetLibrary
EDIT = ue.MaterialEditingLibrary
HERE = Path(__file__).parent
arc = runpy.run_path(str(HERE/'crescent.py'))


def load_owned(package):
    if not ASSETS.does_asset_exist(package):
        return None
    obj = ue.load_asset(package)
    dirty = ue.EditorLoadingAndSavingUtils.get_dirty_content_packages()
    if not obj or ASSETS.get_metadata_tag(obj, TAG) != '1' or obj.get_outermost() in dirty:
        raise RuntimeError('保留外部或未保存改动 ' + package)
    return obj


def save(obj):
    ASSETS.set_metadata_tag(obj, TAG, '1')
    if not ASSETS.save_loaded_asset(obj, False):
        raise RuntimeError('保存失败 ' + obj.get_path_name())
    return obj


def surface(rising, folder=FX, trail=None):
    path = folder + ('/SM_BlueArc_Wake' if rising else '/SM_BlueArc_Edge')
    saved = load_owned(path)
    vertices, uv, indices = [], [], []
    sides = [0, 3] if rising else ([1, -1] if trail else [1, -1, 2])
    steps = trail.steps if trail else 336
    point = trail.point if trail else arc['point']
    for side in sides:
        offset = {0:0, 3:2, 1:0, -1:2, 2:4}[side]
        for i in range(steps+1):
            u = i/steps
            for j in range(13):
                v = j/12
                vertices.append(ue.Vector(*point(u,v,side)))
                uv.append(ue.Vector2D(u,v+offset))
                if i and j:
                    k = len(vertices)-1
                    for tri in [(k-14,k-13,k), (k-14,k,k-1)]:
                        indices.append(ue.IntVector(*(tri[::-1] if side<0 else tri)))
    dynamic = ue.DynamicMesh()
    data = ue.GeometryScriptSimpleMeshBuffers(vertices=vertices, uv0=uv, triangles=indices)
    ue.GeometryScript_MeshEdits.append_buffers_to_mesh(dynamic, data)
    if saved:
        mesh = saved
        _, status = ue.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(
            dynamic, mesh, ue.GeometryScriptCopyMeshToAssetOptions(), ue.GeometryScriptMeshWriteLOD(lod_index=0), False)
    else:
        options = ue.GeometryScriptCreateNewStaticMeshAssetOptions(
            enable_recompute_normals=True, enable_recompute_tangents=True, enable_nanite=False, enable_collision=False)
        mesh, status = ue.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(dynamic, path, options)
    if status != ue.GeometryScriptOutcomePins.SUCCESS:
        raise RuntimeError('蓝焰网格生成失败')
    return save(mesh)


def material(kind, folder=FX, trail=None):
    name = 'M_BlueArc_' + kind
    mat = load_owned(folder + '/' + name)
    if mat:
        EDIT.delete_all_material_expressions(mat)
    else:
        mat = ue.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, ue.Material, ue.MaterialFactoryNew())
    props = dict(shading_model=ue.MaterialShadingModel.MSM_UNLIT, two_sided=True)
    props['blend_mode'] = ue.BlendMode.BLEND_ADDITIVE if kind=='Ember' else ue.BlendMode.BLEND_ALPHA_COMPOSITE
    props['used_with_niagara_sprites' if kind == 'Ember' else 'used_with_niagara_mesh_particles'] = True
    mat.set_editor_properties(props)
    uv = EDIT.create_material_expression(mat, ue.MaterialExpressionTextureCoordinate, -770, -100)
    code = EDIT.create_material_expression(mat, ue.MaterialExpressionCustom, -375, 0)
    inputs = ['UV','Particle']
    source = (HERE/('Ember.hlsl' if kind == 'Ember' else 'Crescent.hlsl')).read_text(encoding='utf8')
    source = source.replace('IS_RISING', 'true' if kind=='Wake' else 'false')
    if trail:
        source = trail.shader(source)
    source = source.replace('SWEEP_FRONT',arc['ramp']('t')).replace('SWEEP_TIME',arc['ramp']('u',True))
    source = source.replace('VISIBLE_FRACTION',f"{arc['VISIBLE_ANGLE']/arc['SPAN']:.8f}")
    configure_native_custom(ue, code, inputs, source, 'CMOT_Float3',
                            '蓝火横斩 / ' + kind, native_sync=lambda _, call: call(),
                            additional_outputs=[] if kind=='Ember' else [('Coverage','CMOT_Float1')])
    if kind!='Ember' and not EDIT.connect_material_property(code, 'Coverage', ue.MaterialProperty.MP_OPACITY):
        raise RuntimeError('焰心覆盖率未连接')
    particle = EDIT.create_material_expression(mat, ue.MaterialExpressionParticleColor, -770, 170)
    if not EDIT.connect_material_expressions(particle, 'RGBA', code, 'Particle'):
        raise RuntimeError('缺粒子输入 ' + name)
    if not EDIT.connect_material_expressions(uv, '', code, 'UV') or not EDIT.connect_material_property(
            code, '', ue.MaterialProperty.MP_EMISSIVE_COLOR):
        raise RuntimeError('材质未接通 ' + name)
    errors = EDIT.recompile_material(mat)
    if errors:
        raise RuntimeError(str(errors))
    return save(mat)
