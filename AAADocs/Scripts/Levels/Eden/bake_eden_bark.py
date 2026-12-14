"""@file bake_eden_bark.py
@brief 在 Blender 后台雕出可平铺的纵裂树皮，烘焙 DirectX 法线和裂隙、厚度、附生物遮罩。
"""

from pathlib import Path

import bpy
import numpy as np

OUT = Path(__file__).resolve().parents[4] / 'Saved/Codex/Eden/FBX'


def surface(n):
    """沿生长方向拉长的片状树皮。用周期噪声扭曲胞元，周边与中心分别控制剥落、隆起。"""
    rng = np.random.default_rng(184)
    t, s = np.mgrid[:n+1, :n+1].astype('f')/n

    def noise(x, y, w, h):
        grid = rng.standard_normal((h, w)).astype('f')
        x, y = (x*w)%w, (y*h)%h
        i, j = x.astype('i')%w, y.astype('i')%h
        a, b = x-np.floor(x), y-np.floor(y)
        a, b = a*a*(3.-2.*a), b*b*(3.-2.*b)
        return (grid[j,i]*(1.-a)+grid[j,(i+1)%w]*a)*(1.-b) + (
            grid[(j+1)%h,i]*(1.-a)+grid[(j+1)%h,(i+1)%w]*a)*b

    x = s+.019*noise(s,t,5,3)+.009*noise(s,t,14,7)+.0025*noise(s,t,43,21)
    y = t+.029*noise(s,t,9,5)+.004*noise(s,t,38,20)
    def plates(w, h):
        # 周期接缝两端共享相同的相邻胞元。
        centers = rng.uniform(.09,.91,(h,w,2)).astype('f')
        a, b = x*w, y*h
        i, j = np.floor(a).astype('i'), np.floor(b).astype('i')
        first = np.full_like(s, 100.)
        second = first.copy()
        for dy in range(-1,2):
            for dx in range(-1,2):
                center = centers[(j+dy)%h,(i+dx)%w]
                d2 = (a-i-dx-center[:,:,0])**2 + (b-j-dy-center[:,:,1])**2
                second = np.minimum(second, np.maximum(first, d2))
                first = np.minimum(first, d2)
        return np.sqrt(second)-np.sqrt(first)

    gap, secondary = plates(12,6), plates(31,11)
    grain = noise(x,y,64,11)
    peel = np.clip(.56+.28*noise(x,y,10,5)+.15*grain,0.,1.)
    crack = np.exp(-(gap/.113)**2)
    rib = np.exp(-((gap-.21)/.11)**2)*peel
    fissure = np.exp(-(secondary/.087)**2)*np.clip(.53+.36*grain,0.,1.)
    scale = noise(x,y,16,6)*.33+noise(x,y,32,12)*.21
    lichen = noise(s,t,6,4)*.51+noise(s,t,16,12)*.29+noise(s,t,63,55)*.14
    z = .0051*scale-.0067*crack+.0029*rib-.0016*fissure+.00084*grain
    z += .00034*noise(x,y,134,41)
    masks = np.stack((1.-.72*crack-.29*fissure, .49+.28*scale+.34*rib+.07*grain, .48+.33*lichen),axis=-1)
    return s, t, z.astype('f'), np.clip(masks,0.,1.).astype('f')


def bake():
    if not bpy.app.background:
        raise RuntimeError('请用独立的 Blender 后台进程制作')
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 1
    scene.cycles.device = 'CPU'
    n = 1024
    s,t,z,masks = surface(n)
    if max(abs(z[-1]-z[0]).max(), abs(z[:,-1]-z[:,0]).max()) > .0001:
        raise RuntimeError('树皮接缝未闭合')
    mesh = bpy.data.meshes.new('Cambium')
    xyz = np.stack((s, t*2., z),axis=-1).astype('f')
    a = np.arange((n+1)**2, dtype='i').reshape(n+1,n+1)[:-1,:-1]
    faces = a[:,:,None]+np.array([0,1,n+2,n+1],dtype='i')
    mesh.vertices.add((n+1)**2)
    mesh.vertices.foreach_set('co', xyz.ravel())
    mesh.loops.add(4*n*n)
    mesh.loops.foreach_set('vertex_index', faces.ravel())
    mesh.polygons.add(n*n)
    mesh.polygons.foreach_set('loop_start', np.arange(0,4*n*n,4,dtype='i'))
    mesh.polygons.foreach_set('use_smooth',np.ones(n*n,dtype=bool))
    mesh.update(calc_edges=True)
    source = bpy.data.objects.new('High_Cambium',mesh)
    scene.collection.objects.link(source)
    bpy.ops.mesh.primitive_plane_add(size=1.,location=(.5,1.,0.))
    receiver = bpy.context.object
    receiver.scale[1] = 2.
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    mat = bpy.data.materials.new('古树树皮烘焙')
    mat.use_nodes = True
    receiver.data.materials.append(mat)
    lookup = bpy.data.images.new('T_EdenCambium',width=n,height=n,alpha=False)
    lookup.colorspace_settings.name='Non-Color'
    rgba = np.ones((n,n,4),'f')
    rgba[:,:,:3] = .25*(masks[1:,1:]+masks[:-1,:-1]+masks[1:,:-1]+masks[:-1,1:])
    lookup.pixels.foreach_set(rgba.ravel())
    normal = bpy.data.images.new('T_EdenCambium_N',width=n*2,height=n*2,alpha=False)
    normal.colorspace_settings.name='Non-Color'
    dest = mat.node_tree.nodes.new('ShaderNodeTexImage')
    dest.image = normal
    mat.node_tree.nodes.active = dest
    source.select_set(True)
    result = bpy.ops.object.bake(type='NORMAL',normal_space='TANGENT',normal_g='NEG_Y',
                                 use_selected_to_active=True,cage_extrusion=.034,max_ray_distance=.072,margin=0)
    if 'FINISHED' not in result:
        raise RuntimeError('古树高模烘焙失败')
    values=np.empty(4*(n*2)**2,dtype='f')
    normal.pixels.foreach_get(values)
    pixels = values.reshape(-1,4)[:,:3]
    if pixels[:,0].std()<.04 or np.min(pixels[:,2])<.48:
        raise RuntimeError('法线没有起伏或有投射漏点')
    for image in (lookup,normal):
        image.filepath_raw=str(OUT/(image.name+'.png'))
        image.file_format='PNG'
        image.save()
    print('EDEN_CAMBIUM',len(mesh.polygons)*2, pixels.std(axis=0), flush=True)
    receiver.hide_set(True)
    receiver.hide_render=True
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT.parent/'Eden_Cambium.blend'),compress=True)


if __name__ == '__main__':
    bake()
