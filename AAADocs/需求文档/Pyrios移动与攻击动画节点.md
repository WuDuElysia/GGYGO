# 佩洛伊斯移动与攻击的原动画节点

## 目标

核对并完善 UE 5.9 正式玩家所有动作的动画、特效及声音。以 GGYGO 的实际触发、控制权和结束条件为准，素材按项目自有方案制作。此前的[移动与攻击节点记录](../Assets/Pyrios/Pyrios_原动画节点.html)保留供查阅。

## 正式动作、特效与声音覆盖

本需求覆盖 GGYGO 在 UE 5.9 中的玩家动作。下表从玩家输入、战斗事件、关卡机关或显式预览进入，分别记录身体动作、可见效果和可听结果。本次实测见下节，其他运行证据来自各行所引历史报告。早期移植或预演资产只用来说明工程现状。后续素材采用项目自制或已获授权的动画、Niagara 与音频。

| 正式入口 | 动画与玩法 | FX | 声音与证据 |
| --- | --- | --- | --- |
| 方向输入、慢走、反向与松键 | `IA_Move`、强制步行输入经 Hero 和 CMC 驱动 `ABP_Pyrios`、`BS_Pyrios_WalkRun`。已有单机起步、走跑切换、两次 TurnBack、收停及回待机记录。 | 三连回普通待机后持续藏剑已有实拍。TurnBack 烟雾和拖尾只有候选系统，未核到正式动作启动与停止接线。 | 走跑实录连续 22 次左右脚交替，停稳后安静。两次转身的 RunOut 各录到五声，Turning 入场拟音另有单次触发记录。[走跑与转身](walkrun_turnback_production_camera.md) · [脚步与入场拟音](fx_audio_wiring.md) · [转身录音记录](../../Saved/Codex/PyriosTurnFoot/交付记录.md) |
| 普通待机转长待机 | 普通待机可达。历史引用查询中，长待机起手和循环片均无动作引用者，未发现自动进入长待机的正式分支。 | 临时 Montage 曾在正式玩家身上验到尘粒跨段延续、武器闪光启停、打断后释放。 | 长待机专用声没有正式触发或录音证据。[动作引用](../../Saved/Codex/PyriosAllActionFX_20261208/afk_referencers.json) · [临时播放记录](../../Saved/Codex/PyriosAllActionFX_20261208/afk_playback.json) |
| 冲刺键、方向选闪与接跑 | 正式 `IA_Sprint → GA_Pyrios_Sprint → AM_Pyrios_Sprint` 已单机验证持方向接跑、松开收势、错过后不补判。新配置已验方向选片、重按、接跑及跨动作输入，双端边界待验。 | 前后闪烟雾及拖尾有候选素材，未核到正式挂载、打断清理。 | 后闪已挂项目原创擦地声，持方向接跑沿用步态脚步；前闪自身拟音未验。[前闪正式键验收](Pyrios冲刺接跑.md) · [单项制作入口](../Scripts/wire_pyrios_gameplay_branches.py) |
| 跳跃键 | 既有正式输入读回含空格／手柄按钮到 `IA_Jump → InputTag.Jump`。本次查到的正式能力和记录尚不能证明 Pyrios 实际起跳、落地及返还控制的动作链。 | 起跳、落地效果未见该输入的运行证据。 | 起跳、落地声音未见该输入的录音。[正式映射与绑定读回](../../Saved/Codex/PyriosOriginalNodes_20261208/probe_nodes.json) |
| 站定或走路按主攻 | `IA_Attack → GA_Pyrios_Attack_Combo` 播前三段。三连打靶扣血 3 次、回能 15，空挥零命中、零回能。 | 9 次发布与回收。三刀的地面效果与敌人命中 Cue 分开。 | 第三刀新增项目落地音，打中、空挥均由 Montage 发声。目标命中仍看 Combat。 [打靶](../../Saved/Codex/ActionCoverage_20261213/play/combo/result.json) · [空挥](../../Saved/Codex/ActionCoverage_20261213/play/combo_miss/result.json) · [旧音源核查](normal03_audio.md) |
| 起跑、持续跑或 TurnBack 按同一主攻 | 同一 GA 的 Rush 段。跑动打靶两次、不回能。急转分流及收招回 W 见上批记录。 | 两段独立的 `NS_GGYGO_RushWake` 挂 `Pyrios_BladeTip_B`，随窗口销毁。GA 的 FX 发布仍为零。 | 两次项目拟音按挥动先后进入主混音。无独立 HitCueTag。 [打靶](../../Saved/Codex/ActionCoverage_20261213/play/run/result.json) · [录音](../../Saved/Codex/ActionCoverage_20261213/play/run/master.wav) |
| 普通与强化特殊技 | 同一可改键 E、同一能力授予。角色蓝图在起手和接续时按是否能支付 40 能量选段。普通 E 实际扣血每次加 5 强化点。 | 普通段发布与归还 2 份，强化段 8 份，已从正式键核到 End。 | 两段沿用各自动作声，用原播放窗口独立淡出。 [35 能量](../../Saved/Codex/ActionCoverage_20261213/play/below/result.json) · [40 能量](../../Saved/Codex/ActionCoverage_20261213/play/earn/result.json) · [后闪打断](../../Saved/Codex/ActionCoverage_20261213/play/special_break/result.json) |
| 强化普攻 | 实测普通 E 攒满 30 点再按主攻，仍出首刀并保留点数。专用四段 Montage 不齐，制作拒绝且无授予。 | 旧武器形态与发光只验过片段。 | 有分段声音候选，未验证正式四段。 [资产查询](../../Saved/Codex/ActionCoverage_20261213/play/availability.json) · [拒绝记录](../../Saved/Codex/ActionCoverage_20261213/play/recheck.json) · [双端对照](../../Saved/Codex/ActionCoverage_20261213/blend/closed.json) |
| 手动换人、死亡替补与脚本换人 | Controller 的 Z／C 经 Teams 权威请求切槽。UE 5.9 已验客户端换人、死亡自动替补。五个手动换出窗已在 GA 保存并实测。Teams 会发送普通进退场事件，普通进退场 GA、Montage 与正式授予已保存。 | 换人、可见性和重新附身有记录，普通进退场特效未见正式事件接线。 | 普通换入、换出分别有原创落脚声、擦地声。手动换出窗仅约束玩家请求。[Teams 调用](../../Source/GGYGO/Teams/GGYGOSquadComponent.cpp) · [UE 5.9 联机结果](../../Saved/Codex/UE59Migration_20261115/Runtime03/Report/index.json) |
| 攻击切入、支援、招架与反击 | 普通换人事件没有攻击切入类型；受击支援、轻重招架、突击支援、完美闪避反击、弹反和强化切入／QTE 均缺各自生产资格、目标或分派。动作片与部分内部衔接已有。 | 两段强化切入曾在片段播放中验到武器发光启停。其余支援、反击特效没有正式事件验收。 | 没有从有效支援、反击或弹反到专用声音的正式录音。普通 Shift 的跑步脚步不能证明这条链。[Teams 事件](../../Source/GGYGO/Teams/GGYGOSquadComponent.cpp) · [强化切入片段观察](../../Saved/Codex/PyriosAllActionFX_20261208/emission_playback.json) |
| 普通受击、破韧、击飞与倒地起身 | 生命／韧性变化及破韧广播已验。已授予的 `GA_HitReact` 在既有生产读回中无触发、无执行线、无 Montage 调用。轻重方向与击飞片在盘；倒地、起身及其打断／恢复尚无正式动作入口。 | 攻击方命中 Cue 可给出反馈。受击者本人的破韧、倒地效果未见动作消费。 | 普攻命中声音已有，受击者专属反应和倒地声音未验。原工程双端数值／姿态专项和当前共享实现均可查。[反应配置及验收边界](refactor_and_squad_switch.md) · [HealthComponent 广播](../../Source/GGYGO/Character/Components/GGYGOHealthComponent.cpp) |
| 零血、死亡结束与复活 | `Event.Death → GA_Pyrios_Death → AM_Pyrios_Death`，结束后由队伍处理替补。UE 5.9 已验致死、死亡前后画面与自动替补。复活动作片在盘，项目尚无正式复活流程。 | 死亡动作与 Pawn 清理有记录，独立死亡或复活 FX 未验。 | 死亡／复活专用声无独立录音验收。[死亡能力](../../Source/GGYGO/AbilitySystem/Abilities/GGYGODeathAbility.cpp) · [UE 5.9 迁移验收](ue59_migration.md) |
| 关卡交互、破门与绳索 | 月坑环站踏板由玩家重叠触发门叶移动，通道另触发换图；上下两条路线已实走。尚无角色破门 GA，也未发现上绳目标、沿绳移动、换绳和脱离的正式生产者。滑索动作片在盘。 | 闸门开启有画面；角色破门、绳索专用 FX 未见接线。 | 环站路线录像无声。闸门、破门及绳索声音均未据此验收。[机关制作](../Scripts/Levels/LunarStation/build_lunar_station.py) · [两条路线实走](月坑环站灰盒试玩.md) |
| 战斗处决、剧情、角色展示与独立预览 | 七段处决有角色、目标替身和镜头的单机预演。既有 17 段 Level Sequence 含处决、任务、强化切入等镜头。战斗中的处决资格、目标配对及授予未接。角色选择、装备／技能页、对话表情及其它展示片在盘，对应 UI／任务的正式调用未证。 | 武器外观在独立播放中有观察；战斗处决效果及退场清理未从玩家入口验证。 | 未见从正式处决、任务或 UI 触发到声音的成套证据。[七段独立预演](../../Saved/Codex/PyriosOriginalPresentation/Pyrios_Execute_Seven_PIE.mp4) · [演出与武器观察](fx_audio_wiring.md) |

### 用户选定的项目规则与验收条件

- 普攻每次有效命中获得 5 能量，普通特殊技每次有效命中获得 5 强化点。按 Combat 去重后的同次伤害实际扣血计算。Rush 是独立的冲刺攻击，默认不回能。强化特殊技和强化普攻分别要求 40 能量、30 强化点，只在服务器成功起手后各扣一次。未开放动作不得扣费。客户端只接收资源结果。
- 玩家在闪避中确实躲过攻击后可按主攻反击。正面来弹可弹反，受击时手动换人可支援，敌方破韧时手动换人可处决。受击、支援及处决窗口由项目配置。资格必须来自相应战斗事实，普通位移、任意来弹或一般换人没有这些资格。死亡替补与脚本换人维持原路径。
- 第三刀接触地面就发声，空挥也响，打中敌人的反馈仍由命中事件触发。Rush 两次挥动各有项目原创轨迹和挥击声。特殊技被打断时快速淡出该次动作声。
- 滑索、跳跃及长待机只接现有机关或正式入口，未定入口继续标缺项。缺专属可用素材的分支关闭，不借用别的动作开通。下文原表、旧验证和只凭名字的推测均保留来源，不能当作本次验收。

下列窗口为本项目建议初值，供对应角色蓝图或动作资产配置。它们没有来自参考表的数值依据。专属素材和正式事件未齐，当前不开放这些动作，也没有把初值写成 C++ 判定或实测结果。

