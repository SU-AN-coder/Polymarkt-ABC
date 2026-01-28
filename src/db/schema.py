"""
数据库 Schema 定义
创建和管理 SQLite 数据库表结构
"""

import sqlite3
import os
from typing import Optional


def init_db(db_path: str) -> sqlite3.Connection:
    """
    初始化数据库，创建所有必要的表
    
    Args:
        db_path: 数据库文件路径
        
    Returns:
        数据库连接对象
    """
    # 确保目录存在
    db_dir = os.path.dirname(db_path)
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir)
    
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row  # 支持按列名访问
    
    cursor = conn.cursor()
    
    # 创建 events 表 - 存储事件信息
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug VARCHAR(255) UNIQUE NOT NULL,
            title TEXT,
            description TEXT,
            neg_risk BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 创建 markets 表 - 存储市场信息
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS markets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER,
            slug VARCHAR(255) UNIQUE NOT NULL,
            title TEXT,
            description TEXT,
            condition_id VARCHAR(66) NOT NULL,
            question_id VARCHAR(66),
            oracle VARCHAR(42),
            collateral_token VARCHAR(42),
            yes_token_id VARCHAR(78),
            no_token_id VARCHAR(78),
            enable_neg_risk BOOLEAN DEFAULT FALSE,
            status VARCHAR(50) DEFAULT 'active',
            outcome_slot_count INTEGER DEFAULT 2,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (event_id) REFERENCES events(id)
        )
    """)
    
    # 创建 trades 表 - 存储交易记录
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            market_id INTEGER,
            tx_hash VARCHAR(66) NOT NULL,
            log_index INTEGER NOT NULL,
            block_number INTEGER NOT NULL,
            order_hash VARCHAR(66),
            maker VARCHAR(42) NOT NULL,
            taker VARCHAR(42) NOT NULL,
            maker_asset_id VARCHAR(78),
            taker_asset_id VARCHAR(78),
            maker_amount_filled VARCHAR(78),
            taker_amount_filled VARCHAR(78),
            fee VARCHAR(78),
            side VARCHAR(10),
            outcome VARCHAR(10),
            price DECIMAL(20, 10),
            size DECIMAL(30, 10),
            token_id VARCHAR(78),
            timestamp TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (market_id) REFERENCES markets(id),
            UNIQUE(tx_hash, log_index)
        )
    """)
    
    # 创建 sync_state 表 - 存储同步状态
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sync_state (
            key VARCHAR(100) PRIMARY KEY,
            last_block INTEGER DEFAULT 0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 创建索引以提高查询性能
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_markets_condition_id 
        ON markets(condition_id)
    """)
    
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_markets_yes_token_id 
        ON markets(yes_token_id)
    """)
    
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_markets_no_token_id 
        ON markets(no_token_id)
    """)
    
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_trades_market_id 
        ON trades(market_id)
    """)
    
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_trades_token_id 
        ON trades(token_id)
    """)
    
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_trades_block_number 
        ON trades(block_number)
    """)
    
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_trades_timestamp 
        ON trades(timestamp)
    """)
    
    conn.commit()
    
    return conn


def reset_db(db_path: str) -> sqlite3.Connection:
    """
    重置数据库（删除并重新创建）
    
    Args:
        db_path: 数据库文件路径
        
    Returns:
        新的数据库连接对象
    """
    if os.path.exists(db_path):
        os.remove(db_path)
    
    return init_db(db_path)


def get_connection(db_path: str) -> sqlite3.Connection:
    """
    获取数据库连接
    
    Args:
        db_path: 数据库文件路径
        
    Returns:
        数据库连接对象
    """
    if not os.path.exists(db_path):
        return init_db(db_path)
    
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn
