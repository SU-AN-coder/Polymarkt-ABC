"""
市场发现服务 (任务 A)
从 Gamma API 获取市场数据并存储到数据库
"""

import requests
import sqlite3
import time
from typing import Dict, List, Any, Optional

from ..db.store import upsert_event, upsert_market, fetch_market_by_slug
from ..decoder.market_decoder import MarketDecoder, compute_token_ids, USDC_ADDRESS


class MarketDiscoveryService:
    """市场发现服务"""
    
    def __init__(
        self,
        conn: sqlite3.Connection,
        gamma_api_url: str = "https://gamma-api.polymarket.com",
        collateral_token: str = USDC_ADDRESS,
        max_retries: int = 3,
        retry_delay: float = 1.0,
    ):
        """
        初始化市场发现服务
        
        Args:
            conn: 数据库连接
            gamma_api_url: Gamma API 基础 URL
            collateral_token: 抵押品代币地址
            max_retries: 最大重试次数
            retry_delay: 重试间隔（秒）
        """
        self.conn = conn
        self.gamma_api_url = gamma_api_url.rstrip("/")
        self.collateral_token = collateral_token
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.decoder = MarketDecoder(collateral_token)
    
    def _request_with_retry(
        self, 
        url: str, 
        params: Optional[Dict] = None
    ) -> Optional[Dict]:
        """
        带重试的 HTTP 请求
        
        Args:
            url: 请求 URL
            params: 查询参数
            
        Returns:
            响应 JSON 或 None
        """
        for attempt in range(self.max_retries):
            try:
                response = requests.get(url, params=params, timeout=30)
                response.raise_for_status()
                return response.json()
            except requests.RequestException as e:
                if attempt < self.max_retries - 1:
                    wait_time = self.retry_delay * (2 ** attempt)
                    print(f"Request failed, retrying in {wait_time}s: {e}")
                    time.sleep(wait_time)
                else:
                    print(f"Request failed after {self.max_retries} attempts: {e}")
                    return None
        return None
    
    def discover_event_by_slug(self, event_slug: str) -> Optional[Dict[str, Any]]:
        """
        通过 slug 获取事件信息
        
        Args:
            event_slug: 事件 slug
            
        Returns:
            事件数据或 None
        """
        url = f"{self.gamma_api_url}/events"
        params = {"slug": event_slug}
        
        result = self._request_with_retry(url, params)
        
        if result and isinstance(result, list) and len(result) > 0:
            return result[0]
        
        # 尝试直接获取
        url = f"{self.gamma_api_url}/events/{event_slug}"
        return self._request_with_retry(url)
    
    def discover_markets_for_event(self, event_slug: str) -> List[Dict[str, Any]]:
        """
        获取事件下的所有市场
        
        Args:
            event_slug: 事件 slug
            
        Returns:
            市场列表
        """
        # 先获取事件信息
        event = self.discover_event_by_slug(event_slug)
        
        if not event:
            print(f"Event not found: {event_slug}")
            return []
        
        # 保存事件信息
        event_id = self._save_event(event)
        
        # 获取市场列表
        markets = event.get("markets", [])
        
        if not markets:
            # 尝试单独获取市场
            url = f"{self.gamma_api_url}/markets"
            params = {"event_slug": event_slug}
            result = self._request_with_retry(url, params)
            if result and isinstance(result, list):
                markets = result
        
        # 处理每个市场
        processed_markets = []
        for market in markets:
            processed = self._process_market(market, event_id, event)
            if processed:
                processed_markets.append(processed)
        
        return processed_markets
    
    def discover_market_by_slug(self, market_slug: str) -> Optional[Dict[str, Any]]:
        """
        通过 slug 获取单个市场
        
        Args:
            market_slug: 市场 slug
            
        Returns:
            市场数据或 None
        """
        url = f"{self.gamma_api_url}/markets"
        params = {"slug": market_slug}
        
        result = self._request_with_retry(url, params)
        
        if result and isinstance(result, list) and len(result) > 0:
            market = result[0]
            return self._process_market(market)
        
        return None
    
    def discover_market_by_token_id(self, token_id: str) -> Optional[Dict[str, Any]]:
        """
        通过 Token ID 获取市场
        
        Args:
            token_id: Token ID
            
        Returns:
            市场数据或 None
        """
        url = f"{self.gamma_api_url}/markets"
        params = {"clob_token_ids": token_id}
        
        result = self._request_with_retry(url, params)
        
        if result and isinstance(result, list) and len(result) > 0:
            market = result[0]
            # 确保 market 是字典类型
            if isinstance(market, dict):
                return self._process_market(market)
        
        return None
    
    def _save_event(self, event: Dict[str, Any]) -> int:
        """
        保存事件到数据库
        
        Args:
            event: 事件数据
            
        Returns:
            事件 ID
        """
        event_data = {
            "slug": event.get("slug", ""),
            "title": event.get("title", ""),
            "description": event.get("description", ""),
            "neg_risk": event.get("negRisk", False) or event.get("neg_risk", False),
        }
        
        return upsert_event(self.conn, event_data)
    
    def _process_market(
        self, 
        market: Dict[str, Any],
        event_id: Optional[int] = None,
        event: Optional[Dict[str, Any]] = None
    ) -> Optional[Dict[str, Any]]:
        """
        处理并保存市场数据
        
        Args:
            market: 市场原始数据
            event_id: 事件 ID
            event: 事件数据
            
        Returns:
            处理后的市场数据或 None
        """
        condition_id = market.get("conditionId") or market.get("condition_id")
        
        if not condition_id:
            print(f"Market missing conditionId: {market.get('slug', 'unknown')}")
            return None
        
        # 计算 Token ID
        yes_token_id, no_token_id = compute_token_ids(
            condition_id, 
            self.collateral_token
        )
        
        # 从 clobTokenIds 验证或获取 Token ID
        clob_token_ids = market.get("clobTokenIds", [])
        # 确保 clob_token_ids 是列表
        if isinstance(clob_token_ids, str):
            # 尝试解析字符串格式
            try:
                import json
                clob_token_ids = json.loads(clob_token_ids)
            except:
                clob_token_ids = []
        
        if clob_token_ids and isinstance(clob_token_ids, list) and len(clob_token_ids) >= 2:
            # 使用 API 提供的值（通常更可靠）
            api_yes = str(clob_token_ids[0])
            api_no = str(clob_token_ids[1])
            
            # 使用 API 值
            yes_token_id = api_yes
            no_token_id = api_no
        
        # 确定是否为负风险市场
        enable_neg_risk = (
            market.get("negRisk", False) or 
            market.get("enableNegRisk", False) or
            (event and event.get("negRisk", False))
        )
        
        # 构建市场数据
        market_data = {
            "event_id": event_id,
            "slug": market.get("slug", ""),
            "title": market.get("question", "") or market.get("title", ""),
            "description": market.get("description", ""),
            "condition_id": condition_id,
            "question_id": market.get("questionId") or market.get("question_id", ""),
            "oracle": market.get("umaResolutionStatus", {}).get("oracle", "") or 
                     market.get("oracle", "") or
                     "0x157Ce2d672854c848c9b79C49a8Cc6cc89176a49",  # UMA Adapter
            "collateral_token": self.collateral_token,
            "yes_token_id": yes_token_id,
            "no_token_id": no_token_id,
            "enable_neg_risk": enable_neg_risk,
            "status": market.get("active", True) and "active" or "inactive",
            "outcome_slot_count": market.get("outcomeSlotCount", 2),
        }
        
        # 保存到数据库
        market_id = upsert_market(self.conn, market_data)
        market_data["id"] = market_id
        
        print(f"Saved market: {market_data['slug']} (ID: {market_id})")
        
        return market_data
    
    def discover_all_markets(
        self, 
        limit: int = 100,
        next_cursor: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        获取所有市场（分页）
        
        Args:
            limit: 每页数量
            next_cursor: 分页游标
            
        Returns:
            市场列表
        """
        url = f"{self.gamma_api_url}/markets"
        params = {"limit": limit}
        
        if next_cursor:
            params["next_cursor"] = next_cursor
        
        result = self._request_with_retry(url, params)
        
        if not result or not isinstance(result, list):
            return []
        
        processed_markets = []
        for market in result:
            processed = self._process_market(market)
            if processed:
                processed_markets.append(processed)
        
        return processed_markets


def run_market_discovery(
    conn: sqlite3.Connection,
    event_slug: str,
    gamma_api_url: str = "https://gamma-api.polymarket.com",
    collateral_token: str = USDC_ADDRESS,
) -> List[Dict[str, Any]]:
    """
    运行市场发现服务
    
    Args:
        conn: 数据库连接
        event_slug: 事件 slug
        gamma_api_url: Gamma API URL
        collateral_token: 抵押品代币地址
        
    Returns:
        发现的市场列表
    """
    service = MarketDiscoveryService(
        conn=conn,
        gamma_api_url=gamma_api_url,
        collateral_token=collateral_token,
    )
    
    return service.discover_markets_for_event(event_slug)
