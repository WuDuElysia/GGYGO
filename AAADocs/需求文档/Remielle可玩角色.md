# Remielle 可玩角色

## 当前交付

在 GGYGO_UE59 运行 [Play_Remielle.cmd](../Scripts/Remielle/Play_Remielle.cmd) 即可进入移动测试地图。独立入口使用 Remielle V4 运动副本，保留原头和原体型，未新加衣物。默认体验、地图及其他玩家角色未改。雕刻会话的 V5 单独保留，不会替换用户选定的 V4 试玩网格。

本机 Blender 工程在 `SourceArt/Characters/Remielle`。雕刻工程、预览与脚本在 `Remielle_Anatomy`，绑定工程和 [半速对照](../../SourceArt/Characters/Remielle/Remielle_V4_Motion/Remielle_AB.mp4) 在 `Remielle_V4_Motion`。原始供应文件留在来源目录。两份工作目录已迁移，雕刻和渲染会话已收到新路径。私有源文件和角色包仅在本机使用，Git 只交付工具与说明。

## 动作和形变

- 在 `Remielle_V4_Motion.blend` 中选择 Armature，可切换 V4_Base、V4_Light 与 V4_Motion。主骨姿态相同，局部惯性强度分别为零、45% 和 100%。立体深度、骨骼阻尼和位移上限按项目试调。参考片段的二维轮廓频率约为 3.0 至 3.1 Hz，不能直接推导出作者的骨骼权重。
- V4 静态表面按原变形键求值后绑定到 53 根动作骨与 11 根局部控制骨。身体保留 13,284 个控制点，每点最多 6 个有效影响，权重归一。运动副本不带原雕刻滑杆。关节、面部、发型与身体分开核对。
- 蓝图 `BP_PC_Remielle` 复用现有角色的输入、GAS、胶囊、碰撞与主动画网格。外观组件 `RemielleSurface` 无碰撞，按相同标签交给现有渲染组件。五个本角色材质槽由渲染组长按视频单独调校。角色可动验收与最终材质验收分开记录。
- `ABP_Remielle` 在无动作接管时使用本地待机序列，按主网格 WalkRun 和步态选取走、跑。启停、折返、换人和 Montage 通过 `RTG_Remielle` 的 20 条链重定向。握点偏差只传给武器显示。Spring Controller 在混合结束后驱动局部控制骨，游戏不播放 Blender 烘焙的附加位移。角色招式仍使用项目已有动作链。
- 骨架和来源动画统一用 `export_cm.py` 从米制工程临时转换成厘米导出，根骨缩放为 1。编辑工程不做放大保存。新建资产可从 [author_remielle.py](../Scripts/Remielle/author_remielle.py) 调用制作步骤，已存在角色时该入口拒绝整体覆盖。已落盘蓝图按分步制作并验证，未在现有目录上重跑全新导入。

## 验证与边界

1. Blender 5.3.1 从新目录重开 V4 雕刻和权重工程、V5 工程。运动版脸与发贴图内嵌。三档运动每隔 3 帧读回一次，共 230 个时刻，动作骨位置差为零。左大腿测区相对基础版的最大附加位移为轻微档 7.45 mm、增强档 16.55 mm。详细测量和分组见本机 `Remielle_V4_Motion/checks/measurements.json`。半速对照用 348 个连续帧，左基础、右增强。
2. UE 5.9 独立 Editor 冷启动后运行 [check_import.py](../Scripts/Remielle/check_import.py) 的 `check()`，确认网格、待机、走、跑和两张贴图的导入源都在项目内的 `Remielle_V4_Motion/work`。UE 数据在 `Saved/Codex/Remielle_V4`。独立 D3D12 游戏冷启动由 [check_game.py](../Scripts/Remielle/check_game.py) 核对正式镜头、玩家附身、骨盆高度、渲染组件和外观动画实例，证据见 `Game/game.json` 和 `Game/Play.png`。
3. 独立 PIE 用 [rem_test.py](../Scripts/Remielle/rem_test.py) 的本地玩家按键桥送入 W、左 Shift、鼠标左键、E、C 和 Z。走跑、前闪、三连、冲刺攻击、普通特殊技、双向换人和回场攻击有记录。用 `python AAADocs/Scripts/Remielle/review_motion.py` 复核 Units、Walk、Combo、Squad、Cold 五组共 2,176 帧，含 5 个局部骨的动态位移。没有把任何按键测试当作真人设备、联机或 Cook 验收。
4. 初次 `Try1` 的 FBX 根骨带百倍缩放，角色在待机缩小、重定向时飞出画面，离线校验第 47 帧可复现拒绝。修正厘米制导出后重新导入并复测。初次 `Standalone` 在游戏进程读取编辑器专属导入数据失败，随后分离为 Editor 的路径检查与独立游戏的运行检查。编辑器启动时记录过 `LogAutomationTest: Condition failed`，制作时临时世界记录过移动组件未就绪，未将本次结果解释为完整自动化套件通过。