| 未开放动作 | 建议的可调条件 | 必须排除 |
| --- | --- | --- |
| 闪避反击 | 在闪避期间由服务器确认一次攻击被躲开，从确认起 0.45 秒内首次主攻 | 只按 Shift、远处空挥、重复使用同一次资格 |
| 正面弹反 | 以角色正前方左右各 60° 为候选范围，另需可反射来弹和真实拦截 | 背后或远离角色的来弹、已命中或已销毁的弹体 |
| 受击与换人支援 | 以确认受击为起点，受击反馈再次触发间隔 0.15 秒，手动换人支援窗口 0.55 秒 | 自伤、未扣血、无可接替队友、死亡或脚本换人 |
| 破韧换人处决 | 敌方破韧开始后 1.2 秒内手动换人，目标提前恢复或失效即关闭 | 无目标、目标已死、只播展示序列、死亡或脚本换人 |

### 项目自有素材的接入与验收

身体动作沿用已有 Montage／AnimBP，移动位移归 CMC。步态声音可复用脚步回调和 SoundCue；挥击拟音和刀光由当前动作播放，真正命中时由该次 HitResult 经 GameplayCue 播放自有撞击声或粒子。Rush、闪避或转身若配置新效果，需要明确附着对象，并能随当前动作的正常结束或中断释放。环站机关声可由踏板实际开门事件发出；独立预览中的声音属于该次演出，退出时一并结束。这些是可用的接入位置，表中逐项记录实际保存与播放状态。

## 2026-12-13 正式资源与动作音画

本轮正式状态由 23 项增至 25 项，新增强化特殊技主体及 End。原来 57 项中的 4 项已验，53 项仍关闭，分类互不重复。下表来自 UE 5.9 D3D12 正式玩家在移动测试图的 InputKey 实打，靶为无行为树诊断目标。单机 10 场，另有同进程监听服务器与所属客户端两场。未改玩家存档、授予表或默认编队。

| 检查项 | 实际结果 |
| --- | --- |
| 资源归属 | [角色制作入口](../Scripts/wire_pyrios_combat_resources.py) 给 `GA_Pyrios_Attack_Special_01` 写入两段。原强化 GA 仅提供已有段定义。角色的 `SelectInitialComboStep` 和 `SelectContinuationComboStep` 通过 `CanPayComboStep(1)` 选段。GAS 按段配置核算，限本次即时 GE 和同一目标生命实减，开窗、空挥、失败均不奖励。起手通过 Montage、CMC 和超时保护后服务器扣一次，纠正补播不再扣。`CombatSet` 的 Energy、Charge 独立，随所属槽向本人复制。[通用处理](../../Source/GGYGO/AbilitySystem/Abilities/GGYGOPlayerComboAbility.cpp) · [属性](../../Source/GGYGO/AbilitySystem/Attributes/GGYGOCombatSet.cpp) · [冷读](../../Saved/Codex/ActionCoverage_20261213/play/cold.json) |
| 资格边界 | 35 能量时 E 仍为普通。连续 6 次有效扣血得 30 强化点。8 次普攻命中后 40 → 0，按同一个 E 打出强化，进入 End。强化的 Shift 门槛 69 帧前请求未切段，过窗可接后闪。过 80 帧再按 E 已切回普通。制作配置还包括主段 A 第 80 帧接第三刀、End 接首刀、移动第 140 帧、玩家主动换出第 79 帧，后三种未在本次穷举实测。[早按](../../Saved/Codex/ActionCoverage_20261213/play/ex_early/result.json) · [过窗](../../Saved/Codex/ActionCoverage_20261213/play/ex_break/result.json) · [接续 E](../../Saved/Codex/ActionCoverage_20261213/play/ex_repeat/result.json) |
| 单靶双端 | 对方玩家移到 1200 cm 外，主机生命不变。客户端按 8 次主攻、两次 E，靶扣血依次 8、5、3 次，双方所见能量 0 → 40 → 0、强化点 0 → 15。强化技能在两端均有 8 个特效和对应音源，最终两端无活动攻击能力、动作位移、特效或音源。单机 `earn` 场强化只打中 4 次，姿态和靶位不同，未把命中数当成固定承诺。[双端明细](../../Saved/Codex/ActionCoverage_20261213/blend/net5.json) · [单机明细](../../Saved/Codex/ActionCoverage_20261213/play/earn/result.json) |
| 关闭分支与混出 | 另测 E、E、主攻。双方强化点均为 30，首刀回 5 能量。自然混出期间被同组新动作替换，UE 只在 Ended 标中断。连段能力现消费原 Task 的 `OnInterruptedAfterNaturalBlendOut`，仅结束仍持有原段的能力。新首刀继续，旧技能在两端释放，未再报超时。[失败日志](../../Saved/Codex/ActionCoverage_20261213/final/Editor.log) · [复测](../../Saved/Codex/ActionCoverage_20261213/blend/closed.json) |
| 第三刀与 Rush | 自制落地音置于第三刀 Montage 0.82 秒的动作落点，按项目接触姿态触发，未做动态地形碰撞。打中及空挥对原始拟音的归一化相关系数均为 0.994。Rush 的自制轨迹窗口为 0.068–0.210、0.280–0.425 秒。两次起点各有独立挥击声，相关系数 0.971、0.969。另用普通 E 空挥作无关声音对照。录音为离线音频设备的 48 kHz 主混音，不用波形推算画面时点或声卡听感。[落地](../../Saved/Codex/ActionCoverage_20261213/play/combo_miss/contact.png) · [第一挥](../../Saved/Codex/ActionCoverage_20261213/play/run/wake1.png) · [第二挥](../../Saved/Codex/ActionCoverage_20261213/play/run/wake2.png) · [生成工具](../Scripts/pyrios_project_swing.py) |
| 特殊技声音 | 原跟随音改为同起点、同音源的 [ActionSound 窗口](../../Source/GGYGO/Animation/Notifies/GGYGOAnimNotifyState_ActionSound.cpp)，按通知实例独立管理，淡出设 55 ms。普通技后闪打断，切入后闪时两份 FX 均已释放，不再扣血，原音源最后一次活动距切入约 27 ms。强化技到合法闪避窗口时声音已自然结束，未把该场计作听到强化技淡出。[普通打断](../../Saved/Codex/ActionCoverage_20261213/play/special_break/result.json) · [普通空挥](../../Saved/Codex/ActionCoverage_20261213/play/special_miss/result.json) |
| 编译和回归 | [最终 Editor 增量构建](../../Saved/Codex/ActionCoverage_20261213/BlendBuild.log) 成功，保留原有 NonInstanced 弃用告警。[7 项 UE 自动化及双端日志](../../Saved/Codex/ActionCoverage_20261213/blend/Editor.log) 覆盖命中、失败不发奖、配置校验、任务重入与原实例纠正。旧 Task 不能写后继 Section。原测试夹具的朝向和撤销事务问题一并修正。四个定向入口重试均零写包，两次错属性对照均拒绝。[读回](../../Saved/Codex/ActionCoverage_20261213/blend/verify.json) |
| 保留的失败及边界 | 初次双端主机靠靶太近，不能从该场归因所有奖励。冷启另一次在渲染资源 Pending 时按键被正式入口拒绝。复测只等待真实 READY，无绕过。旧自动化的夹具、退役任务、临时世界和混出超时记录均保留。[邻近角色](../../Saved/Codex/ActionCoverage_20261213/play/net1.json) · [过早输入](../../Saved/Codex/ActionCoverage_20261213/final/net3.json) · [旧自动化](../../Saved/Codex/ActionCoverage_20261213/regression/Editor.log) |

本批集成边界

编译和实机数据来自本机 UE 5.9 完整工作区。源码仓按改动段提交资源结算、动作声窗口、晚中断和对应测试。父仓同步源码指针、制作依赖和核验入口。较早的蓝图选段、跨动作窗口与八项架构整改仍有未提交的交叉修改。当前工作区的普通攻击 GA、Sprint GA、第三刀 Montage 已混有这些早期修改，保留本机现状，未将整包归入本次提交。独立检出尚不能重现实机结果，制作脚本需在具备这些接口及下列本地资产的工程运行。

本机具备 NumPy、SciPy 时运行 `python -B AAADocs/Scripts/verify_pyrios_combat_resources.py` 复核 [动作、录音及双端原始记录](../Scripts/verify_pyrios_combat_resources.py)。验证按真实扣血逐条比对资源变化和清理。Saved 证据及部分角色包由本机保留。换机还需提供被 Git 忽略的普通特殊技 GA、原强化段模板、Rush 与两种特殊技 Montage、`FX/Movement` 下的 `M_GGYGO_RushWake` 和 `NS_GGYGO_RushWake`，以及 `Audio/Action` 的 `SW_GGYGO_RushRise`、`SW_GGYGO_RushSweep`、`SW_GGYGO_GroundStrike`。仓库未放宽忽略规则。

## 2026-12-13 正式动作入口反查

上一批 UE 5.9 D3D12 单机冷启动，三份角色 GA 蓝图编译并保存，复用现有 Editor DLL。按真实玩家 InputKey 经 Hero、GAS 和 CMC 运行。命中使用无行为树的诊断靶。没有用轻攻替换技能，也未临时授予能力。表中时间为 60 Hz 动作坐标。原 57 项保持 4 项已验、53 项缺正式条件。此次另将 Rush 主体及 End、普通一刀 End、普通特殊技主体及 End 五项从待验或临时授予改为正式实测。

| 上一批单机实测 | 结果及证据 |
| --- | --- |
| 设置页与正式授予 | 正式角色的 IA、默认 IMC、InputConfig 和 AbilitySet 四包已保存。设置页仅一行“战斗／特殊技”，在独立用户目录点击行改到 J，异步保存成功，旧 E 无效。后续 PIE 重入后 J 仍出普通技。原普通 E 和改键 J 各命中 3 次，1000 → 970。 [冷读](../../Saved/Codex/GameplayNodes_20261213/play/cold.json) · [设置页和按键](../../Saved/Codex/GameplayNodes_20261213/play/rebind2/result.json) · [重入](../../Saved/Codex/GameplayNodes_20261213/play/special_ground/result.json) |
| 走跑与转身 | 站定和 Ctrl 慢走均选首刀，靶剩 990。W 刚起步时 CMC 仍是 Walk，按主攻也走首刀。首次进入 Run 时混合权重约 0.10，主攻已出 Rush。持续跑两次命中后剩 980。TurnBack 在 Turning 进入 Rush，原朝向的靶未命中，移到转向一侧后命中一次。 [慢走](../../Saved/Codex/GameplayNodes_20261213/play/walk_fixed/result.json) · [初入 Run](../../Saved/Codex/GameplayNodes_20261213/play/runstart2/result.json) · [转向](../../Saved/Codex/GameplayNodes_20261213/play/turn2/result.json) · [Rush 收招后移动](../../Saved/Codex/GameplayNodes_20261213/play/run_return/result.json) |
| 轻攻、特殊技与中断 | 三连 1000 → 990 → 970 → 940，9 个系统发布并终止。Rush 接二刀、首刀接 E、E 开窗接三刀各打到 960。E 早按轻攻不换段，重按特殊技重起，方向可退出。前后闪早重按不重起，过窗可再闪。闪内轻攻在早窗进入 Rush，晚窗进一刀。前闪持方向接 Run，错过后再按方向进入 Walk。 [三连](../../Saved/Codex/GameplayNodes_20261213/play/combo/result.json) · [E 接三刀](../../Saved/Codex/GameplayNodes_20261213/play/special_third/result.json) · [重按](../../Saved/Codex/GameplayNodes_20261213/play/special_repeat/result.json) · [闪避](../../Saved/Codex/GameplayNodes_20261213/play/branches2.py) |
| 手动换人 | 仅在测试进程把单人编队临时扩成两个同配置槽，用 C 验证首、二、三刀及 Rush、普通 E。五条路径的窗前请求均保持原动作，跨过门槛的首次采样后均正常切槽，下一采样原动作特效为零，出现 SwitchOut 和 SwitchIn，最终旧槽待命、新槽在场。按键采样前后夹住门槛，未声称恰好踩中浮点等号。测试后恢复并重载编队，未保存该包。 [实测数据](../../Saved/Codex/GameplayNodes_20261213/play/switches_ground.json) |
| 特殊技视听（改淡出前） | 打中、空挥均起两个系统和相同动作声。J 后按 Shift，原角色在 36510 帧切至后闪，两份 Niagara 同帧终止，打断后无追加命中。原 PlaySound 音源约再活动 0.12 秒，另一次观察留存约 1.63 秒。没有即时切音保证，组件活动时间不能当作可闻时长。 [打断记录](../../Saved/Codex/GameplayNodes_20261213/play/special_break_ground/result.json) · [主混音](../../Saved/Codex/GameplayNodes_20261213/play/special_break_ground/master.wav) · [空挥](../../Saved/Codex/GameplayNodes_20261213/play/special_miss/result.json) |
| 保留的异常和边界 | 早期测试把 InputKey 的 OutHandled 当作是否提交，导致旧键及 Shift 释放断言失败。已按原桥接接口分别记录返回值、动作和伤害。首次换人测试在角色出生高度约 150 cm、尚未落地时出招，有切槽但缺地面退场，结束 PIE 时保留缺 ASC 的通知告警。等待两脚落稳、胶囊中心约 90.15 cm 后，五项进退场均完成。空中换出未验收。 [原失败](../../Saved/Codex/GameplayNodes_20261213/play/special_break/result.json) · [未落地场](../../Saved/Codex/GameplayNodes_20261213/play/switches_checked.json) · [日志](../../Saved/Codex/GameplayNodes_20261213/play/Editor.log) |

