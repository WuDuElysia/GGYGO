"""@file eden_soil_layers.py
@brief 星庭地表图层。材质制作与独立游戏检查共用，不依赖编辑器的材质图类型。
"""

# 名称、材质实例分组、每次平铺的米数、从世界 XY 到贴图 UV 的旋转。
LAYERS = (
    ('Loam', '01 林地泥土', 2.18, (.96, .28)),
    ('Shingle', '02 湿泥碎石', 1.48, (.6, -.8)),
    ('Petals', '03 落瓣细土', 1.86, (.8, .6)),
    ('Sod', '04 低草', 1.87, (.28, -.96)),
)

TEXTURES = {f'T_Eden{layer}_{channel}': channel for layer, *_ in LAYERS for channel in ('BC', 'N', 'ARH')}
TEXTURES['T_EdenSoilRegions'] = 'ARH'  # 与线性遮罩共用压缩设置。
