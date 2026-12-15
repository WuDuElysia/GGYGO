# 特效与音效接线：普攻、技能、冲刺和转身

**2026-12-16 全身动作接管与移动表现恢复**　UE 5.9 当前工程已修复跑步接攻击后脚步不停的问题。第二刀松开方向后，第三刀收招同一段 2.26 秒内的跑步声由 11 次降至 0 次。持方向时，动作交回移动后脚步正常恢复。[完整录音，先修复前再修复后](../../Saved/Codex/PyriosAttackSteps_20261216/cold_full_compare.wav) · [接管规则及验收](#全身动作如何交还移动)

**2026-12-13 项目动作验收**　正式三刀落地和 Rush 双挥使用项目自制音效，Rush 两段轨迹跟随刀尖。第三刀空挥也有落地声，敌方命中 Cue 仍由伤害链触发。普通和强化特殊技共用正式 E，动作声改由原播放窗口管理。下方早期样本中的缺声、临时授予与参考素材要求保留作历史记录。本批以用户选定的项目配置为准。[双端资源、动作音画及边界](Pyrios移动与攻击动画节点.md#2026-12-13-正式资源与动作音画) · [两段轨迹录音](../../Saved/Codex/ActionCoverage_20261213/play/run/master.wav)

**UE 5.9 当前状态**　2026-12-01 起，Pyrios 特效按绝区零实际使用的资源、条件和着色行为验收。普攻、特殊技、强化特殊技已恢复一批原绘制层并通过单机实打，角色全部特效的视觉还原仍在进行。

**本次佩洛伊斯特效还原的验收要求**　佩洛伊斯每个动作的正式特效均使用对应的绝区零导出 Prefab、网格、纹理、材质和曲线。以实际动作调用确定播放条件，以原 Prefab 的父子变换和模拟空间确定局部挂点与尺寸。原片用于实机对照验收。原片没有的附加表现不添加，缺失的挂点、时序或渲染证据注明来源和不确定性。亮度等用户指定调整落在对应原资产的 UE 绘制层。

## 2026-12-08 全动作 FX 核对与强化切入

原包 `Pyrois_Attack_Normal_Enhance_03_MaterialEffect` 的同一个 `MaterialModifier` 对两把武器应用二次发光。原制作脚本覆盖三个强化普攻状态，遗漏两个强化切入状态。已补写第一段 `SwitchIn_Attack_Ex_01_01` 从第 60 帧到片段结束，第二段 `SwitchIn_Attack_Ex_01_02` 从第 0 帧到第 30 帧前。第二段写在其独立状态变体。原武器材质的颜色和强度沿用工程已有实现。[制作脚本](../Scripts/wire_pyrios_weapon_forms.py) · [修改前后曲线](../../Saved/Codex/PyriosAllActionFX_20261208/emission_readback.json)

在 UE 5.9 D3D12 的正式玩家角色上播放这两个片段，武器材质参数在第一段第 59／60 帧从 0 变为 1，第二段第 29／30 帧从 1 变为 0。两个边界共 21 张连续视口截图。另在 `L_Movement_Test` 经玩家输入分别打完三连、特殊技和强化特殊技，连续视口 555／387／337 帧，命中 3／3／5 次，三个场次均自然收招并释放特效。两种特殊技通过原测试夹具在内存中临时授予。这轮未验联机与 Cook。[切入边界图](../../Saved/Codex/PyriosAllActionFX_20261208/switch_boundaries.jpg) · [材质逐帧读回](../../Saved/Codex/PyriosAllActionFX_20261208/emission_playback.json) · [玩家输入录像](../../Saved/Codex/PyriosAllActionFX_20261208/玩家动作特效.mp4) · [实打结果](../../Saved/Codex/PyriosAllActionFX_20261208/SkillPlayback/run.json)

本机 3.4.0 的 57 份配置已逐个解出。两份控制器分别完整解析出 102 个状态、99 个 Clip 槽。前闪、后闪、TurnBack 的状态分别指向各自的身体动作。前闪到 Run_Loop 的条件含移动状态和第 18 帧阈值，已交 Movement。四个 TurnBack 和五个前后闪 Prefab 已在导出中定位；动作触发这些烟雾、拖尾的帧、挂点及停止条目仍缺。长待机已找到两个实际 AttachEffect 调用，起手第 149 帧进入尘粒窗口，循环态进入时挂武器 A 闪光；两态均配置唯一尘粒 Modifier。独立 Prefab、条件调用和接入 UE 的系统分别可查。[状态与条件](../../Saved/Codex/PyriosAllActionFX_20261208/action_bindings.json) · [控制器过渡](../../Saved/Codex/PyriosAllActionFX_20261208/controller_4238237749.json) · [原包调用](../../Saved/Codex/PyriosAllActionFX_20261208/calls.json) · [导出 Prefab](../../Saved/Codex/PyriosAllActionFX_20261208/sources.json)

### 长待机起手与循环

两套长待机特效已接入正式角色蓝图。原配置让起手和循环共用唯一尘粒实例，循环态另在 `Ctr_Weapon_A_01` 挂武器闪光。角色蓝图指定系统和挂点，身体动作曲线给出启停窗口。通用 C++ 组件在骨骼姿态更新后读曲线，跨片段维持同一实例，在曲线关闭或角色退出时清理。两套 Niagara 共 14 个启用的发射器。实测发现原包每个发射器最多保留一个活粒子，原转换器遗漏该上限，导致地面投影很快用尽材质实例并退出。导入器现保留原 `maxNumParticles`，两套资产已按源值写回。[角色配置](../Scripts/wire_pyrios_afk_fx.py) · [播放组件](../../Source/GGYGO/FX/Components/GGYGOAnimationCurveFXComponent.cpp) · [发射器读回](../../Saved/Codex/PyriosAllActionFX_20261208/afk_limits.json)

UE 5.9 D3D12 在正式玩家角色上通过临时 Montage 播放两个原动作，连续读取 102 个渲染帧。起手第 148 帧没有尘粒，第 149 帧组件已挂上，下一帧 Niagara 进入激活状态。切到循环时沿用同一尘粒，武器 A 闪光启用，两层跨循环边界保持同一实例，打断后全部释放。录像跳至循环末端以覆盖重复边界。项目资产引用查询未找到这两个身体动作的引用者，自动进入长待机仍待接通；原脚本的精确淡出时长也待核。[半速实拍](../../Saved/Codex/PyriosAllActionFX_20261208/长待机动作边界.mp4) · [逐帧实例与挂点](../../Saved/Codex/PyriosAllActionFX_20261208/afk_playback.json) · [动作引用查询](../../Saved/Codex/PyriosAllActionFX_20261208/afk_referencers.json)

### 前后闪避、TurnBack、Rush 和强化切入的剩余调用

前闪两份、后闪三份、TurnBack 四份 Prefab 均已按各自序列化文件核回直接网格、材质和纹理。九份中共 45 个发射器通过离线制作检查，后闪 `03_Trail` 和 TurnBack `02_Smoke` 两份已通过完整渲染制作预检。两者仍缺从动作到 Prefab 的实际起止帧与挂点。TurnBack `03_Trail` 的原屏幕特效组件还写有 `Avatar_Default_RadialBlur_02`；跟随组件里的 `StageCollider` 是原序列化文本，字段定义已剥离。其余绘制层仍有体积阴影、材质变体和速度朝向未核定。已对 20 份能用原 Animator 身份确认的角色资源文件补查 51,653 个对象，未找到指向九份资源的动作调用。[制作状态及逐层缺项](../../Saved/Codex/PyriosAllActionFX_20261208/motion_material_status.json) · [两份完整制作预检](../../Saved/Codex/PyriosAllActionFX_20261208/motion_ready_batch.json) · [跟随与屏幕特效字段](../../Saved/Codex/PyriosAllActionFX_20261208/motion_plugin_fields.json)

两份原控制器中，前闪、后闪、TurnBack、Rush 主体与收招、普攻第三段主体与收招这七个状态都引用同一份 `StateNormalizedTime` 行为。对应的七个身体 Clip 的 `m_Events` 均为空。前闪第 18 帧用于判断能否转入跑步。另查本机 80 份可读输入的 AssetBundle 预加载表，九个前后闪和 TurnBack 特效根只出现在各自的资源条目里。用根对象编号反查组件时，命中均为组件指回所属 GameObject。仍缺动作选择哪层烟雾或拖尾、何时挂到哪根骨骼，以及打断时何时停止的调用记录。[状态与身体 Clip](../../Saved/Codex/PyriosAllActionFX_20261208/action_state_refs_20261211.log) · [资源预加载引用](../../Saved/Codex/PyriosAllActionFX_20261208/action_preloads_20261211.tsv)

Rush 的 `Pyrois_WeaponControl` 从主体第 3 帧开启直剑窗口，收招对应条目的下界为 0、上界为 53。`TransitionEffect02Modifier.OnRemoved` 按武器条件在 `Ctr_Weapon_A_01` 播放 `Common_02_MOD` 或 `Common_03_MOD`。主刀光的 `Eff_Pyrois_Attack_Rush_01_Trail` 内部有 Animation 组件，设定为自动播放默认刀光 Clip。按该 Prefab、刀光 Clip 和 `Rush_01_X-Weapon` 的独立资源地址反查，尚未定位身体动作创建主刀光的记录，触发帧和挂点仍未知。`Common_01/02/03_MOD` 的原网格、纹理、材质和自动播放曲线已核过，换武器层的材质变体、碎片继承速度及金色分支的深度绘制仍待核。跑步中按普攻的入口由动画线在第四个连段步骤实施。[武器条件与动作](../../Saved/Codex/PyriosAllActionFX_20261208/action_bindings.json) · [默认 Clip 与资源地址检索](../../Saved/Codex/PyriosAllActionFX_20261208/rush_addresses_20261211.tsv) · [Rush 动作配置](Pyrios移动与攻击动画节点.md)

强化特殊技原 `GoldenModifer` 的状态窗是第 0–90 帧。实打读回原 `09_MOD` 确实挂在武器 A。精确的原淡出完成帧未确认。另外两段切入 `SwitchIn_Attack_Ex_02/03` 的金色武器调用各自从第 0 帧开始，原上界分别为 45 和 130，挂点均为武器 A。两份 Prefab 指向同一 CAB 和 Clip 对象；当前安装有两份不同的原位置曲线，最后一个关键帧分别在第 60 帧与 99 帧。旧目录所列的单一来源已迁移，两份数据均已保留。正式工程尚缺这两套金色系统。[切入候选版本与渲染缺项](../../Saved/Codex/PyriosAllActionFX_20261208/golden_switch_versions.json) · [强化特殊技实机挂点](../../Saved/Codex/PyriosAllActionFX_20261208/SkillPlayback/ExSpecial/observations.json)

## 走跑脚步、普通三段落剑声与泛光

### 全身动作如何交还移动

复现路径为按住 W 前闪接跑，按主攻出 Rush，第二刀松开 W，再接第三刀。修复前，全身 Montage 权重为 1 时，底层走跑播放器还在发脚步通知。攻击期间共新建 42 个脚步音源。第三刀收招的 11 次起音在母线上都能匹配到跑步采样。改动只在动作接管、移动段和动画图的交接处，不改声音资产和全局音量。

- 动作位移源安装成功后，CMC 结束旧移动段，清掉旧收步和转身锁，保留当前有效输入与接跑请求。动作交还后按当前请求重新选段。
- 全身 `ActionPoseSlot` 继续更新底层姿态，在接管期间过滤 Source 分支允许被过滤的通知。Montage 自身的动作声与取消窗照常派发。按移动源时间触发表现的蓝图通过 `QueryMotionPose` 遵守同一边界。
- 只改 CMC 和 Slot 的首轮验证仍发现人物停稳后继续播步行声。原因是起步和走跑原先只能经 Stop 回待机。正式 `ABP_Pyrios` 的 EnterMove、Moving 现可在移动段为 None 时直接回 NotMoving，新边沿用原停止回待机的 0.1 秒混合。Conduit 按 WalkStart 或 WalkRun／TurnBack 分流。原八条边保留，正常收步仍由 CMC 选择。[冷启动读回十条边](../../Saved/Codex/PyriosAttackSteps_20261216/cold_graph.json)

在 `L_Movement_Test` 用 UE 5.9 D3D12 PIE 按正式键验证。单机覆盖 14 组，包括起步攻击、跑步连段、普通和强化特殊技、前后闪、取消、转身中断与重入、正常走跑和收步。强化由八次普攻有效命中蓄能。三人同进程验证起步攻击、连段及普通特殊技的持键与松键共五组，操作端、监听服务器和旁观端均核对动作与新增音源。冷启动复测七组单机和两组联机。独立姿态覆盖试验另计，保留底层跑步的 72 帧内无新增脚步，前后均有脚步。未测独立进程弱网、Cook 或实际扬声器输出。

[按键回执汇总](../../Saved/Codex/PyriosAttackSteps_20261216/results.json) · [修复前母线匹配](../../Saved/Codex/PyriosAttackSteps_20261216/Anim/rush_mid/matches.json) · [修复后连段](../../Saved/Codex/PyriosAttackSteps_20261216/ColdPIE/rush_mid/result.json) · [十项自动化](../../Saved/Codex/PyriosAttackSteps_20261216/Units.log)

首轮收招后仍有脚步的回执保留在 `PyriosAttackSteps_20261216/After` 和 `Network`。第二轮 `GraphPIE/rush_hold` 的按键早于实际 35/60 秒开窗，未接上第二刀。测试改在 0.60 秒按键后，用 `ColdPIE/rush_hold` 和 `ColdNetwork/rush_hold` 验证接续。正常收步按完整片长观察。重复播放同一普攻按时间回起点、按键和能量变化核验。录音对比取两个新进程各自首场的同长母线，第三刀起点相差一帧。UE 初始化阶段仍有历史 `Condition failed` 日志，所选自动化逐项结果均为 Success。

[定向制作脚本](../Scripts/wire_pyrios_action_recovery.py)默认只检查，确认原有接线后用 `run(inspect_only=False, save_asset=True)` 只保存角色 ABP。正式包在本机已有其它未提交图和相位回调，不能单独替换到缺少这些依赖的分支。独立编辑器中用[按键观察脚本](../Scripts/observe_pyrios_action_steps.py)的 `run(新目录, 用例列表, players)` 采集，单机填 1，三人填 3。等目录中出现 `done` 后用 [verify_pyrios_action_steps.py](../Scripts/verify_pyrios_action_steps.py) 核对各次目录。

### 移动脚步的声音来源

走路和跑步各使用原 Wwise 角色分支在已导出地表中共有的四个脚步采样。六段移动动画按踝骨、趾骨进入支撑的帧触发声音，随当次落地的脚移动。UE 5.9 单机从起步、跑步切到步行再刹停，录得连续 22 次左右脚交替，站稳后安静。[制作脚本](../Scripts/wire_pyrios_footsteps.py) · [脚步录音](../../Saved/Codex/PyriosSoundLight_Dec05/Footsteps.wav) · [落脚记录](../../Saved/Codex/PyriosSoundLight_Dec05/Footsteps/steps.log)

TurnBack 跑出段沿用角色蓝图的移动更新回调，按实际姿态时间在左右脚骨播放同一跑步 SoundCue。UE 5.9 单机连续两次转身，修复前每次缺五声，修复后每次录到左、右、左、右、左五声。接地到母线起音约 33 毫秒，回到普通跑步后声音连续，停稳后保持安静。[前后试听](../../Saved/Codex/PyriosTurnFoot/转身脚步_前后对照.wav) · [数据与边界](../../Saved/Codex/PyriosTurnFoot/交付记录.md)

修复 UE 5.9 实机混音导出路径。单机三连命中三次，靶生命由 1000 降至 940。第三段起刀声在打靶与空挥时均可辨认，命中音只在击中时出现。第三段起刀采样约 0.625 秒后已接近静音，约 0.8 秒落剑时仍缺独立音效。按 12 个原 Wwise 事件的名称及 ID 检索基础包和补丁内 94,078 份 TextAsset，仅在两份声音索引找到匹配，落剑声的选样和触发帧待核。[带声实机打靶](../../Saved/Codex/PyriosSoundLight_Dec05/Pyrios_Combo_Audio.mp4) · [原包检索](../../Saved/Codex/PyriosSoundLight_Dec05/package_scan.log)

在第三段起刀后 0.883 秒和 1.083 秒，用同一机位比较砸地的正式 Bloom 与关闭 Bloom 画面。正式 Bloom 会扩散蓝白亮部，深色地面也使裂纹周围的余光更可见。原材质包含半分辨率透明特效路径，UE 当前按全分辨率绘制。原版最终合成和色调映射仍缺同条件数据，尚不能量化两条渲染管线对亮度差异的贡献。[同机位泛光和地面对照](../../Saved/Codex/PyriosSoundLight_Dec05/Bloom.jpg)

本次步行演示在移动测试场从起步录到停稳。角色以 Walk 速度 200 移动，记录到左右脚的 23 次播放，声音取自同一场游戏的主混音。[带声步行实机](../../Saved/Codex/PyriosGroundAudioHalfRes/Pyrios_Walking.mp4)

原包控制器的普通第三段与收招状态都绑定同一个 `MoleMole.StateNormalizedTime`。该实例的序列化数据中没有音频事件和触发帧。按片段和 Prefab 的对象引用以及 12 个 Wwise 事件号码复查，仍缺少从这两个状态到砸地声音的调用。正式工程的独立落剑声待接。[原状态、片段及行为映射](../../Saved/Codex/PyriosGroundAudioHalfRes/state_rows.log) · [调用检索](../../Saved/Codex/PyriosGroundAudioHalfRes/slam_links.log)

补查普通第三段的拟音分支。`Play_SFX_Char_Foley_Pyrois_Attack_Normal_03_End` 的 Wwise ID 为 791941840。当前安装包的事件 Bank 指向唯一 Play 动作、声音对象和媒体 613259373。解码得到 6.015 秒单声道音频，约 0.81 秒开始出声，较重的两处在 1.05 和 2.54 秒。这些时间均从音频文件开头算起。[单独试听](../../Saved/Codex/PyriosGroundAudioHalfRes/SlamRetrace/Foley_Normal03_End.wav) · [事件与媒体](../../Saved/Codex/PyriosGroundAudioHalfRes/SlamRetrace/Foley_End_Wwise.txt)

此前核对的 13 个事件包括六个 Skill、六个 Impact 和一个收招 Foley，遗漏了独立的 `Play_SFX_Char_Effect_Pyrois_Attack_Normal03_3_Landing`。3.4.0 原包中，这个事件的 ID 是 `1364618643`。事件 Bank `543191634` 的唯一 Play 动作指向声音对象 `819929196`，媒体 Bank `337077662` 收录其 WEM `452895760`。至此已核到 14 个事件，旧试听包收录此前的 13 份。[Landing 事件与两份 Bank 的读回](../../Saved/Codex/PyriosGroundAudioHalfRes/SlamRetrace/OriginalPackage/Normal03_Landing_Bank_Readback.log) · [此前 13 份试听包](../../Saved/Codex/PyriosGroundAudioHalfRes/SlamRetrace/OriginalPackage/Pyrois_Normal03_原包音频.zip)

反查 Landing 的完整名称、名称末段及事件 ID，覆盖 42 份基础和补丁配置块，以及 38 份角色、特效和内置资源输入。ID 只出现在基础与补丁的 `AudioResourceData` 声音索引。57 份已解的角色及通用配置中有 7 处显式声音调用，分别涉及主角选择、闪避支援和怪物效果音。另有一个 Silence 补丁块 `1781766655.blk`，现有 AnimeStudio 未读出序列化对象，覆盖范围不含该块。[对象命中及未读输入](../../Saved/Codex/PyriosAllActionFX_20261208/action_caller_lookup_20261211.tsv) · [显式声音调用](../../Saved/Codex/PyriosAllActionFX_20261208/action_sound_keys_20261211.tsv)

普通第三段主体、收招以及特效 `02_Hit`、`07_Hit`、`08_Hit` 的动画事件表均为空。逐个遍历 19 个第三段特效 Prefab 的组件后，未见 AudioSource 或显式音频脚本。第 10 帧可追到换剑和过渡特效。仍缺动作在落地时发出 Landing 事件或间接声音键的记录，具体触发帧、空挥是否播放及是否要求命中均待核。[角色动画绑定](../../Saved/Codex/PyriosGroundAudioHalfRes/SlamRetrace/OriginalPackage/clip_bindings.log) · [特效动画事件](../../Saved/Codex/PyriosGroundAudioHalfRes/SlamRetrace/OriginalPackage/fx_clips.log) · [19 个 Prefab 的组件](../../Saved/Codex/PyriosAllActionFX_20261208/normal03_prefab_components_20261211.tsv)

原包的 `BlitForOffScreenParticles` 将粒子 RGB 加到按透射率衰减的场景 RGB 上。着色程序提供普通采样和四重多重采样两类路径，后者在一个半分辨率像素覆盖的 2×2 输出像素中分别取不同样本。`Nap Bloom` 另有亮部提取和高斯模糊。原游戏砸地当帧选用的路径和 Bloom 参数仍待核。

UE 5.9 D3D12 在固定机位分别以 100% 和 50% 透明层分辨率实打，均三次命中并自然收招。GPU 记录的扭曲前透明层绘制区域从 702×395 降到 351×197，两次均为单样本。本次 50% 双线性合成的落地竖弧和地纹余光更弱，正式工程沿用全分辨率。对照录像按实际渲染帧对齐，音轨取自左侧全分辨率实打。[同机位带声三连](../../Saved/Codex/PyriosGroundAudioHalfRes/Pyrios_Slam_Full_Half.mp4) · [GPU 绘制区域与采样数](../../Saved/Codex/PyriosGroundAudioHalfRes/gpu_sizes.log)

## 全动作的双剑显隐

角色战斗模型默认藏起两把剑，只有原包要求显示的动作窗口才亮剑。按动画控制器的实际片段引用对应到 UE：`Pyrois_WeaponControl` 有 51 个这样的状态，`AvatarSkill_Pyrois` 另给七段处决全程显示长弧刃。本机 119 段角色动画的原始绑定只有 Transform 和 Animator，没有额外的 Renderer 显隐轨或动画事件。[各状态对应的动画与原包帧窗](../Assets/Pyrios/Rendering/Pyrois_WeaponWindows.json)

以下帧号从各动作或收招片段的开头按 60 Hz 计数，区间结束帧起即收剑。普通站立、跑走与前后闪避双剑隐藏。长待机第 5 帧和冲刺攻击第 3 帧出现直剑，突击支援第 8 帧出现直剑。强化特殊技第 90 帧收起长弧刃。反弹子弹和它的收招共用一个原动画，后一状态前 6 帧同时显示双剑，随后只留长弧刃。濒死和死亡也共用一个原动画，濒死藏剑，死亡从起手持长弧刃到第 290 帧。共用片段而显隐或发光不同的四个状态在 UE 的 `Animation/StateVariants` 下有独立资产。

UE 5.9 D3D12 单机在实际玩家身上检查 119 段身体动作和四个状态变体，共 549 个采样点，剑身与描边一致。三连实打命中三次，结束后普通待机持续藏剑。特殊技、强化特殊技在测试局临时授予后从输入触发，分别命中三次、五次。七个处决 Sequencer 分别播放，开场均显示长弧刃。未开放的状态以动作播放验证，联机、Cook 和原版独立 UI 场景的外部显隐控制未验证。[实机显隐对照](../../Saved/Codex/PyriosComboSourceCurves/WeaponAllActions/Pyrios_Weapon_Windows.jpg) · [三连从出剑到回待机](../../Saved/Codex/PyriosComboSourceCurves/WeaponAllActions/Pyrios_Weapon_Hide_Combo.mp4) · [状态采样](../../Saved/Codex/PyriosComboSourceCurves/WeaponAllActions/play_test.log) · [处决预演](../../Saved/Codex/PyriosComboSourceCurves/WeaponAllActions/cinematic_test.log)

## 普通与强化普攻的双剑切换

按原包 `Pyrois_WeaponControl` 的 60 Hz 动作帧接入两把剑。普通一段第 2 帧显直剑，二段沿用直剑，三段第 9 帧仍持直剑，第 10 帧起换为长弧刃。强化一至四段均从起手持长弧刃。原模型的直剑是 `Pyrois_Weapon_02`（A 骨链），长弧刃是 `Pyrois_Weapon_01`（B 骨链）。UE 导入后两把共用同一材质槽，按各自蒙皮三角形的 UV 分区控制显隐，角色描边读取同一动画曲线。时间均按动作本身计算。[制作脚本](../Scripts/wire_pyrios_weapon_forms.py)

原包 `Pyrois_Attack_Normal_Enhance_03_MaterialEffect` 对两把剑应用相同的二次发光。强化第三段第 45 帧开启，该段收招和强化第四段的前 30 帧开启，第 30 帧关闭。普通三连尚无对应材质调用证据。实机使用武器原材质的二次发光分支，原材质特效覆盖的具体色值与强度仍未获得。[同姿态发光开关对照](../../Saved/Codex/PyriosComboSourceCurves/WeaponSwitch/Pyrios_Weapon_Glow_AB.jpg)

UE 5.9 增量编译通过。Windows D3D12 单机正式攻击键打完三连，各段均命中，靶生命 1000 → 990 → 970 → 940，自然收招。555 帧连续录制中剑身和描边同步切换。强化四段及各段收招用实际玩家的 FullBody 槽播放原动作，核对了武器与发光窗口。强化段的按键和命中、联机和 Cook 均未验。[普通三连实打慢放](../../Saved/Codex/PyriosComboSourceCurves/WeaponSwitch/Pyrios_Weapon_Normal_Slow.mp4) · [强化动作慢放](../../Saved/Codex/PyriosComboSourceCurves/WeaponSwitch/Pyrios_Weapon_Enhanced_Slow.mp4) · [实机日志](../../Saved/Codex/PyriosComboSourceCurves/WeaponSwitch/verify.log)

## 二、三段普攻的 Prefab 局部变换

二段 `02_01_Trail` 的七个弧面继承 `root/Trail` 的原局部缩放 (1, 0.47, 1)，再继承 `rot` 的 0.8 倍缩放及默认片段的 12 个旋转键。原材质控制弧尾透明度。移除项目此前按画面加的缩放、抬腕偏移和弧尾裁切。

三段空间斩恢复各 Prefab 的父子变换、网格枢轴和模拟空间。`03_05_MeleeTrail` 的 `root/Trail` 原局部位置为 (−0.295, 1.69, −0.092)，其下 `rot` 使用默认片段的 7 个旋转键。`03_07_Hit` 的 `root_MeleeTrail` 等比缩放为 0.7；同路径下两个 `Line (2)` 按 Transform 指向的 GameObject 分开处理，一个沿 X 偏移 0.11，另一个沿 Z 偏移 2.49066 并在 X 轴镜像。残影的位移动画只作用于原曲线指定的子树。这里的数值按 Unity 原局部坐标记录，制作脚本负责 UE 的轴向和厘米换算。[二段原 Prefab](../../Saved/Codex/PyriosFXDetails/Prefabs/Eff_Pyrois_Attack_Normal_02_01_Trail.json) · [三段空间斩原 Prefab](../../Saved/Codex/PyriosFXDetails/Prefabs/Eff_Pyrois_Attack_Normal_03_07_Hit.json) · [制作脚本](../Scripts/fit_pyrios_combo_render_anchors.py)

原包导出能确定特效内部的起点、方向和尺寸。动作创建整个 Prefab 时使用的角色骨骼及根变换仍缺调用数据，UE 沿用正式招式的 Mesh 宿主和触发时点。砸地爆闪与裂缝沿用已确认的脚底定位。

本轮按 11 份 Prefab 核对，8 个正式 Niagara 系统完成编译并保存，147 个启用绘制槽的几何绑定已对照原转换。重开工程抽查 5 份 Prefab 的 55 项几何输入，与原转换一致。UE 5.9 D3D12 单机从正式输入连续录制 555 帧，三段分别命中，靶生命 1000 → 990 → 970 → 940，自然收招并回收全部特效。对照中上挑的亮边较宽，空中斩线与残影比原片分散，触地竖弧偏淡。UE 机位按原片取景重建，机位与光照的差异仍在。启动阶段沿用历史运行中相同的 13 条 Condition failed 诊断，PIE 实打阶段无错误日志。本轮覆盖单机打靶，联机和 Cook 未验。[整套三连对照慢放](../../Saved/Codex/PyriosComboSourceCurves/PrefabGeometry/Pyrios_Combo_Original_UE59.mp4) · [冷载核对与实打日志](../../Saved/Codex/PyriosComboSourceCurves/PrefabGeometry/play.log)

## 首刀横劈的入刃位置与扫向

原片在蓄势的末帧还看不到刀面，下一姿态先在画面右前方出现白刃，再横过角色前方扫到左侧。此前第一道白弧先亮在画面左后方，收势仍斜挂在右侧。现按这三个姿态校准首刀原 Prefab 在 UE 角色 Mesh 下的父变换，沿用原局部旋转曲线的 11 个键、刀面尺寸和材质。原游戏逐招调用中的父变换尚未取得，此处为原片拟合值。

首刀的粒子提前一个 60 Hz 模拟步出生，绘制层在旋转曲线起播时一起显影。D3D12 单机打靶慢放中，动作 0.083 秒仍在蓄势，0.100 秒白刃在右前方出现，0.117 秒扫向左侧，0.150 秒亮头随收势回到上缘。整套三连各命中一次并自然结束。原片右侧刃头的白晕仍比 UE 更宽；本次未测其它帧率、联机或 Cook。[原片、修改前与本次实打慢放](../../Saved/Codex/PyriosComboSourceCurves/FirstSweepDelivery/Pyrios_FirstSweep_Original_Before_After.mp4) · [关键姿态对照](../../Saved/Codex/PyriosComboSourceCurves/FirstSweepDelivery/首刀入刃与横扫.jpg) · [实打日志](../../Saved/Codex/PyriosComboSourceCurves/FirstSweepDelivery/play.log)

## 三连刀光受光与落地爆点

三连的刀刃高光与暗面沿用对应原 Prefab 的网格、纹理、动态材质参数和透明度曲线。除第三段最后的落剑使用其原材质外，Pyrios 专用材质用原刀面的世界空间方向、纹理横向和镜头方向计算亮脊、过渡和暗面。高光受原像素发光和遮罩约束。这里的截面受光是 UE 适配。原片中第三道横斩的蓝晕仍较宽。[制作脚本](../Scripts/align_pyrios_combo_light_and_impact.py)

砸地爆闪、冲击环、碎石和裂缝以角色脚底为原点。实打在第三段动作 0.817 秒测得 Mesh 原点离地 66.15 厘米，爆闪和裂缝中心调整到离地 0.50 厘米。贴花保留投影盒的高度，实际纹理落在场地表面。八个 Niagara 系统写回后，重开正式工程，在 D3D12 下连续录制 555 帧，三段各命中一次，靶生命从 1000 降到 940，自然收招并回收特效。本次覆盖单机平地打靶，未测坡地、Cook 和联机。[原片与本次实打慢放](../../Saved/Codex/PyriosComboSourceCurves/BladeFootLive/Pyrios_Combo_Original_vs_UE.mp4) · [修改前后同动作对照](../../Saved/Codex/PyriosComboSourceCurves/BladeFootLive/Contact_and_Light.jpg) · [实打日志](../../Saved/Codex/PyriosComboSourceCurves/BladeFootLive/play.log) · [安装日志](../../Saved/Codex/PyriosComboSourceCurves/BladeFootContact/install.log)

## 第三段起手三斩的高光

三道斩的高光分别取自原 Prefab 的 `03_03/HighLight_main`、`03_05/HighLight`、`03_09/HighLight_main`。它们在各自 Prefab 激活时发射，原粒子寿命依次为 0.06、0.15 和 0.06 秒。此前项目另行移动了发射时钟，材质仍按原来的局部时钟显影。实打采样中首道没有活的高光粒子，第三道高光在动作 0.150–0.200 秒存活时，材质的 `_AlphaFade` 四次均为 0。现已将粒子、材质和折射层对齐到同一工程招式起点，取消朝向制作脚本对发射时点的改写。

三道斩的高光、刃边、细线和辉光共十四个绘制层，从对应原材质读取 HDR 色。UE 局部增益仅乘 RGB，沿用原纹理和透明度曲线。首、三道的高光原 RGB 为 (18.34, 35.50, 76.15)，先前的通用换算压成了 (3.60, 14.02, 76.15)。[制作脚本](../Scripts/apply_pyrios_air_slash_hdr.py)

D3D12 单机实打中，三道高光均在粒子存活时达到原材质的 6.44 峰值。第三道现在约在动作 0.217 秒起光、0.250 秒达到峰值；原片的横向蓝晕仍更宽，亮带留得更久。三段各命中一次，靶生命由 1000 降至 940，收招释放正常。机位按原片姿态重建，此轮未测联机或 Cook。[三斩原片、修前与本次慢放](../../Saved/Codex/PyriosComboSourceCurves/AirSlashFinal/AirSlashes_Source_Before_After.mp4) · [逐帧实打日志](../../Saved/Codex/PyriosComboSourceCurves/AirSlashFinal/play.log)

## 原包曲线在生产招式中的播放

三段普攻使用的九个 Prefab 在原包中启用了 Animation 自动播放。沿各自的默认片段和节点路径，把十六份 UE 曲线接到了生产 Niagara 的粒子变换。系统按 Prefab 激活后的秒数读取刀面四元数或局部平移，同一刀的高光、焰头和焰尾继承同一父节点，分别按各自寿命消散。空中第二道对应的 `03_05_MeleeTrail` 明确引用 `Normal_03_Trail_08`；`03_03_MeleeTrail` 和 `03_09_MeleeTrail` 的原 Prefab 没有默认动画，继续由自己的粒子系统驱动。三处带 Hit 名称的位移动画继续沿用所在演出的条件。顶层逐刀宿主、根挂点和起始时机仍只有部分原包依据，二、三段局部定位以上方 Prefab 记录为准，动作触发时点沿用工程配置。[制作脚本](../Scripts/bind_pyrios_combo_motion.py)

落斩的地表裂痕、拖痕、电纹和外圈辉光，分别使用对应原粒子节点的四通道自定义数据，以各自粒子的归一化寿命驱动原材质。单机 D3D12 实打中，这四层共取得 103 个有效采样，覆盖出现到消退，逐通道对照原切线的最大偏差小于 0.000001。三段各命中一次，靶生命由 1000 依次降至 990、970、940，动作自然结束，组件全部释放。对比录像保留 555 个连续 UE 视口帧，机位依原片角色姿态和场地透视重建。参考片在 9.95 秒切到下一招，后续只呈现实机收刀。原片空中横向蓝斩和触地竖向亮弧仍比 UE 更清楚。本次验证范围为单机。[原片与实机对照](../../Saved/Codex/PyriosComboSourceCurves/ClipBindings/Pyrios_Combo_Original_vs_UE.mp4) · [实机四分之一速](../../Saved/Codex/PyriosComboSourceCurves/ClipBindings/Pyrios_Combo_UE_Full.mp4) · [打靶与粒子采样日志](../../Saved/Codex/PyriosComboSourceCurves/ClipBindings/play.log)

特殊技和强化特殊技另外核到八个自动播放的原 Prefab。十六份旋转或平移曲线已接入六个生产 Niagara 系统。单机 D3D12 分别打靶命中三次、五次并正常收招，八个原动画的运行时采样均与源曲线相符。技能宿主的起始时点沿用现有动作对时。[技能实打与曲线日志](../../Saved/Codex/PyriosComboSourceCurves/ClipBindings/skill_play.log)

## 角色动作、处决镜头与特效动画（2026-12-02）

**动作。** UE 中的 119 段角色动作均有对应原包片段。本次从 FBX 的外层 `Root` 轨道补回跑停和走停各 27 条曲线，保存后核过全部 119 段均有十条根运动曲线。部分动作 JSON 的根运动字段全零，因此以 FBX 实际轨道为准。用户调过的提前移动取消点沿用现有 Montage 配置。[曲线制作](../Scripts/restore_pyrios_stop_motion.py) · [UE 核对日志](../../Saved/Codex/PyriosOriginalPresentation/cold.log)

**镜头和处决。** 已将 17 段原镜头共 4,640 帧的位置、旋转和视野角制成 Level Sequence，放在 `/Game/Characters/Player/Pyrios/Cinematics`。14 段配上同名角色动作。Belle、Wise 的 QuestStart 和带 `_01` 的 SwitchIn 演出仅有已核实的镜头。七段处决分别配上三套原包目标替身中的对应模型与受击动作，同时导入了它们的三段待机。UE 5.9 单机 D3D12 在每个镜头的七个采样帧核过活动相机，并实录了七段处决。录像使用测试场地和项目材质，独立序列可以直接预演。战斗里的触发条件、处决瞬间的材质变化和震屏参数仍需原调用依据。[七段处决实机录像](../../Saved/Codex/PyriosOriginalPresentation/Pyrios_Execute_Seven_PIE.mp4) · [镜头制作](../Scripts/author_pyrios_camera_shots.py)

**特效动画。** 从本版索引定位并导出全部 80 段 `Eff_Pyrois_*.anim`。323 条原轨道转换成 317 份 UE 曲线资产，包含 15,038 个标量通道键，位于 `/Game/Characters/Player/Pyrios/FX/SourceMotion`。可按源节点查看移动、旋转、颜色、亮度、透明度和图集帧。原值与 UE 曲线在键和区间中点合计核对了 29,308 次。此处记录曲线资产的验收；具体技能仍按已核实的挂点、事件和 Niagara 绑定分别计入实机覆盖。[导出入口](../Scripts/export_pyrios_presentation.py) · [UE 曲线制作](../Scripts/author_pyrios_fx_clip_curves.py)

## 原包还原与实打（2026-12-01）

### 落斩裂纹与整套特效核对

第三段触地的表面裂痕使用原包 `Eff_Crack_198_MSH_01` 及其法线和遮罩。两个拖痕节点使用 `Eff_Crack_156`，各自按粒子寿命读取原 Custom1 曲线。电纹使用 `03_16_Boom/floor_Lightning` 的 `Eff_Crack_208`、原溶解与 0.6 秒寿命。裂纹材质从原遮罩取发光区域。主裂口和两层分叉的 RGB 按原粒子色衰减，UE 的局部自发光倍率为 3。原着色器在贴图外沿返回全透明，UE 投影材质现在写入零覆盖率，使两层投影交叠时仍能画出完整分叉。电纹与独立的原 `Glow_Decal_Big` 各自调光。三层表面地纹与足底共用原点，外圈辉光沿用自己的投影中心。修前这三层薄投影盒中心在平地上方 66.15 厘米，盒底仍悬空；此前量到的 0.5 厘米是电纹网格的高度。修后实测三层中心均为 0.5 厘米。亮色测试场中，触地时可见蓝白亮芯和连续分叉；收招时地纹偏灰，外围蓝晕比原片窄。

落剑的竖弧由 `03_14_Trail` 的七个原粒子节点绘制。高光和刃缘换回原转换材质，高光、刃缘、辉光和闪纹使用各自的原 HDR 色。UE 宿主时点依据当前 Montage 的蒙皮刀尖确定，四份 Prefab 在原有相对时序上整体后移两个 60 Hz 模拟步。粒子、父节点旋转、材质动画与仿射网格共用变更后的相位。原游戏在这一刻是否另外切换剑身材质仍缺调用记录。[原落剑 Prefab](../../Saved/Codex/PyriosFXDetails/Prefabs/Eff_Pyrois_Attack_Normal_03_14_Trail.json) · [原触地 Prefab](../../Saved/Codex/PyriosFXDetails/Prefabs/Eff_Pyrois_Attack_Normal_03_16_Boom.json) · [制作脚本](../Scripts/apply_pyrios_slam_materials.py)

UE 5.9 单机 D3D12 实打中，修前地纹在第三段 0.817 秒已经出现。当前动作在这一帧的蒙皮刀尖离地约 336 厘米。修后地纹首次出现在 0.850 秒，刀尖离地约 5.6 厘米，此时落斩的高光、刃缘和辉光仍在播放。整套三连分别命中一次，靶生命从 1000 降至 940，自然收招，连续保留 555 个视口帧。原片的冲击中心更集中，游戏内武器材质切换、联机和 Cook 本轮未验证。[原片、修改前与本次实打](../../Saved/Codex/PyriosComboSourceCurves/ImpactSource/Pyrios_Slam_Original_Before_After.mp4) · [整套三连](../../Saved/Codex/PyriosComboSourceCurves/ImpactSource/Pyrios_Combo_Original_UE59.mp4) · [实打日志](../../Saved/Codex/PyriosComboSourceCurves/ImpactSource/play.log)

本轮核过角色、GA、动作和 Cue 等 144 个相关包的直接引用，在 UE 中检查 22 个 Niagara 系统（含 Rush、前后闪避候选）、431 个绘制槽和 240 份转换材质。19 个直接引用的系统均在核对范围，五个命中 Cue 未引用替代粒子。另按原 Prefab 核对九处投影贴花及前后闪避候选的七个绘制层。后闪烟材质中 `Eff_Noise_005` 是源文件保存的溶解纹理，原材质的 `_UseDissolveTex=0`，对应变体未启用该采样。三连、特殊技、强化特殊技在测试关分别打出 3、3、5 次命中，正常收招、释放特效。普攻保留 555 帧连续实拍。[UE 资源核对与打靶日志](../../Saved/Codex/PyriosComboSourceCurves/LandingCrack/play.log)

当前系统可追到 41 个原 Prefab。已导出的首刀武器层、三组换武器和三组闪避拖尾共七个 Prefab 尚未接入这批系统。换武器有独立状态条件，闪避及 Rush 沿用原玩法边界。三段普攻的原宿主调用与逐帧着色分支仍未确认，本轮只验证单机，未测联机或 Cook。

### 普通第三段的砸地飞石

原 Prefab 的 `03_15_Decal/root/Rocl (1)` 在 20° 锥内发射 5 块，`03_16_Boom` 下的 `Particle_Rock0 (1)` 在 60° 锥内发射 6 块。两组均引用 `Stone_03`、`Stone_04`。后者已从原网格导入，保留 64 个三角形和 UV0。原渲染器未给出两个网格的抽取权重，UE 以等概率在出生时选一次，实体和发光绘制共用此选择。粒子速度在更新之间保留，局部空间的一组同时保留累计位移，继续使用原锥角、初速、重力范围和寿命。

单机 D3D12 打靶，三连三次命中、自然收招。首次采到飞石的动作时刻为 0.850 秒，两组分别有 5、6 块。两种网格都出现在实打中，连续帧可见石块升起、向外散开再下落。两组本次采样的最高点分别约 4.0 米和 1.6 米。随机轨迹及权重未与原游戏逐粒核对。 [同机位修改前后](../../Saved/Codex/PyriosComboSourceCurves/SlamStoneFinal/Stone_Flight.jpg) · [原片与实打慢放](../../Saved/Codex/PyriosComboSourceCurves/SlamStoneFinal/Pyrios_Slam_Stones.mp4) · [运行日志](../../Saved/Codex/PyriosComboSourceCurves/SlamStoneFinal/play.log)

### 普通第三段的剑身亮光（12 月 4 日）

当前补丁的 `Pyrois_WeaponControl` 以第 10 帧为界。普通 `Attack_Normal_03` 前一段显示 `Pyrois_Weapon_02`，后一段显示 `Pyrois_Weapon_01`。两个窗口都启用 `HasWPNModifer`，向两个 Renderer 应用 `MA_Common_Dither_01`。换武器的 `FireEffect` 在各自 Modifier 移除且条件满足时才执行。独立角色 Prefab 里的两把武器各有一个材质槽，都指向 `MAT_Pyrois_Weapon01`。其序列化默认值 `_Emission`、`_SecondaryEmission`、`_SpecialWeaponEmission` 均为 0。角色上内置的粒子 `FX_Light` 位于胸骨 `Bip001 Spine2` 下。

从普通第三段状态沿控制器第 81 号 Clip 槽追到动作原件：495 条 Transform 绑定、14 条 Animator 绑定，事件和材质对象引用曲线均为空，唯一状态行为是 `StateNormalizedTime`。另一个容易混用的调用属于 **强化第三段**。它从该状态的第 45 帧起在 `Ctr_Weapon_A_01` 挂 `Enhance_03_06_weapon`，同时对两把武器应用 `SecondaryEmission_03`。普通第三段的竖弧 `03_14_Trail` 有自己的高光子节点。普通落剑这一瞬另行调用了哪个效果或材质参数、使用哪根骨骼、何时启停，仍缺直接记录。在已有 CAB 依赖索引和本机基础／更新配置中回查 19 个三段 Prefab 容器地址，均未得到这条调用。本轮未改 UE 表现资产。[原包调用核对](../../Saved/Codex/PyriosComboSourceCurves/SlamWeaponCaller/SlamWeaponSource.log)

UE 5.9 中，三段普攻的七处原刀光辉光层与 Pyrios 相机共同产生场景 Bloom。相机强度 2.8、阈值 1.25、尺寸系数 1.4，均为 UE 调色值。同机位开关 Bloom 各实打一次，均三次命中。[场景 Bloom 开关](../../Saved/Codex/PyriosComboSourceCurves/PyriosBloom/EngineBloom.jpg)

12 月 4 日按第三段正式绘制槽回读主裂口、两层分叉和地面电纹。18 个纹理绑定实际用了 13 张不同的图，UE 导入源像素与原包导出逐通道一致。修前投影透明分支丢弃像素，在分叉中央截出直边；单独关闭贴花模板预处理即可复现两种画面的差别。材质现按原程序返回透明，保留 UE 默认模板设置。单机 D3D12 实打三连命中，靶生命 1000 → 940，连续 555 帧、自然收招。慢放按原片姿态对齐并重建机位，保留落剑至地纹消散的 141 个连续帧。原片提前切镜，尾段仅有 UE；参考片的蓝色余光更明显。坡面、联机和 Cook 未验证。[原包裂纹图](../../Saved/Codex/PyriosComboSourceCurves/FloorCrackFinal/Source.jpg) · [同帧修正前后](../../Saved/Codex/PyriosComboSourceCurves/SlamTextureDelivery/Crack_Before_After.jpg) · [原片与 UE 落剑慢放](../../Saved/Codex/PyriosComboSourceCurves/SlamTextureDelivery/Pyrios_Normal03_Slam_To_Fade.mp4) · [实打日志](../../Saved/Codex/PyriosComboSourceCurves/SlamTextureDelivery/play.log)

### 既有接线

- 旧制作脚本关闭了原刀面、焰头、焰尾与侧纹，另画项目刀弧。现行入口按解包制作计划恢复发射器的材质、纹理、网格变换和 Niagara 属性绑定。保留原 Prefab 里默认关闭的两组烟雾，停用四个人工刀面及两层自制砸地绘制。撤下五个命中 Cue 借用的 Kevin 星火，每招自己的命中声音继续使用。
- 现有攻击接线、Rush 和两套闪避共核对 22 个 Niagara 系统，实际改动 219 个绘制槽。240 份转换材质的母材质、纹理、标量和向量参数已在 UE 读回。投影贴花单独检查原生子对象的材质，组件网格单独检查材质、网格与 Niagara 用户参数。Rush 与闪避本次只核资产。[制作入口](../Scripts/restore_pyrios_exported_fx.py) · [材质检查](../../Saved/Codex/PyriosSourcePlayback/bindings.log)
- 从本机 3.3.0 资源补取首刀武器和三组换武器特效。四棵 Prefab 共 36 套粒子及绘制器，另沿材质引用补取 19 张纹理的原始数据。换武器的三组效果受武器状态移除事件约束。普通分支的 01 挂在 `Ctr_Weapon_B_01`，02 挂在 `Ctr_Weapon_A_01`，金色分支的 03 也用 A 挂点。已解析角色配置有 64 条具名特效调用或屏幕效果启停记录，覆盖 34 个效果名，其中包括处决、支援和强化态；基础普攻主斩的宿主调用仍缺。这四组新增源数据留在本机供继续接入。[原始引用和条件](../../Saved/Codex/PyriosSourcePlayback/Native/EffectCalls.json) · [四份解析后的原 Prefab](../../Saved/Codex/PyriosSourcePlayback/Native/Prefabs)
- 单机 D3D12 固定侧机位实打，三连、特殊技、强化特殊技分别命中 3、3、5 次，动作自然收尾，FX 组件均已释放。三连连续采集 555 帧，技能在同一测试关临时授予后由输入触发。联机和 Cook 未验。[运行日志](../../Saved/Codex/PyriosSourcePlayback/Final/play.log) · [原片与 UE 动作对时慢放](../../Saved/Codex/PyriosSourcePlayback/Pyrios_ZZZ_Combo.mp4) · [UE 两版同机位完整连段](../../Saved/Codex/PyriosSourcePlayback/Pyrios_UE_Combo.mp4)
- 视觉未通过全量还原。对照实拍，首刀弧线相对角色偏高，第三段斩痕的交叉方向、焰尾与原片仍有差异。实机普攻特效首次附在角色 Mesh 根，原游戏逐刀的根变换与调用时序尚未还原。强化技 09 武器层的 A 挂点有原配置和实机双重依据。原游戏逐帧着色分支、半分辨率合成及部分脚本字段仍缺证据。

### 三段普攻的刀面旋转与分层消散

三段沿用生产连段的八个原包刀面 Prefab。首刀、上挑和空中第二记刀弧各用自己的四元数关键帧和切线，在同一父变换下带动高光、焰头、焰尾和侧纹。焰头用自己的主纹理与流动曲线，焰尾按独立寿命收束。空中 `03_05` 的两者分别为 0.180 秒、0.150 秒。脚本曲线按该层生存期归一化，焰头沿 U 移动；原包脚本的绝对时基与 UV 通道选择尚未解出。[制作入口](../Scripts/apply_pyrios_combo_source_curves.py)

首刀和上挑的发射器窗口长 0.050 秒。按 60 fps 计，首刀预先发射粒子，在系统启动后第 5 帧显示刀面；上挑在第 6 帧激活。网格材质通过 Niagara 接收扣除这段延迟的时间，避免刀弧显影前曲线已经播放了大半段。

单机 D3D12 同一轮三次命中，靶血量从 1000 依次降至 990、970、940，动作自然结束，特效组件全部释放。前两段各在动作 0.167 秒读到高光、焰头和焰尾各一枚活粒子。空中 `03_05` 的焰尾在动作 0.233 秒最后可见于模拟缓存，焰头在 0.250 秒仍有粒子，两层的网格朝向均随帧变化。三段均在运行中读到变化的高光透明度及焰头 UV 参数。[打靶与逐帧采样日志](../../Saved/Codex/PyriosComboSourceCurves/Delivery/play.log)

对比按原片人物姿态重建机位并对时，保留 555 帧连续游戏视口。原片 9.95 秒切招，剩余收刀单独保留实机画面。参考与工程之间仍有可见差异：首刀前侧白弧较窄，上挑较大，空中首道斩的屏幕倾角与原片有偏差，烟层也更重。此轮覆盖三段普攻的单机打靶、分层播放和释放。[原片与 UE 并排慢放](../../Saved/Codex/PyriosComboSourceCurves/Pyrios_Combo_Original_vs_UE.mp4) · [完整实机四分之一速](../../Saved/Codex/PyriosComboSourceCurves/Pyrios_Combo_UE_Full.mp4)

### 三连刀弧的起点与扫向

3.3.0 的首刀、上挑和空中第二记斩击，在刀弧父节点上分别有 11、12、7 个旋转键。首刀在局部 0 秒绕 Unity 父节点 Y 轴约 −172.13°。技能配置里的效果事件和 Animator 状态已核过，目前没有找到把三段普攻主刀面绑定到角色的那条调用。首刀与三道空中斩的 UE 挂点偏移是按原片角色姿态和刀面投影拟合的，原包局部关键帧与这个偏移分别保存。[首刀原始层级](../../Saved/Codex/PyriosFXDetails/Prefabs/Eff_Pyrois_Attack_Normal_01_01_Trail.json) · [动画曲线](../../Saved/Codex/PyriosFXDetails/materials_and_resources.json)

UE 5.9 D3D12 单机完整打靶取得 555 个连续视口帧，三段各命中一次，靶血量依次为 990、970、940，动作自然结束并释放特效。原片 2.63 秒处，上挑的亮边已和原片一样转到角色画面左侧。空中首道从左下扫向右上，该版实拍的后续亮带偏高、偏厚，烟层遮住斩痕。首刀收弧的亮部与原片也未完全对齐。本次未复验联机或 Cook。[原片与本次实打慢放](../../Saved/Codex/PyriosComboSourceCurves/PlacementOnset/Pyrios_Combo_Original_vs_UE.mp4) · [实机日志](../../Saved/Codex/PyriosComboSourceCurves/PlacementOnset/play.log)

### 三连普攻的独立烟层

按原片相同动作逐层对照，UE 的一、二段会在刀弧外拖出灰条，上挑脚边会冒出烟尘，空中斩会在角色前方形成白团与烟环，落斩后还会留下竖向烟幕。现已在五个正式 Niagara 系统中关闭对应的八个绘制层。刀弧自带的蓝色焰头、焰尾和落斩地面亮纹继续使用原材质。这些烟节点存在于导出的 Prefab 中，原片对应动作看不到上述形态。原游戏具体如何控制它们，现有调用数据仍无法确认。

新开 UE 5.9 实例读回八层均已关闭。D3D12 单机打靶连续采集 555 帧，三段各命中一次，靶血量从 1000 降至 940。空中斩时角色轮廓已露出，蓝紫亮带的倾角、厚度和亮度分布与原片仍有差异。本轮未测联机或 Cook。[原片、修改前后同姿态对照](../../Saved/Codex/PyriosComboSourceCurves/OriginalSmoke/三连烟尘修正对比.jpg) · [三连原片与实机慢放](../../Saved/Codex/PyriosComboSourceCurves/OriginalSmoke/Pyrios_Combo_Original_vs_UE.mp4) · [运行日志](../../Saved/Codex/PyriosComboSourceCurves/OriginalSmoke/play.log)

### 本机 3.3.0 特效细节导出

已从原包读取本批 47 个 Prefab 的 740 个粒子系统，按实际引用整理 290 份材质、288 张原纹理、53 个网格及 20 段动画。逐层页面可查看发射参数、运动曲线、材质纹理槽、UV、局部变换与绘制排序。另有 98 条从特效脚本负载中解出的材质动画曲线。导出包已校验，内含可离线浏览的索引、纹理原图和原始组件数据。[逐层索引](../../Saved/Codex/PyriosFXDetails/index.html) · [离线包](../../Saved/Codex/PyriosFXDetails/Pyrios_ZZZ_FX_Details.zip)

首刀、上挑和空中斩 03_05 的 `root/Trail/rot` 均有独立 60 Hz 旋转动画，分别有 11、12、7 个关键帧。03_05 的高光、焰头、焰尾、侧纹与泛光使用各自的材质。焰头与焰尾共用流向图，主纹理、遮罩和溶解图均不同。已追到的材质引用中仍缺换武器碎片的一张主纹理，三段普攻的宿主启动帧、脚本曲线时基和原游戏当帧的 Shader Pass 仍待确认。[空中斩逐层数据](../../Saved/Codex/PyriosFXDetails/Pages/Eff_Pyrois_Attack_Normal_03_05_MeleeTrail.html) · [原纹理对照](../../Saved/Codex/PyriosFXDetails/Normal03_05_TextureLayers.jpg)

## 目标

- 将有明确用途的 FX 接入角色动作，完成资源准备、播放、附着、自然结束与打断清理。
- 具体角色的时序、挂点、外观保留在蓝图／Niagara／材质资产中；C++ 提供通用机制。
- 逐动作分清已接线、未接线和原版未知项。普攻以完整三连的连续画面验收，保留首刀的刃纹与泛光。
- 本次攻击 FX 追加范围不扩展音效、E／R／F 输入、延期闪避 GA／CMC、命中或伤害规则。

## 方案要点

- **离线制作代码**：`zzz_fx_*` 消费原网格、纹理、材质和曲线，制作 UE 资产。`prepare_pyrios_attack_phases.py` 消费 [Pyrios_Attack_Phases.json](../Assets/Pyrios/FX/Pyrios_Attack_Phases.json)，用阶段局部 `System.Age` 和源内部 Delay 编排可见阶段；粒子自身 Age 和寿命保留。Normal03 后半段沿用 [Pyrios_Normal03_Phases.json](../Assets/Pyrios/FX/Pyrios_Normal03_Phases.json)。这些脚本不承担游戏运行时的第二套调度。
- **运行时代码**：`FGGYGONiagaraEffectUnit::ResolveAttachment` 统一解析单元挂点／相对变换，本地 Task 创建与 Montage FX 发布消费同一结果。默认继承原动作配置；独立覆盖只接受 Attached。动作入场与窗口消费共用 `ValidateFXSocketsOnMesh`：全部单元覆盖时忽略未使用的默认挂点，有继承单元时仍检查默认挂点，World 始终检查动作起点；创建／发布前拒绝实际使用的无效挂点或变换。沿用原 GA、Task、Publication 与资源关闭链，没有新增角色专用 C++、Tick 或管理器。
- **投影贴花**：原 `GGYGOProjectedDecalRenderer` 在引擎重建代理、首次 PostTick 尚未发生时，沿同一 GT 准备方法提交当前真实粒子数据；同时补齐 Native Decal Renderer 初始化。数据仍须匹配原实例、当前缓冲、年龄和材质，缺项明确失败。此早期修正随本次代码交付，已有最终编译及 Normal02 地面可见性证据；未单独覆盖所有代理重建场景。
- **生产接线**：`wire_pyrios_attack_phases.py` 只替换三动作的 FX 单元，并同步 `BP_PC_Pyrios.AbilityInputRenderSystems`。具体挂点保存在 GA，正常闭窗使用 `DeactivateDetachKeepWorld`，打断使用 `DestroyImmediately`；发布记录携带解析后的单元变换。
- **准备入口**：生产 Pawn 的原资源门准备全部实际引用系统；Pending 时仍拒绝本次按下，不缓存或补发输入。测试也等待这条原链，不额外预热或绕过准入。
- **源缺项**：ExSpecial 五根的已知静态资源与曲线已恢复；八个 Mesh 的未知尾部仍未解释，宿主 Mono 类型缺完整 TypeTree。除已查明的金色武器层外，原动作 caller、准确时点和移除条件仍未知；当前阶段配置依据参考姿态、武器轨迹及源曲线制作。
- 制作和取证依赖本机 `Saved/Codex/FXRestoration_20261022_F1`、`Saved/Codex/FXProduction_20261026_R1` 与本需求的源缓存。它们及被忽略的角色素材仍是本机依赖；仓库脚本不代表无素材的全新检出可以独立重建。

### 蓝图挂点入口

打开对应 `GA_Pyrios_Attack_*` 的 **Class Defaults → Combo Steps → FX**。Combo 的第 0／1／2 项分别为三段普攻，Special／ExSpecial 使用第 0 项。

- `Space=Attached` 时，FX 上的 `SocketName`、`LocalTransform` 是整组默认值。
- 要单独移动一层，在 `SystemUnits` 对应项启用 `OverrideAttachment`，填写该项的 `SocketName` 和 `LocalTransform`。此变换**替换**整组默认值；空挂点表示角色 Mesh 根。平移单位为 cm，旋转为度。
- ExSpecial 金色武器层当前挂 `Ctr_Weapon_A_01`。原地面层仍用 Mesh 根；Normal02 的场地表现沿用 −64 cm。可见刀带直接从实际角色 Mesh 取武器骨世界坐标，独立于这一偏移。
- 修改已有单元挂点不需改 C++。新增 Niagara 系统引用时同步角色 `AbilityInputRenderSystems`；调整阶段时点在 Niagara／上述配置中处理，生命周期仍由原 Montage FX 窗口管理。

## 当前状态

| 动作 | 已完成 | 仍保留的边界 |
| --- | --- | --- |
| Normal01 | 原正式组合、声音与命中 Cue 保持；沿用已完成的主弧及冷首击验证 | 本批未重复制作 |
| Normal02 | 地面投影相对 Z=−64 cm 已保存，中心约 2.15 cm；原尺寸保持。生产输入、地面可见贡献及三段清理已验证 | 原版精确触发帧、完整形态等价未证 |
| Normal03 | 7 个正式单元，前半段残影／刀光分阶段，后半段下劈和地面爆发保留；自然结束与取消通过 | 本体仍显示，残影／扰动的外观有差异；按用户最新要求留待视觉调整，不加本体显隐逻辑 |
| Special01 | 2 个正式单元，按三次实际挥刀配置阶段；自然结束／取消／清理通过，当前项目命中窗实跑 3 次命中 | 默认 PawnData 未授予，E／R／F 仍延期；原版时点及声音选用未知 |
| ExSpecial01 | 8 个正式单元：补齐前四斩与末段刃波，保留旧 06／07 及金色武器层；自然结束／取消／清理通过，实跑 4 次命中 | 旧 06／07 造成末段横跨画面的暗色长条，隔离实拍已定位；挂点和外观留作后续调整。原声音与整体视觉等价未证 |
| Rush | 已有 `NS_Pyrios_Rush_MainComposition_291964a4dd84` 素材，尚无生产引用 | 当前移动表现无 Rush 攻击入口；不把它当普通 Sprint 接入，不新增 GA／输入 |
| 冲刺／前后闪避 | 已核用户入口 `L_Movement_Test + LeftShift`。真实输入仍为 `IA_Sprint`，站立／移动两次均未激活 GA、Montage 或 Niagara | 当前授予的空图 `GA_Dodge / InputTag.Dodge` 与 Sprint 不匹配；恢复真正闪避的玩法选择仍待原答复，候选 FX 未擅自接入 |
| TurnBack | 按用户选择，进入 Turning 播第一段 Foley 一次；连续两次入场均只播一次，停止与原生释放通过 | 第二段未接；原版时点、准确 FX 来源及联机纠正／重放未验 |

- 三动作共制作 **16 个系统／337 个发射器**，全部编译保存且无 Niagara 编译警告。ExSpecial 缺失的五根包含 42 个源发射器，已进入当前正式组合。角色准备列表为 **19 个系统**。
- 修复 ExSpecial 末段场材质漏开 Niagara Mesh 用途的问题，通用制作器与准确 Master 均已更新；16 个系统通过原生材质准备。20 个既有 FX 网格的角点位置／UV0／alpha 修复已保存；新增 ExSpecial 八个网格的同类读回也全部吻合。
- 两技能命中窗沿用用户已确认的项目配置和原武器去重链。Special：0.1333～0.25、0.4333～0.55、0.7667～0.9 秒。ExSpecial：0～0.05、0.2～0.2833、0.4～0.5、0.55～0.65、0.85～0.9667、1.2667～1.4833 秒。这些不是原版命中帧。
- TurnBack 由角色 Blueprint 订阅原 `OnCharacterMovementUpdated`，读取 CMC `GetTurnBackPhase()` 的 Turning 入场边沿播放一次，离开后复位。声音附着 Mesh 并自然销毁；ABP 未修改，未增加移动状态或 Tick。
- 三招原声音调用条件尚未恢复。缓存录像只有逐帧图、没有原 MP4 音轨；AnimeStudio 行为／Animator 数据未提供完整声音调用表。`EvadeAid_Start/End` 属于闪避支援，不能作为普通 Sprint 来源。声音返修详见 [normal03_audio](normal03_audio.md)。

### 已完成验证

以下本机证据统一位于 `Saved/Codex/PyriosActionFX_20261111/`：

| 范围 | 结果与证据 |
| --- | --- |
| 最终编译 | `attack_fx_final_build.log`：GGYGOEditor Win64 Development 成功 |
| 原生自动化 | `CodeValidation_20261112/Report/index.json`：8 项 FX 配置／发布回归均成功；其中 2 项既有夹具带残余 lease teardown 警告，诊断保留 |
| 挂点入口补修 | `AttachmentEntryFix_20261112/build.log` 编译成功；`Report/index.json` 的 10 项入口／窗口／配置／发布回归通过。新增用例经真实 PlayerInput→Hero→ASC 入口覆盖 Attached 全覆盖、有继承者、World 无效起点及有效起点四种情况；拒绝诊断保留。`Runtime_Special/run.json` 进一步验证实际窗口：坏默认挂点＋两个覆盖单元正常创建，5 张实拍、3 次命中、自然结束及全 FX 清理通过；`restored.json` 确认临时配置恢复且未保存 |
| 统筹集成 | `RootIntegration_20261112/build.log`：共享工作树增量构建成功，目标已是最新；`Report/index.json`：10 项相关回归成功，保留两项既有清理警告。`Runtime/run.json`：D3D12 普攻和 ExSpecial 两场冒烟通过，本次命中分别为 3／5 次，实际 FX 创建、自然结束及全部清理通过；7 张截图落盘，已查看普攻地面层和强化技能武器发光画面。临时授予恢复、PIE 结束后关闭自有 Editor，无生产资产保存；此轮不补签逐层视觉等价或独立挂点联机 |
| Python | 本批变换链 13 项、原 Shader 22 项、Renderer 9 项通过；纹理整数读取／稀疏 UV 的 3 项针对性检查也通过（`CodeValidation_20261112/source_import_checks.log`）。见 `VisualSourceAudit_R1/*regression.log` 与 `AttackPhasePreparation_20261112/particle_renderer_regression_r2.log` |
| 资产制作及接线 | `AttackPhaseAuthor_20261112/result.json`、`AttackPhaseWiring_20261112_R3/wiring.json`：16 系统完成，Normal03／Special／ExSpecial 为 7／2／8 单元；`final_readback.json` 确认运行后磁盘接线保持 |
| 自然结束 | `AttackPhaseRuntime_Natural_R1/run.json`：Combo／Special／ExSpecial 均通过；51 张实拍，命中分别 2／3／4 次，原 GA 自然结束且 FX 全部清理 |
| 取消 | `AttackPhaseRuntime_Cancel_R1/run.json`：三个场景均通过；原 GA Cancel 后当前段 FX 立即释放，最终全 FX 清理；20 张实拍。Combo 取消后自然视口已核验，见下节 |
| 武器跟随 | 上述自然运行中 ExSpecial 金色层 32 次有效附着采样均吻合 `Ctr_Weapon_A_01`；此前完整尾段观察也已看到余光消失 |
| 可见性诊断 | `AttackPhaseRuntime_Side_R1/` 可见新斩击弧，方向吻合武器轨迹；`AttackPhaseRuntime_FrontOnly_R2/` 隔离旧 06／07 后末段暗长条消失，恢复原配置且未保存诊断修改 |
| 几何 | `Mesh_Repair_R1/mesh_checks.json` 与 `ExSpecialFrontMeshAudit_20261112/result.json`：既有 20 个和新增 8 个网格角点检查通过 |

技能测试在自有 Editor 内临时授予，经真实 InputKey→Process／ASC 入口激活，结束后恢复且不保存临时授予。诊断机位与 MotionBlur 设置已恢复，自有 UE／UBT 均退出。代码自审覆盖默认继承、独立覆盖、本地创建、发布记录及原关闭链；具体招式仍由资产决定。

### 连段取消画面

`AttackPhaseRuntime_Cancel_R1/Combo/observations.json` 与 `frames.jsonl` 已覆盖真实取消前后。第三段（step=2）在 0.25735 秒、frame 55323 经原 `GameplayAbility.CancelAbility` 取消；7 个当前段系统均在该帧记录 `TerminalDispatched / Abort`，取消返回后当前段组件为空，原 GA 完整退出且 `original_exit_cancelled=true`。frame 55324 起的采样及最终清理均无 FX。

已查看[取消前画面](../../Saved/Codex/PyriosActionFX_20261111/AttackPhaseRuntime_Cancel_R1/Combo/008_2_0.213.png)和[取消后画面](../../Saved/Codex/PyriosActionFX_20261111/AttackPhaseRuntime_Cancel_R1/Combo/009_2_0.257.png)：前者弧光／残影仍在，后者已消失。观察脚本在 Slate post-tick 内先申请截帧、再调用取消；截帧接口只订阅原游戏 viewport 的自然渲染回调。第 009 张虽在取消当帧申请，实际 `render_frame=55324`，晚于取消；第 008 张实际渲染帧为 55323，发生在该帧 post-tick 取消前。两张 PNG 均完成写入和读回校验，不能按文件名中的请求时刻把第 009 张归为取消前画面。原运行日志为 `AttackPhaseAuthor_20261112/editor.log` 的 Combo 取消场景结果。

该结果验证当前段的 Abort 清除；正常闭窗的 `DeactivateDetachKeepWorld` 尾迹仍按原自然结束证据验收，不要求早前已正常结束的尾迹随当前段一同立即消失，也不据这组图补签正常活尾。本次仅复核既有图、观察记录与截帧实现，无代码／资产修改、UE 重跑或新增构建。发布 spec 的 Requirement 5.3 仍因 TurnBack 烟雾来源未定而保持部分完成。

## 未完成项

- 按用户最新决定，挂点细调、Normal03 本体／残影差异及 ExSpecial 旧层外观交后续蓝图／资产调整。当前实拍不等于原版逐层或逐像素等价。
- 原声音选用条件、空挥／命中实际听感仍未验收；本批没有用猜测改声音 Notify。Rush 和 LeftShift 的玩法／生产入口沿原待定项处理。
- 本批单元独立挂点的真实联机、Cook、性能和物理输入设备未验；现有发布回归不替代这些结论。
- 普攻 GA 二进制仍混有用户先前未提交改动，保留本机成果，不将其整体提交；相关 FX 重接脚本和配置入库。被忽略的角色素材不强制入库。

## 验收标准

- **本批已满足**：实际引用和资源准备完整；阶段 FX 在真实角色动作中运行；每层附着可在蓝图配置；自然结束及取消清理通过；编译和直接相关回归通过。可见差异与未知来源明确记录。
- **整体仍待满足**：音频实际内容与空挥／命中触发对应且无重复；Rush／闪避按用户确定的入口接入；需要宣称原版等价的部分有原来源和对照证据。用户接受小幅视觉差异不代表这些独立问题已解决。


## 2026-11-25 战斗表现与急转

5.9 副本的首刀由原 Montage FX 窗口驱动原包刀面。第二刀的 Pyrios_UppercutArc 在系统 0.108 秒发射一颗网格粒子，存活 0.176 秒。弧面定位在角色前方的竖直平面上，刃线沿 UV 从身前近地处展开至头顶，再越过举剑姿态。原网格 FXMD_DAO_001 定义弧形，M_Pyrios_UppercutArc 从 089 顶端的冷白与色差带取刃缘，用 116_YZ_06 提亮掠过的笔锋。原烟纹 125 与分叉遮罩 237 在内侧形成斜纹和暗槽。按低位前探和高位举剑的 LOD0 剑尖重新定位椭圆弧面，亮刃从剑锋外侧经过，原出光窗口保持。外侧蓝晕随亮峰铺开，刃背三处蓝紫焰梢随挥动先后拉长、翻卷和消退。第二刀移除武器骨采样带，保留原签名扭曲场、接地投影与命中表现。前两段关闭漂出的锥形烟团。

制作参考为 NTE 残虹首刀导出 NS_Player_Zankou_skill_01a。其中 Mesh_Dark01、Mesh_Glow01、Mesh_Ref01 共用 SM_Zankou_melee_01_New_FX01b，前两者还共用 KLTex（T_KnifeLight_028a），各自用不同的 Details_Tex。佩洛伊斯借用同形网格承载明暗的做法，弧形与贴图来自佩洛伊斯素材。

D3D12 单机固定侧机位实打到第二段后松手，前两段各命中一次。二段从起刀到自然收势连续录下 395 帧，另保留回到待机的 8 帧。将 LOD0 剑尖蒙皮顶点投影与同帧亮刃对齐，0.150 至 0.267 秒的连续 8 帧里，亮刃在剑尖外侧约 11 至 21 像素（此机位的 1033×343 画面）。原片焰边的细碎层次仍有差异。正式二段 Niagara 与材质完成制作，工具 7 项测试通过。命中火花已回池（空闲 1 个、在用 0 个），原组件释放断言仍报错。本轮未测联机或 Cook。[二段起刀到收刀完整慢放](../../Saved/Codex/PyriosUppercutFlame/Pyrios_Uppercut_Full.mp4) · [前后同机位慢放](../../Saved/Codex/PyriosUppercutFlame/Pyrios_Uppercut_Comparison.mp4) · [剑尖投影对照](../../Saved/Codex/PyriosUppercutFlame/SwordTip.jpg) · [原片与实机焰纹对照](../../Saved/Codex/PyriosUppercutFlame/Pyrios_Uppercut_Reference.mp4) · [实拍日志](../../Saved/Codex/PyriosUppercutFlame/Blade/play.log)

首刀的原材质分层使用 125_YZ_01 拖尾、097_YZ_08 刃头和 100 晕光。237 在刃腹留下分叉，116_YZ_06 按原材质的 UV 参数画高光。三段空间斩使用原 andi_main 的 239 铺刃腹，再用 andi_main_line 的 204 细线与 709 遮罩切开刀纹。下劈两道高光分别使用 248、247，后续亮边使用 089。原图决定刃纹形状，UE 材质按粒子寿命控制掠光及透明度。

第三段起手的空中三斩按低位切入、斜向穿过角色、高位横掠分别布置。3.3.0 原包的 03、05、09 三个 MeleeTrail Prefab 均使用 FXMD_DAO_001；其刃面包围尺寸约 3 米。两侧主刀面的局部缩放约 1.87，中间焰头局部缩放约 1.013、起始大小为 2。UE 按这些数据换算切口尺寸，早期版本曾按录像配置起笔时点和落点，当前二、三段局部变换见文首，命中判定沿用原招式。

三道高光均引用 340、148、116_YZ_06 和 156。05 的焰头用 097_YZ_08、191、020 和色带 158，焰尾用 125_YZ_01、237、067 和同一色带，二者共用 093 流向图。UE 分别使用原焰头 0.18 秒、焰尾 0.15 秒的寿命与透明度键，另用 245/1059 画中间刀面，143/709 和 119_WBH_01 画两侧细纹。05 自带动画在 `root/Trail/rot` 有七个旋转键，UE 取角行程驱动焰头在切口上扫过。原网格的逐顶点运动、游戏上层触发时序和原机最终合成仍未逐项复现。238 的材质引用和既有像素可查，本次未从安装目录重新取得该纹理块。D3D12 单机实打三连逐段命中并自然收招，原有组件释放断言仍未通过。[重新解包的材质及粒子字段](../../Saved/Codex/PyriosAerialRework/Native/native-inspection.log) · [原片与同机位前后实拍](../../Saved/Codex/PyriosAerialRework/Pyrios_Aerial_Compare.mp4) · [实打日志](../../Saved/Codex/PyriosAerialRework/Delivery/play.log)

特殊技用本招的 116_YZ_06 和 089 处理挑斩的亮面与外沿。强化特殊技头两道刀腹读取 119_LKJ_01，后续金弧用各自的 116_YZ_06 与 089。落斩与两项特殊技的 23 个高光／亮边材质槽已在编辑器中逐层回读。金色连斩的造型和退光对照了原游戏慢放 34.9–41.8 秒。[原版慢放](https://www.bilibili.com/video/BV1ZdLQ6SEYF/?t=35)

D3D12 单机在固定侧机位分别录下改前和最终版。三连、特殊技、强化特殊技各命中 3、3、5 次，均自然收招，两版各取得 555、387、337 张连续视口帧。两版均未通过收招时的 FX 组件释放断言。刀光制作和原着色程序共 30 项工具测试通过。普通特殊技有同机位前后实拍，缺原片逐动作对时；本次未验证联机与 Cook。[原版录像与实打](../../Saved/Codex/PyriosAttackTextures/Pyrios_Attack_Original.mp4) · [前后同机位全段慢放](../../Saved/Codex/PyriosAttackTextures/Pyrios_Attack_Before_After.mp4) · [实机日志](../../Saved/Codex/PyriosAttackTextures/Final/play.log)

特殊技和强化特殊技的刀面、亮边、雾与闪光按各层原材质实例绑定。实战对照看了[佩洛伊斯演示第 2 P，1 分 04 秒起](https://www.bilibili.com/video/BV1sGEy6mEKe/?p=2&t=64)。五个既有命中 Cue 使用独立接触星屑并保留命中音效。两份闪避资产是候选表现，独立闪避输入仍待玩法确定。

2026-11-30 在 UE 5.9 的正式三连中按《绝区零》导出贴图的通道重做了刀纹与局部辉光。首刀用 116_YZ_03 的 Alpha 留出笔锋间隙，237 红通道形成分叉。上挑保留 089 的刃缘色差，116_YZ_06 的红通道控制掠光。第三段空间切痕用 239 区分刀腹与刃线。当时首刀与落斩的高光材质实例分别回读到 237、239。实现参考了公开抓帧中先提取线性亮部再分尺度扩散的做法，仅调整攻击材质。亮色测试场的蓝晕仍弱于原片。[NapBloom 抓帧分析](https://www.imxqy.com/gametech/techart/zzz_post.html)

修改前后分别用正式攻击输入在同一机位录制，每次从起手到收招均有连续 555 帧。单机三段各命中一次，生命 1000 → 990 → 970 → 940。27 项制作与着色测试通过。两次实打的组件释放断言均未通过，修改后 Niagara 池记录命中火花空闲 1 个、在用 0 个。本次未验证联机。原片按动作对时，两边沿用各自镜头。[同机位半速](../../Saved/Codex/PyriosSourceBloom/Pyrios_Combo_Before_After.mp4) · [原片慢放对照](../../Saved/Codex/PyriosSourceBloom/Pyrios_Combo_Reference.mp4) · [实打日志](../../Saved/Codex/PyriosSourceBloom/Delivery/play.log)

上一版三连用 UE 5.9 D3D12 固定 60 Hz 实打同一目标，从首次攻击输入到自然收招后录得连续 555 个渲染帧。三段各命中一次，目标生命依次为 1000、990、970、940，特效组件释放。首刀平顺横扫，上挑余光在举剑后收净。第三段穿切时三道长痕依次出现。测试场比原片明亮，落地烟尘与原片仍有差别。原片对照使用本地解码缓存，按姿态对时。此次仅覆盖单机。[实机原速](../../Saved/Codex/PyriosComboContinuity/三连_实机原速.mp4) · [同机位完整半速](../../Saved/Codex/PyriosComboContinuity/三连_同机位改前改后_连续半速.mp4) · [原片动作对照](../../Saved/Codex/PyriosComboContinuity/三连_原片动作对照.mp4) · [运行日志](../../Saved/Codex/PyriosComboContinuity/Final/play.log)

5.9 副本用正式攻击键在 D3D12 PIE 打完三段，各命中一次，动作自然收尾，记录到音效播放，FX 组件正常释放。先前版本在二段挥刀至 0.088 秒时，将 Niagara 最新刀带两端与同帧角色刀柄、LOD0 蒙皮刀尖对照，两端误差均小于 0.01 厘米。侧面实拍可见外侧亮线和内层笔触，原先飞出画面的蓝灰烟团已移除。[二段慢放](../../Saved/Codex/PyriosBladeReview/Pyrios_Normal02.webp) · [三连日志](../../Saved/Codex/PyriosBladeReview/side.log) · [特殊技日志](../../Saved/Codex/PyriosBladeReview/play.log)

第三段收刀的刀根和刀尖按武器实际姿态采样。闭合刀带在靠近刀尖处有不对称的厚截面。原烟纹 125 和遮罩 237 组织刀面明暗，089 提出冷色刃线，116 控制掠光。刃面法线决定棱线和凹槽的亮暗。武器刀带与折射共用位置采样。斩痕外围用原 Distor 层 098 和 244 做局部屏幕折射，波峰沿切面向外传播，随后回吸。第三段砸地沿用实际撞点与地面法向，原裂纹纹理 198 叠在地面裂缝上，碎石与断板从同一撞点展开。

第三段在 0.40 秒的转身横扫、0.53 秒的起跳、0.75 秒的下劈分别启用相应刀面。砸地时收窄大面积白光，保留地面裂纹与岩块的扩散范围。地表扫光由原流纹分出两条收尖的蓝色细脊。动作时间来自本机录像和项目 Montage 的姿态对齐。[普攻姿态与接地亮部](../Scripts/pyrios_combo_profiles.py)

首刀方向补偿分布在 0.12 秒内，逐渐加速后收锋。上挑原弧面沿角色前方的竖直平面显形。第三段起手按低扫、斜切、反向高斩依次绘制三道世界空间切口，切口各自带有刃腹纹理、掠光和局部折射。地表扫光保留独立宽度。特殊技与强化特殊技按各自刀面的展开轴放大。此前校准刃腹时，首刀出手约 0.086 秒的同机位实拍中，角色左侧弧段从两线间透底变为可见的蓝紫刃腹。把画面等比缩至 512 像素宽，在相同四列量取相对地面底色有明显色差的像素，高度由每列约 7 像素增至 19–25 像素。第三段的切痕轮廓和落地闪光与原片仍有差异。特殊技录像只对照 UE 修改前后，整体相似度尚未量定。[首刀同姿态局部](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_首刀刀腹局部.jpg) · [三段普攻慢放](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_普攻刀光尺寸.mp4) · [两项特殊技慢放](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_两项特殊技刀光尺寸.mp4)

D3D12 单机用正式输入连续打出三段普攻。空挥命中为零，打靶三段各命中一次，两次均自然收招并释放特效组件。空挥记录沿用打靶断言，命中项为否。两项特殊技在同一测试场临时授予后从输入触发，分别命中三次、五次并收招。联机与 Cook 本次未运行。[刀面编译](../../Saved/Codex/PyriosBladeReview/soften_arc_face.log) · [普攻空挥](../../Saved/Codex/PyriosBladeReview/arc_delivery.log) · [普攻打靶](../../Saved/Codex/PyriosBladeReview/arc_delivery_hit.log) · [特殊技打靶](../../Saved/Codex/PyriosBladeReview/reach_attacks_hit.log)

首刀对照原片 7.608 秒的白芯与蓝晕校色。原刃纹决定白芯的位置，独立的刃缘材质将蓝色高亮送入场景泛光，沿刀弧从白过渡到浅青、蓝色。内侧细闪沿用原噪声和遮罩并降低峰值，弧面用原分叉纹理 239 保留明暗。单独改挂折射材质的试验曾被正式普攻拒绝；交付版沿用原折射材质。两次 UE 5.9 D3D12 单机实拍共用机位和曝光，正式输入三段普攻均自然收招并释放特效。视频按首刀动作对齐原片，底排从实拍原图裁切。此项复验首刀表现，联机与 Cook 未运行。[首刀柔光慢放](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_首刀柔光同机位慢放.mp4) · [原片与两版实拍峰值](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_首刀柔光峰值对比.jpg) · [材质与 Niagara 编译](../../Saved/Codex/PyriosBladeReview/soft_delivery_author.log) · [正式输入实拍](../../Saved/Codex/PyriosBladeReview/soft_delivery.log)

首刀主弧按实机剑尖在约 0.09～0.15 秒的横扫拟合弧心与斩面。独立月牙的七层统一延后 83 毫秒起笔，按武器姿态校准转速，刃纹、白晕和折射一起绕行。俯视对照中，改前亮端提前停在画面上方，改后在横扫过程中随剑尖从右下经过左侧再回到上方。金圈来自实际蒙皮剑尖的屏幕投影。两次慢放里刀弧随横扫同向展开，转得最快时仍有几毫秒的相位差。此项覆盖 D3D12 单机正式普攻空挥，联机与 Cook 未复验。[同机位慢放](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_首刀挥向同机位慢放.mp4) · [俯视关键帧](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_首刀挥向俯视.jpg) · [Niagara 编译](../../Saved/Codex/PyriosBladeReview/swing_final_author.log) · [游戏机位实拍](../../Saved/Codex/PyriosBladeReview/swing_after.log)

三段普攻的九个刀弧光晕层使用角色专用材质实例，沿原弧面的径向展宽蓝光。首刀峰值刃缘给场景泛光提供额外能量，三道空间斩在刻纹两侧留下随笔锋退去的浅蓝光晕。白芯、刃腹纹理与暗槽各自保留。两次 D3D12 单机空挥用同一机位和项目曝光，三段均自然收招并释放 FX。联机与 Cook 未复验。[正式三连运行日志](../../Saved/Codex/PyriosBladeReview/halo_lit.log) · [同机位实拍慢放](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_三连光晕对比.mp4) · [三段关键帧](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_三连光晕关键帧.jpg)

首刀横斩沿已校准的剑锋轨迹展开。正式 Niagara 使用原弧面，白芯集中在迎刃一段，沿弧逐渐转蓝。源纹理 237 在亮部后方拉出细纹；泛光层以同一弧线为中心，近处亮蓝、远处淡蓝紫，各自随距离和挥刀时间衰减。UE 5.9 D3D12 从正式攻击输入空挥三连，在战斗视角与接近挥刀平面的侧视角各回读 45 张首刀画面，均自然收招并释放特效。同机位对照中，旧版有清晰下缘的刃腹已换成逐渐透出背景的光晕。原片峰值处的蓝色更浓，白芯更细；参考录像按挥刀阶段对照，场地与镜头不同。无靶空挥的命中断言未通过，联机和 Cook 未复验。[原片、上版和本次的慢放](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_首刀光晕实机慢放.mp4) · [同机位关键帧](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_首刀光晕关键帧.jpg) · [UE 材质制作和实机日志](../../Saved/Codex/PyriosBladeReview/light_falloff.log)

首刀制作脚本支持在同一编辑器内重试失败的材质编译和保存，保留原始报错。Niagara 查询失败时会指出对应系统、发射器或渲染器。刀面尺寸校准直接按已有渲染器路径读取网格。5 项专项回归通过。UE 5.9 D3D12 中连续两次执行均无 Pyrios 资产变脏，尺寸校准均未导出完整渲染器属性。战斗视角和沿刃侧视各与上版对齐 45 帧，白芯、光晕和刀弧位置一致，画面有轻微像素差异。两次空挥均自然收招，命中由下述有靶实测覆盖。[专项回归](../../Saved/Codex/PyriosBladeReview/code_review_regression.log) · [同机位对照](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_制作工具修复前后同帧.jpg)

残影使用三张纹理的原始 Texture2D 文件头补全导出 JSON 遗漏的 V 轴。Eff_Mask_032 的 U、V 均为 Clamp，两张噪声图均为 Wrap。残影制作与只读检查已接入当前 Niagara 接口，Pyrios 自动回归 106 项通过。刀光材质和 Niagara 资产沿用已认可版本。[回归日志](../../Saved/Codex/GhostSamplerCombo/regression.log)

UE 5.9 D3D12 单机通过正式攻击输入对同一诊断靶打完三连。HealthComponent 回调记录一、二、三段分别造成 10、20、30 点伤害，生命从 1000 降至 940。三次均由玩家发起，动作自然结束，特效正常释放，12 张实机截图均已读回。本次覆盖单机命中，联机与 Cook 未复测。[实机日志](../../Saved/Codex/GhostSamplerCombo/Target/target.log) · [逐段扣血记录](../../Saved/Codex/GhostSamplerCombo/Target/Combo/observations.json) · [三连实拍](../../Saved/Codex/GhostSamplerCombo/Target/三连命中实拍.jpg)

此前对第二刀旧版宽弧的时序做过实拍校准。第三段原来的三道长痕近乎平行，后两道在回摆以后才显形。现按三次穿切分别定向，在第三段的 0.044、0.088、0.138 秒发射。落点和挥向取自实机刃身中段的运动，入刀时按角色朝向转换到世界空间，随后固定。同机位慢放里，上挑宽弧首个有粒子的采样从 0.065 秒移到 0.145 秒，改后剑尖最低帧为 0.137 秒。第二、三道长痕的首个可见采样从 0.140、0.224 秒提前到 0.099、0.148 秒。D3D12 单机正常速度与慢放使用正式普攻输入，三道斩痕方向一致，落笔后固定。此次空挥未覆盖命中、联机或 Cook。[三连实拍慢放](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_整套三连挥向同机位慢放.mp4) · [剑尖关键帧](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯_上挑与空间斩挥向.jpg) · [上挑编译](../../Saved/Codex/PyriosBladeReview/chain_up_author.log) · [空间斩编译](../../Saved/Codex/PyriosBladeReview/chain_lock_author.log) · [正常速度实拍](../../Saved/Codex/PyriosBladeReview/chain_game.log)

首刀的刃缘、白晕和细闪使用角色专用材质。首刀与第三段的原刀面使用继承原高光的角色材质实例。原分叉笔纹 239 在弧线中部铺出蓝紫色刃腹，白色外缘单独绘制。弧面网格在径向有起伏，仅高光层沿厚度方向放大，侧看也能分辨刃面和亮边。第三段三次斩击的 17 层刀面和独立的 03_08 光晕使用各自的原程序材质。这些着色层沿用原网格、粒子顶点输入与内部寿命。首刀的项目手绘月牙已关闭。第三段的三道空间切口在世界空间锁定，窄脊上的流纹与亮点沿各自入刀方向展开，两端收尖。原刀面负责刃腹，同发射器上的折射、光源与地表扫光各自保留。[正式普攻逐层材质](../Scripts/pyrios_source_slashes.py)

本机《绝区零》实录与 UE 5.9 改前、改后对照中，第一刀已能向角色左侧绕出长白弧，弧面仍比原版倾斜。第三段恢复原材质的明暗和颜色分层，斜斩的亮边与地面反光仍未完全对齐。高度和各刀朝向是项目侧按角色实测和录像配置的。正式攻击输入的 D3D12 单机空挥零命中、打靶三次命中，此前两场均观测到当时已接入的 22 层产生粒子、三段自然结束、特效组件释放。整体 90% 还原仍待验。联机与 Cook 未复测。[本机原版与两版 UE 同机位慢放](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯原程序接入_同机位慢放.mp4) · [同机位画面](../../Saved/Codex/PyriosMotionMatch/佩洛伊斯原程序接入_同机位.jpg) · [制作与编译](../../Saved/Codex/PyriosBladeReview/source_direction.log) · [空挥](../../Saved/Codex/PyriosBladeReview/directed_program_studio.log) · [打靶](../../Saved/Codex/PyriosBladeReview/directed_program_hit.log)

本地从绝区零 3.3.0 佩洛伊斯的七个战斗 Prefab 读取粒子、渲染器、材质及纹理。原版实录 8.57–8.85 秒可见三道长痕交错，近处地面随之扭曲。挂点、斩向和招式触发时点依录像配置。原包首刀的四份材质都引用 Particles_Dissolve_CustomColor_Mask，其中一层用 Eff_Noise_228 作主纹、Eff_MeleeTrail_116_YZ_03 作遮罩、Eff_Noise_086 作扰动；另一个材质引用 Distortion UVMove。Normal03_08 已导出与材质本地关键字相符的 TransparentHalfRes 顶点和像素程序。原版当帧实际 Pass、全局关键字、动态参数和上层逐招调用时序仍待确认。UE 主刀面使用原程序移植材质。03_08 的 TransparentHalfRes 在 UE 当前视图全分辨率合成，原版半分辨率合成链尚未复现。特殊技和强化特殊技已恢复 34 个渲染槽各自的材质，两招在独立 D3D12 PIE 临时授予后通过输入触发，分别命中 3 次、5 次，收招后 FX 正常释放。[原版动作演示](https://www.bilibili.com/video/BV1sGEy6mEKe/?p=2&t=64) · [本地原包读取日志](../../Saved/Codex/PyriosSourceReview/live.log) · [技能运行日志](../../Saved/Codex/PyriosBladeReview/volume_special.log)

此前的手绘切面版本在玩家视角和侧面用正式攻击输入打完三段。浅色场地上能分辨切口中央的暗槽、两侧的折边与掠光。在同一蒙太奇姿态关闭再恢复折射，切口附近的角色轮廓与地面线条随开关偏移。暂停取样后继续播放的诊断场次在第三段失去 CMC 移动意图来源，未通过自然收招；侧面连续出招另用全程未暂停的实例验证。[双机位慢放](../../Saved/Codex/PyriosSourceReview/刀光与空间波动.mp4) · [同姿态折射对照](../../Saved/Codex/PyriosSourceReview/刀痕局部折射对照.jpg) · [玩家视角日志](../../Saved/Codex/PyriosBladeReview/rift_game.log) · [连续侧面日志](../../Saved/Codex/PyriosBladeReview/rift_continuous_side.log) · [暂停折射取样日志](../../Saved/Codex/PyriosBladeReview/rift_side.log)

UE 5.9 的普攻连段沿用作者保存在 Montage 中的移动取消点。前两段分别在 0.271、0.294 秒开放移动取消，攻击接续保留自己的窗口。实际按住移动时，两段均在作者通知后取消；未按移动时，正式攻击输入可完成三连。增量 Editor 编译和 MovementPointConfiguration 回归通过。本次覆盖 Windows D3D12 单机，联机、Cook 与性能未复测。[编译日志](../../Saved/Codex/PyriosSourceReview/Editor-build.log) · [通知回归](../../Saved/Codex/PyriosSourceReview/MovementPoint-test.log) · [按住移动实测](../../Saved/Codex/PyriosBladeReview/source_held.log)

UE 5.9 D3D12 单机用侧面和斜侧面各打完一次三连，每段各命中一次，自然收招，特效正常释放。第三段抽查 33 帧刀带前缘，其中 13 帧还与实际蒙皮刀尖顶点比对，最大偏差 0.018 厘米。实拍可见刃面厚度、转身后的贴刀余光以及砸地留在原处的裂纹。联机、Cook 和性能未复测。[双机位慢放](../../Saved/Codex/PyriosBladeReview/Pyrios_BladeVolume.mp4) · [侧面日志](../../Saved/Codex/PyriosBladeReview/bevel_side.log) · [斜侧日志](../../Saved/Codex/PyriosBladeReview/bevel_angle.log)

UE 5.9 D3D12 单机在玩家视角和侧面各从正式攻击键打完三连，每轮三段均命中、自然收招且特效正常释放。实拍与 Niagara 粒子读回确认冲击位置固定，断板随冲击抬升回落。联机、Cook 与性能未复测。[玩家视角与侧面录像](../../Saved/Codex/PyriosBladeReview/Pyrios_GroundBreak.mp4) · [砸地分解图](../../Saved/Codex/PyriosBladeReview/Pyrios_GroundBreak_side.jpg)

CMC 已经转向时，角色骨盆仍大幅反拧。本次只编辑 TurnBack 的 Bip001 旋转轨。原位移和转向曲线、刹步及首尾跑姿均保留。144 个源采样中最大修正 65.5°，修后髋部相对起始朝向最多 30°。月坑环站连续反向输入两次，均经过 Turning、Braking、RunOut 后回到跑步。

月坑环站 D3D12 实机通过实际攻击键打出第一刀。测试场景中的普攻整套、特殊技、强化特殊技均观察到伤害、音效、Niagara、自然收尾与特效释放。两项特殊技走既有的内存临时授予。首轮曾因原首击扭曲材质的着色器不可用而拒绝攻击，重编实际依赖的母版及实例后，在新进程确认 Ready。本轮未复验联机或打包。

本地证据见[战斗实拍](../../Saved/Codex/PyriosCombatArt/Pyrios_Combat.jpg)和[急转实拍](../../Saved/Codex/PyriosCombatArt/turn.png)，同目录的 player_pass.log 和 combat.log 记录了验证结果。角色素材沿用仓库现有忽略范围。持有原素材的副本可在独立编辑器执行[制作脚本](../Scripts/refine_pyrios_combat.py)。
