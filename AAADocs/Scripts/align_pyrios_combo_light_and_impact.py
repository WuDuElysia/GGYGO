"""@file align_pyrios_combo_light_and_impact.py
@brief 用普攻各原图的覆盖率塑造受光截面，并校准砸地 Prefab 的足底原点。
"""
import json
import sys
from pathlib import Path

import unreal as ue

ROOT = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
sys.path.insert(0, str(ROOT / 'AAADocs/Scripts'))
from refine_pyrios_combat import systems
from refine_pyrios_blade import tool
from restore_pyrios_exported_fx import emitters, read_plans, renderers, source_slots
from pyrios_source_slashes import save_authored_material
from zzz_fx_material_ue import configure_native_custom
from zzz_fx_niagara_ue import NS, NiagaraBuilder

DIRECTORY = '/Game/Characters/Player/Pyrios/FX/Dawn/OriginalBladeLight'
PREFIX = 'Eff_Pyrois_Attack_Normal_'
GROUND = {'03_15_Decal', '03_16_Boom', '03_18_Flash'}
GROUND_CRACKS = {
    (PREFIX+'03_15_Decal', 'root/decal (1)'),
    (PREFIX+'03_15_Decal', 'root/Hit_Glow02_di/PBR_tuohen (4)'),
    (PREFIX+'03_16_Boom', 'root (1)/PBR_tuohen (3)'),
}
TRAILS = {'01_01_Trail', '02_01_Trail', '03_03_MeleeTrail', '03_05_MeleeTrail',
          '03_09_MeleeTrail', '03_11_Trail', '03_12_Trail', '03_14_Trail'}
TITLE = '原刀纹截面受光'
# 站姿 Mesh 原点实测高于场地 66.15 cm，裂纹保留半厘米离地间隙。
DROP = 'float3(0.0, 0.0, 65.65)'
OWNER = 'Engine.Owner.Position'
FLOOR = '(' + OWNER + ' - ' + DROP + ' * Engine.Owner.Scale.z)'
LIB = ue.GGYGONiagaraCompileLibrary
EDITOR = ue.EditorAssetLibrary
EDIT = ue.MaterialEditingLibrary
EMISSIVE = ue.MaterialProperty.MP_EMISSIVE_COLOR
OPACITY = ue.MaterialProperty.MP_OPACITY

# 从实际绘制面的世界导数与 UV 求跨刃方向，使亮脊随视角游移。覆盖率与消散仍取原像素程序。
PROFILE = """
float2 uv = Parameters.TexCoords[0].xy;
float2 du = ddx(uv), dv = ddy(uv);
float3 dx = ddx(World), dy = ddy(World);
float3 B = (dy*du.x-dx*dv.x) * sign(du.x*dv.y-du.y*dv.x);
B *= rsqrt(max(dot(B,B),1e-12));
float3 N = cross(dx,dy);
N *= rsqrt(max(dot(N,N),1e-12));
N *= dot(N,Eye)<0 ? -1.0 : 1.0;
float across = clamp(2*uv.y-1,-1,1);
float3 bevel = N*sqrt(max(.045,1-across*across)) + B*across;
bevel *= rsqrt(max(dot(bevel,bevel),1e-12));
float3 H = normalize(Eye+float3(-.30,-.42,.855));
float alignment = saturate(dot(bevel,H));
float shoulder = pow(alignment,3);
float crest = pow(alignment,18);
float a = saturate(Mask);
float3 src = max(Source.rgb,0);
float energy = dot(src,float3(.2126,.7152,.0722));
float grain = energy/(energy+.45);
float litMask = smoothstep(.075, .85, energy/max(a,.0001));
"""
LIGHT = """
float3 reflected = Tint*a*(.16+1.25*shoulder) + float3(.78,.90,1.0)*a*crest*5.0;
return src*(.70+shoulder*.65+crest*1.4) + reflected*litMask*(.40+.60*grain);
"""
UNDER = """
return src + a*(Tint*(.045+.75*shoulder) + float3(.76,.86,1.0)*crest*3.4);
"""


def local_copy(source, name):
    path = DIRECTORY + '/' + name
    obj = ue.load_asset(path) if EDITOR.does_asset_exist(path) else EDITOR.duplicate_asset(source.get_path_name(), path)
    if not obj or obj.get_class() != source.get_class():
        raise RuntimeError('无法复制原材质 ' + path)
    return obj


