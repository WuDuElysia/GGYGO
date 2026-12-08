# Pyrios 冲刺接跑

正式玩家 `BP_PC_Pyrios` 在地面点按冲刺键发起一次完整前闪，默认左 Shift。第 18 帧读取那一刻的方向输入。持方向键则接 Run，松开则继续原动作的停步、收势和回正。错过节点后再按方向，不会补触发接跑。

## 原动作依据

两份安装包 AnimatorController 的 `machines[0]` 均把 `Base Layer.Sub_Move.Evade_Front` 的第 9 条转移（索引 8）指向 `Base Layer.Sub_Move.Run_Loop`。作者给这条边命名为 `RunLoop`，其中 `m_UserID = 1960976242`。两份控制器都通过 Clip 槽 5 引用同一段 `Avatar_Male_Size03_Pyrois_Ani_Evade_Front_01`，PathID 为 `2342600992763292878`。[控制器 2595203494](../../Saved/Codex/PyriosAllActionFX_20261208/controller_2595203494.json) · [控制器 4238237749](../../Saved/Codex/PyriosAllActionFX_20261208/controller_4238237749.json)

| 原字段 | 值与用途 |
| --- | --- |
| 接跑条件 | `Bool_IsMoving` 的 Mode 为 1；`FrameCount` 的 Mode 为 9，阈值为 18。原控制器没有给出 Mode 9 比较符的等号语义。本需求按用户指定，在 18/60 秒做一次选择。 |
| 时间与目标 | `m_HasExitTime = true`、`m_UseFrameCount = true`、`m_FrameCount = 18`、`m_ExitTime ≈ 18/370`。第 97 帧为原前向位移曲线峰值。 |
| 接跑混合 | `m_HasFixedDuration = true`、`m_TransitionDuration ≈ 0.20`。源还记录 `m_TransitionOffset ≈ 0.80`、`m_TransitionOffsetCount = 5`、`m_TotalFramesDest = 24`、`m_AutoTransitionOffset = false`。两种 offset 的运行时取值优先级未从控制器字段单独证实。 |
| 自然退出 | 无条件的 `Evade_Front → Exit` 位于原第 370 帧，60 Hz 下为 6.167 秒。UE 导入序列长度为 6.183 秒，Montage 使用完整导入序列。 |

原 Clip 的 `m_SampleRate = 60`、`m_MuscleClip.m_StopTime = 6.166667`、`m_Events = []`。接跑的可验证来源是控制器状态边。原边只含移动与帧数条件，未引用特效或无敌窗口。旧项目 AnimBP 中的 `Locomotion_Conduit_To_Moving_Direct` 负责走跑入口，没有给出前闪中途的判定帧。[原 AnimationClip](<F:/AnimeStudio/Exports/ZZZ/Pyrois_SkillFX_Evidence/ConvertedAvatarPrecise/1029623905/AnimationClip/Avatar_Male_Size03_Pyrois_Ani_Evade_Front_01%232342600992763292878.anim>)

## 正式接线

`IA_Sprint → InputTag.Sprint → GA_Pyrios_Sprint` 继续使用正式角色的可改键输入和能力授予。完整 `AM_Pyrios_Sprint` 的 `ActionSignal` 轨道在 0.300 秒放置 `Event.Montage.EvadeToRun`。这个 UE 通知对应原控制器的 `RunLoop` 转移。GAS 只接收原 Montage 实例的通知，GA 蓝图调用 `HasMoveInput`，有输入时调用 `RequestRunOnNextMove`，交回 CMC 并以 0.20 秒混出前闪；无输入时继续播放同一 Montage 并消费原位移。

正式角色继续使用 `ABP_Pyrios` 内的 `BS_Pyrios_WalkRun`。该 BlendSpacePlayer 在移动图中继续推进相位，`WalkRunBlendAlpha` 由 CMC 驱动。此次未强制重置目标跑姿为原 Run_Loop 的第 5 帧；项目内的走跑切换不等于重启一个独立的 Run 状态。独立的 `GA_Dodge` 保留占位。

## 单机验收

UE 5.9 编辑器目标与能力蓝图编译通过。以下结果均取自本次返修后的正式玩家、GAS 输入与 D3D12 游戏视口。[本次逐帧记录](../../Saved/Codex/PyriosSprint/Transition_7e990a39/take.json)

| 场景 | 结果 |
| --- | --- |
| 点按左 Shift，保持 W | 实测按键后 0.301 秒原能力和动作位移退出，0.318 秒观察到 Run，0.478 秒时原 WalkRun 权重达到 1。松开 W 后正常收停。[连续实拍](../../Saved/Codex/PyriosSprint/Pyrios_冲刺接跑.mp4) |
| 节点前松开 W | 在前闪位置 0.136 秒松开，原 Montage 越过 0.30 秒并连续播放完整收势。1.803 秒时重新短按 W，角色继续收势。前闪自然结束后保持静止，再按 W 从 Walk 起步。[连续实拍](../../Saved/Codex/PyriosSprint/Pyrios_前闪完整收势.mp4) |
| 菜单改键、中途取消 | 在「移动 · 冲刺」改为 J 后旧 Shift 失效，J 可冲刺，中途取消后按 W 从 Walk 起步。隔离测试配置已恢复左 Shift。[改键记录](../../Saved/Codex/PyriosSprint/transition_rebind.json) |
| 完整前闪自然混出时被同组后继接管 | 原 GA 和位移结束，后继播放继续；W 从 Walk 起步，左 Shift 可再发起冲刺。[中断记录](../../Saved/Codex/PyriosSprint/transition_late.json) |
