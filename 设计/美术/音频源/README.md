# 音频源

16 个音效 WAV：44.1kHz 16bit 单声道，由 `Tools/gen_sfx.py` 程序化合成，可重跑复现。新增的命中三变体 `S_SFX_Hit` / `S_SFX_HitB` / `S_SFX_HitC`、镰刀命中 `S_SFX_BladeHit`、Boss 命中 `S_SFX_BossHit`、冲击波 `S_SFX_Shockwave` 均为脚本原创合成，无外部采样，按 CC0 意向随仓库自由使用。

BGM `S_BGM_Loop.wav`：外部现成曲目《Determined Pursuit (epic orchestra loop)》，作者 Emma_MA，CC0 公有领域、可循环，来源 https://opengameart.org/content/determined-pursuit-epic-orchestra-loop 。44.1kHz 16bit 立体声，108 秒；`Tools/gen_sfx.py` 不生成它。

导入后的资产在 `Content/Game/Audio/`，导入方法见那里的 README。
