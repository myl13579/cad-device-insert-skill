---
name: "CAD设备插入"
description: "通用CAD设备自动插入技能 — 将指定设备图块插入到目标位置的精确位置"
skills_category: ["CAD"]
skills_triggers:
  - "插入设备"
  - "设备插入"
  - "CAD设备"
  - "门禁图块插入"
  - "安防图块"
  - "cad-device-insert"
agent_created: true
---

# CAD设备插入 — 通用设备自动插入

**类别**: CAD二次开发  
**依赖**: Python 3 + ezdxf + pywin32 + 浩辰CAD 2026（COM接口）

---

## 功能

将指定设备图块（如门禁、开关、控制器等）自动插入到 CAD 图纸中所有目标位置（如门、窗、洞口等）的精确位置。

## 核心流程

```
Step0 → Step1 → Step2 ─→ Step3 → Step4 → Step5 → Step6
设置    DWG→DXF 检测     校准    生成    清理    插入
项目    转换    目标     偏移    计划    旧块    新块
                  │                          ↓
                  │                  人工验证结果（建议用QSELECT
                  │                  检查数量、随机抽查位置）
                  │
                  └→ Step2b ──→ (可选) 几何图元目标检测
                        几何     LINE/ARC/CIRCLE/LWPOLYLINE 组合匹配
                        检测     支持 hybrid / geo_only / block_only 三种模式
```

**Step2**（块检测）与 **Step2b**（几何检测）可并行或独立执行。Step2b 的输出通过 `mode` 配置决定是否与 Step2 结果合并。后续步骤（Step3~Step6）对两种来源的目标一视同仁，接口完全兼容。

---

## 用户使用流程

收到用户请求后，AI 先执行 **项目配置检测**，根据结果走对应场景：

```
收到请求
   │
   ├─ project.json 不存在?
   │     → 场景C（收集全部信息）
   │
   ├─ project.json 存在但基础信息不全?
   │     → 场景C（只补缺失项）
   │
   └─ project.json 存在且基础信息完整?
         │
         ├─ geo_detect.enabled=true 但无 rule_script?
         │     → 场景G（补几何规则）
         │
         └─ 全部完整?
               → 场景D（直接执行）
```

**基础信息完整性检查项**（缺任一即走场景C）：

| 检查项 | 字段 | 合格标准 |
|:------:|------|:--------:|
| 文件路径 | `file.dwg` | 非空且文件存在 |
| 设备图块 | `devices` | 至少1个，每个有`scale` |
| 目标 | `targets` 或 `geo_detect.enabled=true` | 至少1个target或启用了几何检测 |
| 映射规则 | `target_device_map` | 每个target都有对应规则 |

**几何检测完整性检查项**（`geo_detect.enabled=true` 时）：

| 检查项 | 字段 | 合格标准 |
|:------:|------|:--------:|
| 规则脚本 | `geo_detect.rule_script` | 非空且文件存在 |
| 模式 | `geo_detect.mode` | `hybrid` / `geo_only` / `block_only` 之一 |

### 场景A：用户提供完整信息

```
用户：文件是 xx.dwg，设备图块是 A$C132469A6（比例1:1），
      插入到 A$Cc362612a 的位置，单门插3个，双门插4个

AI:  → 确认信息完整性
     → 询问：目标位置有部分是几何图形（非图块）吗？
         ├─ 否 → 写 project.json（geo_detect.enabled=false）
         └─ 是 → 进入场景G 收集几何特征 → 生成规则脚本 → 写 project.json
```

### 场景B：用户不知道块名，让AI看

```
用户：这个图纸，我要插一些设备到门上，你帮我看下

AI:  → Step1 先转 DWG→DXF
     → 解析 DXF，列出所有块定义和出现次数
     → 用户选择哪些是设备、哪些是目标（块名或坐标）
     → 询问：目标位置中有几何图形（LINE/ARC等非图块）吗？
         ├─ 否 → 写 project.json（geo_detect.enabled=false）
         └─ 是 → 进入场景G 收集几何特征 → 生成规则脚本 → 写 project.json（mode=hybrid）
```

