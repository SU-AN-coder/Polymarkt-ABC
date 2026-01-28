"""
数据存储层
提供数据库 CRUD 操作函数
"""

import sqlite3
from typing import Dict, List, Optional, Any
from datetime import datetime


# ============== Event 操作 ==============

def upsert_event(conn: sqlite3.Connection, event: Dict[str, Any]) -> int:
    """
    插入或更新事件信息
    
    Args:
        conn: 数据库连接
        event: 事件数据字典
        
    Returns:
        事件 ID
    """
    cursor = conn.cursor()
    
    # 尝试更新
    cursor.execute("""
        UPDATE events SET
            title = COALESCE(?, title),
            description = COALESCE(?, description),
            neg_risk = COALESCE(?, neg_risk),
            updated_at = CURRENT_TIMESTAMP
        WHERE slug = ?
    """, (
        event.get("title"),
        event.get("description"),
        event.get("neg_risk", False),
        event["slug"],
    ))
    
    if cursor.rowcount == 0:
        # 插入新记录
        cursor.execute("""
            INSERT INTO events (slug, title, description, neg_risk)
            VALUES (?, ?, ?, ?)
        """, (
            event["slug"],
            event.get("title"),
            event.get("description"),
            event.get("neg_risk", False),
        ))
    
    conn.commit()
    
    # 获取事件 ID
    cursor.execute("SELECT id FROM events WHERE slug = ?", (event["slug"],))
    row = cursor.fetchone()
    return row["id"] if row else 0


def fetch_event_by_slug(conn: sqlite3.Connection, slug: str) -> Optional[Dict[str, Any]]:
    """
    根据 slug 获取事件信息
    
    Args:
        conn: 数据库连接
        slug: 事件 slug
        
    Returns:
        事件数据字典或 None
    """
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM events WHERE slug = ?", (slug,))
    row = cursor.fetchone()
    
    if row:
        return dict(row)
    return None


# ============== Market 操作 ==============

def upsert_market(conn: sqlite3.Connection, market: Dict[str, Any]) -> int:
    """
    插入或更新市场信息
    
    Args:
        conn: 数据库连接
        market: 市场数据字典
        
    Returns:
        市场 ID
    """
    cursor = conn.cursor()
    
    # 先检查是否存在
    cursor.execute(
        "SELECT id FROM markets WHERE slug = ? OR condition_id = ?",
        (market["slug"], market["condition_id"])
    )
    existing = cursor.fetchone()
    
    if existing:
        # 更新现有记录
        cursor.execute("""
            UPDATE markets SET
                event_id = COALESCE(?, event_id),
                title = COALESCE(?, title),
                description = COALESCE(?, description),
                question_id = COALESCE(?, question_id),
                oracle = COALESCE(?, oracle),
                collateral_token = COALESCE(?, collateral_token),
                yes_token_id = COALESCE(?, yes_token_id),
                no_token_id = COALESCE(?, no_token_id),
                enable_neg_risk = COALESCE(?, enable_neg_risk),
                status = COALESCE(?, status),
                outcome_slot_count = COALESCE(?, outcome_slot_count),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (
            market.get("event_id"),
            market.get("title"),
            market.get("description"),
            market.get("question_id"),
            market.get("oracle"),
            market.get("collateral_token"),
            market.get("yes_token_id"),
            market.get("no_token_id"),
            market.get("enable_neg_risk"),
            market.get("status"),
            market.get("outcome_slot_count"),
            existing["id"],
        ))
        market_id = existing["id"]
    else:
        # 插入新记录
        cursor.execute("""
            INSERT INTO markets (
                event_id, slug, title, description, condition_id,
                question_id, oracle, collateral_token, yes_token_id,
                no_token_id, enable_neg_risk, status, outcome_slot_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            market.get("event_id"),
            market["slug"],
            market.get("title"),
            market.get("description"),
            market["condition_id"],
            market.get("question_id"),
            market.get("oracle"),
            market.get("collateral_token"),
            market.get("yes_token_id"),
            market.get("no_token_id"),
            market.get("enable_neg_risk", False),
            market.get("status", "active"),
            market.get("outcome_slot_count", 2),
        ))
        market_id = cursor.lastrowid
    
    conn.commit()
    return market_id


