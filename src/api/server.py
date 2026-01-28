"""
API Server 实现 (任务 C)
提供 REST API 查询市场和交易数据
"""

import argparse
import sqlite3
from typing import Optional, List, Any, Union
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import uvicorn

from ..db.schema import get_connection
from ..db.store import (
    fetch_event_by_slug,
    fetch_market_by_slug,
    fetch_market_by_id,
    fetch_markets_by_event_id,
    fetch_trades_for_market,
    fetch_trades_by_token_id,
    count_trades_for_market,
)


# ============== 响应模型 ==============

class EventResponse(BaseModel):
    """事件响应模型"""
    id: int
    slug: str
    title: Optional[str] = None
    description: Optional[str] = None
    neg_risk: bool = False
    created_at: Optional[str] = None


class MarketResponse(BaseModel):
    """市场响应模型"""
    market_id: int
    slug: str
    title: Optional[str] = None
    description: Optional[str] = None
    condition_id: str
    question_id: Optional[str] = None
    oracle: Optional[str] = None
    collateral_token: Optional[str] = None
    yes_token_id: Optional[str] = None
    no_token_id: Optional[str] = None
    enable_neg_risk: bool = False
    status: str = "active"
    outcome_slot_count: int = 2
    created_at: Optional[str] = None


class TradeResponse(BaseModel):
    """交易响应模型"""
    trade_id: int
    market_id: Optional[int] = None
    tx_hash: str
    log_index: int
    block_number: int
    order_hash: Optional[str] = None
    maker: str
    taker: str
    side: Optional[str] = None
    outcome: Optional[str] = None
    price: Optional[Union[str, float]] = None
    size: Optional[Union[str, float]] = None
    token_id: Optional[str] = None
    timestamp: Optional[str] = None


# ============== 数据库连接管理 ==============

class Database:
    """数据库连接管理"""
    
    def __init__(self):
        self.db_path: str = "./data/demo_indexer.db"
        self._conn: Optional[sqlite3.Connection] = None
    
    def connect(self, db_path: str):
        """设置数据库路径并连接"""
        self.db_path = db_path
        self._conn = get_connection(db_path)
    
    def get_connection(self) -> sqlite3.Connection:
        """获取数据库连接"""
        if self._conn is None:
            self._conn = get_connection(self.db_path)
        return self._conn
    
    def close(self):
        """关闭连接"""
        if self._conn:
            self._conn.close()
            self._conn = None


# 全局数据库实例
db = Database()


def get_db() -> sqlite3.Connection:
    """依赖注入：获取数据库连接"""
    return db.get_connection()


# ============== FastAPI 应用 ==============

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    yield
    db.close()


app = FastAPI(
    title="Polymarket Indexer API",
    description="Polymarket 链上市场与交易索引器 API",
    version="1.0.0",
    lifespan=lifespan,
)


# ============== API 路由 ==============

@app.get("/")
async def root():
    """根路径"""
    return {
        "name": "Polymarket Indexer API",
        "version": "1.0.0",
        "endpoints": [
            "/events/{slug}",
            "/events/{slug}/markets",
            "/markets/{slug}",
            "/markets/{slug}/trades",
            "/tokens/{token_id}/trades",
        ]
    }


@app.get("/events/{slug}", response_model=EventResponse)
async def get_event(slug: str, conn: sqlite3.Connection = Depends(get_db)):
    """
    获取事件详情
    
    Args:
        slug: 事件 slug
    """
    event = fetch_event_by_slug(conn, slug)
    
    if not event:
        raise HTTPException(status_code=404, detail=f"Event not found: {slug}")
    
    return EventResponse(
        id=event["id"],
        slug=event["slug"],
        title=event.get("title"),
        description=event.get("description"),
        neg_risk=bool(event.get("neg_risk", False)),
        created_at=event.get("created_at"),
    )


@app.get("/events/{slug}/markets", response_model=List[MarketResponse])
async def get_event_markets(slug: str, conn: sqlite3.Connection = Depends(get_db)):
    """
    获取事件下的所有市场
    
    Args:
        slug: 事件 slug
    """
    event = fetch_event_by_slug(conn, slug)
    
    if not event:
        raise HTTPException(status_code=404, detail=f"Event not found: {slug}")
    
    markets = fetch_markets_by_event_id(conn, event["id"])
    
    return [
        MarketResponse(
            market_id=m["id"],
            slug=m["slug"],
            title=m.get("title"),
            description=m.get("description"),
            condition_id=m["condition_id"],
            question_id=m.get("question_id"),
            oracle=m.get("oracle"),
            collateral_token=m.get("collateral_token"),
            yes_token_id=m.get("yes_token_id"),
            no_token_id=m.get("no_token_id"),
            enable_neg_risk=bool(m.get("enable_neg_risk", False)),
            status=m.get("status", "active"),
            outcome_slot_count=m.get("outcome_slot_count", 2),
            created_at=m.get("created_at"),
        )
        for m in markets
    ]