### 场景C：信息不足，询问用户

```
AI:  → 依次询问缺失的 5 项信息：
       1. 文件路径（DWG/DXF 的绝对路径）
       2. 设备图块：名称？每个比例是多少？
       3. 目标位置：块名称？坐标？还是截图？
       4. 映射规则：每种目标插几个什么设备？
       5. ⚠ 目标位置中是否有几何图形（非图块，如 LINE+ARC 表示的门）？
            ├─ 否 → 跳过几何检测
            └─ 是 → 进入场景G 收集几何特征
     → 用户回答全部后，写 project.json
     → ⚠ 告知：请先在 CAD 中手动插入 1 组正确位置的设备样本
       （每种目标各插 1 组），完成后告诉 AI 继续。
```

如果项目已有部分配置（如只有文件路径，缺设备/映射规则），**只问缺失项**，已配置的保留不动。

> 如果用户回答的是**截图**，AI 先读取截图中的图块列表，再让用户确认哪些是设备、哪些是目标。
> 如果用户回答的是**坐标**，则直接定位插入点（非批量插入场景）。

### 场景D：已有完整配置，直接执行

```
AI:  → 检测到 project.json 配置完整（含 geo_detect）
     → 跳过 Step0，直接执行 Step1 → Step2 → [Step2b] → ...
```

### 场景G：收集几何特征，生成规则脚本

**触发条件**：用户确认有几何图形目标，但缺少 `geo_detect.rule_script` 或规则脚本不存在。

**流程**：

```
AI 依次向用户收集以下信息：

1. 图层过滤（可选）
   Q: 目标几何图形在哪个图层？不填则不过滤。
   A: PUB_TEXT（例如）

2. 图元组合 — 每种目标类型的组成
   Q: [目标A]由哪些图元组成？每种几个？
      - 类型：LINE / ARC / CIRCLE / LWPOLYLINE
      - 数量：每种类型的个数
   A: 单门 = 2条LINE + 1条ARC（例如）
      双门 = 两扇单门组合（例如）

3. 尺寸约束
   Q: [目标A]的尺寸范围？
      - LINE 长度范围（min ~ max）
      - ARC 半径范围（min ~ max）
      - CIRCLE 半径范围（min ~ max）
   A: LINE长度 500~1500，ARC半径 500~1500（例如）

4. 空间关系（可选）
   Q: 图元之间有什么位置关系？
      - 端点相连？（endpoint_connect）
      - LINE之间平行？（parallel）
      - 需要夹角约束？（angle_between）
   A: 两条LINE平行，ARC与两条LINE端点相连（例如）

5. 插入点定位
   Q: [目标A]的插入点应该在哪个图元的什么位置？
      - 参考图元：LINE / ARC / CIRCLE
      - 点类型：中点 / 起点 / 终点 / 圆心
      - 旋转方向：沿图元方向 / 法线方向
   A: LINE0的中点，方向沿LINE（例如）

6. 多目标组合（可选）
   Q: 有没有由多个单目标组合而成的目标？
      比如"双门 = 两个单门并排"？
   A: 双门 = 两个单门合并，间距 < 800，方向差 < 30°（例如）

→ AI 根据以上信息，自动生成规则脚本（.py文件）
→ 写入项目目录（如 项目目录/geo_rules.py）
→ 在 project.json 中配置 geo_detect.rule_script 指向该文件
→ 配置 geo_detect.mode（hybrid / geo_only）
```

#### 规则脚本注意事项

- 脚本模板参照 `docs/geo_rule_template.py`
- 约束值使用用户提供的范围，禁止自己猜测
- 双门合并等后处理逻辑写在 `detect_geo_targets()` 函数内
- 图层过滤在规则脚本内部用 `e.dxf.layer == 'XXX'` 实现
- **⚠ `find_matches()` 返回的 xscale 默认硬编码为 -1.0，必须在后处理中根据 ARC sweep 修正**：
  - `door['xscale'] = -1.0 if sa > ea else 1.0` (CW→NEG, CCW→POS)
  - 需从 dxf_doc 中查询 ARC 实体的 start_angle / end_angle 判断扫掠方向
