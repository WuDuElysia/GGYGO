"""按原发光层校准佩洛伊斯三连的场景 Bloom，并对齐空中斩的粒子与材质时钟。"""
import json
import sys
from pathlib import Path

import unreal as ue

ROOT = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
sys.path.insert(0, str(ROOT / 'AAADocs/Scripts'))
from align_pyrios_combo_light_and_impact import GROUND_CRACKS
from pyrios_blade_reach import update_slash_inputs
from refine_pyrios_blade import tool
from apply_pyrios_combo_source_curves import restore_burst_clock
from refine_pyrios_combat import systems
from restore_pyrios_exported_fx import BLOOM_GAINS, original_tint_delta, restore_landing_glow, emitters, read_plans, renderers, source_slots

SOURCE = ROOT / 'Saved/Codex/PyriosFXDetails'
LAYER_PATHS = {
    '03_03': ('root/andi_main/', ('HighLight_main', 'light_edge', 'line', 'bloom')),
    '03_05': ('root/Trail/rot/', ('HighLight', 'light_edge', 'Line_Side', 'Line_Side (1)', 'Shining', 'bloom')),
    '03_09': ('root/andi_main/', ('HighLight_main', 'light_edge', 'line', 'bloom')),
}
# 取自导出材质的颜色保持原 RGB 比例。以下是 UE 画面校色，范围只覆盖刀面和辉光。
DISPLAY_GAIN = {'HighLight_main': 2.0, 'HighLight': 2.0, 'light_edge': 5.0, 'line': 5.0,
                'Line_Side': 3.0, 'Line_Side (1)': 3.0, 'Shining': 2.0}


def expose_crack_tail(ref, emitter, spec):
    # 用原粒子当前最亮通道给衰减后段补曝光，沿用原 RGB 比例。原色为零时自然熄灭。
    pin = 'Particles.UEFX_SourceColor'
    if [(k, expr) for k, _, expr in spec['update'] if k == pin] != [(pin, 'Particles.Color')]:
        raise RuntimeError('地纹投影需要原粒子色 ' + emitter)
    peak = 'max(Particles.Color.r, max(Particles.Color.g, Particles.Color.b))'
    gain = 'clamp(pow(0.32 / max(0.001, ' + peak + '), 0.82), 1.0, 40.0)'
    expr = 'float4(Particles.Color.rgb * ' + gain + ', Particles.Color.a)'
    return update_slash_inputs(tool, dict(system=ref, emitterName=emitter, scriptName='ParticleUpdateScript'), {pin: expr})


def set_pyrios_camera_bloom(preview=False):
    # 玩家相机只让 HDR 亮部参与较宽的泛光，避免整片亮地面跟着抬白。
    bp = ue.load_asset('/Game/BP/Character/Player/BP_PC_Pyrios')
    pawn = ue.get_default_object(bp.generated_class())
    camera = pawn.get_component_by_class(ue.GGYGOCameraComponent)
    if not camera or camera.get_outer() != pawn or camera.post_process_blend_weight <= 0:
        raise RuntimeError('缺少佩洛伊斯自己的有效相机镜头模板')
    settings = camera.post_process_settings
    values = {'bloom_intensity': 2.8, 'bloom_threshold': 1.25, 'bloom_size_scale': 1.4}
    changed = False
    for key, value in values.items():
        if not settings.get_editor_property('override_'+key) or abs(settings.get_editor_property(key)-value) > 1e-5:
            settings.set_editor_property('override_'+key, True)
            settings.set_editor_property(key, value)
            changed = True
    if changed:
        bp.modify()
        pawn.modify()
        camera.modify()
        camera.set_editor_property('post_process_settings', settings)
        if not preview and not ue.EditorAssetLibrary.save_loaded_asset(bp, False):
            raise RuntimeError('玩家相机的 Bloom 设置保存失败')


def apply(*, bloom_only=False, preview=False):
    gains = dict(BLOOM_GAINS)
    if not bloom_only:
        for part, (parent, leaves) in LAYER_PATHS.items():
            for leaf in leaves:
                if leaf != 'bloom':
                    gains['Eff_Pyrois_Attack_Normal_'+part+'_MeleeTrail', parent+leaf] = DISPLAY_GAIN[leaf]
    resources = json.loads((SOURCE / 'materials_and_resources.json').read_bytes())
    nodes = {}
    for prefab in {prefab for prefab, _ in gains}:
        for node in json.loads((SOURCE / 'Prefabs' / (prefab+'.json')).read_bytes())['nodes']:
            key = prefab, node['path'].removeprefix('/'+prefab+'/')
            if key in gains and node['activeHierarchy'] and node['ParticleSystemRenderer']['m_Enabled']:
                nodes[key] = node
    if nodes.keys() != gains.keys():
        raise ValueError('缺少原包启用的发光层 '+str(gains.keys()-nodes.keys()))
    plans, _ = read_plans()
    found = set()
    expected = nodes.keys() | GROUND_CRACKS
    source_prefabs = {prefab for prefab, _ in expected}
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
            if not bloom_only and prefab.endswith('_MeleeTrail'):
                changed |= restore_burst_clock({'refPath': system.get_path_name()}, name, spec, 0.0)
            key = prefab, spec['path']
            if key in GROUND_CRACKS:
                changed |= expose_crack_tail({'refPath': system.get_path_name()}, name, spec)
                found.add(key)
                continue
            if key not in nodes:
                continue
            material_path = spec['renderer']['material']
            (index, props), = [(i, data) for _, i, data in renderers(system, name)
                               if data['bIsEnabled'] and material_path in source_slots(data)]
            found.add(key)
            delta = original_tint_delta(props, mats[material_path], nodes[key], resources, gain=gains[key])
            if not delta:
                continue
            result = lib.authoring_set_renderer_data(system, name, index, json.dumps(delta))
            if not result.succeeded:
                raise RuntimeError(result.error)
            changed = True
        if changed:
            state = lib.compile_authoring_batch(system)
            if not state.native_ready or not state.system_valid:
                raise RuntimeError(lib.read_system_compile_diagnostics(system).export_text())
            if not preview and not ue.EditorAssetLibrary.save_loaded_asset(system, False):
                raise RuntimeError('保存失败 ' + path)
        ue.log('[AirSlashHDR] ' + path)
    if found != expected:
        raise RuntimeError('普攻发光层接线不全 ' + str(expected - found))
    restore_landing_glow(plans, preview=preview)
    set_pyrios_camera_bloom(preview)
    ue.log(f'[AirSlashHDR] 核对 {len(found)} 个原发光层')


if __name__ == '__main__':
    apply()