**上批本地资产依赖**　默认 IMC 和角色 InputConfig 引用 IA_Attack_Special，角色 AbilitySet 授予普通特殊技。当前 Git 忽略了 `Content/Characters/Player/Pyrios/` 下的 `Abilities/GA_Pyrios_Attack_Special_01.uasset` 和 `Animation/Attack/AM_Pyrios_Attack_Special_01.uasset`。两包本机存在，换机需连同角色本地素材提供。仅检出仓库无法重现本项实测。

运行 `python -B AAADocs/Scripts/verify_pyrios_formal_inputs.py` 可复查本机 35 场正式输入和 5 场地面换人，涵盖输入、能力实例、命中、退出、发布回收和母线非零。35 场是测试数，节点数量另计。[离线复核程序](../Scripts/verify_pyrios_formal_inputs.py) · [角色授予及直接引用](../../Saved/Codex/GameplayNodes_20261213/play/entry_references.json)


| 动作与正式入口 | 条件、目标和资源 | FX、声音、命中与清理 |
| --- | --- | --- |
| 走跑、起步与收步（移动输入 → CMC → ABP） | 起步松键 <0.2 秒走短收步，长按后松键走普通收步，已有正反例。制作配置另有步行起步 64 → 循环 18、步行循环 38 → 跑循环；前次短收步实测未测这两次目标相位。 | 脚接地通知取当前步态 SoundCue。步行循环左 1／右 19，跑循环右 10／左 23。短、长收步都录到 Walk 脚步；没有据收步动作推定烟尘。[接地点](../Scripts/wire_pyrios_footsteps.py) · [短按和长按](../../Saved/Codex/GameplayNodes_20261212/walk1/trial.json) |
| 前后闪（Shift → Sprint GA） | 蓝图按有无方向选片。前闪第 18 帧只判断一次是否接跑；历史场持方向在约 0.301 秒退原能力，先松方向再按未补判。目标跑循环第 5 帧见制作配置，该次历史实录只测到切到 Run。后闪第 38 帧是持续合格移动的起点，无方向时经过此处继续收势。 | 第 18 帧是移动决策。后闪观察到擦地声及约 118 cm 后退；前后闪主刀光／烟雾缺可核实的创建来源、挂点和终止记录。[前闪实录](../../Saved/Codex/PyriosSprint/Transition_7e990a39/take.json) · [目标相位](../Scripts/wire_pyrios_original_input_windows.py) · [后闪实录](../../Saved/Codex/GameplayNodes_20261212/grounded/result.json) |
| TurnBack（反向移动输入 → CMC 相位 → ABP） | 原转移的 42 帧释放、48 帧新反向重入、90 帧持方向接 Run 第 22 帧可在制作配置定位。历史两次转身跑出的声音样本均跨过 90 帧直至 140；它们不能同时验收最新的 90 帧转移或转移后仍播放其余脚步。 | 项目把一次衣甲声挂在进入 Turning 的边沿。RunOut 的接地按本次原姿态过点发声，历史两次记录的接地点均为 92／104／116／128／140。静止 1.1 秒无活动音源，混音峰值为零。转身烟雾的创建／打断仍缺事件。[相位条件](../Scripts/wire_pyrios_original_move_nodes.py) · [脚步与混音](../../Saved/Codex/PyriosTurnFoot/AfterTurns/verification.json) |
| 普通三连、Rush（同一轻攻输入 → Combo GA） | 站定／步行走第 0 项；非空 TurnBack 相位优先，否则须 Run 且有移动输入才走第 3 项 Rush。Rush 第 35 帧可接普通二刀，第 45 帧可移动。项目用两次挥刃区间 5–11、18–24 帧，倍率取首刀。历史正式三连的扣血链为 1000 → 990 → 970 → 940；本次 Rush 已验打靶和空挥，见上表。 | Rush 的 GA 发布仍为 Disabled，无独立 HitCueTag。新增的两份自制轨迹和两声挥动由 Montage 驱动。武器形态曲线只管显隐。三连历史场有 9 个实际 Niagara 系统随角色 Mesh、无命名 socket，创建与终止各 9 次；第三刀空挥/命中分离见下文。二者各自的刀光、声音不可互证。[分流与两挥](../Scripts/wire_pyrios_original_attack_nodes.py) · [三连原记录](../../Saved/Codex/PyriosAllActionFX_20261208/SkillPlayback/Combo/observations.json) |
| 普通／强化特殊技（正式目标为同一可改键 E） | 工程已有原生 InputTag 与两个 GA。可改键 IA 已正式接入普通技。历史两场都临时把轻攻授予替换为测试能力，保留原输入标签，场后还原。普通扣血 3 次至 970；强化扣血 5 次至 950。当前正式 E 由同一份蓝图能力按余额选普通或强化段。仅授予该能力。 | 普通技 2 个 Niagara 系统、强化技 8 个，均有发布和对应终止。强化技其中 1 个实际挂 Ctr_Weapon_A_01，其余 7 个挂 Mesh 无命名 socket；普通技 2 个均无命名 socket。两场各有 1 份挂角色的动作音源记录。挂点为本项目运行实况。[普通技逐次事件](../../Saved/Codex/PyriosAllActionFX_20261208/SkillPlayback/Special/observations.json) · [强化技逐次事件](../../Saved/Codex/PyriosAllActionFX_20261208/SkillPlayback/ExSpecial/observations.json) · [正式输入制作](../Scripts/wire_pyrios_special_key.py) |

**第三刀落剑与命中。** Montage 的 Skill 声、目标被命中时的 Impact 声和落剑声触发不同。Combat 每窗去重，GA 核对原激活、当前段与 Trace 窗后走目标 GE，步骤配置了 HitCueTag 才在目标 ASC 执行 Cue。原空挥记录没有 Impact 实例。第 10 帧切换剑形只改显示。项目按[动作接地记录](../../Saved/Codex/PyriosBladeReview/groundbreak_game_112314/Combo/081_2_0.82.png)单独添加落剑声，打中和空挥都已录到。旧 Skill 素材内部是否混入撞击声仍单列待核。[命中消费](../../Source/GGYGO/AbilitySystem/Abilities/GGYGOPlayerComboAbility.cpp) · [空挥与打中](normal03_audio.md) · [武器形态](fx_audio_wiring.md)

**中断归还。** Combo 的窗口回调区分命中窗和 FX 窗；切段或结束时，旧步骤退订并关闭原 Trace，释放自身的 Niagara 请求／Task。正常 End 可以留原尾效，中断走取消路径。上述三个历史记录证明了自然收招和各自特效终止。角色动作音源的首次采到时刻或组件仍可枚举，均不能证明某段声音在打断当帧停播。本次验证已记录打断当帧的 FX 归还和单独的音源尾音。[窗口与终止](../../Source/GGYGO/AbilitySystem/Abilities/GGYGOPlayerComboAbility.cpp) · [FX 归还](../../Source/GGYGO/AbilitySystem/Abilities/GGYGOMontageActionResources.cpp)

**53 项的真实上游。** Teams 在权威换人链确实生产 SwitchIn／SwitchOut，普通两项已经消费；事件没有从这次请求给出攻击、处决类型及目标。HealthSet 有真实伤害消息和破韧边沿，HealthComponent 向外广播 OnPoiseBroken；它们尚不能决定哪位队友应支援、轻重招架和相应目标。地面后闪成功也不产生完美闪避资格；在工程 C++ 中只定位到 Event.PerfectEvade 标签声明与注册。Boss 投射物会报告命中并在阻挡时销毁，未找到玩家有效反射事件。绳索仍缺挂接对象与可用的绳上移动控制。既有资料中 CurSP 跨 40 写 Int_BranchIndex，强化普攻由另一项 Pyrois_CurChargePoint 跨 30 写 Bool_CanUseEnhanceAttack；这两项参考只说明资格。现按用户指定的项目规则接入 Energy 与 Charge，独立判费。30 点的强化普攻缺专属可用 Montage，因此不能触发或扣点。[换人生产者](../../Source/GGYGO/Teams/GGYGOSquadComponent.cpp) · [伤害与破韧](../../Source/GGYGO/AbilitySystem/Attributes/GGYGOHealthSet.cpp) · [破韧广播](../../Source/GGYGO/Character/Components/GGYGOHealthComponent.cpp) · [投射物处理](../../Source/GGYGO/AI/Boss/Abilities/GGYGOBossProjectile.cpp)

[UE 项目动作候选清单](../../Saved/Codex/ActionCoverage_20261213/play/availability.json)里，强化普攻有分段声音候选，未找到四段专属正式 Montage。反击检出的 GA 和 Montage 属于 Kevin，不能借给玩家。支援、弹反、切入和处决未定位到可配套使用的玩家专属 GA 与 Montage。受击消息和破韧广播可以定位，未授予动作不消耗消息或抢走普通换人。七段独立演出没有战斗配对与控制权交接。检索也没有可接的滑索机关。跳跃映射和长待机候选仍按缺入口处理。只按名称列出的推测见逐名表。关闭分支未启用或实测任何默认时间窗。

**离线复跑。** 在 UE59 根目录执行 `python -B AAADocs/Scripts/verify_pyrios_original_nodes_offline.py` 可从 SkillPlayback 的原始事件核对授予、逐次扣血、动作音源、Niagara 命名挂点，以及每次发布对应的终止。执行 `python -B -m unittest discover -s AAADocs/Scripts/tests -p test_pyrios_action_entry_checks.py -v` 可核正常路径与损坏样例。定向制作现在会拒绝同名却错时的前后闪通知；Rush 已有第四段时也须核独立取消点、两对命中标签、时长和并发标志。发现冲突先报出，不改原通知。增加单靶归因、资源复制、未开放分支和能力退出反例后，11 项离线测试通过。[定向制作](../Scripts/wire_pyrios_gameplay_branches.py) · [离线复核](../Scripts/verify_pyrios_original_nodes_offline.py) · [回归](../Scripts/tests/test_pyrios_action_entry_checks.py)