- **⚠ 双门合并时旋转角需支持 180° 平行**：用 `rot % 180` 归一化后比较方向差

---

## 用户需要提供的信息

| # | 信息 | 说明 |
|:-:|------|------|
| 1 | **文件路径** | DWG或DXF文件的路径 |
| 2 | **设备图块** | 要插入的设备图块名称（如 `A$C132469A6`），可传多个；也可传CAD截图由AI识别 |
| 3 | **目标位置** | 插入点的坐标信息，或图块名称（多目标场景） |
| 4 | **映射规则** | 每个目标插几个什么设备（如"单门：1刷脸+1控制器"） |
| 5 | **设备比例** | 每个设备图块的插入比例 |
| 6 | **目标图层**（可选） | 设备插入到哪个图层（默认 EQUIP-安防） |
| 7 | **几何图形目标** ⚠ | 目标中是否有非图块表示的目标（LINE+ARC等）？如有，需提供：图层、图元组合类型和数量、尺寸范围、空间关系、插入点定位、多目标组合方式 |

> ⚠ **第7项是关键判断点**：在 project.json 生成前必须确认。如果用户确认有几何图形目标，则走场景G收集几何特征。

---

## project.json 模板

```json
{
  "project_name": "荆州门禁",
  "work_dir": "D:/workbuddy工作目录/门禁图块插入",

  "file": {
    "dwg": "C:/Users/14454/Desktop/荆州项目门禁.dwg",
    "dxf": "C:/Users/14454/Desktop/荆州项目门禁.dxf"
  },

  "devices": {
    "A$C132469A6": {"label": "刷脸门禁", "scale": 1.0},
    "$equip$00002474": {"label": "门禁控制器", "scale": 500.0},
    "$equip_U$00000208(B013497)": {"label": "门开关", "scale": 0.5}
  },

  "targets": {
    "A$Cc362612a": {"label": "单门"},
    "$DorLib2D$00000001": {"label": "单门"},
    "$DorLib2D$00000002": {"label": "双门"}
  },

  "target_device_map": {
    "A$Cc362612a": [
      {"block": "A$C132469A6", "count": 1},
      {"block": "$equip$00002474", "count": 1},
      {"block": "$equip_U$00000208(B013497)", "count": 1}
    ],
    "$DorLib2D$00000002": [
      {"block": "A$C132469A6", "count": 1},
      {"block": "$equip$00002474", "count": 2},
      {"block": "$equip_U$00000208(B013497)", "count": 1}
    ]
  },

  "double_targets": ["$DorLib2D$00000002"],

  "double_ctrl_offsets": {
    "NEG": [
      {"local_x": 338.4, "local_y": -125.2, "delta_rot": 176.0},
      {"local_x": -265.0, "local_y": -118.9, "delta_rot": 176.0}
    ],
    "POS": [
      {"local_x": -338.4, "local_y": -125.2, "delta_rot": 184.0},
      {"local_x": 265.0, "local_y": -118.9, "delta_rot": 184.0}
    ]
  },

  "cad": {
    "target_layer": "EQUIP-安防",
    "prog_id": "GCAD.Application"
  },

  "has_direction": true,
  "offsets": {},

  "geo_detect": {
    "enabled": true,
    "rule_script": "D:/project/geo_rules/my_rules.py",
    "mode": "hybrid"
  }
}
```

---

## 各步骤说明

| 步骤 | 脚本 | 功能 | 运行方式 |
|:----:|------|------|:--------:|
| Step0 | — | AI与用户对话收集参数，写 project.json | AI对话 |
| Step1 | `step1_convert_dwg.py` | DWG→DXF 自动转换 | `--project` |
| Step2 | `step2_detect_targets.py` | 自动检测目标位置（支持嵌套块） | `--project` |
| Step2b | `step_geo_detect.py` | **几何图元目标检测**（LINE/ARC/CIRCLE组合匹配） | `--project` |
| Step3 | `step3_calibrate.py` | 从CAD样本反算偏移量（需用户先插1个样本） | `--project` |
| Step4 | `step4_generate_plan.py` | 生成完整插入计划 | `--project` |
| Step5 | `step5_cleanup.py` | LISP批量清理旧设备 | `--project` |
| Step6 | `step6_insert.py` | COM批量插入新设备 | `--project` |

