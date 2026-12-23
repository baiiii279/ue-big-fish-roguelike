# ADR 索引

本仓库的架构决策逐条记在这里。一条决策一个文件，编号不复用、不重排。

冲突时以 ADR 为准，`设计/架构修订.md` 保留叙述、现状与未定项，`设计/架构骨架.md` 是摘要。

前十条于 2026-12-01 19:45（Asia/Shanghai）由用户采用，原样迁自 `设计/架构修订.md` 的「本次定下的架构决定」一节。

| 编号 | 决策 |
| --- | --- |
| [0001](0001-travel-is-async-handoff.md) | 切关是异步手递 |
| [0002](0002-frontend-backend-boundary.md) | 前后端边界与 UIFlow 中介 |
| [0003](0003-travel-mask-owned-by-gi.md) | TravelMask 由 GI 跨关持有 |
| [0004](0004-config-referenced-by-two-gamemodes.md) | 配置由两个 GameMode 各自引用 |
| [0005](0005-run-rewards-committed-at-settle.md) | 对局收益在结算时写入存档 |
| [0006](0006-gating-owned-by-gamemode.md) | 门控由 GameMode 拥有并广播 |
| [0007](0007-deprecate-enemycap.md) | 废弃 EnemyCap=30 作为刷怪限制 |
| [0008](0008-single-levelup-entry.md) | 升级只走一个入口 |
| [0009](0009-no-enemy-tagged-prop.md) | 对局场地不留带 Enemy 标签的原木桩 |
| [0010](0010-gpt-at-wave-8.md) | 最终头目 GPT 在第 8 波出现 |
| [0011](0011-partial-cpp.md) | 只在蓝图工具链做不到的边界引入 C++ |
| [0012](0012-menu-view-single-write.md) | 菜单视图链单入口单写点 |
| [0013](0013-request-entry-uiflow.md) | 三个切关 Request 的入口归属 UIFlow |
| [0014](0014-run-duration-not-end-condition.md) | RunDuration 不是常规结束条件 |
| [0015](0015-cpp-allowed.md) | 解除「不写 C++」限制，C++ 与蓝图均可用 |
| [0016](0016-numeric-authority-contact-radius.md) | 数值决定权移交 Chief，接触半径 160→100 |
| [0017](0017-time-driven-continuous-spawn.md) | 取消 8 波：15 分钟时间驱动连续刷怪（取代 0010） |
| [0018](0018-start-weapon-choice-and-facing.md) | 开局自选初始武器与朝向规则 |
| [0019](0019-quality-card-pool-in-weapon-library.md) | 三选一质变卡：卡池与效果统一放 C++ 函数库 |
| [0020](0020-upgrade-skill-state-and-split-flow.md) | 升级技能：本局状态放 GameMode，效果在函数库，数值在配置 |
| [0021](0021-playtest-feedback-round2.md) | 试玩反馈修复：UI 文本、血条吸附、性能与内容裁定 |
| [0022](0022-round3-low-poly-art.md) | 改版 3 美术：低多边形卡通、可读光照、草地贴图与移动参照 |
| [0023](0023-round4-combat-performance-minimap.md) | 改版 4：战斗门控、敌人模拟缓存、小地图与镰刀朝向 |
| [0024](0024-round5-input-facing.md) | 改版 5：WASD 移动与方向键瞄准分离，导弹不再回退速度朝向 |
| [0025](0025-round5-scene-boundary.md) | 改版 5：无脚影、木栅贴 ±4000 边界与不可见空气墙 |
| [0026](0026-round5-run-timeline-boss-countdown.md) | 改版 5：12:00 出 GPT，180 秒 Boss 倒计时与 12:00 停刷 |
| [0027](0027-round5-review-card-levels-and-presentation-exceptions.md) | 改版 5 review：卡等级显式计数与表现层例外 |
| [0028](0028-round6-remove-grok-glm.md) | 改版 6：删除 Grok、GLM 与精英/中途头目 |
| [0029](0029-round6-tower-health.md) | 改版 6：目标塔按座次血量，镰刀路线未达标 |
| [0030](0030-round6-xp-orb-pickup-rule.md) | 改版 6：经验球 50 厘米单一入账与原地吸取动画 |
| [0031](0031-round6-hud-display-and-card-text-lint.md) | 改版 6：HUD 移速/全局倒计时/塔提示与卡面文字边界 |
| [0032](0032-round6-tower-blade-damage-scale.md) | 改版 6：塔受环绕刃伤害按座次系数，双路线 30–45 秒（被 0033 取代） |
| [0033](0033-round6-review-fixes.md) | 改版 6 试玩反馈：身体朝向、经验球平面拾取、塔血条与塔提示框 |

## 新增一条时

编号接上一个，文件名 `<编号>-<英文短横线slug>.md`。写清状态、背景、决策、后果。改了既有决策不要改旧文件的意思，新开一条把旧的标成 `Superseded by NNNN`。