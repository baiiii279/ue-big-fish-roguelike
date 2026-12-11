# BuildMenuView 目标规格（07 结构改造 · 第一步）

写于 2026-12-11。只写规格，未动任何节点。

## 0. 现状事实（MCP 实读，2026-12-11 18:1x）

| 事实 | 读数 |
|---|---|
| `GI_GameInstance:BuildMenuView` 节点数 | A1 前快照 9、入口参数 无；A1 后 25、五个参数（A2 目标 45） |
| 它有没有调用方 | 没有。全仓 `find_nodes("BuildMenuView")` 只命中它自己的入口节点 |
| 入口参数 | A1 前：无（只有 `then`）；A1 后：五个 int 参数（顺序见 §1） |
| `GI.MenuViewRef` 类型 | `S_MenuView_C` 对象引用 |
| `GI.SaveRef` 类型 | `BP_SaveGame_C` |
| `BP_SaveGame` 变量 | `Gold`、`HealthLv`、`SharpLv`、`StepLv`、`HeadStartLv` |
| `BP_SaveGame` 资产路径 | `/Game/Game/Core/BP_SaveGame`（不是 `Data`） |
| `LoadSave` 是否回写 `SaveRef` | **回写，三处**：槽存在 → `LoadGameFromSlot` → `CastToBP_SaveGame` → `Set SaveRef`；槽不存在 → `CreateSaveGameObject` → `Set SaveRef`；Cast 失败 → `CreateSaveGameObject` → `Set SaveRef`。所以 `ReadSave` 之后取 `SaveRef.*` 是有效值 |
| `LoadSave` 里的字面量 | `SaveSlotName="Progress"`、`Price1=15`、`Price2=30`、`Price3=50`、`MaxUpgradeLevel=3` |
| `S_MenuView` 变量 | `Gold`、`HealthLv/SharpLv/StepLv/HeadStartLv`、`HealthPrice/SharpPrice/StepPrice/HeadStartPrice`、`bCanBuyHealth/Sharp/Step/HeadStart` |
| `GI` 内价格运算 | 无。`Purchase` 已在 17:59 改成吃 `Price` 参数，内部只剩比较与扣款 |

结论：算价的唯一合法位置是 `BP_MenuGameMode`；`BuildMenuView` 只做「把算好的值写进视图并算可否购买」。

## 1. 入口参数（名字、类型、顺序）

| # | 名字 | 类型 | 说明 |
|---|---|---|---|
| 1 | `PriceHealth` | int | 生命升级单价 |
| 2 | `PriceSharp` | int | 锋利升级单价 |
| 3 | `PriceStep` | int | 步伐升级单价 |
| 4 | `PriceHeadStart` | int | 先机升级单价 |
| 5 | `MaxUpgradeLevel` | int | 单项等级上限 |

金币与当前等级**不作参数**：它们在 `SaveRef` 里，由 GI 自己读。传参只传「外部算出来的价与上限」。

## 2. 函数体目标形状

执行链（顺序固定）：```
FunctionEntry
  → ReadSaveIfNeeded（现有节点：读 SaveRef，空则 LoadSave；沿用现状）
  → 写视图字段（九个 Set；执行顺序见本节末尾的顺序规则）
  → 计算 bCanBuy*（四个）
  → Return(1)
```

写入 `S_MenuView`（目标对象 `GI.MenuViewRef`，每个 Set 的 `self` 接 `GetMenuViewRef` 输出）。下表是**字段清单，不是执行顺序**，执行顺序见 §2 的顺序规则：

| # | 节点 | 源 |
|---|---|---|
| 1 | `Set Gold` | `SaveRef.Gold` |
| 2 | `Set HealthLv` | `SaveRef.HealthLv` |
| 3 | `Set SharpLv` | `SaveRef.SharpLv` |
| 4 | `Set StepLv` | `SaveRef.StepLv` |
| 5 | `Set HeadStartLv` | `SaveRef.HeadStartLv` |
| 6 | `Set HealthPrice` | 参数 `PriceHealth` |
| 7 | `Set SharpPrice` | 参数 `PriceSharp` |
| 8 | `Set StepPrice` | 参数 `PriceStep` |
| 9 | `Set HeadStartPrice` | 参数 `PriceHeadStart` |

引脚类型约束：`self` 为 `S_MenuView_C` 对象引用；`Gold`/四个 `Lv`/四个 `Price` 均为 int；`SaveRef` 取出的字段同为 int。

比序与来源约束（画错也照样能编译，所以写死成可核条款）：

- 比较一律走 `Math|Integer|CompareInt`：`>=` 写成 `NOT(CompareInt 的 < 输出)`，`<` 直接取 `CompareInt 的 < 输出`。接线里出现 `>` 或 `==` 输出即红。
- 四条判定式里的金币一律直接取 `SaveRef.Gold`，不许读 `MenuViewRef.Gold`。后者在功能上等价（刚 Set 完），但事后比对分不出是哪个来源，所以禁止。

返回值（按 FunctionResult 实读签名重定，2026-12-11）：

