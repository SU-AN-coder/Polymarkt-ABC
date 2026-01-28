"""
交易索引器核心实现 (任务 B)
扫描链上 OrderFilled 事件，解析交易并存入数据库
"""

import sqlite3
import time
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
from decimal import Decimal

from web3 import Web3
from web3.exceptions import Web3Exception

from ..config import Settings
from ..db.store import (
    insert_trades,
    fetch_market_by_token_id,
    update_sync_state,
    get_sync_state,
    build_token_id_to_market_map,
)
from ..decoder.trade_decoder import TradeDecoder, ORDER_FILLED_TOPIC
from .market_discovery import MarketDiscoveryService


class TradesIndexer:
    """交易索引器"""
    
    def __init__(
        self,
        w3: Web3,
        conn: sqlite3.Connection,
        settings: Settings,
        exchange_address: str,
        neg_risk_exchange: str,
    ):
        """
        初始化索引器
        
        Args:
            w3: Web3 实例
            conn: 数据库连接
            settings: 配置
            exchange_address: 普通交易所地址
            neg_risk_exchange: 负风险交易所地址
        """
        self.w3 = w3
        self.conn = conn
        self.settings = settings
        self.exchange_address = Web3.to_checksum_address(exchange_address)
        self.neg_risk_exchange = Web3.to_checksum_address(neg_risk_exchange)
        self.decoder = TradeDecoder(w3)
        
        # 市场发现服务
        self.market_discovery = MarketDiscoveryService(
            conn=conn,
            gamma_api_url=settings.gamma_api_url,
            collateral_token=settings.usdc_address,
        )
        
        # Token ID 到市场的映射缓存
        self._token_market_map: Dict[str, Dict] = {}
        self._refresh_market_map()
    
    def _refresh_market_map(self):
        """刷新 Token ID 到市场的映射"""
        self._token_market_map = build_token_id_to_market_map(self.conn)
    
    def _get_logs_with_retry(
        self,
        from_block: int,
        to_block: int,
        addresses: List[str],
    ) -> List[Dict]:
        """
        带重试的获取日志
        
        Args:
            from_block: 起始区块
            to_block: 结束区块
            addresses: 合约地址列表
            
        Returns:
            日志列表
        """
        for attempt in range(self.settings.max_retries):
            try:
                logs = self.w3.eth.get_logs({
                    "address": addresses,
                    "topics": [ORDER_FILLED_TOPIC],
                    "fromBlock": from_block,
                    "toBlock": to_block,
                })
                return list(logs)
            except Web3Exception as e:
                if attempt < self.settings.max_retries - 1:
                    wait_time = self.settings.retry_delay * (2 ** attempt)
                    print(f"getLogs failed, retrying in {wait_time}s: {e}")
                    time.sleep(wait_time)
                else:
                    raise
        return []
    
    def _find_market_for_token(self, token_id: str) -> Optional[Dict]:
        """
        查找 Token ID 对应的市场
        
        Args:
            token_id: Token ID
            
        Returns:
            市场信息或 None
        """
        # 先从缓存查找
        if token_id in self._token_market_map:
            return self._token_market_map[token_id]
        
        # 从数据库查找
        market = fetch_market_by_token_id(self.conn, token_id)
        if market:
            # 确定 outcome
            if market.get("yes_token_id") == token_id:
                market["outcome"] = "YES"
            else:
                market["outcome"] = "NO"
            self._token_market_map[token_id] = market
            return market
        
        # 尝试从 Gamma API 发现 (忽略错误)
        try:
            discovered = self.market_discovery.discover_market_by_token_id(token_id)
            if discovered:
                self._refresh_market_map()
                return self._token_market_map.get(token_id)
        except Exception as e:
            # API 返回数据格式可能有问题，忽略
            pass
        
        return None
    
    def index_block_range(
        self,
        from_block: int,
        to_block: int,
        include_exchange: bool = True,
        include_neg_risk: bool = True,
    ) -> Tuple[int, List[Dict]]:
        """
        索引指定区块范围的交易
        
        Args:
            from_block: 起始区块
            to_block: 结束区块
            include_exchange: 是否包含普通交易所
            include_neg_risk: 是否包含负风险交易所
            
        Returns:
            (插入数量, 交易列表)
        """
        # 构建地址列表
        addresses = []
        if include_exchange:
            addresses.append(self.exchange_address)
        if include_neg_risk:
            addresses.append(self.neg_risk_exchange)
        
        if not addresses:
            return 0, []
        
        print(f"Fetching logs from block {from_block} to {to_block}...")
        
        # 获取日志
        logs = self._get_logs_with_retry(from_block, to_block, addresses)
        print(f"Found {len(logs)} OrderFilled events")
        
        if not logs:
            return 0, []
        
        # 解码日志
        trades = self.decoder.decode_logs(logs)
        
        # 处理每个交易
        processed_trades = []
        for trade in trades:
            # 添加时间戳
            trade = self.decoder.enrich_with_timestamp(trade)
            
            # 查找对应的市场
            token_id = trade.get("token_id")
            market = self._find_market_for_token(token_id) if token_id else None
            
            if market:
                trade["market_id"] = market["id"]
                trade["outcome"] = market.get("outcome", "UNKNOWN")
            else:
                trade["market_id"] = None
                trade["outcome"] = "UNKNOWN"
                print(f"Warning: Unknown token ID {token_id} in tx {trade['tx_hash']}")
            
            processed_trades.append(trade)
        
        # 批量插入
        inserted = insert_trades(self.conn, processed_trades)
        print(f"Inserted {inserted} trades")
        
        # 更新同步状态
        update_sync_state(self.conn, "trade_sync", to_block)
        
        return inserted, processed_trades
    
    def run(
        self,
        from_block: Optional[int] = None,
        to_block: Optional[int] = None,
        batch_size: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        运行索引器
        
        Args:
            from_block: 起始区块（None 则从上次同步位置继续）
            to_block: 结束区块（None 则到最新区块）
            batch_size: 每批次区块数量
            
        Returns:
            索引结果统计
        """
        batch_size = batch_size or self.settings.batch_size
        
        # 确定起始区块
        if from_block is None:
            from_block = get_sync_state(self.conn, "trade_sync")
            if from_block > 0:
                from_block += 1  # 从上次处理的下一个区块开始
        
        # 确定结束区块
        if to_block is None:
            to_block = self.w3.eth.block_number
        
        print(f"Starting indexer from block {from_block} to {to_block}")
        
        total_inserted = 0
        all_trades = []
        current_block = from_block
        
        while current_block <= to_block:
            batch_end = min(current_block + batch_size - 1, to_block)
            
            inserted, trades = self.index_block_range(current_block, batch_end)
            total_inserted += inserted
            all_trades.extend(trades)
            
            current_block = batch_end + 1
        
        return {
            "from_block": from_block,
            "to_block": to_block,
            "total_inserted": total_inserted,
            "total_trades": len(all_trades),
            "trades": all_trades,
        }


def run_indexer(
    w3: Web3,
    conn: sqlite3.Connection,
    settings: Settings,
    from_block: int,
    to_block: int,
    exchange_address: str,
    neg_risk_exchange: str,
    ctf_address: str = None,
    exchange_abi: List = None,
    ctf_abi: List = None,
    include_ctf: bool = False,
    include_exchange: bool = True,
    include_neg_risk: bool = True,
    event_slug: Optional[str] = None,
) -> Dict[str, Any]:
    """
    运行索引器的入口函数
    
    Args:
        w3: Web3 实例
        conn: 数据库连接
        settings: 配置
        from_block: 起始区块
        to_block: 结束区块
        exchange_address: 普通交易所地址
        neg_risk_exchange: 负风险交易所地址
        ctf_address: CTF 合约地址 (可选)
        exchange_abi: 交易所 ABI (可选)
        ctf_abi: CTF ABI (可选)
        include_ctf: 是否包含 CTF 事件
        include_exchange: 是否包含普通交易所
        include_neg_risk: 是否包含负风险交易所
        event_slug: 事件 slug (用于市场发现)
        
    Returns:
        索引结果
    """
    # 如果提供了 event_slug，先进行市场发现
    if event_slug:
        print(f"Running market discovery for event: {event_slug}")
        discovery = MarketDiscoveryService(
            conn=conn,
            gamma_api_url=settings.gamma_api_url,
            collateral_token=settings.usdc_address,
        )
        markets = discovery.discover_markets_for_event(event_slug)
        print(f"Discovered {len(markets)} markets")
    
    # 创建索引器并运行
    indexer = TradesIndexer(
        w3=w3,
        conn=conn,
        settings=settings,
        exchange_address=exchange_address,
        neg_risk_exchange=neg_risk_exchange,
    )
    
    # 索引交易
    total_inserted, trades = indexer.index_block_range(
        from_block=from_block,
        to_block=to_block,
        include_exchange=include_exchange,
        include_neg_risk=include_neg_risk,
    )
    
    # 构建返回结果
    result = {
        "from_block": from_block,
        "to_block": to_block,
        "inserted_trades": total_inserted,
        "trades": trades,
    }
    
    if event_slug:
        result["event_slug"] = event_slug
    
    return result


def index_transaction(
    w3: Web3,
    conn: sqlite3.Connection,
    settings: Settings,
    tx_hash: str,
    event_slug: Optional[str] = None,
) -> Dict[str, Any]:
    """
    索引单个交易
    
    Args:
        w3: Web3 实例
        conn: 数据库连接
        settings: 配置
        tx_hash: 交易哈希
        event_slug: 事件 slug (用于市场发现)
        
    Returns:
        索引结果
    """
    # 如果提供了 event_slug，先进行市场发现
    if event_slug:
        print(f"Running market discovery for event: {event_slug}")
        discovery = MarketDiscoveryService(
            conn=conn,
            gamma_api_url=settings.gamma_api_url,
            collateral_token=settings.usdc_address,
        )
        markets = discovery.discover_markets_for_event(event_slug)
        print(f"Discovered {len(markets)} markets")
    
    # 获取交易收据
    receipt = w3.eth.get_transaction_receipt(tx_hash)
    
    if not receipt:
        raise ValueError(f"Transaction not found: {tx_hash}")
    
    block_number = receipt["blockNumber"]
    
    # 创建索引器
    indexer = TradesIndexer(
        w3=w3,
        conn=conn,
        settings=settings,
        exchange_address=settings.exchange_address,
        neg_risk_exchange=settings.neg_risk_exchange_address,
    )
    
    # 索引该区块
    total_inserted, trades = indexer.index_block_range(
        from_block=block_number,
        to_block=block_number,
    )
    
    # 过滤出该交易的记录
    tx_trades = [t for t in trades if t.get("tx_hash", "").lower() == tx_hash.lower()]
    
    return {
        "tx_hash": tx_hash,
        "block_number": block_number,
        "inserted_trades": len(tx_trades),
        "trades": tx_trades,
        "all_block_trades": total_inserted,
    }
