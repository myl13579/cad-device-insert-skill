# CAD设备插入 · 通用设备自动插入 Skill

> **项目类型：WorkBuddy Skill（智能体技能）**
> 这是一个供 AI 智能体（Agent）调用的技能包，不是独立运行的应用。

[![Type](https://img.shields.io/badge/Type-Skill-blue)](./SKILL.md)
[![Category](https://img.shields.io/badge/Category-CAD二次开发-green)](#)

## 概述

将指定设备图块（如门禁、开关、控制器等）自动插入到 CAD 图纸中所有目标位置（如门、窗、洞口等）的精确位置。基于块检测与几何图元检测双引擎，支持嵌套块与 LINE/ARC/CIRCLE/LWPOLYLINE 组合目标。

**依赖**：Python 3 + ezdxf + pywin32 + 浩辰CAD 2026（COM 接口）

## 核心流程

```
Step0 → Step1 → Step2 ─→ Step3 → Step4 → Step5 → Step6
设置    DWG→DXF 检测     校准    生成    清理    插入
项目    转换    目标     偏移    计划    旧块    新块
                  │
                  └→ Step2b ──→ (可选) 几何图元目标检测
                        几何     LINE/ARC/CIRCLE/LWPOLYLINE 组合匹配
```

| 步骤 | 脚本 | 功能 |
|:----:|------|------|
| Step0 | — | AI 对话收集参数，生成 project.json |
| Step1 | `step1_convert_dwg.py` | DWG→DXF 转换（LibreDWG → 浩辰CAD COM） |
| Step2 | `step2_detect_targets.py` | 块匹配检测目标（支持嵌套块） |
| Step2b | `step_geo_detect.py` | 几何图元目标检测（LINE/ARC 组合匹配） |
| Step3 | `step3_calibrate.py` | 从 CAD 样本反算偏移量 |
| Step4 | `step4_generate_plan.py` | 生成完整插入计划 |
| Step5 | `step5_cleanup.py` | LISP 批量清理旧设备 |
| Step6 | `step6_insert.py` | COM 批量插入新设备 |

## 核心特性

- **双引擎检测**：块匹配 + 几何图元匹配（`hybrid`/`geo_only`/`block_only` 三种模式）
- **嵌套块处理**：自动检测嵌套 INSERT，通过 `matrix44()` 变换坐标，支持多级嵌套
- **偏移量校准**：从 CAD 手动样本反算偏移量，支持 NEG/POS 方向与旋转
- **双门等组合目标**：支持单目标/多目标/双目标特殊处理
- **容错重试**：插入失败自动重连 COM 重试，每 100 块自动保存

## 目录结构

```
CAD图块自动填充/
├── SKILL.md                    # Skill 定义（核心）
├── README.md                   # 本文件
├── config/
│   └── skill_defaults.json     # 默认配置
├── docs/
│   ├── 2026-05-19-geo-detect-design.md  # 几何检测设计文档
│   └── geo_rule_template.py    # 规则脚本模板
└── scripts/
    ├── step1_convert_dwg.py    # DWG→DXF 转换
    ├── step2_detect_targets.py # 块检测
    ├── step_geo_detect.py      # 几何检测
    ├── step3_calibrate.py      # 偏移量校准
    ├── step4_generate_plan.py  # 生成计划
    ├── step5_cleanup.py        # 清理旧设备
    ├── step6_insert.py         # 插入新设备
    └── lib/                    # 工具库（几何计算、匹配引擎）
```

## 快速开始

### 1. 配置 project.json

AI 通过对话收集项目参数（文件路径、设备图块、目标位置、映射规则），生成 `project.json`。

### 2. 执行检测

```bash
# 块检测
python scripts/step2_detect_targets.py --project project.json

# 几何检测（可选，需要规则脚本）
python scripts/step_geo_detect.py --project project.json
```

### 3. 生成插入计划并执行

```bash
python scripts/step3_calibrate.py --project project.json   # 先手动插样本
python scripts/step4_generate_plan.py --project project.json
python scripts/step5_cleanup.py --project project.json
python scripts/step6_insert.py --project project.json
```

## 几何检测规则脚本

规则脚本参考模板 `docs/geo_rule_template.py`，需提供 `detect_geo_targets(dxf_doc)` 函数，返回 `list[dict]`。

规则包含三部分：
1. **composition** — 图元组合（类型、数量、尺寸约束）
2. **spatial_rules** — 空间关系（端点相连、夹角、平行、垂直）
3. **insertion** — 插入点定位（参考图元、点类型、旋转参考）

## 踩坑经验速查

| 问题 | 症状 | 关键参数 |
|:--|:--|:--|
| LINE 匹配过严 | 合格 ARC 大量被淘汰 | `LENGTH_TO_RADIUS_TOLERANCE` |
| Z<0 坐标偏移 | 插入位置/双门配对错误 | `_ocs_to_wcs()` |
| 角度容差过宽 | 非门 ARC 误判为门 | `ANGLE_TOLERANCE` |
| 图层名/范围不对 | 目标图层 ARC 数量异常 | `TARGET_LAYERS` |
| 双门拆分 | 双门被拆成两单门 | `ENDPOINT_COINCIDE_TOL` |
| xscale 硬编码 | 设备全在门同一侧 | `arc.dxf.extrusion[2]` |

完整踩坑记录见 [SKILL.md](./SKILL.md)。

## 安装为 Skill

将整个目录复制到：

```
~/.workbuddy/skills/CAD设备插入/
```

## License

MIT License
