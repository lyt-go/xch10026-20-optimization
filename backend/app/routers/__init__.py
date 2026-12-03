"""业务路由汇总：工作流专用路由先注册，通用资源路由后注册。

``/api/obs/...`` 与通用路由 ``/api/{module}/{entry_id}`` 形态相近，
Starlette 按注册顺序匹配，因此 obs_workflow 必须排在 resource 前面。
"""
from app.routers import obs_workflow, resource

ROUTERS = [obs_workflow.router, resource.router]