def fetch_market_by_slug(conn: sqlite3.Connection, slug: str) -> Optional[Dict[str, Any]]:
    """
    根据 slug 获取市场信息
    
    Args:
        conn: 数据库连接
        slug: 市场 slug
        
    Returns:
        市场数据字典或 None
    """
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM markets WHERE slug = ?", (slug,))
    row = cursor.fetchone()
    
    if row:
        return dict(row)
    return None


def fetch_market_by_token_id(
    conn: sqlite3.Connection, 
    token_id: str
) -> Optional[Dict[str, Any]]:
    """
    根据 token ID 获取市场信息
    
    Args:
        conn: 数据库连接
        token_id: Token ID (yes 或 no)
        
    Returns:
        市场数据字典或 None
    """
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM markets 
        WHERE yes_token_id = ? OR no_token_id = ?
    """, (token_id, token_id))
    row = cursor.fetchone()
    
    if row:
        return dict(row)
    return None


def fetch_market_by_id(conn: sqlite3.Connection, market_id: int) -> Optional[Dict[str, Any]]:
    """
    根据 ID 获取市场信息
    
    Args:
        conn: 数据库连接
        market_id: 市场 ID
        
    Returns:
        市场数据字典或 None
    """
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM markets WHERE id = ?", (market_id,))
    row = cursor.fetchone()
    
    if row:
        return dict(row)
    return None


def fetch_markets_by_event_id(
    conn: sqlite3.Connection, 
    event_id: int
) -> List[Dict[str, Any]]:
    """
    获取事件下的所有市场
    
    Args:
        conn: 数据库连接
        event_id: 事件 ID
        
    Returns:
        市场列表
    """
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM markets WHERE event_id = ? ORDER BY id",
        (event_id,)
    )
    return [dict(row) for row in cursor.fetchall()]


def fetch_all_markets(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """
    获取所有市场
    
    Args:
        conn: 数据库连接
        
    Returns:
        市场列表
    """
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM markets ORDER BY id")
    return [dict(row) for row in cursor.fetchall()]


# ============== Trade 操作 ==============

def insert_trade(conn: sqlite3.Connection, trade: Dict[str, Any]) -> bool:
    """
    插入单条交易记录（幂等操作）
    
    Args:
        conn: 数据库连接
        trade: 交易数据字典
        
    Returns:
        是否成功插入（False 表示重复）
    """
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            INSERT INTO trades (
                market_id, tx_hash, log_index, block_number, order_hash,
                maker, taker, maker_asset_id, taker_asset_id,
                maker_amount_filled, taker_amount_filled, fee,
                side, outcome, price, size, token_id, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            trade.get("market_id"),
            trade["tx_hash"],
            trade["log_index"],
            trade["block_number"],
            trade.get("order_hash"),
            trade["maker"],
            trade["taker"],
            trade.get("maker_asset_id"),
            trade.get("taker_asset_id"),
            trade.get("maker_amount_filled"),
            trade.get("taker_amount_filled"),
            trade.get("fee"),
            trade.get("side"),
            trade.get("outcome"),
            trade.get("price"),
            trade.get("size"),
            trade.get("token_id"),
            trade.get("timestamp"),
        ))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        # 重复记录，忽略
        return False


def insert_trades(conn: sqlite3.Connection, trades: List[Dict[str, Any]]) -> int:
    """
    批量插入交易记录（幂等操作）
    
    Args:
        conn: 数据库连接
        trades: 交易数据列表
        
    Returns:
        成功插入的数量
    """
    inserted = 0
    for trade in trades:
        if insert_trade(conn, trade):
            inserted += 1
    return inserted


def fetch_trades_for_market(
    conn: sqlite3.Connection,
    market_id: int,
    limit: int = 100,
    offset: int = 0,
    from_block: Optional[int] = None,
    to_block: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    获取市场的交易记录
    
    Args:
        conn: 数据库连接
        market_id: 市场 ID
        limit: 返回数量限制
        offset: 偏移量
        from_block: 起始区块
        to_block: 结束区块
        
    Returns:
        交易列表
    """
    cursor = conn.cursor()
    
    query = "SELECT * FROM trades WHERE market_id = ?"
    params: List[Any] = [market_id]
    
    if from_block is not None:
        query += " AND block_number >= ?"
        params.append(from_block)
    
    if to_block is not None:
        query += " AND block_number <= ?"
        params.append(to_block)
    
    query += " ORDER BY block_number DESC, log_index DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    
    cursor.execute(query, params)
    return [dict(row) for row in cursor.fetchall()]


