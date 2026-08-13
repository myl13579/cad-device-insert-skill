#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
坐标变换工具模块 — 旋转/反算/方向修正
"""
import math


def rotate(local_x, local_y, angle_deg):
    """将局部偏移旋转到全局方向（绕Z轴旋转）"""
    rad = math.radians(angle_deg)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    return (
        local_x * cos_a - local_y * sin_a,
        local_x * sin_a + local_y * cos_a
    )


def world_to_local(world_dx, world_dy, angle_deg):
    """将全局偏移转换到目标的局部坐标系（逆旋转）"""
    rad = math.radians(angle_deg)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    local_x = world_dx * cos_a + world_dy * sin_a
    local_y = -world_dx * sin_a + world_dy * cos_a
    return local_x, local_y


def compute_xscale_sign(xscale):
    """根据 xscale 返回 'NEG' 或 'POS'"""
    return 'NEG' if xscale < 0 else 'POS'


def mirror_delta_rot(delta_rot):
    """镜像角度偏移：POS方向delta_rot = (360 - NEG_delta_rot) % 360"""
    return (360 - delta_rot) % 360


def angle_avg(angles_deg):
    """
    角度向量平均（处理0°和360°的边界问题）
    返回 0~360 范围内的平均角度
    """
    if not angles_deg:
        return 0.0
    rads = [math.radians(a) for a in angles_deg]
    avg_rad = math.atan2(
        sum(math.sin(r) for r in rads),
        sum(math.cos(r) for r in rads)
    )
    return math.degrees(avg_rad) % 360
