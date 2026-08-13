#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试规则脚本 — 基于实际图纸几何特征（2LINE+1ARC单门，4LINE+2ARC双门）

适用图纸：门由几何图元（LINE+ARC）表示，非块INSERT
图层：PUB_TEXT

几何特征（来自截图数据）：
- 单门：2条平行LINE + 1条ARC连接两端
  - LINE长度≈1023.75，角度≈188°
  - ARC半径≈1023.75，起点角98°，端点角186°
- 双门：4条平行LINE + 2条对称ARC
  - LINE长度≈731.25，角度≈98°
  - ARC半径≈731.25，起点角98°，端点角186°
"""

import math
from lib.geo_detect_utils import distance_between_points
from lib.geo_matcher import find_matches


# ====================================================================
# 规则定义
# ====================================================================

SINGLE_DOOR_RULE = {
    "name": "single_door",
    "label": "单门",
    "composition": [
        {"type": "LINE", "count": 2, "constraints": {"length_min": 500, "length_max": 1500}},
        {"type": "ARC",  "count": 1, "constraints": {"radius_min": 500, "radius_max": 1500}},
    ],
    "spatial_rules": [
        # 两条LINE互相平行（角度差<15°）
        {"relation": "parallel", "entity_a": "LINE0", "entity_b": "LINE1", "max_angle_diff": 15},
        # ARC与LINE0端点相连
        {"relation": "endpoint_connect", "entity_a": "LINE0", "entity_b": "ARC", "max_distance": 100},
        # ARC与LINE1端点相连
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
# 必须实现的函数
# ====================================================================

def detect_geo_targets(dxf_doc, **kwargs):
    """
    规则匹配函数

    策略：
      1. 先用单门规则（2LINE+1ARC）检测所有单门
      2. 后处理：将相邻且方向相同的单门合并为双门
    """
    # 只取 PUB_TEXT 图层的 LINE 和 ARC
    msp = [
        e for e in dxf_doc.modelspace().query('LINE ARC')
        if e.dxf.layer == 'PUB_TEXT'
    ]

    print(f'  模型空间 LINE+ARC 总数: {len(msp)}')
    print(f'  PUB_TEXT 图层图元数: {len(msp)}')

    # 步骤1：检测单门
    single_doors = find_matches(msp, [SINGLE_DOOR_RULE])
    print(f'  单门候选: {len(single_doors)} 个')

    # 步骤2：后处理 —— 相邻单门合并为双门
    double_doors = []
    used_indices = set()

    for i in range(len(single_doors)):
        if i in used_indices:
            continue
        door1 = single_doors[i]

        for j in range(i + 1, len(single_doors)):
            if j in used_indices:
                continue
            door2 = single_doors[j]

            # 距离检查：两个单门间距 < 800（双门两扇间距经验值）
            dist = distance_between_points(
                (door1['x'], door1['y']),
                (door2['x'], door2['y'])
            )
            if dist > 800:
                continue

            # 方向检查：两单门方向差 < 30°
            rot_diff = abs(door1['rotation'] - door2['rotation'])
            if rot_diff > 180:
                rot_diff = 360 - rot_diff
            if rot_diff > 30:
                continue

            # 合并为双门
            double_doors.append({
                'block_name': '双门',
                'x': round((door1['x'] + door2['x']) / 2, 4),
                'y': round((door1['y'] + door2['y']) / 2, 4),
                'rotation': round(door1['rotation'], 2),
                'xscale': -1.0,
                'source': 'geo',
                'rule_name': 'double_door',
                'entity_handles': list(set(door1['entity_handles'] + door2['entity_handles'])),
            })
            used_indices.add(i)
            used_indices.add(j)
            break  # door1 已配对，不再找其他

    # 未配对的单门保留
    single_remaining = [
        single_doors[i] for i in range(len(single_doors))
        if i not in used_indices
    ]

    total = len(single_remaining) + len(double_doors)
    print(f'  最终: 单门 {len(single_remaining)} 个, 双门 {len(double_doors)} 个, 总计 {total} 个')

    return single_remaining + double_doors
