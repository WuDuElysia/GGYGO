"""@file preview.py
@brief 使用星庭源工程内的摄影机检查地面、树冠、池塘与玻璃台阶。"""

import os
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_route import RISE, STRIDE

sc = bpy.context.scene
out = Path(bpy.data.filepath).parent
opt = bpy.context.preferences.addons["cycles"].preferences
opt.compute_device_type = 'OPTIX'
opt.get_devices()
for dev in opt.devices:
    dev.use = dev.type == 'OPTIX'
if '--gpu' in sys.argv and any(dev.use for dev in opt.devices):
    sc.cycles.device = 'GPU'
args = [x for x in sys.argv[sys.argv.index('--') + 1 :] if x != '--gpu']
sc.cycles.samples = int(args[0])
sc.render.resolution_percentage = int(args[1])
origins = {o.name: o.location.copy() for o in sc.objects if o.type == 'CAMERA'}
for tag in args[2:]:
    name, _, frame = tag.partition('_')
    sc.frame_set(int(frame) if frame else 1)
    sc.camera = bpy.data.objects[name]
    sc.camera.location = origins[name].copy()
    if frame:
        pos = (400 - abs(int(frame) - 400)) / 4
        sc.camera.location.x += pos * STRIDE * 0.01
        sc.camera.location.z += pos * RISE * 0.01
    sc.render.filepath = str(out / (os.environ.get('EDEN_PREFIX', 'Eden_') + tag + '.png'))
    bpy.ops.render.render(write_still=True)
