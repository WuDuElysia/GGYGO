"""@file bake_eden_leaves.py
@brief Blender 后台运行，烘焙灌木叶、草叶和花瓣的高模细节。只导出 DirectX 切线法线，不导出高模。
"""

from pathlib import Path

import bpy
import numpy as np

OUT = Path(__file__).resolve().parents[4] / 'Saved/Codex/Eden/FBX'


def profile(kind, x, t):
    """叶片半宽、主脉和表面起伏均在单个图块的局部坐标内定义。"""
    def ridge(distance, width):
        return np.exp(-(distance / width)**2)

    if kind == 'Rosette':
        span = np.minimum(t/.46, (1.-t)/.54)
        length = t - abs(x)*(.18+.19*abs(x)) + .018*np.sin(13.*t) + .032*np.sign(x)
        phase = length*8.7 + .13*np.sin(length*17.) + .03*np.cos(23.*x)
        ribs = .0032*ridge(np.sin(np.pi*phase), .235)
        fold = .029*(np.sqrt(x*x+.012)-.1)
        height = fold + .009*ridge(x, .046-.017*t) + ribs + .003*np.sin(phase*np.pi*2.)
    elif kind == 'Blade':
        span = np.clip((1.-t)/.40, .06, 1.)
        a = x/span**.64 + .022*np.sin(13.*t+x*2.)
        height = .014*ridge(a, .115)+.017*ridge(a, .52)
        height += .0018*np.cos(27.*a+1.4*np.sin(a*7.)) + .00052*np.sin(85.*a+5.*t)
    else:
        # 主体弯曲留给低模，花瓣卷边和细小放射褶由高模传递。
        span = np.interp(t, [0., .23, .54, .81, .958, 1.], [0., .53, 1., .88, .46, 0.])
        a = x/(.10+t) + .044*np.sin(t*9.+x*2.)
        height = .025*x*x + .006*np.cos(11.*a) + .0018*np.cos(28.*a+2.6*np.sin(4.*a))
        height += .00056*np.cos(65.*a+4.*t)+.012*ridge(abs(x)-span, .092)
    return height * np.clip((span-abs(x)+.15)/.15, 0., 1.) * np.clip(30.*t*(1.-t), 0., 1.)


def make_relief(scene, kind, i, j):
    n = 512
    t, u = np.mgrid[:n+1, :n+1].astype('f')/n
    z = profile(kind, (u-.5)/.46875, np.clip((t-.03125)/.9375, 0., 1.))
    xyz = np.stack((i+u, 2.-j-t, z), axis=-1).astype('f')
    start = np.arange((n+1)**2, dtype='i').reshape((n+1, n+1))[:-1, :-1]
    faces = start[:, :, None] + np.array([0, n+1, n+2, 1], dtype='i')
    mesh = bpy.data.meshes.new(kind)
    mesh.vertices.add((n+1)**2)
    mesh.vertices.foreach_set('co', xyz.ravel())
    mesh.loops.add(4*n*n)
    mesh.loops.foreach_set('vertex_index', faces.ravel())
    mesh.polygons.add(n*n)
    mesh.polygons.foreach_set('loop_start', np.arange(0, 4*n*n, 4, dtype='i'))
    mesh.polygons.foreach_set('use_smooth', np.ones(n*n, dtype=bool))
    mesh.update(calc_edges=True)
    obj = bpy.data.objects.new('High_'+kind, mesh)
    scene.collection.objects.link(obj)
    return obj


def bake():
    if not bpy.app.background:
        raise RuntimeError('请在独立的 Blender 后台进程烘焙，保留当前编辑会话')
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 1
    scene.cycles.device = 'CPU'
    # 在展开后的 UV0 上做正交投射。各图块平面留出独立外扩，避免 mip 边缘串色。
    targets = [('Rosette', 0, 0), ('Blade', 1, 0), ('Petal', 0, 1)]
    high = [make_relief(scene, *row) for row in targets]
    bpy.ops.mesh.primitive_plane_add(size=2., location=(1., 1., 0.))
    low = bpy.context.object
    low.name = 'UV0_Receiver'
    mat = bpy.data.materials.new('叶片法线投射')
    mat.use_nodes = True
    low.data.materials.append(mat)
    normal = bpy.data.images.new('EdenLeafNormal', width=2048, height=2048, alpha=False)
    normal.colorspace_settings.name = 'Non-Color'
    normal.generated_color = (.5, .5, 1., 1.)
    dest = mat.node_tree.nodes.new('ShaderNodeTexImage')
    dest.image = normal
    mat.node_tree.nodes.active = dest
    for obj in high:
        obj.select_set(True)
    result = bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT', normal_g='NEG_Y',
                                 use_selected_to_active=True, cage_extrusion=.085, max_ray_distance=.18,
                                 use_clear=False, margin=0)
    if 'FINISHED' not in result:
        raise RuntimeError('叶片法线烘焙未完成')
    pixels = np.empty(2048*2048*4, dtype='f')
    normal.pixels.foreach_get(pixels)
    pixels = pixels.reshape((2048, 2048, 4))[::-1]
    for kind, i, j in targets:
        tile = pixels[j*1024:(j+1)*1024, i*1024:(i+1)*1024, :3]
        if tile[..., 0].std() < .016 or tile[..., 2].min() < .45:
            raise RuntimeError(kind+' 未烘到有效法线或出现投射漏点')
        print('EDEN_BAKED', kind, tile.std(axis=(0, 1)), flush=True)
    normal.filepath_raw = str(OUT / 'T_EdenVenation_N.png')
    normal.file_format = 'PNG'
    normal.save()
    # 单独保留可检查的高模和投射面，不让高模进入 UE 或混入关卡导出。
    low.hide_set(True)
    low.hide_render = True
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT.parent / 'Eden_LeafRelief.blend'), compress=True)


if __name__ == '__main__':
    bake()
