"""
市场解码器
计算和验证 Polymarket 市场的 Token ID
"""

from web3 import Web3
from typing import Tuple, Optional


# USDC 地址 (Polygon Mainnet)
USDC_ADDRESS = "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174"

# 空的 parent collection ID
EMPTY_PARENT_COLLECTION_ID = bytes(32)


def compute_collection_id(
    condition_id: str,
    index_set: int,
    parent_collection_id: bytes = EMPTY_PARENT_COLLECTION_ID
) -> bytes:
    """
    计算 Collection ID
    
    Collection ID = keccak256(parentCollectionId, conditionId, indexSet)
    
    Args:
        condition_id: 条件 ID (hex string with 0x prefix)
        index_set: 索引集 (1 for YES, 2 for NO in binary markets)
        parent_collection_id: 父 Collection ID (默认为空)
        
    Returns:
        Collection ID (32 bytes)
    """
    # 确保 condition_id 是 bytes
    if isinstance(condition_id, str):
        condition_id_bytes = bytes.fromhex(condition_id.replace("0x", ""))
    else:
        condition_id_bytes = condition_id
    
    # 编码 index_set 为 uint256 (32 bytes)
    index_set_bytes = index_set.to_bytes(32, byteorder='big')
    
    # 拼接并计算 keccak256
    data = parent_collection_id + condition_id_bytes + index_set_bytes
    return Web3.keccak(data)


def compute_position_id(
    collateral_token: str,
    collection_id: bytes
) -> int:
    """
    计算 Position ID (Token ID)
    
    Position ID = uint256(keccak256(collateralToken, collectionId))
    
    Args:
        collateral_token: 抵押品代币地址 (如 USDC)
        collection_id: Collection ID
        
    Returns:
        Position ID (uint256)
    """
    # 确保地址是 20 bytes，左侧补零到 32 bytes
    address_bytes = bytes.fromhex(collateral_token.replace("0x", "").lower())
    address_padded = address_bytes.rjust(32, b'\x00')
    
    # 拼接并计算 keccak256
    data = address_padded + collection_id
    hash_bytes = Web3.keccak(data)
    
    # 转换为 uint256
    return int.from_bytes(hash_bytes, byteorder='big')


def compute_token_ids(
    condition_id: str,
    collateral_token: str = USDC_ADDRESS
) -> Tuple[str, str]:
    """
    计算市场的 YES 和 NO Token ID
    
    Args:
        condition_id: 条件 ID
        collateral_token: 抵押品代币地址 (默认 USDC)
        
    Returns:
        (yes_token_id, no_token_id) 元组，都是十进制字符串
    """
    # YES token: index_set = 1 (二进制 01，代表 outcome 0)
    yes_collection_id = compute_collection_id(condition_id, 1)
    yes_token_id = compute_position_id(collateral_token, yes_collection_id)
    
    # NO token: index_set = 2 (二进制 10，代表 outcome 1)
    no_collection_id = compute_collection_id(condition_id, 2)
    no_token_id = compute_position_id(collateral_token, no_collection_id)
    
    return str(yes_token_id), str(no_token_id)


def verify_token_ids(
    condition_id: str,
    clob_token_ids: list,
    collateral_token: str = USDC_ADDRESS
) -> bool:
    """
    验证 Gamma API 返回的 Token ID 是否正确
    
    Args:
        condition_id: 条件 ID
        clob_token_ids: Gamma API 返回的 Token ID 列表
        collateral_token: 抵押品代币地址
        
    Returns:
        是否验证通过
    """
    computed_yes, computed_no = compute_token_ids(condition_id, collateral_token)
    
    if len(clob_token_ids) != 2:
        return False
    
    # clob_token_ids[0] 应该是 YES, clob_token_ids[1] 应该是 NO
    return (
        str(clob_token_ids[0]) == computed_yes and
        str(clob_token_ids[1]) == computed_no
    )


def compute_condition_id(
    oracle: str,
    question_id: str,
    outcome_slot_count: int = 2
) -> str:
    """
    计算 Condition ID
    
    Condition ID = keccak256(oracle, questionId, outcomeSlotCount)
    
    Args:
        oracle: 预言机地址
        question_id: 问题 ID
        outcome_slot_count: 结果槽数量 (默认 2)
        
    Returns:
        Condition ID (hex string with 0x prefix)
    """
    # 编码参数
    oracle_bytes = bytes.fromhex(oracle.replace("0x", "").lower()).rjust(32, b'\x00')
    question_id_bytes = bytes.fromhex(question_id.replace("0x", ""))
    outcome_bytes = outcome_slot_count.to_bytes(32, byteorder='big')
    
    # 拼接并计算 keccak256
    data = oracle_bytes + question_id_bytes + outcome_bytes
    return Web3.keccak(data).hex()


class MarketDecoder:
    """市场解码器类"""
    
    def __init__(self, collateral_token: str = USDC_ADDRESS):
        """
        初始化解码器
        
        Args:
            collateral_token: 抵押品代币地址
        """
        self.collateral_token = collateral_token
    
    def decode_market(self, market_data: dict) -> dict:
        """
        解码市场数据，计算 Token ID
        
        Args:
            market_data: 从 Gamma API 获取的市场数据
            
        Returns:
            包含计算后的 Token ID 的市场数据
        """
        condition_id = market_data.get("conditionId") or market_data.get("condition_id")
        
        if not condition_id:
            return market_data
        
        # 计算 Token ID
        yes_token_id, no_token_id = compute_token_ids(
            condition_id, 
            self.collateral_token
        )
        
        # 验证 CLOB Token IDs (如果提供)
        clob_token_ids = market_data.get("clobTokenIds", [])
        if clob_token_ids:
            is_valid = verify_token_ids(condition_id, clob_token_ids, self.collateral_token)
            if not is_valid:
                print(f"Warning: Token ID verification failed for condition {condition_id}")
                # 使用 API 提供的值
                if len(clob_token_ids) >= 2:
                    yes_token_id = str(clob_token_ids[0])
                    no_token_id = str(clob_token_ids[1])
        
        return {
            **market_data,
            "yes_token_id": yes_token_id,
            "no_token_id": no_token_id,
        }
