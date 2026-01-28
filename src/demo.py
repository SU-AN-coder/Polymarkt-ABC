"""
Demo 入口脚本
命令行工具用于运行索引器和测试功能
"""

import argparse
import json
import os
import sys
from datetime import datetime
from typing import Optional

from web3 import Web3

from .config import load_settings
from .db.schema import init_db, reset_db, get_connection
from .db.store import (
    fetch_market_by_slug,
    fetch_trades_for_market,
    get_sync_state,
)
from .indexer.run import run_indexer, index_transaction
from .indexer.market_discovery import run_market_discovery


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description="Polymarket Indexer Demo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 索引单个交易
  python -m src.demo --tx-hash 0x916cad96dd5c219997638133512fd17fe7c1ce72b830157e4fd5323cf4f19946 --event-slug will-there-be-another-us-government-shutdown-by-january-31
  
  # 指定区块范围索引
  python -m src.demo --from-block 66000000 --to-block 66001000 --event-slug will-there-be-another-us-government-shutdown-by-january-31
  
  # 重置数据库并索引
  python -m src.demo --tx-hash 0x916cad96dd5c219997638133512fd17fe7c1ce72b830157e4fd5323cf4f19946 --event-slug will-there-be-another-us-government-shutdown-by-january-31 --reset-db
        """,
    )
    
    # 基本参数
    parser.add_argument(
        "--tx-hash",
        type=str,
        help="Transaction hash to index",
    )
    parser.add_argument(
        "--from-block",
        type=int,
        help="Start block number",
    )
    parser.add_argument(
        "--to-block",
        type=int,
        help="End block number",
    )
    parser.add_argument(
        "--event-slug",
        type=str,
        default="will-there-be-another-us-government-shutdown-by-january-31",
        help="Event slug for market discovery",
    )
    
    # 数据库参数
    parser.add_argument(
        "--db",
        type=str,
        default="./data/demo_indexer.db",
        help="Database file path",
    )
    parser.add_argument(
        "--reset-db",
        action="store_true",
        help="Reset database before indexing",
    )
    
    # 输出参数
    parser.add_argument(
        "--output",
        type=str,
        help="Output JSON file path",
    )
    
    # 环境参数
    parser.add_argument(
        "--env",
        type=str,
        help="Path to .env file",
    )
    
    args = parser.parse_args()
    
    # 加载配置
    settings = load_settings(args.env)
    
    # 验证 RPC URL
    if not settings.rpc_url:
        print("Error: RPC_URL not configured. Please set it in .env file.")
        sys.exit(1)
    
    # 初始化 Web3
    print(f"Connecting to RPC: {settings.rpc_url[:50]}...")
    w3 = Web3(Web3.HTTPProvider(settings.rpc_url))
    
    # 添加 POA 中间件 (Polygon 需要)
    try:
        from web3.middleware import ExtraDataToPOAMiddleware
        w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    except ImportError:
        try:
            from web3.middleware import geth_poa_middleware
            w3.middleware_onion.inject(geth_poa_middleware, layer=0)
        except ImportError:
            print("Warning: Could not load POA middleware")
    
    if not w3.is_connected():
        print("Error: Failed to connect to RPC")
        sys.exit(1)
    
    print(f"Connected to chain ID: {w3.eth.chain_id}")
    
    # 初始化数据库
    db_path = args.db
    if args.reset_db:
        print(f"Resetting database: {db_path}")
        conn = reset_db(db_path)
    else:
        conn = init_db(db_path)
    
    print(f"Database initialized: {db_path}")
    
    # 执行索引
    result = {}
    
    try:
        if args.tx_hash:
            # 索引单个交易
            print(f"\nIndexing transaction: {args.tx_hash}")
            
            tx_result = index_transaction(
                w3=w3,
                conn=conn,
                settings=settings,
                tx_hash=args.tx_hash,
                event_slug=args.event_slug,
            )
            
            # 获取市场信息
            market = None
            market_id = None
            if tx_result.get("trades"):
                market_id = tx_result["trades"][0].get("market_id")
                if market_id:
                    from .db.store import fetch_market_by_id
                    market = fetch_market_by_id(conn, market_id)
            
            # 构建输出结果
            result = {
                "stage2": {
                    "from_block": tx_result["block_number"],
                    "to_block": tx_result["block_number"],
                    "inserted_trades": tx_result["inserted_trades"],
                    "market_slug": market["slug"] if market else args.event_slug,
                    "market_id": market_id,
                    "sample_trades": [
                        {
                            "tx_hash": t.get("tx_hash"),
                            "log_index": t.get("log_index"),
                            "block_number": t.get("block_number"),
                            "timestamp": t.get("timestamp"),
                            "side": t.get("side"),
                            "outcome": t.get("outcome"),
                            "price": t.get("price"),
                            "size": t.get("size"),
                            "token_id": t.get("token_id"),
                        }
                        for t in tx_result.get("trades", [])[:10]
                    ],
                    "db_path": db_path,
                }
            }
            
        elif args.from_block is not None:
            # 索引区块范围
            to_block = args.to_block
            if to_block is None:
                to_block = w3.eth.block_number
            
            print(f"\nIndexing blocks {args.from_block} to {to_block}")
            
            indexer_result = run_indexer(
                w3=w3,
                conn=conn,
                settings=settings,
                from_block=args.from_block,
                to_block=to_block,
                exchange_address=settings.exchange_address,
                neg_risk_exchange=settings.neg_risk_exchange_address,
                event_slug=args.event_slug,
            )
            
            # 获取市场信息
            market = fetch_market_by_slug(conn, args.event_slug)
            market_id = market["id"] if market else None
            
            # 构建输出结果
            result = {
                "stage2": {
                    "from_block": args.from_block,
                    "to_block": to_block,
                    "inserted_trades": indexer_result["inserted_trades"],
                    "market_slug": args.event_slug,
                    "market_id": market_id,
                    "sample_trades": [
                        {
                            "tx_hash": t.get("tx_hash"),
                            "log_index": t.get("log_index"),
                            "block_number": t.get("block_number"),
                            "timestamp": t.get("timestamp"),
                            "side": t.get("side"),
                            "outcome": t.get("outcome"),
                            "price": t.get("price"),
                            "size": t.get("size"),
                            "token_id": t.get("token_id"),
                        }
                        for t in indexer_result.get("trades", [])[:10]
                    ],
                    "db_path": db_path,
                }
            }
            
        else:
            # 仅运行市场发现
            print(f"\nRunning market discovery for: {args.event_slug}")
            
            markets = run_market_discovery(
                conn=conn,
                event_slug=args.event_slug,
                gamma_api_url=settings.gamma_api_url,
            )
            
            result = {
                "stage2": {
                    "market_discovery": True,
                    "event_slug": args.event_slug,
                    "markets_found": len(markets),
                    "markets": [
                        {
                            "slug": m.get("slug"),
                            "condition_id": m.get("condition_id"),
                            "yes_token_id": m.get("yes_token_id"),
                            "no_token_id": m.get("no_token_id"),
                        }
                        for m in markets
                    ],
                    "db_path": db_path,
                }
            }
        
        # 输出结果
        print("\n" + "=" * 60)
        print("Result:")
        print(json.dumps(result, indent=2))
        
        # 保存到文件
        if args.output:
            output_dir = os.path.dirname(args.output)
            if output_dir and not os.path.exists(output_dir):
                os.makedirs(output_dir)
            
            with open(args.output, "w", encoding="utf-8") as f:
                json.dump(result, f, indent=2, ensure_ascii=False)
            
            print(f"\nOutput saved to: {args.output}")
        
        # 显示数据库统计
        print("\n" + "=" * 60)
        print("Database Statistics:")
        
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as count FROM events")
        events_count = cursor.fetchone()["count"]
        
        cursor.execute("SELECT COUNT(*) as count FROM markets")
        markets_count = cursor.fetchone()["count"]
        
        cursor.execute("SELECT COUNT(*) as count FROM trades")
        trades_count = cursor.fetchone()["count"]
        
        print(f"  Events: {events_count}")
        print(f"  Markets: {markets_count}")
        print(f"  Trades: {trades_count}")
        
        # 同步状态
        last_block = get_sync_state(conn, "trade_sync")
        print(f"  Last synced block: {last_block}")
        
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    finally:
        conn.close()
    
    print("\nDone!")


if __name__ == "__main__":
    main()
