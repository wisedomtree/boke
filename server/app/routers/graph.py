"""知识图谱接口：属知识库私域，读与重建均仅作者。"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..auth import require_author
from ..knowledge import graph_service
from ..models.schemas import GraphOut

router = APIRouter(prefix="/api/graph", tags=["graph"])


@router.get("", response_model=GraphOut, dependencies=[Depends(require_author)])
def get_graph():
    return graph_service.get()


@router.get("/domains", response_model=GraphOut, dependencies=[Depends(require_author)])
def get_domain_graph():
    """域折叠视图（P5）：活跃域为节点、跨域共现为边，规避条目级规模爆炸。"""
    return graph_service.domain_view()


@router.post("/rebuild", response_model=GraphOut, dependencies=[Depends(require_author)])
def rebuild():
    return graph_service.rebuild()