进一步核到[既有节点手册](../Assets/Pyrios/Pyrios_原动画节点.html)的两处资源规则。两项额外奖励尚缺对应的项目生产调用，与本次普通命中每次加 5 独立。

| 手册内可定位的规则 | 实际动作与尚缺字段 |
| --- | --- |
| `rules.SwitchIn_Attack_Ex_03`，`Pyrois_UniqueSkill`，Frame 0 | 对角色资源 `Pyrois_CurChargePoint` 执行 Add，金额引用 `%AS_ExQTE01_Recover`。工程的普通 SwitchIn 无这个切入类型；把回充挂到普通换人会在错误场景发奖。 |
| `rules.Attack_ExSpecial_01`，`Pyrois_CardS3_Base_03`，Frame 41 | 持有 `GP_Reward_Modifier` 才执行两笔不同奖励：`RecoverSPAction(%AS_AddedEnergy)`、向 `Pyrois_CurChargePoint` 增加 `%AS_AddedPersonalResource`，其后移除 Modifier。该记录没有这两个金额的实数，也未给出工程的 Modifier 授予、正式费用或消费时点。 |

共用 E 已验证的链路为原生 `InputTag.Attack.Special` → 单一可改键 IA／默认 IMC → PawnData 引用的 InputConfig 与 AbilitySet → 特殊技 GA 的普通或强化段。设置菜单枚举当前 Enhanced Input Profile 的映射行。制作时原本误用 Python 的 Key 包装对象比较，现按动作、键名和设置继承方式核对映射。[改键菜单](../../Source/GGYGO/Input/GGYGOKeyBindingMenu.cpp) · [原普通 IA 保存失败](../../Saved/Codex/PyriosOriginalNodes_20261208/author_nodes.result)

## 2026-12-12 从原有 57 项接到正式入口

| 节点 | 角色上层、玩法入口与实测 | FX 与声音 |
| --- | --- | --- |
| `Walk_Start_End` | 正式 MovementSet 将步行起步的短收步门槛从 0.3 秒改为严格小于 0.2 秒。冷启动后，Ctrl + W 分别约 0.09 和 0.33 秒松键，正式 ABP 分别读出 Walk_Start_End 与 Walk_End，两次都回待机。 | 两种收步都观察到 Walk 脚步 SoundCue，角色没有活动 Niagara 组件。 [输入与逐次姿态](../../Saved/Codex/GameplayNodes_20261212/walk1/trial.json) |
| `Evade_Back` | 正式 Shift、闪避 GA 的无方向分支、FullBody Montage、CMC。后闪约 1 秒，胶囊沿入场朝向后退 118.07 cm。连续无方向经过移动窗后动作自然结束。 | 新 Montage 挂项目原创鞋底擦地声。无独立 Niagara 接线。 |
| `SwitchIn_Normal` | Teams 的 SwitchIn 事件由已授予的角色 GA 接收，选择落稳动作。为处理重新附身后输入绑定更新，换入 GA 在移动窗订阅同一 Pawn 与控制者的当前输入。 | 换入 Montage 挂项目原创轻落脚声。无独立 Niagara 接线。 |
| `SwitchOut_Normal` | Teams 的 SwitchOut 事件由另一份正式 GA 接收，选择侧撤，旧角色走 Exiting 到 Benched。C 换人、Z 换回，均观察到新旧两名角色各自的正式 Montage。双人名单仅用于 PIE，本项目默认名单仍是一人。 | 换出 Montage 复用原创擦地声。无独立 Niagara 接线。 |

