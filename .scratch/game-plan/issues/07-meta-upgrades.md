# 07: 局外四项购买生效并存档

**What to build:** 主菜单可以花金币购买生命、锋利、步伐、先机。等级、价格和能否购买由 BP_MenuGameMode 按配置计算，结果交给 GI 写入存档。GI 不算价。下一局能看出生命、伤害或移动速度的变化。先机的具体效果仍是未定：四项都要能买、能存档，先机不要编造效果。

购买链路要看见对局金币，依赖任务 06 把本局奖励写入存档，也依赖能回到主菜单。旧 json 里还没有单独的购买价格字段，不要把不存在的字段当成已有配置，也不要在执行节写死价格。击杀掉落或结算获得的金币要够把购买链路跑通。

**Blocked by:** 05 把已定数值收进 BP_GameConfig；06 接触伤害、死亡与结算回菜或重开

**Status:** ready-for-agent

- [ ] 金币足够时可以买下生命、锋利或步伐中的一项，菜单上的等级和价格随之更新
- [ ] 回到主菜单后，刚才的购买结果还在
- [ ] 新开一局后，能观察到与所买项目对应的生命、伤害或移动速度变化
- [ ] 先机也可以购买并写入存档，但不编造未定的战斗效果
- [ ] 对局里有金币来源，买完后金币会减少，价格由菜单 GameMode 按配置计算，测完恢复正式默认

## 2026-12-11 进展与阻塞（B 段：菜单 GameMode 调 BuildMenuView）

`GI_GameInstance:BuildMenuView` 已画完并核过：45 个节点、一条执行链、九个字段 Set、四组 `InRange`+`NOT`+`AND`、四个 `bCanBuy*` Set、`View ← Get MenuViewRef`。缺的是调用方——`BP_MenuGameMode` 里的算价与调用（B 段）。

B 段被这套 MCP 工具链挡住，三条具体阻塞，都已实测：

```
类引用变量的 getter       |GetGameConfigClass、变量|默认|获取GameConfigClass、
                         变量|默认|获取Game Config Class、|GetGame Config Class 四条全部 does not exist；
                         且变量 getter 不进 find_node_types（UIFlow/ShowCat/ConfigClass/GameConfig 四个过滤词全 0）
Get Class Defaults 的 Class 脚  set_pin_value 写 /Game/Game/Data/BP_GameConfig.BP_GameConfig_C 返回 ok，
                         但输出脚读回仍是 bShowCatHomework / CatInstance / GameConfigClass（解析成本蓝图自身的默认），
                         字面量没有改变解析出的类
跨类 Target              Get GameInstance → BuildMenuView 的 self 直接 LINK_ERR，
                         报错「此蓝图（自身）并非是一个 GI_GameInstance_C，因此 Target 必须拥有一个连接」，
                         编辑器不自动插 Cast
```

Dev 试完已把新建的四个节点删干净、回到 7 节点、编译恢复、未存盘。

**用户手画五个节点**（MCP 做不了），画完 Compile + Save：

```
1  BeginPlay → Branch(bShowCatHomework) 的 else 支，接在现有 SetupMenu 之后
2  把 GameConfigClass 变量拖进图 → Get GameConfigClass
3  加 Get Class Defaults，右侧 Details 面板把 Class 选成 BP_GameConfig（MCP 设不生效）
4  从它五个输出脚引出 UpgradePrice_Health / Sharp / Step / HeadStart / MaxUpgradeLevel
5  Get Game Instance → 拉线到 BuildMenuView 的 Target，编辑器自动插 CastToGIGameInstance
6  BuildMenuView 五参按上面顺序接（生命、锋利、步伐、先机、上限）
```

画完由 Gate 跑六条验证：

```
1  挂载点在 BeginPlay 的 else 支、SetupMenu 之后（then 支/SetupCatHomework 内即红）
2  五个参数来自 Get Class Defaults 的五个输出，不是常量、不是 LoadSave 的 Price1/2/3
3  调用目标是真的 GI 实例（Get GameInstance 输出经自动 Cast）
4  PIE 读 S_MenuView 的 HealthPrice/SharpPrice/StepPrice/HeadStartPrice，逐个对 15/30/50/20（抓参数错位）
5  四组 bCanBuy：① 金币 999/上限 3 → 全 true ② 金币 10 → 全 false ③ 金币 999/上限 0 → 全 false
   ④ 金币 15/上限 3 → 只有 Health 为 true（判 InRange 的 InclusiveMin）
6  Class 脚：若用户用变量拖入，核「Class 脚接的是 Get GameConfigClass 的输出」；
   若仍用字面量，核 BP_MenuGameMode 的 GameConfigClass CDO 等于该字面量
```
