"""仅在开发者目录生成手绘第一段的独立预览，沿用蓝焰材质与 Niagara 结构。"""
import runpy
from pathlib import Path
import unreal as ue

HERE = Path(__file__).resolve().parent
Trail = runpy.run_path(str(HERE/'trail.py'))['Trail']
base = runpy.run_path(str(HERE.parent/'author.py'))
assets = base['assets']


def make(trail, version):
    if not version.isdigit():
        raise ValueError('使用本机草图的数字版本号')
    folder = '/Game/Developers/FXSketch/Arc'+version
    meshes = {k:assets['surface'](k=='Wake',folder,trail) for k in ('Edge','Wake')}
    materials = {k:assets['material'](k,folder,trail) for k in ('Edge','Wake')}
    materials['Ember'] = ue.load_asset(assets['FX']+'/M_BlueArc_Ember')
    if not materials['Ember']:
        raise RuntimeError('未找到共享火屑材质')
    return base['build'](meshes, materials, folder, trail)