三段替代动作分别选用 Mesh2Motion 的 `dodge-back-rm`、`jump-land` 和 `dodge-left-rm`，依照实际身体轨与根位移选择。来源信息已写入新 AnimationSequence。进场落稳与离场侧撤是项目配置。角色选择和声音通知均位于蓝图或 Montage，CMC 执行位置曲线，姿态 Slot 消费身体和轨迹骨。[素材作者与 CC0 授权](https://github.com/Mesh2Motion/mesh2motion-assets) · [本次三个源动作所在版本](https://github.com/Mesh2Motion/mesh2motion-app/tree/342da14956893dab0d2a4687588c2ce09f423e01/static/assets/human/animations) · [换人定向制作](../Scripts/wire_pyrios_normal_switch.py)

其余 53 项保留其制作状态。21 个攻击切入或处决换人节点缺类型及目标分派，10 个滑索节点缺可挂接对象与移动控制，10 个支援节点缺受击、轻重招架及援助分派，8 个强化普攻节点已有攒点来源，缺四段专属可用 Montage 与正式授予，2 个反击节点缺完美闪避资格，2 个弹反节点缺有效反射事件。各名字的功能推测仍逐行列在下表；同名动作片、音效及特效候选均未计入正式触发。

最终单机测试录到 48 kHz 双声道母线，16 位 PCM 峰值 3247。角色按正式 Mesh 的厘米骨长重定向。首次换入时，零位移动作原先把待命角色锁在出生高度。换入 GA 现配置为由 CMC 继续应用重力，胶囊中心从 150 cm 下降，在动作第 0.44 秒已稳定于 90.15 cm。三个 Montage 的角色音源、身体高度及 C／Z 往返均通过实测。早期全静音和录音写锁的失败记录保留。[正式按键与逐帧数据](../../Saved/Codex/GameplayNodes_20261212/grounded/result.json) · [后闪](../../Saved/Codex/GameplayNodes_20261212/grounded/back.png) · [换人](../../Saved/Codex/GameplayNodes_20261212/grounded/switch.png) · [录音](../../Saved/Codex/GameplayNodes_20261212/grounded/master.wav)

Development Editor 增量编译通过。独立编辑器的 D3D12 双端 PIE 中，正式换人键、换回、移动输入重新绑定与死亡替补通过。所属 Slot 在原 Pawn 失去本地附身后仍实际播放侧撤和擦地声，另一队角色的进退场在旁观端也能播放。上述客户端采样均无本地动作位移。遇到服务器起播先于 Avatar 绑定时，GA 保留本次激活的播放版本，等原生绑定回调补播。先换出后失去附身、首次换入落地已有运行数据，对反向消息到达的所有次序尚未逐一注入验证。[最终构建](../../Saved/Codex/GameplayNodes_20261212/DeferredBuild.log) · [两端姿态、Slot 与声音](../../Saved/Codex/GameplayNodes_20261212/ownedslot/observed.json)

最终双端换人与两项输入回归共 3 项通过、0 错误，换人用例保留 13 条告警。位移时序与归属用例也单项通过。曾把该用例排在换人前执行，当时它创建的临时世界未被回收，连跑还暴露了换入早于 Avatar 的错误。原失败报告保留。独立进程、丢包与物理音频设备试听未验。[最终换人及输入回归](../../Saved/Codex/GameplayNodes_20261212/OwnedSlotReport/index.json) · [位移单项及原连跑失败](../../Saved/Codex/GameplayNodes_20261212/GroundedReport/index.json)

## 节点逐名对照

**还没有全部还原。** 手册的动作页有 **102 个控制器状态**和 **13 个只见于配置的动作名**。下表按手册所在子图逐项列出。另附 3 个 Any State 入口、22 个 Entry／Exit 路由，以及未被该控制器直接引用的片段。可直接搜索完整英文名。[原节点表](../Assets/Pyrios/Pyrios_原动画节点.html)

“用途”按名字推测。`Start` 通常是起手，`Loop` 是持续姿态，`End` 是收势，`Ex`／`Enhance` 可能指强化或特殊变体。数字只用来区分变体或段号，不能由此推出按键、能量、伤害或优先级。受击名里的 F／B 和片段名 Front／Back 对应，如何根据来袭方向选择仍需玩法规则。

| 102 个身体或叠加状态的工程证据 | 个数 | 如何解读 |
| --- | ---: | --- |
| 正式实测 | 25 | 正式玩法曾跑出对应外在行为。新改动和节点的全部出边另行验收。 |
| 正式已接待验 | 0 | 之前三项已验到正式动作及收招。 |
| 临时授予实测 | 0 | 原强化特殊技两项已改由正式 E 验证。 |
| 制作待落盘 | 53 | 有相关制作逻辑，目标图、窗口或角色正式调用至少有一项尚缺。 |
| 有素材或预演 | 15 | 已定位身体片、状态变体或预演，正式玩法触发尚未得到证明。 |
| 无对应证据 | 9 | 有表中名字，但没有证据把这个独立状态对应到工程内的正式动作。 |

各动作家族的运行记录、FX 和声音见本文[正式动作覆盖](#正式动作特效与声音覆盖)。行内的正式实测仅限所述行为，不能换算为“已一比一还原”的比例。[UE 5.9 运行报告](../../Saved/Codex/UE59Migration_20261115/Runtime03/Report/index.json) · [单项制作入口](../Scripts/wire_pyrios_gameplay_branches.py)

### 基础状态（5）

图位置为 `Base Layer`。

| 状态名 | 按名字推测的用途 | UE 5.9 现状 | 依据或缺口 |
| --- | --- | --- | --- |
| `PlaceHolder` | 控制器启动时的占位状态。 | 无对应证据 | 表中没有绑定片段；项目使用自己的初始化流程。 |
| `Death` | 角色死亡时的身体动作。 | 正式实测 | 零血进入死亡 GA，播放死亡 Montage 并完成替补。 |
| `InstantOut` | 可能用于立刻退场或隐藏角色。 | 无对应证据 | 表中带 Death 标签且没有片段；不能确定与换下场、死亡移除是否相同。 |
| `LevelSwitch` | 切换关卡时维持过渡姿态。 | 无对应证据 | 表中使用待机片；项目过门换图实测不能证明经过此身体状态。 |
| `Dying` | 濒死或进入死亡过程时的姿态。 | 有素材或预演 | 与 Death 共用身体片，工程有濒死外观变体；独立濒死准入未证。 |

### 地面移动、闪避与反击（16）

图位置为 `Base Layer.Sub_Move`。

| 状态名 | 按名字推测的用途 | UE 5.9 现状 | 依据或缺口 |
| --- | --- | --- | --- |
| `Run_Loop` | 持续跑步时重复的步态。 | 正式实测 | CMC 驱动走跑 BlendSpace，跑步与脚步有单机记录。 |
| `Run_End` | 松开跑步后减速并收步。 | 正式实测 | 前闪接跑后松方向已验收停；细分退出条件仍待核。 |
| `Evade_Front` | 有方向时向前闪避。 | 正式实测 | 此前前闪持方向接跑、松开收势已验；本批双向选片及早晚重按已验，客户端确认待验证。 |
| `Run_Start` | 从停止或较慢步态开始跑。 | 无对应证据 | 表内与跑循环共片，既有核查未发现进入此独立状态的边；工程跑起可用。 |
| `Evade_Back` | 无方向时后闪拉开距离。 | 正式实测 | 无方向按正式 Shift 后退约 118 cm，原地收势时归还移动。见本批实测。 |
| `TurnBack` | 移动中反向转身再跑出。 | 正式实测 | 已有连续两次转身、跑出脚步记录；新增转移条件待实测。 |
| `Attack_Counter` | 满足反击资格后的还击动作。 | 制作待落盘 | 准备了主体与收招；缺发放反击资格的玩法事件。 |
| `Attack_Rush` | 从跑动或急转发起冲刺攻击。 | 正式实测 | 起跑与持续跑分别实中两次。转身选同一段，靶在转向一侧时命中一次。 |
| `Walk_End` | 步行结束，减速站稳。 | 正式实测 | 本批长按约 0.33 秒后松键，播放常规收步并回待机。 |
| `Walk_Start` | 从站立迈出第一步。 | 正式实测 | 正式步态与起步脚步有记录，本批已保存短收步门槛并实测起步后短按、长按两个分支。 |
| `Walk_Loop` | 保持行走的循环步态。 | 正式实测 | 走跑 BlendSpace 与交替脚步有记录。 |
| `Walk_Start_End` | 刚迈步便松方向时缩短步幅并收步。 | 正式实测 | 正式 Ctrl + W 短按选短收步，长按选普通收步，两次回到待机。 |
| `Attack_Counter_End` | 反击完成后收招。 | 制作待落盘 | 与反击主体的内部衔接已准备；缺正式反击入口。 |
| `Attack_Rush_End` | 冲刺攻击结束时收刀并回到可操作状态。 | 正式实测 | 第四段进 End 并自然结束，W 可恢复移动。 |
| `ReflectBullet` | 反射或拨开来袭弹体。 | 制作待落盘 | 内部动作衔接已准备；缺有效弹反的玩法事件。 |
| `ReflectBullet_End` | 结束反弹动作、回收姿态。 | 制作待落盘 | 表中与主体共片；衔接脚本已有，正式弹反未接。 |

### 滑索（10）

图位置为 `Base Layer.Sub_Move.ZipLineLocomotion`。

| 状态名 | 按名字推测的用途 | UE 5.9 现状 | 依据或缺口 |
| --- | --- | --- | --- |
| `ZipLine_Move_Loop` | 挂在绳索上持续滑行。 | 制作待落盘 | 是多条内部衔接的目标；工程缺绳索目标和移动控制。 |
| `ZipLine_Exit` | 主动或正常离开滑索。 | 制作待落盘 | 离绳姿态有离线制作入口；正常离绳及落地交接未证。 |
| `ZipLine_TurnBack` | 在绳索上折返。 | 制作待落盘 | 内部衔接已准备；绳上反向操作未接。 |
| `ZipLine_Change` | 滑行中换绳或换轨。 | 制作待落盘 | 表中主体借用滑行循环；换绳目标及操作未接。 |
| `ZipLine_Enter_Loop` | 开始上绳后维持过渡姿态。 | 制作待落盘 | 属于已准备的入场链；实际挂接入口未接。 |
| `ZipLine_Enter_End` | 结束上绳动作，准备进入稳定滑行。 | 制作待落盘 | 属于已准备的入场链；实际挂接入口未接。 |
| `ZipLine_HitFly` | 滑索上受击、可能被打离绳索。 | 制作待落盘 | 制作逻辑使用表中实际引用的滑行循环片；受击脱离的玩法未接。 |
| `ZipLine_QTE_01` | 滑行中的一次时机输入动作。 | 制作待落盘 | 表中引用换绳片；内部衔接已准备，QTE 输入与判定未接。 |
| `ZipLine_Fall` | 离开或掉下滑索后的下落。 | 制作待落盘 | 有掉落姿态制作逻辑；未经绳上状态实际触发。 |
| `ZipLine_Enter_Start` | 开始抓绳、上绳。 | 制作待落盘 | 内部入场链已准备；工程没有确认可用的挂接发起者。 |

### 待机、交互、出生与复活（12）

图位置为 `Base Layer.Sub_Idle`。

| 状态名 | 按名字推测的用途 | UE 5.9 现状 | 依据或缺口 |
| --- | --- | --- | --- |
| `Idle` | 普通站立待机。 | 正式实测 | 三连结束返回普通待机、持续藏剑有单机记录。 |
| `Idle_AFK_01` | 长时间无操作后的待机小动作起手。 | 有素材或预演 | 临时 Montage 中验证过，自动从普通待机进入未接。 |
| `QuestStart` | 任务开始时的登场或过场动作。 | 有素材或预演 | 有动作与独立镜头；正式任务触发未证。 |
| `Action_Interact_01_Start` | 开始一段场景交互。 | 无对应证据 | 表中借用待机片；环站踏板重叠开门不触发此动作。 |
| `Action_Interact_01_Loop` | 交互持续期间保持姿态。 | 无对应证据 | 表中借用待机片；未核到持续交互调用。 |
| `Action_Interact_01_End` | 交互完成后回到可操作姿态。 | 无对应证据 | 表中借用待机片；未核到角色交互结束调用。 |
| `Revive_01` | 复活表现变体 01。 | 有素材或预演 | 有复活片；没有正式复活流程，编号用途未证。 |
| `Revive_02` | 复活表现变体 02。 | 有素材或预演 | 有复活片；与其他编号的选择条件未证。 |
| `Revive_03` | 复活表现变体 03。 | 有素材或预演 | 有复活片；与其他编号的选择条件未证。 |
| `Revive_04` | 复活表现变体 04。 | 有素材或预演 | 有复活片；与其他编号的选择条件未证。 |
| `Born` | 首次生成或登场时的初始姿态。 | 无对应证据 | 表中借用待机片；项目出生可用，此独立动作入口未证。 |
| `Idle_AFK_01_Loop` | 长待机起手后反复播放的部分。 | 有素材或预演 | 预演验到尘粒跨段和闪光，自动进入循环未接。 |

### 受击方向与轻重（6）

图位置为 `Base Layer.Sub_Hit`。

| 状态名 | 按名字推测的用途 | UE 5.9 现状 | 依据或缺口 |
| --- | --- | --- | --- |
| `Hit_L_F` | 角色遭受轻击时的前向变体。 | 有素材或预演 | 有前向轻受击片；受击 GA 无触发和动作调用。 |
| `Hit_L_B` | 角色遭受轻击时的后向变体。 | 有素材或预演 | 有后向轻受击片；受击 GA 无触发和动作调用。 |
| `HitFly_F` | 被击飞时的前向变体。 | 有素材或预演 | 有击飞片；朝向、位移、落地与起身规则未接。 |
| `HitFly_B` | 被击飞时的后向变体。 | 有素材或预演 | 有击飞片；F／B 的参考坐标与位移规则未证。 |
| `Hit_H_F` | 角色遭受重击时的前向变体。 | 有素材或预演 | 有前向重受击片；重击、破韧与打断规则未定。 |
| `Hit_H_B` | 角色遭受重击时的后向变体。 | 有素材或预演 | 有后向重受击片；重击、破韧与打断规则未定。 |

### 进退场、支援与切入（33）

图位置为 `Base Layer.Sub_Switch`。

| 状态名 | 按名字推测的用途 | UE 5.9 现状 | 依据或缺口 |
| --- | --- | --- | --- |
| `SwitchOut_Normal` | 正常切换队员时，原角色退场。 | 正式实测 | 真实换出事件激活专用 GA，旧角色侧撤，动作结束进入 Benched。 |
| `SwitchIn_Normal` | 正常切换队员时，新角色进场。 | 正式实测 | 真实换入事件驱动专用 GA 播落稳动作，Z／C 往返均记录到该 Montage。 |
| `SwitchIn_Attack` | 换人时以攻击动作登场。 | 制作待落盘 | 已准备相应动作段；普通换人事件缺攻击切入类型。 |
| `SwitchOut_Attack` | 以攻击状态或攻击型换人方式退场。 | 制作待落盘 | 制作逻辑引用表中指定的后闪片；换出攻击的选择与判定未证。 |
| `SwitchIn_Attack_End` | 结束攻击型入场并收招。 | 制作待落盘 | 已准备与主体衔接；缺攻击切入选择。 |
| `SwitchIn_Attack_Ex_02` | 强化切入攻击的 02 型主体。 | 制作待落盘 | 有动作和内部衔接；缺强化切入资格，专用金色效果未落盘。 |
| `SwitchIn_Attack_Ex_02_End` | 强化切入 02 型的收招。 | 制作待落盘 | 内部衔接已准备；正式玩法未触发。 |
| `SwitchIn_Attack_Ex_Start` | 强化攻击切入的通用起手。 | 制作待落盘 | 内部衔接已准备；缺指定队员和切入类型的事件。 |
| `Attack_BeHitAid` | 队友受击时触发的支援攻击。 | 制作待落盘 | 与反击共用身体片，受击支援事件未接。 |
| `Attack_BeHitAid_End` | 受击支援攻击后的收势。 | 制作待落盘 | 与反击收招共片；没有正式受击支援分派。 |
| `Attack_ParryAid_H_Start` | 重型招架支援起手。 | 制作待落盘 | 轻重起手共片，已列入姿态制作；缺正式招架与支援分派。 |
| `Attack_ParryAid_L` | 轻型招架支援的主体动作。 | 制作待落盘 | 主体与收招可准备；轻重选择、目标未接。 |
| `Attack_ParryAid_L_End` | 轻型招架支援收招。 | 制作待落盘 | 从轻型支援主体进入的正式链未接。 |
| `Attack_ParryAid_H_End` | 重型招架支援收招。 | 制作待落盘 | 从重型支援主体进入的正式链未接。 |
| `Attack_ParryAid_H` | 重型招架支援的主体动作。 | 制作待落盘 | 主体与收招可准备；轻重选择、目标未接。 |
| `Attack_AssaultAid` | 队友发动的突击支援。 | 制作待落盘 | 主体与收招可准备；战斗没有确认这种支援的分派。 |
| `Attack_AssaultAid_End` | 突击支援完成后的收招。 | 制作待落盘 | 专项收招已准备；缺正式突击支援入口。 |
| `Attack_ParryAid_L_Start` | 轻型招架支援起手。 | 制作待落盘 | 与重型起手共片，已列入姿态制作；没有正式选择结果。 |
| `SwitchIn_Attack_Ex_03` | 强化切入攻击的 03 型主体。 | 制作待落盘 | 有动作和内部衔接；缺强化切入资格，专用金色效果未落盘。 |
| `SwitchIn_Attack_Ex_04` | 强化切入攻击的 04 型主体。 | 制作待落盘 | 内部衔接已准备；实际触发、命中未证。 |
| `SwitchIn_Attack_Ex_Start_01` | 强化切入 01 型的起手。 | 制作待落盘 | 可核到独立内部后继；未接正式 QTE 选择。 |
| `SwitchIn_Attack_Ex_Start_02` | 强化切入 02 型的起手。 | 制作待落盘 | 可核到独立内部后继；未接正式 QTE 选择。 |
| `SwitchIn_Attack_Ex_Start_03` | 强化切入 03 型的起手。 | 制作待落盘 | 可核到独立内部后继；未接正式 QTE 选择。 |
| `SwitchIn_Attack_Ex_Start_04` | 强化切入 04 型的起手。 | 制作待落盘 | 可核到独立内部后继；未接正式 QTE 选择。 |
| `SwitchIn_Attack_Ex_03_End` | 强化切入 03 型的收招。 | 制作待落盘 | 缺正式强化切入入口。 |
| `SwitchIn_Attack_Ex_04_End` | 强化切入 04 型的收招。 | 制作待落盘 | 缺正式强化切入入口。 |
| `SwitchIn_Attack_Ex_01_01` | 强化切入 01 型的第一小段。 | 制作待落盘 | 武器发光已单独预演；整套切入未由正式事件发起。 |
| `SwitchIn_Attack_Ex_01_02` | 强化切入 01 型的第二小段。 | 制作待落盘 | 复用强化普攻第四段身体片；发光已预演，切入未接。 |
| `SwitchIn_Attack_Ex_01_02_End` | 强化切入 01 型第二小段的收招。 | 制作待落盘 | 借用强化普攻第四段收招；缺切入生产者。 |
| `SwitchIn_Attack_01` | 攻击型换入的 01 号变体。 | 制作待落盘 | 有动作片和内部段；和无编号版的正式选择条件未证。 |
| `SwitchIn_Attack_Ex_Start_01_Start` | 进入强化切入 01 型起手之前的引导段。 | 制作待落盘 | 有独立片段及姿态制作逻辑；未从正式 QTE 进入。 |
| `SwitchIn_Attack_01_End` | 01 号攻击型换入的收招。 | 制作待落盘 | 与主体的内部衔接已准备，正式选择未接。 |
| `SwitchIn_Execute_01` | 换人时承接处决表现的 01 型。 | 制作待落盘 | 姿态制作引用处决结束片；普通换人事件没有处决类型。 |

### 普通与强化普攻（14）

图位置为 `Base Layer.Sub_Attack.Sub_Attack_Normal`。

| 状态名 | 按名字推测的用途 | UE 5.9 现状 | 依据或缺口 |
| --- | --- | --- | --- |
| `Attack_Normal_02` | 普通连击的第二次攻击。 | 正式实测 | 正式三连打靶和手动换出已验，原作者独立通知仍保留。 |
| `Attack_Normal_01_End` | 普通连击第一段的收招。 | 正式实测 | 单按首刀进入 End，原能力及动作位移退出后可走动。 |
| `Attack_Normal_03` | 普通连击的第三次攻击。 | 正式实测 | 正式三连打靶和手动换出已验，原作者独立通知仍保留。 |
| `Attack_Normal_03_End` | 普通连击第三段的收招。 | 正式实测 | 有三连结束回待机的记录；新落剑声在打中与空挥场都有录音，最新段边界仍另验。 |
| `Attack_Normal_02_End` | 普通连击第二段的收招。 | 正式实测 | 有松手停在第二段并自然收势、回待机的实拍；最新段边界待验。 |
| `Attack_Normal_01` | 普通连击的第一次攻击。 | 正式实测 | 正式三连打靶和手动换出已验，原作者独立通知仍保留。 |
| `Attack_Normal_Enhance_04_End` | 强化普攻第四段的收招。 | 制作待落盘 | 普通 E 已可攒点。缺四段专属可用 Montage，未授予，30 点不扣。 |
| `Attack_Normal_Enhance_01_End` | 强化普攻第一段的收招。 | 制作待落盘 | 普通 E 已可攒点。缺四段专属可用 Montage，未授予，30 点不扣。 |
| `Attack_Normal_Enhance_03_End` | 强化普攻第三段的收招。 | 制作待落盘 | 普通 E 已可攒点。缺四段专属可用 Montage，未授予，30 点不扣。 |
| `Attack_Normal_Enhance_02_End` | 强化普攻第二段的收招。 | 制作待落盘 | 普通 E 已可攒点。缺四段专属可用 Montage，未授予，30 点不扣。 |
| `Attack_Normal_Enhance_02` | 强化普攻第二段主体。 | 制作待落盘 | 普通 E 已可攒点。缺四段专属可用 Montage，未授予，30 点不扣。 |
| `Attack_Normal_Enhance_03` | 强化普攻第三段主体。 | 制作待落盘 | 普通 E 已可攒点。缺四段专属可用 Montage，未授予，30 点不扣。 |
| `Attack_Normal_Enhance_04` | 强化普攻第四段主体。 | 制作待落盘 | 普通 E 已可攒点。缺四段专属可用 Montage，未授予，30 点不扣。 |
| `Attack_Normal_Enhance_01` | 强化普攻第一段主体。 | 制作待落盘 | 普通 E 已可攒点。缺四段专属可用 Montage，未授予，30 点不扣。 |

### 特殊技（4）

图位置为 `Base Layer.Sub_Attack.Sub_Attack_Branch`。

| 状态名 | 按名字推测的用途 | UE 5.9 现状 | 依据或缺口 |
| --- | --- | --- | --- |
| `Attack_Special_01` | 普通特殊技的主体攻击。 | 正式实测 | E 与改键 J 各命中 3 次，进入 End 后自然收招。 |
| `Attack_ExSpecial_01_End` | 强化特殊技结束时的收招。 | 正式实测 | 同一次正式强化 E 在两端进入 End，能量未重复扣费。 |
| `Attack_Special_01_End` | 普通特殊技结束时的收招。 | 正式实测 | E 与改键 J 各命中 3 次，进入 End 后自然收招。 |
| `Attack_ExSpecial_01` | 强化特殊技的主体攻击。 | 正式实测 | 8 次普攻实扣血得 40 能量，正式 E 选段 1，起手一次扣 40。 |

### 受击抖动叠加层（2）

图位置为 `HitShake Layer`。

| 状态名 | 按名字推测的用途 | UE 5.9 现状 | 依据或缺口 |
| --- | --- | --- | --- |
| `Empty` | 叠加层空闲，不施加额外受击姿态。 | 无对应证据 | 表中没有身体片；未证项目另设了同名叠加状态。 |
| `Hit_Shake` | 在基础姿态上叠加短暂的受击颤动。 | 有素材或预演 | 有抖动片；受击强度、叠加入口与恢复未接。 |

### 只出现在动作配置中的名字（13）

| 配置动作名 | 按名字推测的用途 | 工程依据或缺口 |
| --- | --- | --- |
| `Attack_BlinkGP_01` | 与瞬步或防御时机有关的攻击变体。 | GP 的含义、触发输入和判定均未确认。 |
| `Attack_BreakDoor_01` | 用攻击破门或破坏可互动阻挡。 | 环站踏板是不同的机关入口，没有对应角色破门攻击。 |
| `Attack_Execute_A01` | 处决演出的 A 型第一个变体。 | 处决序列已有独立预演；战斗选择目标及本变体的资格未接。 |
| `Attack_Execute_A02` | 处决演出的 A 型第二个变体。 | 处决序列已有独立预演；战斗选择目标及本变体的资格未接。 |
| `Attack_Execute_B01` | 处决演出的 B 型第一个变体。 | 处决序列已有独立预演；战斗选择目标及本变体的资格未接。 |
| `Attack_Execute_B02` | 处决演出的 B 型第二个变体。 | 处决序列已有独立预演；战斗选择目标及本变体的资格未接。 |
| `Attack_Execute_B03` | 处决演出的 B 型第三个变体。 | 处决序列已有独立预演；战斗选择目标及本变体的资格未接。 |
| `Attack_Execute_B04` | 处决演出的 B 型第四个变体。 | 处决序列已有独立预演；战斗选择目标及本变体的资格未接。 |
| `Attack_Execute_C01` | 处决演出的 C 型第一个变体。 | 处决序列已有独立预演；战斗选择目标及本变体的资格未接。 |
| `Blink` | 瞬步或快速闪身。 | 未证明有独立于前后闪的同名可玩动作；是否位移到目标点未知。 |
| `EvadeAid` | 以闪避介入的支援。 | 缺谁支援谁、何时取得资格的正式分派。 |
| `PerfectBlink` | 满足时机的完美闪身。 | 有配置与完美闪避事件名，缺实际判定和触发者。 |
| `Sprint` | 快速奔跑或主城冲刺时的表现。 | 该配置名涉及主城冲刺，不能与工程 Shift 的前闪能力视为同一项。 |

### 全局入口与子图路由（3 + 22）

Any State 表示可从该层任意活动状态检查的入口。Entry、Exit 分别用于进入子图时选择分支和离开子图时交还控制。它们自身没有独立招式可供打靶；相应玩法的进度见最后一列。

| 手册路由 | 按名字推测的用途 | 当前依据 |
| --- | --- | --- |
| `Base Layer Any State` | 全身层的全局转移入口。 | 表中有 11 条全局出边，项目相应动作的覆盖程度不同。 |
| `HitShake Layer Any State` | 受击抖动层的全局入口。 | 表中无出边。 |
| `SE Layer Any State` | SE 层的全局入口。 | 表中无出边。 |
| `Base Layer ／ Entry`、`Base Layer ／ Exit` | 处理全身状态的总入口与返回。 | 角色、GA 与 AnimBP 分担运行，整套总路由未验。 |
| `Base Layer.Sub_Move ／ Entry`、`Base Layer.Sub_Move ／ Exit` | 进入或退出地面移动动作。 | CMC、AnimBP 和闪避 GA 已覆盖部分行为。 |
| `Base Layer.Sub_Move.ZipLineLocomotion ／ Entry`、`Base Layer.Sub_Move.ZipLineLocomotion ／ Exit` | 进入或离开滑索移动子图。 | 缺滑索目标与控制权的正式交接。 |
| `Base Layer.Sub_Idle ／ Entry`、`Base Layer.Sub_Idle ／ Exit` | 在待机、交互和登场间分派。 | 普通待机已用，其他入口见对应状态。 |
| `Base Layer.Sub_Hit ／ Entry`、`Base Layer.Sub_Hit ／ Exit` | 分派受击类型后返回。 | 缺受击选择、打断与恢复规则。 |
| `Base Layer.Sub_Switch ／ Entry`、`Base Layer.Sub_Switch ／ Exit` | 分派进退场、切入或支援后返回。 | 普通换人事件已有，支援、攻击切入类型缺失。 |
| `Base Layer.Sub_Attack ／ Entry`、`Base Layer.Sub_Attack ／ Exit` | 把攻击请求交给普攻或特殊分支。 | 主攻分流和 E 两种资源分支均有正式键记录。 |
| `Base Layer.Sub_Attack.Sub_Attack_Normal ／ Entry`、`Base Layer.Sub_Attack.Sub_Attack_Normal ／ Exit` | 进入或退出普通及强化连段。 | 普攻主体可玩，强化点已接，专属四段缺可用 Montage，未授予。 |
| `Base Layer.Sub_Attack.Sub_Attack_Branch ／ Entry`、`Base Layer.Sub_Attack.Sub_Attack_Branch ／ Exit` | 进入或退出分支攻击、特殊技。 | 普通与强化技均由同一可改键 E 按余额进入，双端实测已验。 |
| `HitShake Layer ／ Entry`、`HitShake Layer ／ Exit` | 进入或退出叠加的受击抖动。 | 尚未核到正式伤害事件驱动该层。 |
| `SE Layer ／ Entry`、`SE Layer ／ Exit` | 该层的入口与出口占位。 | 表内零状态，SE 的含义和音效接线均未证。 |

### 片段库里另外的名字

手册列出 **119 个动画片段**。其中 83 个被控制器状态直接引用，另 36 个列在下面。一个片段可能由多个状态共用，片段条目数不等于还原节点数。为便于检索，下表省略共同资产名前缀。

| 片段名 | 按名字推测的用途 | 工程依据或缺口 |
| --- | --- | --- |
| `TL_Destroy` | 片段名可能指破坏演出，TL 的含义未证。 | 未核到正式销毁或演出入口。 |
| `UI_CharSel_Start`、`UI_CharSel_Loop`、`UI_CharSel_Loop_02` | 角色选择页面的开场与两种待机循环。 | 片段在盘，正式选角页面播放未证。 |
| `UI_Detail`、`UI_Equipment`、`UI_Skill` | 详情、装备、技能页的角色展示。 | 片段在盘，具体页面调用未证。 |
| `UI_DtoE`、`UI_EtoD`、`UI_DtoS`、`UI_StoD`、`UI_EtoS`、`UI_StoE` | 三个界面状态间的双向切换。D／E／S 可能对应详情、装备、技能。 | 字母展开是推测，未见 UI 切页接线。 |
| `Gal_Idle` | 剧情或对话展示的中性待机。 | 未证对应正式对话调用。 |
| `Gal_Angry_Start`、`Gal_Angry_Loop`、`Gal_Angry_End` | 对话中生气姿态的起手、维持和结束。 | 未证对应正式对话调用。 |
| `Gal_Sad_Start`、`Gal_Sad_Loop`、`Gal_Sad_End` | 对话中悲伤姿态的起手、维持和结束。 | 未证对应正式对话调用。 |
| `Gal_Surprise_Start`、`Gal_Surprise_Loop`、`Gal_Surprise_End` | 对话中惊讶姿态的起手、维持和结束。 | 未证对应正式对话调用。 |
| `Gal_Think_Start`、`Gal_Think_Loop`、`Gal_Think_End` | 对话中思考姿态的起手、维持和结束。 | 未证对应正式对话调用。 |
| `MC_Stand_Idle01_Loop`、`MC_Stand_Think_Loop` | 可能是主城或其他展示场景中的站立、思考循环；MC 的全称未证。 | 未证对应场景的自动切换。 |
| `ZipLine_HitFly` | 滑索上受击飞离的候选身体片。 | 同名控制器状态实际引用滑行循环片，不能仅按片名配对。 |
| `Attack_Execute_A01`、`Attack_Execute_A02`、`Attack_Execute_B01`、`Attack_Execute_B02`、`Attack_Execute_B03`、`Attack_Execute_B04`、`Attack_Execute_C01` | 处决的 A、B、C 三组变体。 | 七段独立预演有记录，正式处决入口未接。 |


## 已有输入与能力接线

以下四项记录上批已落盘的输入改动、制作入口及待验部分。

| 项目入口 | 本次确认 |
| --- | --- |
| 闪避、接跑与跨动作取消 | 服务器选片并核重按。修正两处可从调用链复现的时序问题。GAS 源技能被 ScopeLock 锁住时，换招现在当场拒绝，原技能继续。所属端补播失败、中断或到包时已经越过当前 Section，只清理该端原段播放及位移。原激活保留到服务器确认结束，后续接跑或重按结果仍可投递。改动在 [通用能力](../../Source/GGYGO/AbilitySystem/Abilities/GGYGOGameplayAbility.cpp) 和 [地面能力](../../Source/GGYGO/AbilitySystem/Abilities/GGYGOGroundMovementAbility.cpp)。 |
| 主攻击 | 正式 IA_Attack 对应轻攻击标签，角色能力集已授予普攻 GA。保存过的 GA 按 CMC 步态、移动意图及转身状态选择普通起手或 Rush。走跑两路打靶和回到移动通过单机实测，网络纠正待验。 |
| 可改键 E | 制作脚本先检查默认 IMC 中 AttackSpecial 设置行名、动作的输入标签、普通特殊技 GA 的既有授予，再依次保存 IA、IMC、InputConfig、AbilitySet。六种纯 Python 替身路径通过，涵盖首次写入、已保存 IA 续作、同名设置行或重复授予冲突、PIE 拒绝及 IMC 保存失败；成功后重跑的写包数为零。当前四包均已保存，独立实例重启后改键与打靶已通过。[E 制作脚本](../Scripts/wire_pyrios_special_key.py) |
| 主动换人 | 指定槽及相邻槽的玩家 RPC 均传 PlayerRequest，Teams 在旧能力收到换出回调前读原激活的 Montage 实例及准入点。死亡替补、脚本入口各自传对应来源。两个 GA 的五个手动换出门槛冷读和地面切人均已验。 [权威换人入口](../../Source/GGYGO/Teams/GGYGOSquadComponent.cpp) |

12 月 12 日重建 Editor，上一批输入验收沿用该 DLL。新增资源和音源窗口后已重新构建并复测，见上方正式资源与动作音画。

### 正式玩法分支的定向制作

[仓内单项入口](../Scripts/wire_pyrios_gameplay_branches.py) 每次接受一个动作名。可在工程自己的 UE Python 环境从该脚本调用 `run("held_run")` 等单项，也可把动作名作为脚本的唯一参数。脚本依赖位于同一仓内目录。原本机 `author_nodes` 入口现只转发一个显式动作名；空请求会报错。

| 动作名 | 当前正式包与制作边界 |
| --- | --- |
| `primary_attack` | 普攻 GA、普通三段与 Rush 已落盘。当前包包含起手函数、步态、方向及 TurnBack 查询和 Rush 引用。入口按条件的真假执行线和四个正式引用验证站走出普攻、跑动与 TurnBack 出 Rush。既有接线吻合时写包数为零。 |
| `held_run` | 前闪 Montage 的接跑点、闪避 GA 的服务器方向判定和请求接跑已保存。既有引脚读档显示，持续持方向才会请求接跑。所属端确认图与接跑设置共用此入口。本批已保存确认图和接跑配置，并由新实例冷读。 |
| `directional_dodge` | 有方向取前闪、无方向取后闪；后闪归入持续移动监听。正式 `AM_Pyrios_Evade_Back` 已保存并由闪避蓝图选择。入口要求两份现有 Montage 和各自播放段、Slot 内的指定通知，缺依赖时零写入。 |
| `manual_switch_combo`、`manual_switch_special` | 分别只改普攻 GA 或普通特殊技 GA 的主动换人窗口。两项独立于闪避，沿用已确定的配置，保留同一表中其它动作的条目。已保存，重跑未追加或重写。 |
| `special_key` | 普通 E 的 IA、IMC、角色输入配置及能力授予。重复执行检查设置和已有引用，跳过已完成项。 |
| `combat_resources` | [普攻、E 与闪避 GA 的资源及窗口](../Scripts/wire_pyrios_combat_resources.py)。强化 E 的动作定义来自工程已有能力，原模板只读。 |
| `combat_audio_fx` | [三刀、Rush、普通与强化特殊技 Montage](../Scripts/wire_pyrios_combat_audio_fx.py)。检查其他轨道和原命中通知不变。 |
| `input_windows` | 给同一条动作链补齐 Combo、普通特殊技、Sprint 的 7／11／11 条输入许可和 5 个手动换人门槛。只给两份既有 Montage 追加缺失输入通知。独立冷读后重复执行未写包。 |
| `native_walk` | 角色配置曾将同一 Ctrl 同时投递给 Hero 原生慢走和无对应 Spec 的 GAS 路由，日志出现 NoMatchingSpec。只移除重复能力行，原生入口和其他输入行保持一致。重新加载配置，持续 Ctrl + W 后左键仍出首刀，无新增该告警。 [修正前](../../Saved/Codex/GameplayNodes_20261213/play/before_walk.json) · [修正后](../../Saved/Codex/GameplayNodes_20261213/play/after_walk.json) |

已验证的单机输入、音画与地面切人见[正式动作入口反查](#2026-12-13-正式动作入口反查)。本轮联机包含同进程单靶资源、E 选段、音画和混出交接。

## 先前移动与攻击需求的决定

凡原包能确认的动作行为，以原版为准。只有缺少原始依据且影响玩法的选择才向用户询问，已有明确答复的项目配置继续沿用。

包括走跑起停、前后闪、TurnBack、普攻、强化普攻、特殊技、强化特殊技，以及原图放在移动、换人和支援分组下的攻击。移动组中的绳索动作、需要外部战斗事件的切入和反击，须核实项目里是否已有对应生产入口。逐项记录缺少的前置条件。
跑步起步、持续跑和 TurnBack 中按普攻进入 `Attack_Rush`，步行和站定时同键进入普通三连。用正式输入对靶核验两条路由及收招。
玩家手动换人按原动作开窗，普攻一、二、三段分别第 18、20、70 帧，冲刺攻击第 35 帧，普通特殊技第 40 帧。过窗后沿用现有离场续招规则。死亡自动换人和脚本换人继续走原入口。
站定按 Shift 后闪，有方向输入时前闪。冲刺攻击的命中窗取实际有效挥刃段，伤害沿用项目普通近战倍率；两项是用户选定的项目配置。原包已确认的是动作、武器显示与出招条件。
普通与强化特殊技共用可改键的 E。原包 Pyrois_SpecialSkill 监听 CurSP 的 40 点阈值，向上、向下分别写 Int_BranchIndex 为 1、0。强化普攻另由 Pyrois_CurChargePoint 的 30 点阈值驱动 Bool_CanUseEnhanceAttack。项目已分别接入 5 点奖励。E 起手按能量选段。强化普攻按用户要求在素材未齐时继续关闭。
首刀移动取消目标为第 26 帧，正式资产仍为 0.486282 秒。攻击通知实读 0.275024 秒，接续选择另有第 18 帧门槛。两份已有通知本次未移动。前闪第 18 帧持方向单次接跑，目标从跑循环第 5 帧播放。错过这一帧后，第 24 帧起仍可由合格移动意图交还步态。

## 实现与验收

本需求由负责人自主推进和编译，按看板协调构建及 UE 使用。本次资源与音画涉及通用 C++、角色能力蓝图和 Montage，已构建 Development Editor。

动画节点和窗口由角色资产表达，GAS 负责能力，CMC 负责移动。通过正式玩家入口验证对应条件成立和不成立时的结果，攻击检查接续、打断、收招、出招与命中。仅有导出字段、Clip 或编辑器预览的条目单列。当前由动画资产原会话实施。

## 12 月 8 日离线批次落盘记录（UE 5.9）

下表仅记录 12 月 8 日暂停编译时的历史状态。当时已完成两次 Development Editor 构建并保存两个正式资产。当前工程 `F:/ue_project/GGYGO_UE59` 的结果以[正式动作入口反查](#2026-12-13-正式动作入口反查)和[原有 57 项](#2026-12-12-从原有-57-项接到正式入口)为准。实测使用本地普通特殊技包。

| 交付状态 | 对象和内容 |
| --- | --- |
| 正式包已保存 | [GA_Pyrios_Attack_Combo](../../Content/Characters/Player/Pyrios/Abilities/GA_Pyrios_Attack_Combo.uasset) 的起手与接续函数、第四段 Rush；[AM_Pyrios_Attack_Rush_01](../../Content/Characters/Player/Pyrios/Animation/Attack/AM_Pyrios_Attack_Rush_01.uasset) 的攻击、移动和两段命中窗。冷启动读回和本需求的正式输入仍待验。 |
| 源码已写，待新构建 | GAS 先核实际 Mesh、socket、Trace、曲线、通知与任务配置，服务器按当前原激活及 Montage 窗口批准跨动作取消。地面选片、24／28 帧重按及第 18 帧接跑由服务器决定，所属端按 Spec、激活键与播放版本消费；迟到接跑独立于本地播放对象。RMS 保持相同权威起点及持续时间，补播进度单独消费。Teams 在现有权威换出入口识别玩家请求。 |
| 制作脚本已写，尚待保存 | 普攻三个攻击点与三个移动点、六组收招边界、步态 ABP 与 Pyrios MovementSet、前后闪、普通切换、E 的改键映射与正式授予，以及有原始后继的强化、支援、切入与绳索姿态。角色 ABP 有已有修改；正式包制作时核对每条原规则的节点、函数、连接与阈值，检查共用、脏包及已有回调。如果形状有冲突，保留该包并报告具体过渡，其余独立资产可以继续。本表保留先前整批制作记录。本轮正式玩法分支使用[单项入口](../Scripts/wire_pyrios_gameplay_branches.py)。 |
| 原失败记录 | E 保存阶段编辑器处于 PIE，`save_loaded_asset` 返回 false。该次执行停在 IA，后面的动作没有写入。新入口制作前及每次保存前检查 PIE，先保存 IA，再保存 IMC、InputConfig 和 AbilitySet，分别检查返回值和文件。冷启动续作按实际文件核对同名 IA、配置与授予，不重复追加。已存在的脏包须保留。[原错误](../../Saved/Codex/PyriosOriginalNodes_20261208/author_nodes.result) · [编辑器日志](../../Saved/Codex/PyriosOriginalNodes_20261208/editor2.log) |

## 原图逐项核对

以下帧均按原片 60 Hz。条件里的 FrameCount 与开启 HasExit 的退出帧分别读取；没有 HasExit 的转移，其旁列帧值不作为附加门槛。UE 制作的普攻、闪避窗口按含下界、不含上界处理。原控制器保留了 FrameCount 的比较模式和阈值；自定义模式 9 在相等帧的求值顺序尚未经原游戏运行验证。

| 原图状态或配置项 | 正式来源、行为与当前差异 |
| --- | --- |
| Idle、Walk_Start、Walk_Start_End、Walk_Loop、Walk_End、Run_Start、Run_Loop、Run_End、TurnBack | Pyrios 配置将 Walk_Start 第 64 帧接到 Walk_Loop 第 18 帧，混合 0.3 秒；松键 <12 帧选短收步。Walk_Loop 在原第 38 帧读走转跑条件，准备从跑循环第 0 帧接管。Walk_Start_End、Walk_End、Run_End 原自然退出为 260、336、306 帧。正式 ABP 读取 CMC 入段相位并继续驱动已有 BlendSpace 播放器。在原资源中尚未定位 Bool_WalkToRun 的置位者，目前该资格使用工程既有持续输入。 |
| TurnBack／Run_End 边缘 | 原片同一时钟上，第 42 帧起释放方向可收跑；第 48 帧起出现新的有效反向输入可重入 TurnBack，混合 0.03 秒；第 90 帧持方向回 Run_Loop 第 22 帧。角色设置使用原时间窗，CMC 继续负责曲线、胶囊位移和真实 RunOut。原先需要先完成 RunOut 水平位移才能重入，会挡住第 48 帧的可见边，Pyrios 已改为在原窗读反向输入。跑停反向在 <9 帧时有效。原 Run_Start 与 Run_Loop 共用 Run_Loop 片；核遍 state、AnyState、selector 没有发现 Run_Start 入边。实际跑起按普攻仍选 Rush。 |
| Evade_Front／Back | 有方向按 Shift 前闪，无方向后闪。前闪第 18 帧单次接跑，第 24 帧起允许后续合格移动；后闪第 38 帧起监听合格意图，持续无输入则继续收势。A 在前闪 [4,24)、后闪 [4,38) 接 Rush，随后接普通首刀；Shift 重按下界分别为 24、28 帧。服务器核原段和实例，所属端消费选片与接跑结果。后闪和持续移动通知已落盘。单机重按和跨动作已验，双端窗口待验。 |
| Attack_Normal_01／02／03，各自 End | 首刀现攻击点 0.275024 秒、移动点 0.486282 秒。原移动阈值 26/60=0.433333 秒，正式点约晚 3.18 帧，此次保留已有通知，尚未对齐。正式二、三刀移动点实读 0.294483、1.399900 秒，制作目标 0.5、1.333333 秒。A 在 [18,48)、[20,50) 接下一刀，超上界重起首刀；三刀从第 70 帧可再出首刀。End 可重起。 |
| Attack_Rush／End | 跑步起步、持续跑或 TurnBack 按同一普攻键选 Rush，步行／站定选普攻。第 35 帧 A 接普通二刀、45 帧可移动。普通一刀近战倍率 1.0；项目双命中窗为 5–11、18–24 帧，刀尖主要加速段分别在 7–10、19–22 帧。原包提供动作和武器显示，命中窗与倍率属项目配置。两次实扣血、收招和回移动通过本次单机正式输入验证。 |
| Attack_Special_01／End、Attack_ExSpecial_01／End | 普通 E 在普攻 18／20／70、Rush 35 帧后可进；普通特殊技第 40 帧允许 A 接三刀或 E 重起，第 50 帧可移动。可改键 E 先核 40 能量，达标选强化段并在成功起手时扣，余额不足选普通。普通和强化没有两份授予。 |
| Attack_Normal_Enhance_01–04 及各 End | 八个源片在盘。未授予的强化 GA 制作逻辑按原 32／40／80 帧和真实持续按压接二、三、四段；三段 End 前 30 帧新按 A 可接四段。各 Main→End、各 End 退出保留原片、帧与混合。Pyrois_CurChargePoint 30 点写强化资格；工程普通技每次有效命中获得 5 强化点。制作逻辑仅首段配置 30 点费用，缺四段专属可用 Montage，已验证未开放时不扣费。强化定义不设推测伤害。[强化连段](../Scripts/wire_pyrios_enhanced_combo.py) · [段间转移](../Scripts/wire_pyrios_original_input_windows.py) |
| Attack_Counter／End、Attack_BeHitAid／End、ReflectBullet／End | Counter 与 BeHitAid 共用 Counter_01 及收招片，已准备各自 Main→End。ReflectBullet 依原退出转入 End 并接 Run_Loop。完美闪避、受击支援、反弹命中是独立的外部资格，目前缺少对应生产者。 |
| SwitchIn_Normal、SwitchOut_Normal | Teams 已有普通换入、换出事件和退场等待。两个独立地面 GA 已接两事件。换入第 6 帧方向仍按住时先接跑；错过该单点后，后续移动交回普通步态。同帧原攻击／移动的优先级待正式验证。原玩家主动换出门槛为普攻一／二／三刀 18／20／70、Rush 35、特殊技 40 帧。现行 Teams 接受手动换人后依策略取消或留场，按用户选择，仅玩家手动换出受原门槛限制，过窗后继续现有离场续招；死亡自动及脚本换人沿用现行规则。 |
| SwitchIn_Attack／End、SwitchIn_Attack_01／End、SwitchOut_Attack、SwitchIn_Execute_01 | 原状态分别依赖换入攻击选择、换出攻击或处决类型。SwitchOut_Attack 引用 Evade_Back_01，SwitchIn_Execute_01 引用 Execute_End_01。现行普通 Squad 事件没有原切换类型，不能据事件名判定攻击。 |
| SwitchIn_Attack_Ex_Start、Start_01_Start、Start_01–04，Ex_01_01、Ex_01_02／End、Ex_02／03／04 各 End | 原 QTE 选择器和方向技能配置存在；Start_01／02／03／04 的自然后继分别为 Ex_03／Ex_02／Ex_01_01／Ex_04，Ex_01_02 用强化普攻四段。工程没有对应 ExQTE 类型和参战选择事实。 |
| Attack_ParryAid_L_Start、H_Start、L／H 及 End，Attack_AssaultAid／End | 两个起手共享原 ParryAid_Start 片，轻重结果和突击支援取决于受击、招架与援助类型。当前无生产该类型的正式支援分派。 |
| ZipLine_Enter_Start／Loop／End、Move_Loop、Exit、TurnBack、Change、HitFly、QTE_01、Fall | 原入场、转身、换绳和 QTE 的确定后继接 Move_Loop。HitFly 原引用 ZipLine_Middle_Loop 的 18 帧周期，播放至原第 60 帧；Exit／Fall 自然退出为 90／33。上绳、换绳、沿绳移动、受击掉落及 QTE 尚无正式玩法生产者；Exit 第 42 帧有移动输入的提前离开需该上游。[原姿态状态链](../Scripts/wire_pyrios_source_state_chains.py) |
| 配置独有的 Sprint、Blink、PerfectBlink、EvadeAid、Attack_BlinkGP_01、Attack_BreakDoor_01、Attack_Execute_A01／A02／B01–04／C01 | 可核到配置回调。Sprint 包含主城表现规则；其余需要闪避支援、破门及处决等对应事件、目标与资格。配置回调、表现或同名 Clip 均不能单独授予攻击。 |

六组 Montage 实读的 End 起点分别为 101／81／84、68、121／141 帧。原普攻一二三、Rush、普通／强化特殊的 End 起点分别为 100／80／83、67、120／140 帧，End 段自己的退出为 198／300／391、215、220／150 帧。制作器只在 Montage 组合层按原退出裁段并移动 End 的起点，核对原 Slot、片段、Section、绝对通知、Guid、时间与时长；原 AnimationSequence 保留完整。六个包分别核对、保存和重试。缓存中的 31 条原作者通知均在修正后片长内；改后的资产仍待冷读。[正式资产读回](../../Saved/Codex/PyriosOriginalNodes_20261208/inspect_nodes.json) · [制作脚本](../Scripts/wire_pyrios_source_attack_poses.py)

## 待运行验收

1. 单机已验证设置页、改键保存、正式授予及冷读。物理键盘和打包版本尚未验证。
2. 站定、步行、跑步、转身、三连、Rush、E 和双向闪避已用正式 InputKey 验证。第三刀独立落地声与 Rush 两次挥击已由录音复核。专用命中声与动作声内容分离、设备听感仍待验。
3. 同一源时钟在 TurnBack 第 42／48／90 帧前后释放、反向和持方向；48 帧用真实新反向且 RunOut 尚未完成的样例。核第 22 帧入跑、0.03 秒重入混合、跑停第 9 帧前后反向及实际胶囊位移。在普通换入第 6 帧同时输入攻击与移动，核对原优先级。
4. 两端测原窗前后输入、前后闪 24／28 帧重按拒绝与接受、服务器拒绝攻击后旧闪避仍播放、无方向后闪跨 38 帧继续、迟到 Started 后的接跑只触发一次。取服务器／所属端 CMC 中同一源的 MontageStartSeconds、Duration、GetTime 与最终胶囊结果。坏 socket、Trace 或缺通知应保留原动作。未取得运行结果前保持待验。
5. 地面换人已有窗前及首个过窗采样。两端继续在普攻一二三、Rush、普通特殊技各自切人窗口的前一帧、当帧和后一帧按正式换人键；观察拒绝时原技继续，有效时依现行规则取消或留场。另测窗前死亡、脚本指定换人和其它角色的普通手动换人。两端记录在场角色、原激活、窗口与换出决定。

## 已完成的离线校验

- 核对原控制器 102 个状态的条件、顺序、退出帧、混合与目标偏移，六个独立普攻通知及五个玩家换人窗的 15 个边界样例。离线命令为 `python -B AAADocs/Scripts/verify_pyrios_original_nodes_offline.py`。[可重复核对](../Scripts/verify_pyrios_original_nodes_offline.py)
- 对有确定输入片和后继的 10 条状态链核到 20 条原边。替身执行经过 29 个未授予 Montage 制作目标，并覆盖一包冲突后继续其余五包、重试成功和重复运行。11 份制作与实测脚本通过语法和全局名称检查。本次实测仅覆盖已接入的正式玩法。离线准备的未授予动作不计入正式验证。