@app.get("/markets/{slug}", response_model=MarketResponse)
async def get_market(slug: str, conn: sqlite3.Connection = Depends(get_db)):
    """
    获取市场详情
    
    Args:
        slug: 市场 slug
    """
    market = fetch_market_by_slug(conn, slug)
    
    if not market:
        raise HTTPException(status_code=404, detail=f"Market not found: {slug}")
    
    return MarketResponse(
        market_id=market["id"],
        slug=market["slug"],
        title=market.get("title"),
        description=market.get("description"),
        condition_id=market["condition_id"],
        question_id=market.get("question_id"),
        oracle=market.get("oracle"),
        collateral_token=market.get("collateral_token"),
        yes_token_id=market.get("yes_token_id"),
        no_token_id=market.get("no_token_id"),
        enable_neg_risk=bool(market.get("enable_neg_risk", False)),
        status=market.get("status", "active"),
        outcome_slot_count=market.get("outcome_slot_count", 2),
        created_at=market.get("created_at"),
    )


@app.get("/markets/{slug}/trades", response_model=List[TradeResponse])
async def get_market_trades(
    slug: str,
    limit: int = Query(default=100, ge=1, le=1000),
    cursor: int = Query(default=0, ge=0),
    fromBlock: Optional[int] = Query(default=None),
    toBlock: Optional[int] = Query(default=None),
    conn: sqlite3.Connection = Depends(get_db),
):
    """
    获取市场交易记录
    
    Args:
        slug: 市场 slug
        limit: 返回条数限制 (默认 100, 最大 1000)
        cursor: 分页偏移量
        fromBlock: 起始区块
        toBlock: 结束区块
    """
    market = fetch_market_by_slug(conn, slug)
    
    if not market:
        raise HTTPException(status_code=404, detail=f"Market not found: {slug}")
    
    trades = fetch_trades_for_market(
        conn=conn,
        market_id=market["id"],
        limit=limit,
        offset=cursor,
        from_block=fromBlock,
        to_block=toBlock,
    )
    
    return [
        TradeResponse(
            trade_id=t["id"],
            market_id=t.get("market_id"),
            tx_hash=t["tx_hash"],
            log_index=t["log_index"],
            block_number=t["block_number"],
            order_hash=t.get("order_hash"),
            maker=t["maker"],
            taker=t["taker"],
            side=t.get("side"),
            outcome=t.get("outcome"),
            price=t.get("price"),
            size=t.get("size"),
            token_id=t.get("token_id"),
            timestamp=t.get("timestamp"),
        )
        for t in trades
    ]


@app.get("/tokens/{token_id}/trades", response_model=List[TradeResponse])
async def get_token_trades(
    token_id: str,
    limit: int = Query(default=100, ge=1, le=1000),
    cursor: int = Query(default=0, ge=0),
    fromBlock: Optional[int] = Query(default=None),
    toBlock: Optional[int] = Query(default=None),
    conn: sqlite3.Connection = Depends(get_db),
):
    """
    根据 Token ID 获取交易记录
    
    Args:
        token_id: Token ID
        limit: 返回条数限制 (默认 100, 最大 1000)
        cursor: 分页偏移量
        fromBlock: 起始区块
        toBlock: 结束区块
    """
    trades = fetch_trades_by_token_id(
        conn=conn,
        token_id=token_id,
        limit=limit,
        offset=cursor,
        from_block=fromBlock,
        to_block=toBlock,
    )
    
    return [
        TradeResponse(
            trade_id=t["id"],
            market_id=t.get("market_id"),
            tx_hash=t["tx_hash"],
            log_index=t["log_index"],
            block_number=t["block_number"],
            order_hash=t.get("order_hash"),
            maker=t["maker"],
            taker=t["taker"],
            side=t.get("side"),
            outcome=t.get("outcome"),
            price=t.get("price"),
            size=t.get("size"),
            token_id=t.get("token_id"),
            timestamp=t.get("timestamp"),
        )
        for t in trades
    ]


@app.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "ok"}


# ============== 启动服务器 ==============

def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="Polymarket Indexer API Server")
    parser.add_argument(
        "--db",
        type=str,
        default="./data/demo_indexer.db",
        help="Database file path",
    )
    parser.add_argument(
        "--host",
        type=str,
        default="127.0.0.1",
        help="Server host",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Server port",
    )
    
    args = parser.parse_args()
    
    # 连接数据库
    db.connect(args.db)
    
    print(f"Starting Polymarket Indexer API Server...")
    print(f"Database: {args.db}")
    print(f"Server: http://{args.host}:{args.port}")
    
    # 启动服务器
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
