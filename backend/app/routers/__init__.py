"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import resource, dashboard, reissue

# reissue 的 /api/reissue/* 具体路径须先于 /api/{module} 动态路径注册。
ROUTERS = [dashboard, reissue, resource]