### Step0: 设置项目（AI对话）

**先检测 project.json 完整性**：
- 文件不存在 → 走场景A/B/C
- 存在但缺 `file.dwg` / `devices` / `targets` / `target_device_map` → 走场景C，只补缺失项
- 存在且基础完整、但 `geo_detect.enabled=true` 却无有效 `rule_script` → 走场景G
- 存在且完整 → 走场景D，跳过Step0

**场景A（用户给全信息）** →
1. 确认信息完整性
2. **必须询问**：目标中有几何图形（非图块）目标吗？
   - 没有 → `geo_detect.enabled=false`，不启用 Step2b
   - 有 → 走场景G
3. 写 project.json

**场景B（用户让AI看）** →
1. 先做 DWG→DXF 转换（仅此例外）
2. 解析 DXF 列出所有块定义及出现次数
3. 用户选择设备块和目标块
4. **必须询问**：目标中有几何图形（非图块）目标吗？
   - 没有 → `geo_detect.enabled=false`
   - 有 → 走场景G（mode=hybrid）
5. 写 project.json

**场景C（信息不足，询问用户）** →
1. 检查已配置项，列出缺失项
2. 一次问用户全部缺失信息（含第5项"是否有几何图形插入点"）
3. 如果有几何图形目标 → 走场景G
4. 写 project.json

**场景D（已有完整配置）** →
1. 检测到 project.json 配置完整（含 geo_detect 及有效 rule_script）
2. 跳过 Step0，直接进入 Step1

**场景G（收集几何特征 + 生成规则脚本）** → 见上文场景G详细流程

> **核心规则**：
> 1. 基础信息（文件路径、设备、目标、映射规则）缺失时，必须先问用户确认，禁止自行猜测或直接执行！
> 2. **几何图形目标判断在 project.json 生成前必须完成**。有几何目标 → 走场景G → 生成规则脚本 → 写 project.json；无几何目标 → `geo_detect.enabled=false` → 只执行 Step2
> 3. 规则脚本中的约束值、图层名等，必须由用户提供，AI 禁止自行猜测

### Step1: DWG→DXF 转换

转换链路（降级）：LibreDWG → 浩辰CAD COM

### Step2: 检测目标（块匹配）

自动检测目标块在图纸中的位置：
- 直接INSERT → 使用模型空间坐标
- 嵌套INSERT（在其他块定义内部）→ 自动检测嵌套链，通过 `matrix44()` 变换坐标
- 自动去重

### Step2b: 检测目标（几何图元匹配）

**适用场景**：当图纸中的目标不是块（INSERT），而是由基本几何图元（LINE、ARC、CIRCLE、LWPOLYLINE）组成的图形时，使用几何检测代替或补充块检测。

如：门的表示是 1条LINE+1条ARC（单门）或 2条LINE+2条ARC（双门），而不是图块 INSERT。

#### 工作方式

通过 Python 规则脚本定义"什么几何组合算一个目标"，匹配引擎在 DXF 模型空间中搜索符合定义的图元组合，计算插入点和旋转角度。

```
用户写规则脚本 → step_geo_detect.py --project project.json
                → 读取 DXF → 加载规则脚本 → 执行匹配 → 输出 geo_targets.json
```

#### 三种模式（project.json 中的 `geo_detect.mode`）

| 模式 | 值 | 行为 |
|:----:|:--:|------|
| 混合 | `hybrid` | 同时执行 Step2（块检测）和 Step2b（几何检测），合并结果后写入 `targets.json` |
| 仅几何 | `geo_only` | 跳过块检测，仅用几何检测结果覆盖 `targets.json` |
| 仅块 | `block_only` | 跳过几何检测，恢复为纯块检测的原始流程 |

