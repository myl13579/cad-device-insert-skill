#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
几何检测工具模块 — 从 DXF 几何图元中提取几何信息

支持图元类型: LINE, ARC, CIRCLE, LWPOLYLINE

提供函数:
  get_line_endpoints, get_arc_params, get_circle_params,
  get_lwpolyline_vertices, get_entity_midpoint, get_entity_endpoint,
  get_entity_center, get_entity_direction, get_entity_length,
  get_entity_radius, distance_between_points,
  min_distance_between_entities, angle_between_vectors,
  direction_from_points, filter_entities_by_type,
  filter_by_constraints
"""
import math


# ====================================================================
# 图元参数提取
# ====================================================================

def get_line_endpoints(entity):
    """从 LINE 实体提取端点坐标
    
    Returns:
        tuple: (start_x, start_y, end_x, end_y) 或 None（如果不是LINE）
    """
    if entity.dxftype() != 'LINE':
        return None
    start = entity.dxf.start
    end = entity.dxf.end
    return (start.x, start.y, end.x, end.y)


def get_arc_params(entity):
    """从 ARC 实体提取参数
    
    Returns:
        dict: {
            'cx': float, 'cy': float,       # 圆心
            'radius': float,                  # 半径
            'start_angle': float,             # 起始角（度）
            'end_angle': float,               # 终止角（度）
            'start_x': float, 'start_y': float,  # 起点
            'end_x': float, 'end_y': float       # 终点
        } 或 None
    """
    if entity.dxftype() != 'ARC':
        return None
    center = entity.dxf.center
    radius = entity.dxf.radius
    sa = entity.dxf.start_angle   # 度
    ea = entity.dxf.end_angle     # 度

    sa_rad = math.radians(sa)
    ea_rad = math.radians(ea)

    return {
        'cx': center.x,
        'cy': center.y,
        'radius': radius,
        'start_angle': sa,
        'end_angle': ea,
        'start_x': center.x + radius * math.cos(sa_rad),
        'start_y': center.y + radius * math.sin(sa_rad),
        'end_x': center.x + radius * math.cos(ea_rad),
        'end_y': center.y + radius * math.sin(ea_rad),
    }


def get_circle_params(entity):
    """从 CIRCLE 实体提取参数
    
    Returns:
        dict: {'cx': float, 'cy': float, 'radius': float} 或 None
    """
    if entity.dxftype() != 'CIRCLE':
        return None
    center = entity.dxf.center
    return {
        'cx': center.x,
        'cy': center.y,
        'radius': entity.dxf.radius,
    }


def get_lwpolyline_vertices(entity):
    """从 LWPOLYLINE 提取顶点列表
    
    Returns:
        list[tuple[float, float]]: 顶点坐标列表，或 None
    """
    if entity.dxftype() != 'LWPOLYLINE':
        return None
    pts = []
    for vertex in entity.get_points():
        pts.append((vertex[0], vertex[1]))
    return pts


# ====================================================================
# 常用几何计算
# ====================================================================

def get_entity_midpoint(entity):
    """获取图元中点（WCS）
    
    Returns:
        tuple: (x, y) 或 None
    """
    dxftype = entity.dxftype()

    if dxftype == 'LINE':
        sx, sy, ex, ey = get_line_endpoints(entity)
        return ((sx + ex) / 2, (sy + ey) / 2)

    elif dxftype == 'ARC':
        p = get_arc_params(entity)
        # 弧中点（弧角度范围的中点）
        mid_angle = (p['start_angle'] + p['end_angle']) / 2
        if p['end_angle'] < p['start_angle']:
            mid_angle = (p['start_angle'] + p['end_angle'] + 360) / 2
        mid_rad = math.radians(mid_angle)
        return (
            p['cx'] + p['radius'] * math.cos(mid_rad),
            p['cy'] + p['radius'] * math.sin(mid_rad),
        )

    elif dxftype == 'CIRCLE':
        p = get_circle_params(entity)
        return (p['cx'], p['cy'])

    elif dxftype == 'LWPOLYLINE':
        pts = get_lwpolyline_vertices(entity)
        if not pts:
            return None
        # 所有顶点的平均
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        return (cx, cy)

    return None


def get_entity_endpoint(entity, which='start'):
    """获取图元的端点
    
    Args:
        entity: DXF 图元
        which: 'start' 或 'end'
    
    Returns:
        tuple: (x, y) 或 None
    """
    dxftype = entity.dxftype()

    if dxftype == 'LINE':
        sx, sy, ex, ey = get_line_endpoints(entity)
        return (sx, sy) if which == 'start' else (ex, ey)

    elif dxftype == 'ARC':
        p = get_arc_params(entity)
        return (p['start_x'], p['start_y']) if which == 'start' else (p['end_x'], p['end_y'])

    elif dxftype in ('CIRCLE', 'LWPOLYLINE'):
        # 圆和多段线没有显式端点，返回中点
        return get_entity_midpoint(entity)

    return None


def get_entity_center(entity):
    """获取圆心/弧心
    
    Returns:
        tuple: (x, y) 或 None（LINE/LWPOLYLINE 返回 None）
    """
    dxftype = entity.dxftype()
    if dxftype == 'ARC':
        p = get_arc_params(entity)
        return (p['cx'], p['cy'])
    elif dxftype == 'CIRCLE':
        p = get_circle_params(entity)
        return (p['cx'], p['cy'])
    return None


def get_entity_direction(entity):
    """获取图元方向角度（度），0~360
    
    - LINE: 从起点到终点的方向
    - ARC: 从圆心到弧中点的方向
    - CIRCLE: 0（无方向）
    - LWPOLYLINE: 第一个顶点到第二个顶点的方向（如有）
    
    Returns:
        float: 角度（度），0~360
    """
    dxftype = entity.dxftype()

    if dxftype == 'LINE':
        sx, sy, ex, ey = get_line_endpoints(entity)
        return direction_from_points((sx, sy), (ex, ey))

    elif dxftype == 'ARC':
        p = get_arc_params(entity)
        mid_angle = (p['start_angle'] + p['end_angle']) / 2
        if p['end_angle'] < p['start_angle']:
            mid_angle = (p['start_angle'] + p['end_angle'] + 360) / 2
        # 圆心到弧中点的方向
        return direction_from_points(
            (p['cx'], p['cy']),
            (p['cx'] + math.cos(math.radians(mid_angle)),
             p['cy'] + math.sin(math.radians(mid_angle)))
        )

    elif dxftype == 'LWPOLYLINE':
        pts = get_lwpolyline_vertices(entity)
        if pts and len(pts) >= 2:
            return direction_from_points(pts[0], pts[1])
        return 0.0

    return 0.0


def get_entity_length(entity):
    """获取图元长度
    
    Returns:
        float: 长度，或 0.0
    """
    dxftype = entity.dxftype()

    if dxftype == 'LINE':
        sx, sy, ex, ey = get_line_endpoints(entity)
        return math.sqrt((ex - sx)**2 + (ey - sy)**2)

    elif dxftype == 'ARC':
        p = get_arc_params(entity)
        angle_span = abs(p['end_angle'] - p['start_angle'])
        if angle_span > 360:
            angle_span = 360 - angle_span % 360
        return 2 * math.pi * p['radius'] * angle_span / 360

    elif dxftype == 'CIRCLE':
        p = get_circle_params(entity)
        return 2 * math.pi * p['radius']

    elif dxftype == 'LWPOLYLINE':
        pts = get_lwpolyline_vertices(entity)
        if not pts:
            return 0.0
        length = 0.0
        for i in range(len(pts) - 1):
            dx = pts[i+1][0] - pts[i][0]
            dy = pts[i+1][1] - pts[i][1]
            length += math.sqrt(dx*dx + dy*dy)
        return length

    return 0.0


def get_entity_radius(entity):
    """获取图元半径（ARC/CIRCLE）
    
    Returns:
        float: 半径，或 None
    """
    dxftype = entity.dxftype()
    if dxftype == 'ARC':
        return get_arc_params(entity)['radius']
    elif dxftype == 'CIRCLE':
        return get_circle_params(entity)['radius']
    return None


# ====================================================================
# 空间计算
# ====================================================================

def distance_between_points(p1, p2):
    """两点欧氏距离"""
    return math.sqrt((p2[0] - p1[0])**2 + (p2[1] - p1[1])**2)


def _collect_points(entity):
    """收集图元的所有关键点（端点+中点+圆心）用于距离计算"""
    pts = []
    dxftype = entity.dxftype()

    if dxftype == 'LINE':
        sx, sy, ex, ey = get_line_endpoints(entity)
        pts = [(sx, sy), (ex, ey), ((sx+ex)/2, (sy+ey)/2)]
    elif dxftype == 'ARC':
        p = get_arc_params(entity)
        pts = [
            (p['start_x'], p['start_y']),
            (p['end_x'], p['end_y']),
            (p['cx'], p['cy']),
            get_entity_midpoint(entity),
        ]
    elif dxftype == 'CIRCLE':
        p = get_circle_params(entity)
        pts = [(p['cx'], p['cy'])]
    elif dxftype == 'LWPOLYLINE':
        verts = get_lwpolyline_vertices(entity)
        pts = list(verts)
        mp = get_entity_midpoint(entity)
        if mp:
            pts.append(mp)
    else:
        mp = get_entity_midpoint(entity)
        if mp:
            pts.append(mp)

    return pts


def min_distance_between_entities(e1, e2):
    """两个图元间的最小距离（遍历关键点）"""
    pts1 = _collect_points(e1)
    pts2 = _collect_points(e2)
    if not pts1 or not pts2:
        return float('inf')
    min_d = float('inf')
    for p1 in pts1:
        for p2 in pts2:
            d = distance_between_points(p1, p2)
            if d < min_d:
                min_d = d
    return min_d


def endpoint_distance_between_entities(e1, e2):
    """两个图元端点间的最小距离（只比较端点，不比较中点/圆心）"""
    eps1 = []
    eps2 = []

    dxftype1 = e1.dxftype()
    if dxftype1 == 'LINE':
        sx, sy, ex, ey = get_line_endpoints(e1)
        eps1 = [(sx, sy), (ex, ey)]
    elif dxftype1 == 'ARC':
        p = get_arc_params(e1)
        eps1 = [(p['start_x'], p['start_y']), (p['end_x'], p['end_y'])]
    elif dxftype1 == 'LWPOLYLINE':
        pts = get_lwpolyline_vertices(e1)
        if pts:
            eps1 = [pts[0], pts[-1]]
    else:
        return min_distance_between_entities(e1, e2)

    dxftype2 = e2.dxftype()
    if dxftype2 == 'LINE':
        sx, sy, ex, ey = get_line_endpoints(e2)
        eps2 = [(sx, sy), (ex, ey)]
    elif dxftype2 == 'ARC':
        p = get_arc_params(e2)
        eps2 = [(p['start_x'], p['start_y']), (p['end_x'], p['end_y'])]
    elif dxftype2 == 'LWPOLYLINE':
        pts = get_lwpolyline_vertices(e2)
        if pts:
            eps2 = [pts[0], pts[-1]]
    else:
        return min_distance_between_entities(e1, e2)

    min_d = float('inf')
    for p1 in eps1:
        for p2 in eps2:
            d = distance_between_points(p1, p2)
            if d < min_d:
                min_d = d
    return min_d


def angle_between_vectors(v1_deg, v2_deg):
    """计算两个方向向量之间的夹角（0~180度）"""
    diff = abs(v1_deg - v2_deg) % 360
    if diff > 180:
        diff = 360 - diff
    return diff


def direction_from_points(p1, p2):
    """从两点计算方向角度（度），0~360
    
    Args:
        p1: (x, y) 起点
        p2: (x, y) 终点
    Returns:
        float: 角度（度），0~360
    """
    return math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0])) % 360


# ====================================================================
# 实��过滤工具（供 geo_matcher 使用）
# ====================================================================

def filter_entities_by_type(msp_entities, dxf_type, layers=None):
    """按 DXF 类型过滤图元列表
    
    Args:
        msp_entities: 模型空间图元列表
        dxf_type: str, 如 'LINE', 'ARC', 'CIRCLE', 'LWPOLYLINE'
        layers: list[str] 或 None, 图层名集合，None=所有图层
    
    Returns:
        list: 匹配类型的图元列表
    """
    result = [e for e in msp_entities if e.dxftype() == dxf_type]
    if layers:
        result = [e for e in result if e.dxf.layer in layers]
    return result


def filter_by_constraints(candidates, constraints):
    """应用尺寸约束过滤图元列表
    
    Args:
        candidates: list[entity] 图元列表
        constraints: dict, 支持字段:
            - length_min: float, 最小长度
            - length_max: float, 最大长度
            - radius_min: float, 最小半径
            - radius_max: float, 最大半径
    
    Returns:
        list[entity]: 满足所有约束的图元
    """
    if not constraints:
        return candidates

    result = list(candidates)
    length_min = constraints.get('length_min')
    length_max = constraints.get('length_max')
    radius_min = constraints.get('radius_min')
    radius_max = constraints.get('radius_max')

    filtered = []
    for e in result:
        ok = True

        if length_min is not None or length_max is not None:
            length = get_entity_length(e)
            if length_min is not None and length < length_min:
                ok = False
            if length_max is not None and length > length_max:
                ok = False

        if ok and (radius_min is not None or radius_max is not None):
            radius = get_entity_radius(e)
            if radius is not None:
                if radius_min is not None and radius < radius_min:
                    ok = False
                if radius_max is not None and radius > radius_max:
                    ok = False
            else:
                ok = False  # 要求半径但实体无半径属性

        if ok:
            filtered.append(e)

    return filtered
