"""将每招的弧面与立面各合并成单份静态网格。UV1 存扫过时刻和余焰时长。"""
import runpy
import sys
from pathlib import Path
import unreal as ue

HERE=Path(__file__).resolve().parent
if str(HERE.parents[1]) not in sys.path:
    sys.path.insert(0,str(HERE.parents[1]))
from zzz_fx_material_ue import configure_native_custom

base=runpy.run_path(str(HERE.parent/'materials.py'))
edit=ue.MaterialEditingLibrary
FX=base['FX']+'/Set'
model=runpy.run_path(str(HERE/'strokes.py'))
attacks=model['ATTACKS']


def surface(name, kind):
    path=FX+'/SM_BlueArc_'+name+'_'+kind
    existing=base['load_owned'](path)
    if existing:
        return existing
    vertices,uv,times,indices=[],[],[],[]
    for stroke in attacks[name]:
        for i in range(161):
            u=i/160
            for j in range(9):
                v=j/8
                p=model['coordinates'](stroke,u,v,kind=='Wake')
                vertices.append(ue.Vector(*p))
                uv.append(ue.Vector2D(u,v))
                times.append(ue.Vector2D(stroke.ignition(u),stroke.burn*(-1 if stroke.impact else 1)))
                if i and j:
                    k=len(vertices)-1
                    indices.extend([ue.IntVector(k-10,k-9,k),ue.IntVector(k-10,k,k-1)])
    dynamic=ue.DynamicMesh()
    data=ue.GeometryScriptSimpleMeshBuffers(vertices=vertices,uv0=uv,uv1=times,triangles=indices)
    ue.GeometryScript_MeshEdits.append_buffers_to_mesh(dynamic,data)
    options=ue.GeometryScriptCreateNewStaticMeshAssetOptions(enable_recompute_normals=True,
        enable_recompute_tangents=True,enable_nanite=False,enable_collision=False)
    mesh,status=ue.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(dynamic,path,options)
    if status!=ue.GeometryScriptOutcomePins.SUCCESS:
        raise RuntimeError('弧面生成失败 '+path)
    subsystem=ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    settings=subsystem.get_lod_build_settings(mesh,0)
    if settings.get_editor_property('generate_lightmap_u_vs'):
        settings.set_editor_property('generate_lightmap_u_vs',False)
        subsystem.set_lod_build_settings(mesh,0,settings)
    if subsystem.get_num_uv_channels(mesh,0)<2:
        raise RuntimeError('缺扫过时间通道 '+path)
    return base['save'](mesh)


def material(kind):
    name='M_BlueArc_Set_'+kind
    mat=base['load_owned'](FX+'/'+name)
    if mat:
        return mat
    mat=ue.AssetToolsHelpers.get_asset_tools().create_asset(name,FX,ue.Material,ue.MaterialFactoryNew())
    mat.set_editor_properties(dict(shading_model=ue.MaterialShadingModel.MSM_UNLIT,two_sided=True,
        blend_mode=ue.BlendMode.BLEND_ALPHA_COMPOSITE,used_with_niagara_mesh_particles=True))
    uv=edit.create_material_expression(mat,ue.MaterialExpressionTextureCoordinate,-770,-120)
    clock=edit.create_material_expression(mat,ue.MaterialExpressionTextureCoordinate,-770,80)
    clock.set_editor_property('coordinate_index',1)
    particle=edit.create_material_expression(mat,ue.MaterialExpressionParticleColor,-770,265)
    custom=edit.create_material_expression(mat,ue.MaterialExpressionCustom,-370,0)
    code=(HERE.parent/'Flame.hlsl').read_text(encoding='utf8')
    # 复用首刀的噪声场、截面和发光，局部燃烧时间来自当前刀的 UV1。
    start=code.index('float t = Particle.r')
    end=code.index('float age =',start)
    code=code[:start]+"""float local = (Particle.r - Timing.x)/max(abs(Timing.y),.01);
float t = .099 + .042*u + local;
""" +code[end:]
    code=code.replace('IS_RISING','true' if kind=='Wake' else 'false')
    configure_native_custom(ue,custom,['UV','Timing','Particle'],code,'CMOT_Float3','蓝火 / 分段燃烧',
        native_sync=lambda _,call:call(),additional_outputs=[('Coverage','CMOT_Float1')])
    for expr,output,slot in ((uv,'','UV'),(clock,'','Timing'),(particle,'RGBA','Particle')):
        if not edit.connect_material_expressions(expr,output,custom,slot):
            raise RuntimeError('蓝火材质连线失败 '+slot)
    for output,prop in [('',ue.MaterialProperty.MP_EMISSIVE_COLOR),('Coverage',ue.MaterialProperty.MP_OPACITY)]:
        if not edit.connect_material_property(custom,output,prop):
            raise RuntimeError('蓝火材质输出失败 '+output)
    errors=edit.recompile_material(mat)
    if errors:
        raise RuntimeError(str(errors))
    return base['save'](mat)
