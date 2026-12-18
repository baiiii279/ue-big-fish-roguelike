# 51: T13 音效 10 个 + BGM（父 #38）

**What to build:** 10 个音效接入：导弹射出、命中、击杀、受伤、升级弹出、选卡确认、拾取经验、按钮、GPT 出场、结算成功/失败；加一条 BGM 循环播放。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 10 个音效接入工程并在对应事件触发
- [x] 一条 BGM 循环播放
- [x] 音效资源导入工程

## 做法

- 11 个音效由 `Tools/gen_sfx.py` 合成 WAV，`Tools/import_audio.py` 导入 `/Game/Game/Audio/SFX/` 为 SoundWave。
- BGM `S_BGM_Loop` 为 CC0 现成曲目《Determined Pursuit (epic orchestra loop)》（Emma_MA，OpenGameArt，108 秒立体声），导入时置循环。
- 事件接线：BP_Projectile 出生播发射，BP_EnemyBase:TakeHit 播命中、死亡分支播击杀，ApplyPlayerDamage 扣血后播受伤，BeginLevelUp 播升级弹出，PickOption 播选卡确认，ApplyPickup 播拾取经验，NotifyGPTSpawned 播 GPT 出场，NotifyGPTDefeated / NotifyPlayerDead 播结算成功/失败，AC_UIFlow 六个按钮入口播按钮。
- BGM 在 BP_GameMode:EventBeginPlay 用 SpawnSound2D 播放，音量读 `BP_GameConfig.BgmVolume`。
- 门禁 `audio_check` 核资产存在、bLooping、15 个触发点指向与执行链位置。
