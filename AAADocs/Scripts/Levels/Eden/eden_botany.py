"""@file eden_botany.py
@brief 从叶根到尖端组织 UV0，烘焙叶脉、花丝和表皮的线性材质遮罩。保留原顶点和色调通道。
"""

import bpy
import numpy as np


def bake_venation(directory):
    """每区 1024 像素，边缘扩展 32 像素。右下留给枝、花蕊等无叶脉的表面。"""
    width = 1024
    t, u = np.mgrid[:width, :width].astype('f')
    x = (u + .5 - 512.) / 480.
    t = np.clip((t + .5 - 32.) / 960., 0., 1.)
    atlas = np.empty((2048, 2048, 4), 'f')
    atlas[:] = (0., .5, 0., 1.)

    def stroke(d, radius):
        return np.exp(-np.square(d / radius))

    def paint(i, j, veins, skin, rim):
        block = atlas[i*width:(i+1)*width, j*width:(j+1)*width]
        block[:, :, :3] = np.clip(np.stack((veins, skin, rim), axis=2), 0., 1.)

    # 侧脉在主脉两侧错开，细脉分叉并在叶缘前渐隐。
    broad = np.minimum(t/.46, (1.-t)/.54)
    edge = np.maximum(0., broad - abs(x))
    s = t - abs(x)*(.18+.19*abs(x)) + .018*np.sin(13.*t) + .032*np.sign(x)
    phase = s * 8.7 + .13*np.sin(s*17.) + .03*np.cos(23.*x)
    rib = stroke(x, .038-.023*t)
    branch = stroke(np.sin(np.pi*phase), .14) * np.clip(7.*edge, 0., 1.)
    net = stroke(np.sin(36.*x+np.cos(phase*6.28)+11.*s), .23)
    skin = .32 + .31*t + .11*np.sin(6.28*phase) + .068*net + .12*stroke(x, .17)
    paint(0, 0, .86*rib + .47*branch + .084*net, skin, stroke(edge, .043))

    # 草叶长纤维向叶尖汇拢。叶身左右明暗分开，叶脊和边缘留透光线。
    span = np.clip((1.-t)/.40, .06, 1.)
    a = x / span**.64 + .022*np.sin(13.*t+x*2.)
    fibres = .5 + .25*np.sin(27.*a+1.4*np.sin(a*7.)) + .25*np.sin(85.*a+5.*t)
    paint(0, 1, .83*stroke(a,.063)+.26*fibres**3,
          .25+.19*t+.21*stroke(a,.5)+.16*np.tanh(6.*x)+.22*fibres, stroke(abs(x)-span,.066))

    # 沿花瓣展开方向画放射丝和暖色蜜标。
    radial = x/(.10+t) + .044*np.sin(t*9.+x*2.)
    filaments = stroke(np.sin(14.*radial+1.3*np.sin(radial*4.)), .16)
    grain = np.sin(65.*radial+4.*t)*.06
    petal = np.interp(t, [0., .23, .54, .81, .958, 1.], [0., .53, 1., .88, .46, 0.])
    border = np.maximum(0., petal-abs(x))
    paint(1, 0, .58*filaments + .85*stroke(radial,.58)*stroke(t,.35),
          .15+.70*t+.13*np.cos(11.*radial)+grain, stroke(border,.079))

    tex = bpy.data.images.new('EdenVeins', width=2048, height=2048, alpha=False)
    tex.colorspace_settings.name = 'Non-Color'
    tex.pixels.foreach_set(atlas[::-1].copy().ravel())
    tex.filepath_raw = str(directory / 'T_EdenVenation.png')
    tex.file_format = 'PNG'
    tex.save()
    bpy.data.images.remove(tex)


def leaf_uv(name, mesh, indices):
    """按 Part.leaf、blade 和 star_lily 的造型顺序铺图。非叶片保留局部投影切线。"""
    if name not in ('SM_Rosettes', 'SM_Eden_MeadowRush', 'SM_Eden_StarLily', 'SM_Eden_Silkgrass'):
        return
    count = len(mesh.vertices)
    uv = np.zeros((count, 2), 'f')
    used = np.zeros(count, bool)

    def chart(start, cell, points):
        ids = np.asarray(start)[:, None] + np.arange(len(points))
        uv[ids] = (np.asarray(cell)*.5+.015625) + .46875*np.asarray(points)
        used[ids] = True

    blade = [(u, v) for v in (0., .5, 1.) for u in (0., .5, 1.)]
    if name == 'SM_Rosettes':
        # 四个三角面共用折脊，排除同一网格里的茎、枝及花心。
        starts = np.empty(len(mesh.polygons), 'i')
        mesh.polygons.foreach_get('loop_start', starts)
        rows = starts[starts+11 < len(indices)]
        base = indices[rows+2]
        rows = rows[(indices[rows] == base+4) & (indices[rows+1] == base+1)]
        pattern = [4, 1, 0, 4, 2, 1, 4, 3, 2, 4, 0, 3]
        ids = indices[rows[:, None]+np.arange(12)]
        roots = ids[np.all(ids-ids[:, 2:3] == pattern, axis=1), 2]
        if not len(roots):
            raise ValueError(name+' 未识别到灌木叶片')
        chart(roots, (0, 0), [(.5, 0), (0, .48), (.5, 1), (1, .44), (.5, .43)])
    elif name == 'SM_Eden_StarLily':
        # 每株包含花茎、三片折叶、六片花瓣、两圈花心及六枚花蕊。
        petal = [(.5, 0.)]
        for t, width in ((.23, .53), (.54, 1.), (.81, .88), (.958, .46)):
            petal.extend([(.5-.5*width, t), (.5, t), (.5+.5*width, t)])
        petal.append((.5, 1.))
        per_plant = 6+3*9+6*len(petal)+18+6*7
        if count != 7*per_plant:
            raise ValueError(name+' 花冠拓扑已变化')
        starts = np.arange(7)*per_plant
        for i in range(3):
            chart(starts+6+i*9, (1, 0), blade)
        for i in range(6):
            chart(starts+33+i*len(petal), (0, 1), petal)
    elif name == 'SM_Eden_Silkgrass':
        grass = [(u, v) for v in (0., .31, .61, .84) for u in (0., 1.)] + [(.5, 1.)]
        chart(np.arange(0, count, len(grass)), (1, 0), grass)
    else:
        chart(np.arange(0, count, 9), (1, 0), blade)

    layer = mesh.uv_layers[0].data
    result = np.empty((len(indices), 2), 'f')
    layer.foreach_get('uv', result.ravel())
    sizes = np.empty(len(mesh.polygons), 'i')
    mesh.polygons.foreach_get('loop_total', sizes)
    local = result - np.repeat(result[np.cumsum(sizes)-1], sizes, axis=0)
    result = (.75 + .19*np.tanh(local)).astype('f')
    mapped = used[indices]
    result[mapped] = uv[indices[mapped]]
    result[:, 1] = 1. - result[:, 1]
    layer.foreach_set('uv', result.ravel())
    print('EDEN_LEAF_UV', name, int(used.sum()), count, flush=True)
