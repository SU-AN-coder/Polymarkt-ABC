"""
交易解码器
解析 OrderFilled 事件日志，提取交易信息
"""

from web3 import Web3
from typing import Dict, List, Any, Optional
from decimal import Decimal
from datetime import datetime


# OrderFilled 事件签名
ORDER_FILLED_SIGNATURE = "OrderFilled(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)"


def get_order_filled_topic() -> str:
    """
    获取 OrderFilled 事件的 topic0
    
    Returns:
        事件签名的 keccak256 哈希 (带 0x 前缀)
    """
    topic = Web3.keccak(text=ORDER_FILLED_SIGNATURE).hex()
    if not topic.startswith("0x"):
        topic = "0x" + topic
    return topic


# 预计算的 topic
ORDER_FILLED_TOPIC = get_order_filled_topic()


class TradeDecoder:
    """交易解码器"""
    
    def __init__(self, w3: Web3):
        """
        初始化解码器
        
        Args:
            w3: Web3 实例
        """
        self.w3 = w3
        self._block_timestamps: Dict[int, int] = {}
    
    def decode_order_filled_log(self, log: Dict[str, Any]) -> Dict[str, Any]:
        """
        解码单个 OrderFilled 事件日志
        
        Args:
            log: 日志对象 (来自 eth_getLogs)
            
        Returns:
            解码后的交易信息字典
        """
        # 提取 topics
        topics = log.get("topics", [])
        if len(topics) < 4:
            raise ValueError(f"Invalid log topics: expected 4, got {len(topics)}")
        
        # topics[0] 是事件签名
        # topics[1] 是 orderHash (indexed)
        # topics[2] 是 maker (indexed)
        # topics[3] 是 taker (indexed)
        
        order_hash = topics[1].hex() if isinstance(topics[1], bytes) else topics[1]
        maker = self._decode_address(topics[2])
        taker = self._decode_address(topics[3])
        
        # data 包含非索引参数
        data = log.get("data", "0x")
        if isinstance(data, bytes):
            data = data.hex()
        elif data.startswith("0x"):
            data = data[2:]
        
        # 解码 data: makerAssetId, takerAssetId, makerAmountFilled, takerAmountFilled, fee
        # 每个 uint256 是 64 个十六进制字符 (32 bytes)
        if len(data) < 320:  # 5 * 64
            raise ValueError(f"Invalid log data length: {len(data)}")
        
        maker_asset_id = int(data[0:64], 16)
        taker_asset_id = int(data[64:128], 16)
        maker_amount_filled = int(data[128:192], 16)
        taker_amount_filled = int(data[192:256], 16)
        fee = int(data[256:320], 16)
        
        # 确定交易方向和价格
        # 如果 makerAssetId == 0，maker 在卖 USDC 买头寸，所以是 BUY
        # 如果 takerAssetId == 0，taker 在卖 USDC 买头寸，所以 maker 是 SELL
        
        if maker_asset_id == 0:
            # Maker 卖 USDC (makerAmountFilled)，买头寸 (takerAmountFilled)
            # 交易方向：BUY
            side = "BUY"
            token_id = str(taker_asset_id)
            # 价格 = USDC / 头寸数量
            # USDC 是 6 位小数，头寸是 6 位小数
            if taker_amount_filled > 0:
                price = Decimal(maker_amount_filled) / Decimal(taker_amount_filled)
            else:
                price = Decimal(0)
            size = Decimal(taker_amount_filled) / Decimal(10 ** 6)
        else:
            # Maker 卖头寸 (makerAmountFilled)，买 USDC (takerAmountFilled)
            # 交易方向：SELL
            side = "SELL"
            token_id = str(maker_asset_id)
            # 价格 = USDC / 头寸数量
            if maker_amount_filled > 0:
                price = Decimal(taker_amount_filled) / Decimal(maker_amount_filled)
            else:
                price = Decimal(0)
            size = Decimal(maker_amount_filled) / Decimal(10 ** 6)
        
        # 获取区块信息
        block_number = log.get("blockNumber")
        if isinstance(block_number, str):
            block_number = int(block_number, 16)
        
        log_index = log.get("logIndex")
        if isinstance(log_index, str):
            log_index = int(log_index, 16)
        
        tx_hash = log.get("transactionHash")
        if isinstance(tx_hash, bytes):
            tx_hash = tx_hash.hex()
        if not tx_hash.startswith("0x"):
            tx_hash = "0x" + tx_hash
        
        return {
            "tx_hash": tx_hash,
            "log_index": log_index,
            "block_number": block_number,
            "order_hash": order_hash,
            "maker": maker,
            "taker": taker,
            "maker_asset_id": str(maker_asset_id),
            "taker_asset_id": str(taker_asset_id),
            "maker_amount_filled": str(maker_amount_filled),
            "taker_amount_filled": str(taker_amount_filled),
            "fee": str(fee),
            "side": side,
            "token_id": token_id,
            "price": str(price),
            "size": str(size),
        }
    
    def decode_logs(self, logs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        批量解码日志
        
        Args:
            logs: 日志列表
            
        Returns:
            解码后的交易列表
        """
        trades = []
        for log in logs:
            try:
                trade = self.decode_order_filled_log(log)
                trades.append(trade)
            except Exception as e:
                tx_hash = log.get("transactionHash", "unknown")
                print(f"Warning: Failed to decode log from tx {tx_hash}: {e}")
        return trades
    
    def get_block_timestamp(self, block_number: int) -> Optional[int]:
        """
        获取区块时间戳（带缓存）
        
        Args:
            block_number: 区块号
            
        Returns:
            时间戳（Unix timestamp）
        """
        if block_number in self._block_timestamps:
            return self._block_timestamps[block_number]
        
        try:
            block = self.w3.eth.get_block(block_number)
            timestamp = block.get("timestamp")
            if timestamp:
                self._block_timestamps[block_number] = timestamp
            return timestamp
        except Exception as e:
            print(f"Warning: Failed to get block {block_number} timestamp: {e}")
            return None
    
    def enrich_with_timestamp(self, trade: Dict[str, Any]) -> Dict[str, Any]:
        """
        为交易添加时间戳
        
        Args:
            trade: 交易数据
            
        Returns:
            带时间戳的交易数据
        """
        block_number = trade.get("block_number")
        if block_number:
            timestamp = self.get_block_timestamp(block_number)
            if timestamp:
                trade["timestamp"] = datetime.utcfromtimestamp(timestamp).isoformat()
        return trade
    
    def _decode_address(self, topic: Any) -> str:
        """
        从 topic 解码地址
        
        Args:
            topic: bytes32 topic
            
        Returns:
            地址字符串 (带 0x 前缀)
        """
        if isinstance(topic, bytes):
            # 取后 20 bytes
            addr_bytes = topic[-20:]
            return "0x" + addr_bytes.hex()
        elif isinstance(topic, str):
            # 十六进制字符串
            if topic.startswith("0x"):
                topic = topic[2:]
            # 取后 40 个字符 (20 bytes)
            return "0x" + topic[-40:]
        else:
            raise ValueError(f"Unknown topic type: {type(topic)}")


def decode_trade_from_receipt(
    w3: Web3,
    tx_hash: str,
    exchange_addresses: List[str]
) -> List[Dict[str, Any]]:
    """
    从交易收据解码交易信息
    
    Args:
        w3: Web3 实例
        tx_hash: 交易哈希
        exchange_addresses: 交易所合约地址列表
        
    Returns:
        交易列表
    """
    # 获取交易收据
    receipt = w3.eth.get_transaction_receipt(tx_hash)
    
    if not receipt:
        raise ValueError(f"Transaction not found: {tx_hash}")
    
    # 过滤 OrderFilled 日志
    decoder = TradeDecoder(w3)
    exchange_addresses_lower = [addr.lower() for addr in exchange_addresses]
    
    trades = []
    for log in receipt.get("logs", []):
        log_address = log.get("address", "")
        if isinstance(log_address, bytes):
            log_address = log_address.hex()
        log_address = log_address.lower()
        
        # 检查是否来自交易所合约
        if log_address not in exchange_addresses_lower:
            continue
        
        # 检查是否是 OrderFilled 事件
        topics = log.get("topics", [])
        if not topics:
            continue
        
        topic0 = topics[0]
        if isinstance(topic0, bytes):
            topic0 = "0x" + topic0.hex()
        
        if topic0.lower() != ORDER_FILLED_TOPIC.lower():
            continue
        
        try:
            trade = decoder.decode_order_filled_log(log)
            trade = decoder.enrich_with_timestamp(trade)
            trades.append(trade)
        except Exception as e:
            print(f"Warning: Failed to decode log: {e}")
    
    return trades
