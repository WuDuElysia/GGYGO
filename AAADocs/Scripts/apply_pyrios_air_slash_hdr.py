"""对齐三道空中斩的粒子与材质时钟，并用原 HDR 色校准各自的 Niagara 绘制槽。"""
import json
import math
import sys
from pathlib import Path

import unreal as ue

ROOT = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
sys.path.insert(0, str(ROOT / 'AAADocs/Scripts'))
from apply_pyrios_combo_source_curves import restore_burst_clock
from refine_pyrios_combat import systems
from restore_pyrios_exported_fx import emitters, read_plans, renderers, source_slots

SOURCE = ROOT / 'Saved/Codex/PyriosFXDetails'
LAYER_PATHS = {
    '03_03': ('root/andi_main/', ('HighLight_main', 'light_edge', 'line', 'bloom')),
    '03_05': ('root/Trail/rot/', ('HighLight', 'light_edge', 'Line_Side', 'Line_Side (1)', 'Shining', 'bloom')),
    '03_09': ('root/andi_main/', ('HighLight_main', 'light_edge', 'line', 'bloom')),
}
TINT = '_MultiplyParticleColor'
# 取自导出材质的颜色保持原 RGB 比例。以下是 UE 画面校色，范围只覆盖刀面和辉光。
DISPLAY_GAIN = {'HighLight_main': 2.0, 'HighLight': 2.0, 'light_edge': 5.0, 'line': 5.0,
                'Line_Side': 3.0, 'Line_Side (1)': 3.0, 'Shining': 2.0, 'bloom': 2.5}


def source_colors():
    library = json.loads((SOURCE / 'materials_and_resources.json').read_bytes())
    colors = {}
    for part, (parent, leaves) in LAYER_PATHS.items():
        prefab = 'Eff_Pyrois_Attack_Normal_' + part + '_MeleeTrail'
        data = json.loads((SOURCE / 'Prefabs' / (prefab + '.json')).read_bytes())
        nodes = {n['path']: n for n in data['nodes']}
        for leaf in leaves:
            path = parent + leaf
            node = nodes['/' + prefab + '/' + path]
            renderer = node['ParticleSystemRenderer']
            if not node['activeHierarchy'] or not renderer['m_Enabled']:
                raise ValueError('原包未启用此发光层 ' + path)
            material_id, = renderer['materials']
            material = library[material_id]
            colors[prefab, path] = material['name'], material['colors'][TINT]
    return colors


def apply():
    colors = source_colors()
    plans, _ = read_plans()
    found = set()
    source_prefabs = {prefab for prefab, _ in colors}
    lib = ue.GGYGONiagaraCompileLibrary
    for path in systems():
        table = plans.get(path.rsplit('/', 1)[-1], {})
        members = {name: (prefab, spec, mats) for name, (prefab, spec, mats) in table.items()
                   if prefab in source_prefabs}
        if not members:
            continue
        system = ue.load_asset(path)
        changed = False
        for name in sorted(emitters(system)):
            member = members.get(name.removesuffix('_UEFX'))
            if not member:
                continue
            prefab, spec, mats = member
            # 共用当前 Montage 配置的 Prefab 起点与原粒子延时，发射时钟与材质动画对齐。
            changed |= restore_burst_clock({'refPath': system.get_path_name()}, name, spec, 0.0)
            key = prefab, spec['path']
            if key not in colors:
                continue
            source_name, source_color = colors[key]
            gain = DISPLAY_GAIN[spec['path'].rsplit('/', 1)[-1]]
            color = {c: source_color[c] * gain for c in 'rgb'}
            color['a'] = source_color['a']
            material_path = spec['renderer']['material']
            if mats[material_path]['material'] != source_name:
                raise ValueError('UE 绘制材质与原节点不同 ' + name)
            (index, props), = [(i, data) for _, i, data in renderers(system, name)
                               if data['bIsEnabled'] and material_path in source_slots(data)]
            params = props['MaterialParameters']
            overrides = params['vectorParameters']
            current = next((v['value'] for v in overrides if v['materialParameterName'] == TINT), {})
            found.add(key)
            if all(math.isclose(current.get(c, -1), color[c], rel_tol=1e-6) for c in 'rgba'):
                continue
            other = [v for v in overrides if v['materialParameterName'] != TINT]
            override = dict(materialParameterName=TINT, value=color)
            delta = {'MaterialParameters': dict(params, vectorParameters=other + [override])}
            result = lib.authoring_set_renderer_data(system, name, index, json.dumps(delta))
            if not result.succeeded:
                raise RuntimeError(result.error)
            changed = True
        if changed:
            state = lib.compile_authoring_batch(system)
            if not state.native_ready or not state.system_valid:
                raise RuntimeError(lib.read_system_compile_diagnostics(system).export_text())
            if not ue.EditorAssetLibrary.save_loaded_asset(system, False):
                raise RuntimeError('保存失败 ' + path)
        ue.log('[AirSlashHDR] ' + path)
    if found != colors.keys():
        raise RuntimeError('空中斩发光层接线不全 ' + str(colors.keys() - found))
    ue.log(f'[AirSlashHDR] 核对 {len(found)} 个原发光层')


if __name__ == '__main__':
    apply()