- 签名实为 `BuildMenuView(五个 int) → (ReturnValue: int, View: S_MenuView)`，没有 bool 返回。
- 主链设 `ReturnValue = 1`；`Is Not Valid` 分支接同一 `Return` 并设 `0`。两条路靠 1/0 区分「写入完成」与「指针缺失」。
- `View` 输出接 `Get MenuViewRef`，让函数不再返回 `View=None`。

顺序规则（已按实际链改，功能等价：九个写入互不依赖）：

```
SetHealthPrice → SetSharpPrice → SetStepPrice → SetHeadStartPrice
→ SetGold → SetHealthLv → SetSharpLv → SetStepLv → SetHeadStartLv
```

比对时按 `execute`/`then` 的连线顺序逐跳核，与本节上方的顺序规则一致。

## 3. bCanBuy* 判定式

```
bCanBuyHealth     = AND( NOT(Gold < PriceHealth)     , HealthLv     < MaxUpgradeLevel)
bCanBuySharp      = AND( NOT(Gold < PriceSharp)      , SharpLv      < MaxUpgradeLevel)
bCanBuyStep       = AND( NOT(Gold < PriceStep)       , StepLv       < MaxUpgradeLevel)
bCanBuyHeadStart  = AND( NOT(Gold < PriceHeadStart)  , HeadStartLv  < MaxUpgradeLevel)
```

每个式子三个输入：金币（`SaveRef.Gold`）、单价（对应参数）、当前等级与上限（`SaveRef.*Lv` 与参数 `MaxUpgradeLevel`）。比较一律用整型 `AND` 组合，不自造容差。

四个 Set 节点 `bCanBuy*` 的输入必须直接是 `AND` 的输出，中间不许再插运算节点。

## 4. 真值配置下的期望（Health 15 / Sharp 30 / Step 50 / HeadStart 20 / 上限 3）

```
金币 0    → 四个 bCanBuy* 全 false（钱不够）
金币 999  → 四个全 true（钱够，且等级 0 < 上限 3）
```

「买不了」只有在金币低于价格或等级已达上限时才是正确结果；价格与上限都不再是 0，不能用旧的 0 期望去判。

## 5. 机械比对规则（第三步用）

画完导出节点级快照，逐项比：

1. 入口参数：名字、类型、顺序，与第 1 节完全一致（多一个少一个都红）
2. 9 个 `Set` 节点存在，且每个的来源对象与第 2 节表一致
3. 每个 `Set` 的目标字段名正确、`self` 来自 `GetMenuViewRef`
4. 四个 `bCanBuy*` 的输入分别是四个 `AND`，`AND` 的 A 侧是 `NOT` 的输出、B 侧是等级比较；四个 `NOT` 的输入必须来自某个 `Math|Integer|CompareInt` 的 `<` 输出，四个等级比较也必须取 `CompareInt` 的 `<` 输出；全图出现 `>` 或 `==` 输出的接线即红；金币一侧的来源节点必须是 `Get SaveRef`，不是 `Get MenuViewRef`
   - `CompareInt` 引脚方向（钉死，反了语义就翻）：金币四组 `Input ← Gold`、`CompareWith ← 对应价格参数`；等级四组 `Input ← 对应 Lv`、`CompareWith ← MaxUpgradeLevel`
5. 执行链从入口到 Return 首尾相连，无断链；9 个 Set 的先后与 §2 的顺序规则一致（四个价格 → 五个字段）
6. 节点数粗筛：A1 结束 25、A2 结束 45（25 + 8 `CompareInt` + 4 `NOT` + 4 `AND` + 4 个 `bCanBuy` Set）。多一个少一个都要说清是什么
7. 每个 `Set` 的值脚来源必须与 §2 表「源」列逐字对应（`Set Gold` ← `Get Gold`、`Set HealthLv` ← `Get HealthLv`，以此类推）。字段名对、`self` 对但值来源串了，一律红
8. 返回值三项：主链 `ReturnValue = 1`；`Is Not Valid` 链尾接同一个 `Return` 且该脚 `= 0`；`View` 脚接 `Get MenuViewRef` 的输出。三项缺一即红（盘上现状正是三项都不成立：`ReturnValue=0`、`Is Not Valid` 未接、`View` 空）
9. 四个 `NOT` 各自只吃本组 `CompareInt` 的 `<` 输出，不许跨组：Health 的 `NOT` ← Health 那组、Sharp 的 ← Sharp 那组，四组各自闭环。跨组接线方向对、类型对、数量对，但四个判定全错

任一项不符即红，不以「编译通过」代替。

## 6. 行为验证（PIE）

1. 金币 999、上限 3、价 15/30/50/20 → 四个 `bCanBuy*` 全 true
2. 金币 10（低于任何一项价格）→ 四个全 false
3. 金币 999、上限改成 0 → 四个全 false（被上限卡住；与第 1 组只差上限，是对照）

## 7. 不在本规格内

- `BP_MenuGameMode` 的算价路径（另写规格）
- `PickOption` 三个字面量（另写规格）
- 删 GI 的 `Price1/2/3`、`MaxUpgradeLevel`（等 `LoadSave` 四个 Set 清掉之后）
- 任何价格数值（等用户定）
