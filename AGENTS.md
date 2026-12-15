# GGYGO 协作规则

中文交流、文档、注释和 commit。代码标识符及 UE 术语保持原文。按目标工程办事，只读当前步骤需要的材料。

## 常驻红线

- 权威状态唯一。BossAI 选招请求 GAS，GA 管能力生命周期，CMC 执行胶囊位移，Animation 管姿态及窗口，Combat 查询并去重命中，GA／GE／Execution／AttributeSet 结算伤害。不读写其它模块内部状态，不新增循环依赖或第二套帧调度。
- C++ 只做底层通用机制、接口、权限、校验和资源生命周期。顶层流程、表现层和具体 Boss／角色／招式逻辑用蓝图及可视化资产实现。
- 只改当前需求和必要依赖，修根因。必需配置或资产无效时明确拒绝并诊断。
- 一个需求一位负责人，在原长期会话从实现做到验证、交付。作者自己登记和撤销占用。统筹只管看板、并行排期和冲突，项目会话间必要协调已获持续授权。
- 需求歧义、玩法／输入／镜头、实质兼容选择、引擎修改或可能丢失现有工作时，给出场景和选项请用户决定。不重复问已决定的事。
- 不覆盖用户未保存工作，不 SaveAll。父工程、Source/GGYGO 子仓、Obsidian 分别提交，只暂存本需求改动。

## 按场景读取

| 场景 | 入口 |
| --- | --- |
| 接手、续接、协调 | [TaskWorkflow](AAADocs/Rules/TaskWorkflow.md) 和本工程[看板](AAADocs/Coordination/Board.md)的本需求行及相关占用 |
| 改架构或模块边界 | [ArchitecturePrinciples](AAADocs/Rules/ArchitecturePrinciples.md) |
| 写代码或审代码 | [CodeConventions](AAADocs/Rules/CodeConventions.md) |
| 验证或提交 | [VerificationDelivery](AAADocs/Rules/VerificationDelivery.md) |
| 文档、Obsidian 或上下文管理 | [Documentation](AAADocs/Rules/Documentation.md) |