def shade(source, underside, tint):
    master = local_copy(source.parent, 'M_Relief_' + source.parent.get_name())
    node = EDIT.get_material_property_input_node(master, EMISSIVE)
    code = PROFILE + ('\nconst float3 Tint = float3(%.6f,%.6f,%.6f);\n' % tint) + (UNDER if underside else LIGHT)
    changed = False
    if not isinstance(node, ue.MaterialExpressionCustom) or node.get_editor_property('description') != TITLE:
        mask = EDIT.get_material_property_input_node(master, OPACITY)
        if not node or not mask:
            raise RuntimeError('原材质没有预乘发光／透明度 ' + source.get_path_name())
        color_pin = EDIT.get_material_property_input_node_output_name(master, EMISSIVE)
        alpha_pin = EDIT.get_material_property_input_node_output_name(master, OPACITY)
        eye = EDIT.create_material_expression(master, ue.MaterialExpressionCameraVectorWS, 500, 680)
        world = EDIT.create_material_expression(master, ue.MaterialExpressionWorldPosition, 500, 820)
        lit = EDIT.create_material_expression(master, ue.MaterialExpressionCustom, 840, 100)
        configure_native_custom(ue, lit, ['Source','Mask','Eye','World'], code, 'CMOT_Float3', TITLE, native_sync=lambda _,fn:fn())
        for prev, pin, param in [(node,color_pin,'Source'), (mask,alpha_pin,'Mask'), (eye,'','Eye'), (world,'','World')]:
            if not EDIT.connect_material_expressions(prev, pin, lit, param):
                raise RuntimeError('截面受光接线失败 ' + param)
        if not EDIT.connect_material_property(lit, '', EMISSIVE):
            raise RuntimeError('截面发光输出未连接')
        changed = True
    elif node.get_editor_property('code') != code:
        node.modify()
        node.set_editor_property('code', code)
        changed = True
    save_authored_material(master, changed)
    mi = local_copy(source, 'MI_Relief_' + source.get_name())
    changed = mi.parent != master
    if changed:
        EDIT.set_material_instance_parent(mi, master)
    save_authored_material(mi, changed)
    return mi

def align_ground(ref, emitter, spec):
    # 三层原包 PBR 地纹投影盒较薄，须与足底对齐才会覆盖地面。大范围辉光仍沿用源投影中心。
    keep_projector_origin = (spec['renderer']['kind'] == 'projected_decal'
                             and (spec.get('source_prefab'), spec['path']) not in GROUND_CRACKS)
    changed = False
    for stage, script in (('spawn','ParticleSpawnScript'), ('update','ParticleUpdateScript')):
        # 世界空间连同噪声的源空间逆变换一起校正。局部粒子只平移最终绝对位置。
        keys = {k for k, _, expr in spec[stage] if
                (k == 'Particles.Position' if spec['local_space'] else OWNER in expr)}
        if not keys:
            continue
        loc = dict(system=ref, emitterName=emitter, scriptName=script)
        stack = tool(NS+'GetScriptStackTopology', scriptRef=loc)
        found = set()
        for mod in stack['modules']:
            names = {i['name'] for i in mod.get('inputs', [])} & keys
            if not names or not mod.get('bIsSetParametersModule'):
                continue
            m = dict(loc, moduleName=mod['moduleName'])
            values = tool(NS+'GetModuleInputValues', moduleRef=m)['inputs']
            for item in values:
                key = item['name']
                if key not in names:
                    continue
                expr = item['value']['value']['hlslExpression']
                if spec['local_space']:
                    updated = expr if DROP in expr or 'Particles.Position' in expr else '(' + expr + ' - ' + DROP + ')'
                else:
                    original_frame = expr.replace(FLOOR, OWNER)
                    updated = original_frame if keep_projector_origin else original_frame.replace(OWNER, FLOOR)
                found.add(key)
                if updated != expr:
                    tool(NS+'SetStackInputData', stackInputRef=dict(m,inputNameStack=[key]),
                         inputData=NiagaraBuilder.hlsl(updated))
                    changed = True
        if keys != found:
            raise ValueError('落地层缺少位置输入 ' + emitter + str(keys-found))
    return changed


# 三道空间斩的底面使用原包黑色材质。刃缘和高光另有自己的原节点。
AIR_DARK = {'03_03_MeleeTrail', '03_05_MeleeTrail', '03_09_MeleeTrail'}