#### 规则脚本

用户可以自己写 `.py` 文件作为规则脚本，放在项目目录或任意位置。参考模板：
```
docs/geo_rule_template.py
```

规则脚本必须提供一个 `detect_geo_targets(dxf_doc)` 函数，返回 `list[dict]`（每个 dict 是目标实例，格式与 Step2 的 `targets.json` 完全兼容）。

规则脚本中可以使用 `lib/` 目录的所有工具函数：

| 模块 | 工具函数 | 用途 |
|:----:|----------|------|
| `lib/geo_detect_utils.py` | `get_line_endpoints` / `get_arc_params` / `get_circle_params` / `get_lwpolyline_vertices` | 提取图元几何参数 |
| | `get_entity_midpoint` / `get_entity_endpoint` / `get_entity_center` | 点定位 |
| | `get_entity_direction` / `get_entity_length` / `get_entity_radius` | 尺寸和方向 |
| | `distance_between_points` / `min_distance_between_entities` / `endpoint_distance_between_entities` | 距离计算 |
| | `angle_between_vectors` / `direction_from_points` | 角度计算 |
| | `filter_entities_by_type` / `filter_by_constraints` | 图元过滤 |
| `lib/geo_matcher.py` | `find_matches(msp_entities, rules)` | 规则匹配引擎 |

#### 规则定义格式（composition + spatial_rules + insertion）

每条规则包含三个部分：

1. **composition** — 图元组合定义：指定类型（LINE/ARC/CIRCLE/LWPOLYLINE）、数量、尺寸约束（长度/半径范围）
2. **spatial_rules** — 空间关系验证（可选）：端点相连（`endpoint_connect`）、夹角范围（`angle_between`）、平行（`parallel`）、垂直（`perpendicular`）
3. **insertion** — 插入点定位：参考图元、点类型（中点/端点/圆心）、旋转参考

#### project.json 配置示例

```json
{
  "geo_detect": {
    "enabled": true,
    "rule_script": "D:/project/geo_rules/door_rule.py",
    "mode": "hybrid"
  }
}
```

| 字段 | 说明 |
|:----:|------|
| `enabled` | 是否启用 Step2b（`true`/`false`，默认 `true`） |
| `rule_script` | 规则脚本的绝对路径 |
| `mode` | `hybrid`（默认）／ `geo_only` / `block_only` |

**注意**：如果 `geo_detect` 未配置或 `enabled=false`，Step2b 跳过执行，流程退回原始块检测模式。

#### 使用步骤

1. **创建规则脚本**：复制 `docs/geo_rule_template.py` 到项目目录，修改其中的 `RULES` 列表
2. **配置 project.json**：添加 `geo_detect` 段，指向规则脚本，选择模式
3. **执行检测**：`python scripts/step_geo_detect.py --project 项目目录/project.json`
4. **覆盖 rules 路径**：`--rules path/to/rule.py` 可在运行时临时覆盖 project.json 中的规则脚本路径

### Step3: 偏移量校准

**前提**：用户在CAD中手动插入1个正确位置的设备样本（每类目标各插1个）
**脚本**：COM连接CAD → 提取样本和目标位置 → 计算 `world_to_local()` → 保存偏移量到 project.json

### Step4: 生成计划

- 读 targets + offsets → 计算每个设备位置
- 支持单目标/多目标、NEG/POS方向
- 双目标特殊处理（如双门插2个控制器）

### Step5: 清理

- 通过 LISP `ssget "x"` + `entdel` 批量删除旧设备

### Step6: 插入

- COM `InsertBlock` 批量插入
- 每20目标报告进度，每100块自动保存
- 插入失败自动重连COM重试

---

## 核心技术

### 偏移量旋转
```python
gx = local_x * cos(angle) - local_y * sin(angle)
gy = local_x * sin(angle) + local_y * cos(angle)
device_pos = (target_x + gx, target_y + gy)
device_rot = (target_rot + delta_rot) % 360
```

