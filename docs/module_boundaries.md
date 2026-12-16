# 共享模块与运行配置

根目录保留命令行入口及兼容接口。新代码可以直接导入 `wanxiangqi` 下的组件。共享层不导入策略、动作或识别入口，单独处理文本、坐标和棋盘快照时无需加载视觉模型。

| 模块 | 负责的工作 | 调用示例 |
| --- | --- | --- |
| `paths` | 以源码所在位置定位工程根目录、日志和截图 | `from wanxiangqi.paths import ACTION_SHOTS` |
| `config` | 读取 UTF-8 JSON，定位嵌套坐标配置 | `region_at(config, "shop", "card_slots")` |
| `geometry` | 比例坐标、等比缩放与居中偏移、裁剪边界 | `region_center(region)` |
| `text` | 统一 OCR 文本的匹配键 | `normalize("免费 刷新")` |
| `shop` | 依据 OCR 结果判断商店等级、刷新状态和次数 | `free_refresh_count("免费刷新 ×2")` |
| `board_report` | 读取并排版已保存的棋盘快照 | `board_state_lines()` |
| `adb` | 查找可执行程序，解析设备、屏幕和画布配置 | `AdbSettings.from_env()` |
| `samples` | 选择离线样本、读取截图和追加评测日志 | `find_frames(directory, ACTIONS)` |

坐标配置中的 `xywh` 表示左上角和宽高。`crop_box` 返回以像素表示的左右、上下边界，顺序为左、上、右、下。商店概率必须唯一匹配等级表。识别证据不足时返回 `None`，由策略决定下一步。

## 迁移到其他设备

保留项目中的 `config/`、`data/`、`策略/` 和识别素材的相对位置。当前 Python 缺少视觉依赖时，会优先检查项目的 `.venv`，再检查系统环境。设置 `WANXIANQI_NO_REEXEC=1` 可关闭自动切换。原生窗口捕获、鼠标和部分 OCR 功能仍依赖 macOS。

| 环境变量 | 默认行为 |
| --- | --- |
| `WANXIANQI_ADB` | 优先查找当前用户腾讯模拟器自带的 adb，然后查找 PATH 中的 adb。安装了多个版本时可指定完整路径 |
| `WANXIANQI_DEVICE` | `emulator-5554` |
| `WANXIANQI_DISPLAY` | `2`，截图和触屏使用相同显示屏 |
| `WANXIANQI_WIDTH`、`WANXIANQI_HEIGHT` | Android 输入画布为 2560 × 1600，识别画面仍统一到 2206 × 1380 |
| `WANXIANQI_CATALOGS` | 模板提取和日志核验工具读取工程内的 `data/`，可指定其他目录，包含 hero、effect、equipment、talent 四个 JSON 文件 |

先检查设备序列号、显示屏和画布尺寸。运行 `python3 识别调试.py` 只读取截图和写入识别日志。**直接运行 `启动bot_adb.py` 会执行真实操作。**

## 离线评测

以下命令在项目根目录运行。可省略 `--directory`，工具会在 `日志/动作截图/` 下从最新日期开始查找有匹配 JPG 的目录。显式指定的相对路径按启动命令所在目录解析。

```sh
python3 识别率评测.py --directory 日志/动作截图/2026-12-10
python3 识别记录扫描.py --directory 日志/动作截图/2026-12-10
python3 tools/classify_states_smoke.py --directory 日志/动作截图/2026-12-12
python3 -m pytest -q tests/test_shared_modules.py
```

评测和扫描分别固定随机种子抽取至多 25 和 40 张动作帧，扫描还包括出价帧。扫描结果写入 `日志/识别记录_<目录名>.csv`，再次扫描同名目录会覆盖该文件。分类抽查按文件名排序，每隔 300 帧取一张，最多 10 张，保留原图尺寸。
