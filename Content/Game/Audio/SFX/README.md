16 个一次性音效 SoundWave。事件触发点在蓝图或 C++ 里用 PlaySound2D 播放。

命中音效：S_SFX_Hit / S_SFX_HitB / S_SFX_HitC 是普通命中的三个轮换音色，S_SFX_BladeHit 是镰刀命中叠加音，S_SFX_BossHit 是精英与头目命中音，S_SFX_Shockwave 是冲击波释放音。它们都由 Tools/gen_sfx.py 程序化合成，原创无外部采样，按 CC0 意向随仓库自由使用；源 WAV 在 设计/美术/音频源/，导入脚本是 Tools/import_audio.py，来源与许可可追溯。