### NEG/POS方向
- NEG（xscale<0）：标准方向
- POS（xscale>0）：镜像方向 → delta_rot = (360 - NEG_delta_rot) % 360

### 嵌套块检测
- 遍历所有块定义 → 发现目标块被嵌套在其他块中
- 找到父块在模型空间中的INSERT → `matrix44()` 变换坐标
- 自动处理多级嵌套

---

## 踩坑经验

> 以下内容来自荆州门禁项目（2026-05-21 ~ 2026-05-22）几何门检测迭代实战，
> 记录每次踩坑的问题、根因及解决方案，方便后续类似项目快速排查。

---

### 坑1: LINE+ARC 联合匹配大量漏检

**现象**：127 个 88°/89° ARC 中只有 32 个能找到配套 LINE，95 个被淘汰，最终仅检出 35 个门。

**根因**：图纸中的"门"由 ARC+LINE 组合表示是错误假设。实际图纸中大量门只有裸 ARC，没有配套 LINE 图元。`_find_parallel_line_pair()` 要求 LINE 长度 = ARC 半径 ±0.5%，过于严格。

**排查方法**：逐步骤诊断。先运行完整检测看各阶段数据——
```
Step1 图层: ✅ 1062 ARC
Step2 角度: ✅ 127 个 88/89°
Step3 LINE: ❌ 仅 32 通过（95 个淘汰）
```
然后对单个 ARC（handle=28AC7）写诊断脚本 `.debug_trace_arc.py`，逐步骤打印通过/淘汰状态，精确定位瓶颈。

**解决方案**：改为纯 ARC 匹配，不用 LINE。

| 对比 | LINE+ARC | 纯 ARC |
|:--:|:---:|:--:|
| 检出 | 35 | 128 |

---

### 坑2: 法向Z<0 的 ARC 坐标错误

**现象**：Z>0 的 ARC 全部匹配正常，Z<0 的 ARC 虽然通过角度匹配但插入位置/双门配对出错。

**根因**：DXF 中 ARC 的圆心/端点坐标存储在 OCS（Object Coordinate System）下，当 extrusion Z = -1 时，OCS→WCS 需做转换。直接使用 `get_arc_params()` 返回的 OCS 坐标做端点距离计算和插入点定位，导致 Z<0 的 ARC 坐标全部偏移。

**OCS→WCS 转换公式（Z<0）**：
```python
wcs_x = -ocs_x       # X 轴反转
wcs_y = ocs_y        # Y 轴不变
wcs_angle = (180 - ocs_angle) % 360  # 角度变换
```

**排查方法**：写 `debug_extrusion.py`，统计 Z>0/Z<0 的 ARC 角度分布，发现 Z<0 的 57 个 88.5° ARC 全部通过了角度匹配，但实际插入位置不对 → 锁定坐标转换问题。

**教训**：几何检测脚本中所有坐标计算必须先做 OCS→WCS 转换。不能假设 `e.dxf.center` 返回的就是 WCS 坐标。

---

### 坑3: 角度容差过宽导致 90° 非门 ARC 误匹配

**现象**：±1° 容差将 44 个 90.0° 的 ARC 误判为门（89°±1° → 包含 90°）。

**根因**：图纸中实际角度分布为 88.53°（门弧）和 90.0°（非门弧，如墙角弧）。±1° 对 89° 刚好覆盖到 90.0°，造成 44 个假阳性。

**角度分布诊断**：
```
88.5307°: 105 个  → 真正的门弧
90.0°:    44 个   → 非门弧，需排除
```

**解决方案**：角度范围改为 `[88, 90]` 区间匹配（而非离散值 ±容差），后续如需更精确可用 ±0.6° 容差（包 88.53° 排 90.0°），最终选择区间方式。

**教训**：先统计实际角度分布再定容差，不要假设图纸中角度恰好是整数。

---

### 坑4: 图层名不完整

**现象**：只用 `PUB_TEXT` + `京洲家具` 两个图层，漏了图层"0"和"京洲家具图层"。

**根因**：
1. 图层名实际是"京洲家具图层"（6 个字），配置中写成了"京洲家具"（4 个字）
2. 遗漏了图层"0"，该图层有 1719 个 ARC 其中含 59 个门弧

