# 几何图形插入点识别及设备插入 — 设计方案

**日期**: 2026-05-19
**技能**: CAD设备插入
**状态**: 设计已确认，待实施

---

## 1. 需求总览

在 `CAD设备插入` 技能中新增几何图形检测能力，作为现有图块检测的补充。

| 维度 | 结论 |
|:----:|:----:|
| 定位 | **补充**现有图块检测，两者并存 |
| 检测对象 | **基本图元组合**（LINE+ARC 等组合） |
| 组合规则 | **自定义** — Python 脚本定义 |
| 插入点定位 | **用户指定参考图元** — 指定某图元的端点/中点/圆心为插入点 |
| 匹配条件 | **类型 + 尺寸范围 + 空间关系 + 端点距离** |
| 流程集成 | **新增独立步骤**（`step_geo_detect.py`），结果与 step2 合并 |
| 后续流程 | 复用现有 step3(校准) → step4(计划) → step5(清理) → step6(插入) |

---

## 2. 整体流程

```
Step0 → Step1 → Step2(detect_blocks) ──→ Step3 → Step4 → Step5 → Step6
设置    转换        ↓                    校准    生成    清理    插入
项目    DWG→DXF   targets.json           计划    计划    旧块    新块
                     │
              Step2b(geo_detect)  ←  用户提供规则.py
                     │
              geo_targets.json
                     │
              merged → merged_targets.json
```

### 操作模式

| 模式 | `geo_detect.mode` | 执行步骤 | 目标来源 |
|:----:|:-----------------:|:--------:|:---------:|
| 纯块检测（原行为） | `block_only`（默认） | step2 | targets.json |
| 纯几何检测 | `geo_only` | step2b | geo_targets.json |
| 混合模式 | `hybrid` | step2 + step2b | merged_targets.json |

---

## 3. Python 规则脚本格式

### 脚本入口

规则脚本是一个独立的 `.py` 文件，函数签名固定，由 `step_geo_detect.py` 动态导入调用：

```python
def detect_geo_targets(dxf_doc, **kwargs) -> list[dict]:
    """
    返回匹配到的几何目标列表
    
    返回值每个元素格式：
    {
      "target_id": "geo_door_001",       # 唯一ID
      "target_type": "单门",              # 类型标签
      "insertion_point": (x, y, 0),      # 插入点（WCS）
      "rotation": 45.0,                   # 参考旋转角度（度）
      "entities": ["handle1", "handle2"], # 组成该目标的图元句柄
      "bbox": (minx, miny, maxx, maxy),   # 包围盒
      "xscale": 1.0                       # 镜像标志（用于 NEG/POS）
    }
    """
```

### 规则定义建议格式

脚本内部建议用字典定义规则，结构如下：

```python
RULES = [
    {
        "name": "single_door",
        "label": "单门",
        "composition": [
            {
                "type": "LINE",
                "count": 1,
                "constraints": {
                    "length_min": 100,
                    "length_max": 1200,
                }
            },
            {
                "type": "ARC",
                "count": 1,
                "constraints": {
                    "radius_min": 50,
                    "radius_max": 800,
                }
            }
        ],
        "spatial_rules": [
            {"relation": "endpoint_connect", "entity_a": "LINE", "entity_b": "ARC", "max_distance": 10},
            {"relation": "angle_between", "entity_a": "LINE", "entity_b": "ARC", "min_deg": 80, "max_deg": 100},
        ],
        "insertion": {
            "ref_entity": "LINE",
            "point_type": "midpoint",       # midpoint / endpoint_start / endpoint_end / center
            "rotation_ref": "LINE",
            "rotation_axis": "direction"    # direction / normal
        }
    }
]
```

### 内置辅助函数

`step_geo_detect.py` 提供以下辅助函数供规则脚本使用：

| 函数 | 功能 |
|:----:|:----:|
| `get_entity_endpoints(entity)` | 获取图元端点 |
| `get_entity_midpoint(entity)` | 获取图元中点 |
| `get_entity_center(entity)` | 获取圆心/弧心 |
| `get_entity_direction(entity)` | 获取图元方向向量 |
| `entity_distance(a, b)` | 计算两图元间最短距离 |
| `angle_between_entities(a, b)` | 计算两图元方向夹角 |
| `entities_form_closed_polygon(ents)` | 判断图元是否形成闭合轮廓 |

---

## 4. project.json 扩展

```json
{
  "geo_detect": {
    "enabled": true,
    "rule_script": "path/to/geo_rule.py",
    "mode": "hybrid"        // "hybrid" | "geo_only" | "block_only"
  }
}
```

---

## 5. 新增/修改文件清单

### 新增文件

| 文件 | 功能 |
|:----:|:------|
| `scripts/step_geo_detect.py` | 几何图形检测主脚本，载入规则脚本并执行检测 |
| `scripts/lib/geo_detect_utils.py` | 几何检测工具函数（端点/中点/方向/距离等） |
| `scripts/lib/geo_matcher.py` | 图元匹配引擎（按规则组合、空间关系匹配） |
| `docs/geo_rule_template.py` | 规则脚本模板文件，供用户参考编写 |

### 修改文件

| 文件 | 修改内容 |
|:----:|:---------|
| `SKILL.md` | 新增几何检测功能说明、规则脚本编写指南 |
| `scripts/step4_generate_plan.py` | 支持读取 `merged_targets.json`（含 geo 来源） |
| `scripts/config.py` | 加载 `geo_detect` 配置段 |

---

## 6. 涉及工具模块复用

| 现有模块 | 复用方式 |
|:---------:|:---------:|
| `lib/com_utils.py` | Step6 插入复用，无需修改 |
| `lib/geo_utils.py` | `world_to_local()` 坐标变换复用 |
| `lib/detect_nested.py` | 不涉及（几何检测不走嵌套块） |
| `config.py` | 扩展配置加载支持 geo_detect |
| `step3_calibrate.py` | 偏移量校准逻辑复用，目标来源改为 geo targets |
| `step5_cleanup.py` | 清理逻辑复用，无修改 |
| `step6_insert.py` | 插入逻辑复用，无修改 |
