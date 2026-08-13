"""
几何检测规则脚本模板
=====================
用户指南 — 将此文件复制到项目目录，修改 `detect_geo_targets` 函数。

三步上手:
  1. 复制此文件到项目目录
  2. 修改 RULES 列表，定义你的几何目标组合
  3. 在 project.json 中配置 geo_detect.rule_script 指向你的规则文件

============================================================
函数签名（必须实现）
============================================================

def detect_geo_targets(dxf_doc, **kwargs) -> list[dict]:
    参数:
        dxf_doc: ezdxf.Document 对象（已读取的 DXF 文件）
    
    返回:
        list[dict]: 匹配到的几何目标列表，每个目标格式：
            {
                "block_name": str,    # 目标类型标签（对应 project.json 中的 targets）
                "x": float,           # 插入点 X（WCS）
                "y": float,           # 插入点 Y（WCS）
                "rotation": float,    # 旋转角度（度）
                "xscale": -1.0,       # 默认 -1（NEG 方向）
                "source": "geo",      # 固定标记
                "rule_name": str,     # 规则名称
                "entity_handles": [], # 组成图元的句柄列表
            }

============================================================
规则定义格式
============================================================

RULES = [
    {
        "name":        str,   # 规则唯一名称（内部使用）
        "label":       str,   # 目标类型标签（用于 project.json target_device_map）
        
        "composition": [      # 图元组合定义（支持 LINE/ARC/CIRCLE/LWPOLYLINE）
            {
                "type":  str,     # 图元 DXF 类型: "LINE" / "ARC" / "CIRCLE" / "LWPOLYLINE"
                "count": int,     # 所需数量（默认 1）
                "constraints": {  # 尺寸约束（可选）
                    "length_min": float,   # 最小长度（LINE/LWPOLYLINE）
                    "length_max": float,   # 最大长度
                    "radius_min": float,   # 最小半径（ARC/CIRCLE）
                    "radius_max": float,   # 最大半径
                }
            },
            ...
        ],
        
        "spatial_rules": [    # 空间关系验证（可选）
            {
                "relation": "endpoint_connect",   # 端点相连
                "entity_a": "LINE",               # 类型+索引（LINE0, LINE1 等）
                "entity_b": "ARC",
                "max_distance": 10,               # 最大端点距离
            },
            {
                "relation": "angle_between",      # 两图元方向夹角在范围内
                "entity_a": "LINE",
                "entity_b": "ARC",
                "min_deg": 80,
                "max_deg": 100,
            },
            {
                "relation": "parallel",            # 两图元平行
                "entity_a": "LINE0",
                "entity_b": "LINE1",
                "max_angle_diff": 15,
            },
            {
                "relation": "perpendicular",       # 两图元垂直
                "entity_a": "LINE",
                "entity_b": "ARC",
                "max_angle_diff": 15,
            },
        ],
        
        "insertion": {       # 插入点定位规则
            "ref_entity":   "LINE",      # 参考图元类型
            "point_type":   "midpoint",  # 点类型:
                                         #   "midpoint"      - 中点
                                         #   "endpoint_start"- 起点
                                         #   "endpoint_end"  - 终点
                                         #   "center"        - 圆心/弧心
            "rotation_ref": "LINE",      # 旋转参考图元（默认同 ref_entity）
            "rotation_axis": "direction" # "direction" - 沿图元方向
                                         # "normal"    - 沿图元法线（方向+90°）
        }
    },
    ...
]

============================================================
内置辅助函数（可在规则脚本中使用）
============================================================

以下函数在规则脚本中可直接使用（已自动 import）：

  from lib.geo_detect_utils import (
      get_line_endpoints,           # 获取LINE端点
      get_arc_params,               # 获取ARC参数（圆心、半径、起止角）
      get_circle_params,            # 获取CIRCLE参数（圆心、半径）
      get_lwpolyline_vertices,      # 获取LWPOLYLINE顶点
      get_entity_midpoint,          # 获取图元中点
      get_entity_endpoint,          # 获取图元端点
      get_entity_center,            # 获取圆心/弧心
      get_entity_direction,         # 获取图元方向
      get_entity_length,            # 获取图元长度
      get_entity_radius,            # 获取图元半径
      distance_between_points,      # 两点距离
      min_distance_between_entities,# 两图元最小距离
      endpoint_distance_between_entities,  # 两图元端点距离
      angle_between_vectors,        # 两方向夹角
      direction_from_points,        # 两点生成方向
  )

============================================================
常见示例
============================================================
"""

# ====================================================================
# 示例 1: 单门识别（2条平行LINE + 1条ARC，端点相连）
# ====================================================================

