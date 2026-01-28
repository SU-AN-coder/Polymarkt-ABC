"""
配置管理模块
加载环境变量和应用配置
"""

import os
from dataclasses import dataclass
from typing import Optional
from dotenv import load_dotenv


@dataclass
class Settings:
    """应用配置类"""
    
    # RPC 配置
    rpc_url: str
    
    # 数据库配置
    db_path: str
    
    # Gamma API
    gamma_api_url: str
    
    # 合约地址
    exchange_address: str
    neg_risk_exchange_address: str
    ctf_address: str
    usdc_address: str
    uma_adapter_address: str
    
    # 索引器设置
    batch_size: int
    max_retries: int
    retry_delay: float


def load_settings(env_path: Optional[str] = None) -> Settings:
    """加载配置"""
    
    # 加载 .env 文件
    if env_path:
        load_dotenv(env_path)
    else:
        load_dotenv()
    
    return Settings(
        rpc_url=os.getenv("RPC_URL", ""),
        db_path=os.getenv("DB_PATH", "./data/indexer.db"),
        gamma_api_url=os.getenv("GAMMA_API_URL", "https://gamma-api.polymarket.com"),
        exchange_address=os.getenv(
            "EXCHANGE_ADDRESS", 
            "0x4bFb41d5B3570DeFd03C39a9A4D8dE6Bd8B8982E"
        ),
        neg_risk_exchange_address=os.getenv(
            "NEG_RISK_EXCHANGE_ADDRESS",
            "0xC5d563A36AE78145C45a50134d48A1215220f80a"
        ),
        ctf_address=os.getenv(
            "CTF_ADDRESS",
            "0x4D97DCd97eC945f40cF65F87097ACe5EA0476045"
        ),
        usdc_address=os.getenv(
            "USDC_ADDRESS",
            "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174"
        ),
        uma_adapter_address=os.getenv(
            "UMA_ADAPTER_ADDRESS",
            "0x157Ce2d672854c848c9b79C49a8Cc6cc89176a49"
        ),
        batch_size=int(os.getenv("BATCH_SIZE", "10000")),
        max_retries=int(os.getenv("MAX_RETRIES", "3")),
        retry_delay=float(os.getenv("RETRY_DELAY", "1")),
    )


# 合约 ABI 定义

# OrderFilled 事件 ABI (CTFExchange / NegRiskCTFExchange)
ORDER_FILLED_EVENT_ABI = {
    "anonymous": False,
    "inputs": [
        {"indexed": True, "name": "orderHash", "type": "bytes32"},
        {"indexed": True, "name": "maker", "type": "address"},
        {"indexed": True, "name": "taker", "type": "address"},
        {"indexed": False, "name": "makerAssetId", "type": "uint256"},
        {"indexed": False, "name": "takerAssetId", "type": "uint256"},
        {"indexed": False, "name": "makerAmountFilled", "type": "uint256"},
        {"indexed": False, "name": "takerAmountFilled", "type": "uint256"},
        {"indexed": False, "name": "fee", "type": "uint256"},
    ],
    "name": "OrderFilled",
    "type": "event",
}

# Exchange ABI (简化版，只包含必要的事件)
EXCHANGE_ABI = [ORDER_FILLED_EVENT_ABI]

# CTF (Conditional Tokens Framework) 事件 ABI
CTF_ABI = [
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "name": "conditionId", "type": "bytes32"},
            {"indexed": True, "name": "oracle", "type": "address"},
            {"indexed": True, "name": "questionId", "type": "bytes32"},
            {"indexed": False, "name": "outcomeSlotCount", "type": "uint256"},
        ],
        "name": "ConditionPreparation",
        "type": "event",
    },
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "name": "stakeholder", "type": "address"},
            {"indexed": False, "name": "collateralToken", "type": "address"},
            {"indexed": True, "name": "parentCollectionId", "type": "bytes32"},
            {"indexed": True, "name": "conditionId", "type": "bytes32"},
            {"indexed": False, "name": "partition", "type": "uint256[]"},
            {"indexed": False, "name": "amount", "type": "uint256"},
        ],
        "name": "PositionSplit",
        "type": "event",
    },
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "name": "stakeholder", "type": "address"},
            {"indexed": False, "name": "collateralToken", "type": "address"},
            {"indexed": True, "name": "parentCollectionId", "type": "bytes32"},
            {"indexed": True, "name": "conditionId", "type": "bytes32"},
            {"indexed": False, "name": "partition", "type": "uint256[]"},
            {"indexed": False, "name": "amount", "type": "uint256"},
        ],
        "name": "PositionsMerge",
        "type": "event",
    },
]

# OrderFilled 事件签名会在 trade_decoder.py 中动态计算
