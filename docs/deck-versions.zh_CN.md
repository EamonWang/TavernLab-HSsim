[English](deck-versions.md)

# 套牌版本

在收藏页新建或编辑卡组，先选「对战版本」，再选「对战模式」。展开「可用系列」查看当前卡池。新卡组默认使用通灵学园标准模式。保存 30 张合法卡牌后，在大厅直接选择套牌即可。版本、模式和旧版单卡效果都跟随套牌，AI 和随机席位自动跟随。双人房间要求两套自选卡组的三项设置完全一致。

- 经典至探险者协会固定为「经典环境」，不显示可切换的标准和狂野选项。
- 从上古之神起，标准模式按当年的轮换和荣誉室记录筛选，狂野模式保留截至该版本的卡牌。标准模式允许选用合法卡牌的旧版效果。
- 切换后超出卡池的卡牌会标红。可以保存草稿，修正前无法对战。切回原模式可以继续使用仍然合法的卡牌。
- 旧套牌按原年代归入经典环境或狂野模式。没有版本记录的套牌使用默认全卡池。旧回放保留原始卡池。
- 通用随机选牌受本局卡池约束。脚本明确要求从已退环境的牌中选择时，仅可选当时已发行且不在标准中的牌。竞技场独立运行。

### 时间范围

[标准模式推出时的规则](https://hearthstone.blizzard.com/en-us/news/19995505/a-new-way-to-play)从海怪年开始实施。后续轮换参照[猛犸年](https://hearthstone.blizzard.com/en-us/news/20475356/a-year-of-mammoth-proportions-2-16-2017)、[渡鸦年](https://hearthstone.blizzard.com/en-gb/news/21694420/update-11-0-april-10-enter-the-witchwood)、[巨龙年](https://hearthstone.blizzard.com/en-us/news/22912682)和[凤凰年](https://hearthstone.blizzard.com/en-us/news/23319441)的公告。

扩展包按上线时的卡池处理，另有[2018 年 11 月](https://hearthstone.blizzard.com/en-us/news/22483774)、[2019 年 7 月](https://hearthstone.blizzard.com/en-us/news/23037180/hearthstone-update-july-1-preparing-for-saviors-of-uldum)和[2020 年 3 月 26 日](https://hearthstone.blizzard.com/en-us/news/23357896)三个单独时间点，覆盖基础、经典和荣誉室调整。预设沿用现有引擎、英雄选择和默认数值，未逐一还原临时返场活动、分批开放日期、历次平衡补丁和历史结算顺序。卡图和印刷说明可能仍显示默认版本。

## 本地补丁

将 JSON 文件保存到 `~/.config/tavernlab/patches/example.json`，重启网页服务。可用 `TAVERNLAB_PATCH_DIR` 指定其他目录。文件名去掉扩展名后须为 1 至 48 位英文字母、数字、下划线或短横线。下例用自定数值演示格式。

```json
{
  "name": "本地测试",
  "base": "NAXX",
  "include": [],
  "exclude": ["EX1_169"],
  "legacy": ["EX1_084"],
  "stats": {"EX1_084": {"cost": 7}}
}
```

只需填写 name 和 base。可选的基础版本 ID 见 [deck_versions.py](../fireplace/deck_versions.py) 的 ERAS。include 和 exclude 接受现有可收藏卡牌 ID，先加入后排除。标准模式仍受基础版本轮换和荣誉室限制，需保留足够中立牌供 AI 组成整套牌。legacy 指定默认勾选的旧版效果，可在组牌页调整。stats 优先于旧版脚本的基础数值。费用 cost 和攻击力 attack 可填 0 至 999 的整数，生命值 health 和耐久度 durability 可填 1 至 999 的整数。

补丁被修改或移走后，已有套牌可能失效。重新选择版本并检查卡牌后即可保存。为了保留回放，建议保留原文件和文件名，每次修订都另存新文件。回放会校验卡池、实际生效的单卡设置和引擎兼容性。