def restore_source_surface(system, name, index, props, original):
    current = source_slots(props)
    if current == {original}:
        return False
    adapted = DIRECTORY + '/MI_Relief_' + original.rsplit('/', 1)[-1]
    slots = props['OverrideMaterials']
    if current != {adapted} or len(slots) != 1 or slots[0].get('userParamBinding', {}).get('parameter', {}).get('name') not in (None, 'None'):
        raise RuntimeError('刀面不是本工程的截面材质 ' + name)
    material = ue.load_asset(original)
    if not material:
        raise RuntimeError('无法载入原包刀面 ' + original)
    delta = {'bOverrideMaterials': True, 'OverrideMaterials': [{'ExplicitMat': material.get_path_name()}]}
    result = LIB.authoring_set_renderer_data(system, name, index, json.dumps(delta))
    if not result.succeeded:
        raise RuntimeError(result.error)
    return True


def apply(*, preview=False):
    plans, _ = read_plans()
    details = ROOT/'Saved/Codex/PyriosFXDetails'
    resources = json.loads((details/'materials_and_resources.json').read_bytes())
    tints = {}
    for short in TRAILS:
        data = json.loads((details/'Prefabs'/(PREFIX+short+'.json')).read_bytes())
        edge = next(n for n in data['nodes'] if n['activeHierarchy'] and n['path'].split('/')[-1].startswith('light_edge'))
        mat, = edge['ParticleSystemRenderer']['materials']
        color = resources[mat]['colors']['_MultiplyParticleColor']
        tints[short] = tuple(color[k] for k in 'rgb')
    adapted = {}
    ground, blades = set(), set()
    for path in systems():
        if 'NS_Pyrios_Normal' not in path:
            continue
        system = ue.load_asset(path)
        ref = {'refPath':system.get_path_name()}
        members = plans[system.get_name()]
        changed = False
        for name in sorted(emitters(system)):
            member = members.get(name.removesuffix('_UEFX'))
            if not member:
                continue
            prefab, spec, materials = member
            short = prefab.removeprefix(PREFIX)
            if short in GROUND:
                changed |= align_ground(ref, name, spec)
                ground.add(short)
            leaf = spec['path'].split('/')[-1]
            if short not in TRAILS or not (leaf in ('andi','andi_main') or leaf.startswith(('HighLight','light_edge','An_HighLight'))):
                continue
            if spec['renderer']['kind'] != 'mesh':
                continue
            original = spec['renderer']['material']
            for _, index, props in renderers(system, name):
                if not props['bIsEnabled'] or not props.get('OverrideMaterials'):
                    continue
                dark = short in AIR_DARK and leaf in ('andi', 'andi_main')
                if dark and tuple(materials[original]['params']['_MultiplyParticleColor']['value'][:3]) != (0, 0, 0):
                    raise ValueError('空中斩底色与原包不符 ' + original)
                if dark or short == '03_14_Trail':
                    changed |= restore_source_surface(system, name, index, props, original)
                    blades.add(short)
                    continue
                if original not in adapted:
                    adapted[original] = shade(ue.load_asset(original), leaf in ('andi','andi_main'), tints[short])
                material = adapted[original]
                expected = material.get_path_name().split('.')[0]
                current = source_slots(props)
                if current == {expected}:
                    blades.add(short)
                    continue
                if current != {original} or len(props['OverrideMaterials']) != 1:
                    raise RuntimeError('刀面绘制槽与源材质不符 ' + name)
                slot = props['OverrideMaterials'][0]
                if slot.get('userParamBinding',{}).get('parameter',{}).get('name') not in ('None',None):
                    raise RuntimeError('刀面已有运行时材质绑定 ' + name)
                delta = {'OverrideMaterials':[{'ExplicitMat':material.get_path_name()}],'bOverrideMaterials':True}
                result = LIB.authoring_set_renderer_data(system, name, index, json.dumps(delta))
                if not result.succeeded:
                    raise RuntimeError(result.error)
                blades.add(short)
                changed = True
        pending = system.get_outermost() in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages()
        if changed or pending:
            state = LIB.compile_authoring_batch(system)
            if not state.native_ready or not state.system_valid:
                raise RuntimeError(LIB.read_system_compile_diagnostics(system).export_text())
            if not preview and not EDITOR.save_loaded_asset(system, False):
                raise RuntimeError('保存失败 ' + path)
        ue.log('[BladeContact] ' + path + ' 已检查')
    if ground != GROUND or blades != TRAILS:
        raise RuntimeError('源层未覆盖 ' + str((GROUND-ground,TRAILS-blades)))
    ue.log('[BladeContact] 三连原刀面与落地层制作完成')


if __name__ == '__main__':
    apply()