SINGLE_DOOR_RULE = {
    "name": "single_door",
    "label": "单门",
    "composition": [
        {"type": "LINE", "count": 2, "constraints": {"length_min": 500, "length_max": 1500}},
        {"type": "ARC",  "count": 1, "constraints": {"radius_min": 500, "radius_max": 1500}},
    ],
    "spatial_rules": [
        # 两条LINE互相平行
        {"relation": "parallel", "entity_a": "LINE0", "entity_b": "LINE1", "max_angle_diff": 15},
        # ARC与两条LINE的端点相连
        {"relation": "endpoint_connect", "entity_a": "LINE0", "entity_b": "ARC", "max_distance": 100},
        {"relation": "endpoint_connect", "entity_a": "LINE1", "entity_b": "ARC", "max_distance": 100},
    ],
    "insertion": {
        "ref_entity": "LINE0",
        "point_type": "midpoint",
        "rotation_ref": "LINE0",
        "rotation_axis": "direction",
    },
}


# ====================================================================
# 示例 2: 双门识别（通过后处理合并两个相邻单门）
# ====================================================================
# 双门 = 两个单门并排组合。策略：先检测单门（2LINE+1ARC），
# 然后对间距小、方向相同的两个单门合并为双门。
# 需要在 detect_geo_targets() 中实现合并逻辑。
#
# 合并参数：
#   - 最大间距: 800（CAD单位）
#   - 最大方向差: 30°


# ====================================================================
# 示例 3: 矩形窗识别（4条LINE组成闭合矩形）— 仅保留，暂未验证
# ====================================================================


# ====================================================================
# 示例 3: 矩形窗识别（4条LINE组成闭合矩形）
# ====================================================================

RECT_WINDOW_RULE = {
    "name": "rect_window",
    "label": "矩形窗",
    "composition": [
        {"type": "LINE", "count": 4, "constraints": {"length_min": 200, "length_max": 3000}},
    ],
    "spatial_rules": [
        # 端点依次相连形成闭合：LINE0终点→LINE1起点；LINE1终点→LINE2起点；LINE2终点→LINE3起点；LINE3终点→LINE0起点
        {"relation": "endpoint_connect", "entity_a0": "LINE0", "entity_b0": "LINE1", "max_distance": 10},
        {"relation": "endpoint_connect", "entity_a1": "LINE1", "entity_b1": "LINE2", "max_distance": 10},
        {"relation": "endpoint_connect", "entity_a2": "LINE2", "entity_b2": "LINE3", "max_distance": 10},
        {"relation": "endpoint_connect", "entity_a3": "LINE3", "entity_b3": "LINE0", "max_distance": 10},
        # LINE0和LINE2平行
        {"relation": "parallel", "entity_a": "LINE0", "entity_b": "LINE2", "max_angle_diff": 10},
        # LINE1和LINE3平行
        {"relation": "parallel", "entity_a": "LINE1", "entity_b": "LINE3", "max_angle_diff": 10},
    ],
    "insertion": {
        "ref_entity": "LINE0",
        "point_type": "midpoint",
        "rotation_ref": "LINE0",
        "rotation_axis": "direction",
    },
}


# ====================================================================
# 示例 4: 圆形设备底座（1个CIRCLE）
# ====================================================================

CIRCLE_BASE_RULE = {
    "name": "circle_base",
    "label": "圆形底座",
    "composition": [
        {"type": "CIRCLE", "count": 1, "constraints": {"radius_min": 100, "radius_max": 500}},
    ],
    "spatial_rules": [],
    "insertion": {
        "ref_entity": "CIRCLE",
        "point_type": "center",
        "rotation_ref": "CIRCLE",
        "rotation_axis": "direction",
    },
}


# ====================================================================
# 必须实现的函数 — 在此处组合你的规则
# ====================================================================

def detect_geo_targets(dxf_doc, **kwargs):
    """
    规则匹配函数（必须实现）
    
    参数:
        dxf_doc: ezdxf.Document 对象（已读取的 DXF 文件）
    
    返回:
        list[dict]: 匹配到的几何目标列表
    """
    # ===== 在此选择要启用的规则 =====
    RULES = [
        SINGLE_DOOR_RULE,
        # DOUBLE_DOOR_RULE,    # 双门（如需要则取消注释）
        # RECT_WINDOW_RULE,    # 矩形窗（如需要则取消注释）
        # CIRCLE_BASE_RULE,    # 圆形底座（如需要则取消注释）
    ]

    # ===== 导入匹配引擎 =====
    from lib.geo_matcher import find_matches

    # ===== 提取模型空间中所有几何图元 =====
    msp = list(dxf_doc.modelspace().query('LINE ARC CIRCLE LWPOLYLINE'))

    # ===== 执行匹配 =====
    matches = find_matches(msp, RULES)

    # ===== 自定义后处理（可选） =====
    # 如果规则默认的插入点/旋转不满足需求，在此处修正
    # 例如：双门的插入点在两组LINE的中点连线的中点
    # for m in matches:
    #     if m['rule_name'] == 'double_door':
    #         # 自定义计算逻辑
    #         pass

    print(f'  规则匹配完成: {len(matches)} 个目标')
    return matches