**排查方法**：在检测输出中打印各图层 ARC 数量：
```python
for layer, count in sorted(by_layer.items()):
    print(f'    {layer}: {count} 个')
```

**教训**：图层名必须精确匹配 CAD 中的实际名称。检测脚本应在输出中打印各图层分布，方便核对。

---

### 坑5: 双门 ARC 配对依赖端点重合

**现象**：128 个几何目标中检出 58 个双门、70 个单门。58 个双门配对依据仅 ARC 端点重合。

**根因**：当前双门匹配逻辑是"两段 ARC 起点↔终点距离 ≤10"。如果图纸中存在端点不严格重合的双门，将被误判为两个独立单门。

**潜在风险**：如果实际双门的 ARC 端点有间隙（>10 单位），会被拆成两个单门。未来若发现双门漏检，可增加兜底规则（如中心距+平行检查）。

**当前容差**：`ENDPOINT_COINCIDE_TOL = 10`

---

### 坑6: xscale 硬编码导致设备偏移到错误侧

**现象**：几何门检测正常（128个目标），插入成功（1490/1490），但设备位置偏离预期 —— 69个门（54%）设备在门错误一侧。

**根因**：`_make_single_door()` / `_make_double_door()` 中 `xscale` 硬编码为 `-1.0`（全部NEG），导致所有几何门都使用NEG偏移量组。而实际图纸中：
- extZ<0 (X轴翻转, WCS中CW): NEG(xscale=-1.0) ✓
- extZ>0 (无翻转, WCS中CCW): POS(xscale=1.0) ← 被错误分配为NEG

**数据**：186个合格ARC中，84个extZ>0(POS) + 102个extZ<0(NEG)。双门配对两种ARC的extZ始终一致（无混合Z对）。

**解决方案**：根据 ARC 实体的 `dxf.extrusion[2]` 符号动态确定 xscale：
```python
xscale = -1.0 if arc.dxf.extrusion[2] < 0 else 1.0  # 单门
xscale = -1.0 if arc_a_info['entity'].dxf.extrusion[2] < 0 else 1.0  # 双门（两弧extZ已验证一致）
```

**排查方法**：统计 geo_targets.json 中 xscale 分布 → 全部-1.0 → 查阅 SKILL.md 中关于 xscale 的警告 → 确认硬编码问题 → 诊断 extZ 分布（84个应POS）→ 确定修复方向。

**教训**：几何检测脚本中 `xscale` 不能硬编码。NEG/POS 方向取决于 ARC 的 extZ 符号，而非固定值。编写规则脚本时必须用 `find_matches()` 返回的 xscale 或自行从ARC实体判定。

---

### 踩坑速查表

| 问题 | 症状 | 排查切入 | 关键参数 |
|:--|:--|:--|:--|
| LINE 匹配过严 | 合格 ARC 大量被淘汰 | 对比各步骤通过率 | `LENGTH_TO_RADIUS_TOLERANCE` |
| Z<0 坐标偏移 | 插入位置/双门配对错误 | 统计 Z 分布 + 对比 | `_ocs_to_wcs()` |
| 角度容差过宽 | 非门 ARC 误判为门 | 打印角度分布直方图 | `ANGLE_TOLERANCE` |
| 图层名/范围不对 | 目标图层 ARC 数量异常 | 打印各图层 ARC 数量 | `TARGET_LAYERS` |
| 双门拆分 | 双门被拆成两单门 | 检查端点距离 | `ENDPOINT_COINCIDE_TOL` |
| **xscale 硬编码** | **设备全在门同一侧** | **检查 geo_targets xscale 分布** | **`arc.dxf.extrusion[2]`** |

---

## 历史

- 基于 `cad-door-access`（荆州门禁项目）重构
- 2026-05-14 首次创建通用版本
- 2026-05-22 加入几何门检测踩坑经验（6 个坑）
- 2026-05-22 xscale 硬编码修复：根据 extZ 符号动态判定 NEG/POS