def fetch_trades_by_token_id(
    conn: sqlite3.Connection,
    token_id: str,
    limit: int = 100,
    offset: int = 0,
    from_block: Optional[int] = None,
    to_block: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    根据 Token ID 获取交易记录
    
    Args:
        conn: 数据库连接
        token_id: Token ID
        limit: 返回数量限制
        offset: 偏移量
        from_block: 起始区块
        to_block: 结束区块
        
    Returns:
        交易列表
    """
    cursor = conn.cursor()
    
    query = "SELECT * FROM trades WHERE token_id = ?"
    params: List[Any] = [token_id]
    
    if from_block is not None:
        query += " AND block_number >= ?"
        params.append(from_block)
    
    if to_block is not None:
        query += " AND block_number <= ?"
        params.append(to_block)
    
    query += " ORDER BY block_number DESC, log_index DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    
    cursor.execute(query, params)
    return [dict(row) for row in cursor.fetchall()]


def count_trades_for_market(conn: sqlite3.Connection, market_id: int) -> int:
    """
    统计市场的交易数量
    
    Args:
        conn: 数据库连接
        market_id: 市场 ID
        
    Returns:
        交易数量
    """
    cursor = conn.cursor()
    cursor.execute(
        "SELECT COUNT(*) as count FROM trades WHERE market_id = ?",
        (market_id,)
    )
    row = cursor.fetchone()
    return row["count"] if row else 0


# ============== Sync State 操作 ==============

def get_sync_state(conn: sqlite3.Connection, key: str) -> int:
    """
    获取同步状态
    
    Args:
        conn: 数据库连接
        key: 状态键名
        
    Returns:
        最后处理的区块高度
    """
    cursor = conn.cursor()
    cursor.execute("SELECT last_block FROM sync_state WHERE key = ?", (key,))
    row = cursor.fetchone()
    return row["last_block"] if row else 0


def update_sync_state(conn: sqlite3.Connection, key: str, last_block: int) -> None:
    """
    更新同步状态
    
    Args:
        conn: 数据库连接
        key: 状态键名
        last_block: 最后处理的区块高度
    """
    cursor = conn.cursor()
    
    cursor.execute("""
        INSERT INTO sync_state (key, last_block, updated_at)
        VALUES (?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET
            last_block = ?,
            updated_at = CURRENT_TIMESTAMP
    """, (key, last_block, last_block))
    
    conn.commit()


# ============== 工具函数 ==============

def build_token_id_to_market_map(
    conn: sqlite3.Connection
) -> Dict[str, Dict[str, Any]]:
    """
    构建 Token ID 到市场的映射
    
    Args:
        conn: 数据库连接
        
    Returns:
        Token ID -> 市场信息的映射字典
    """
    markets = fetch_all_markets(conn)
    mapping: Dict[str, Dict[str, Any]] = {}
    
    for market in markets:
        if market.get("yes_token_id"):
            mapping[market["yes_token_id"]] = {
                **market,
                "outcome": "YES"
            }
        if market.get("no_token_id"):
            mapping[market["no_token_id"]] = {
                **market,
                "outcome": "NO"
            }
    
    return mapping
