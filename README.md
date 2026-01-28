# Polymarket On-Chain Indexer

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A comprehensive on-chain data indexer for Polymarket prediction markets on the Polygon network. This project fetches market data from the Gamma API, indexes `OrderFilled` events from the blockchain, and provides a REST API for querying the data.

## 🎯 Features

### Task A: Market Discovery Service
- Fetches market metadata from Polymarket's Gamma API
- Computes Token IDs for YES/NO outcomes
- Stores market and event data in SQLite database

### Task B: Trades Indexer
- Scans `OrderFilled` events from Polymarket Exchange contracts
- Decodes trade data including maker, taker, price, and size
- Determines trade side (BUY/SELL) and outcome (YES/NO)
- Links trades to corresponding markets via Token ID
- Supports checkpoint resumption for interrupted syncs

### Task C: REST API Server
- FastAPI-based REST API for querying indexed data
- Endpoints for markets, events, and trades
- Pagination and filtering support
- Auto-generated OpenAPI documentation

## 📋 Requirements

- Python 3.10+
- Polygon RPC endpoint (e.g., Infura, Alchemy)

## 🚀 Quick Start

### 1. Clone and Install

```bash
git clone https://github.com/yourusername/polymarket-indexer.git
cd polymarket-indexer

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

Copy `.env.example` to `.env` and configure:

```bash
cp .env.example .env
```

Edit `.env`:
```env
RPC_URL=https://polygon-mainnet.infura.io/v3/YOUR_API_KEY
GAMMA_API_URL=https://gamma-api.polymarket.com
```

### 3. Run the Indexer

```bash
# Index a specific block range
python -m src.demo --from-block 81324595 --to-block 81324595 \
    --event-slug will-there-be-another-us-government-shutdown-by-january-31

# Index a single transaction
python -m src.demo --tx-hash 0x916cad96dd5c219997638133512fd17fe7c1ce72b830157e4fd5323cf4f19946 \
    --event-slug will-there-be-another-us-government-shutdown-by-january-31

# Reset database and re-index
python -m src.demo --reset-db --from-block 81324595 --to-block 81324595

# Save output to JSON file
python -m src.demo --from-block 81324595 --to-block 81324595 --output result.json
```

### 4. Start the API Server

```bash
python -m src.api.server
```

The API will be available at `http://127.0.0.1:8000`

## 📡 API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | API information and available endpoints |
| `/health` | GET | Health check |
| `/events/{slug}` | GET | Get event details by slug |
| `/events/{slug}/markets` | GET | Get all markets for an event |
| `/markets/{slug}` | GET | Get market details by slug |
| `/markets/{slug}/trades` | GET | Get trades for a market |
| `/tokens/{token_id}/trades` | GET | Get trades by token ID |

### Query Parameters

For trade endpoints:
- `limit` (default: 100, max: 1000) - Number of results
- `cursor` (default: 0) - Pagination offset
- `fromBlock` - Filter by start block
- `toBlock` - Filter by end block

### Example Requests

```bash
# Get market info
curl http://127.0.0.1:8000/markets/will-there-be-another-us-government-shutdown-by-january-31

# Get market trades with pagination
curl "http://127.0.0.1:8000/markets/will-there-be-another-us-government-shutdown-by-january-31/trades?limit=10&cursor=0"

# Get trades by token ID
curl http://127.0.0.1:8000/tokens/52607315900507156846622820770453728082833251091510131025984187712529448877245/trades

# Health check
curl http://127.0.0.1:8000/health
```

### Example Response

**GET /markets/{slug}**
```json
{
  "market_id": 1,
  "slug": "will-there-be-another-us-government-shutdown-by-january-31",
  "title": "US government shutdown Saturday?",
  "description": "This market will resolve to \"Yes\" if...",
  "condition_id": "0x43ec78527bd98a0588dd9455685b2cc82f5743140cb3a154603dc03c02b57de5",
  "yes_token_id": "52607315900507156846622820770453728082833251091510131025984187712529448877245",
  "no_token_id": "108988271800978168213949343685406694292284061166193819357568013088568150075789",
  "status": "active"
}
```

**GET /markets/{slug}/trades**
```json
[
  {
    "trade_id": 64,
    "market_id": 1,
    "tx_hash": "0x916cad96dd5c219997638133512fd17fe7c1ce72b830157e4fd5323cf4f19946",
    "log_index": 1265,
    "block_number": 81324595,
    "maker": "0x38e59b36aae31b164200d0cad7c3fe5e0ee795e7",
    "taker": "0x4bfb41d5b3570defd03c39a9a4d8de6bd8b8982e",
    "side": "BUY",
    "outcome": "YES",
    "price": 0.23,
    "size": 13.0,
    "timestamp": "2026-01-07T06:47:29"
  }
]
```

## 📁 Project Structure

```
stage2/
├── .env                    # Environment configuration
├── .env.example            # Example configuration
├── .gitignore
├── README.md
├── requirements.txt
├── data/
│   └── demo_indexer.db     # SQLite database
└── src/
    ├── __init__.py
    ├── config.py           # Settings and contract ABIs
    ├── demo.py             # CLI entry point
    ├── api/
    │   ├── __init__.py
    │   └── server.py       # FastAPI REST server
    ├── db/
    │   ├── __init__.py
    │   ├── schema.py       # Database schema
    │   └── store.py        # CRUD operations
    ├── decoder/
    │   ├── __init__.py
    │   ├── market_decoder.py   # Token ID computation
    │   └── trade_decoder.py    # OrderFilled event decoding
    └── indexer/
        ├── __init__.py
        ├── market_discovery.py # Gamma API integration
        └── run.py              # Main indexer logic
```

## 🗃️ Database Schema

### Tables

**events**
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| slug | TEXT | Unique event slug |
| title | TEXT | Event title |
| description | TEXT | Event description |
| neg_risk | BOOLEAN | Negative risk flag |
| created_at | DATETIME | Creation timestamp |

**markets**
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| event_id | INTEGER | Foreign key to events |
| slug | TEXT | Unique market slug |
| condition_id | TEXT | Gnosis condition ID |
| yes_token_id | TEXT | YES outcome token ID |
| no_token_id | TEXT | NO outcome token ID |
| status | TEXT | Market status |

**trades**
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| market_id | INTEGER | Foreign key to markets |
| tx_hash | TEXT | Transaction hash |
| log_index | INTEGER | Log index in transaction |
| block_number | INTEGER | Block number |
| maker | TEXT | Maker address |
| taker | TEXT | Taker address |
| side | TEXT | BUY or SELL |
| outcome | TEXT | YES, NO, or UNKNOWN |
| price | REAL | Trade price |
| size | REAL | Trade size |
| timestamp | TEXT | Block timestamp |

**sync_state**
| Column | Type | Description |
|--------|------|-------------|
| key | TEXT | State key |
| value | TEXT | State value |
| updated_at | DATETIME | Last update timestamp |

## ⚙️ Contract Addresses (Polygon Mainnet)

| Contract | Address |
|----------|---------|
| Exchange | `0x4bFb41d5B3570DeFd03C39a9A4D8dE6Bd8B8982E` |
| NegRisk Exchange | `0xC5d563A36AE78145C45a50134d48A1215220f80a` |
| USDC Collateral | `0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174` |

## 📊 Demo Output

```
============================================================
Polymarket Indexer - Task A/B/C Verification
============================================================

Database Statistics:
   Events: 1
   Markets: 6
   Trades: 80
   Trades with market_id: 52

API Endpoints:
   GET /health -> {'status': 'ok'}
   GET /markets/{slug} -> US government shutdown Saturday?
   GET /markets/{slug}/trades -> 2 trades

✅ All Tasks Completed Successfully!
============================================================
```

## 🔧 CLI Options

```
usage: python -m src.demo [OPTIONS]

Options:
  --tx-hash TEXT       Transaction hash to index
  --from-block INT     Start block number
  --to-block INT       End block number
  --event-slug TEXT    Event slug for market discovery
  --db TEXT            Database file path (default: ./data/demo_indexer.db)
  --reset-db           Reset database before indexing
  --output TEXT        Output JSON file path
  --env TEXT           Path to .env file
```

## 🔧 Development

### Running Tests

```bash
# Verify module imports
python -c "from src.config import load_settings; print('OK')"
python -c "from src.db.schema import init_db; print('OK')"
python -c "from src.indexer.run import run_indexer; print('OK')"
python -c "from src.api.server import app; print('OK')"
```

### API Documentation

When the server is running, visit:
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

## 🛠️ Tech Stack

- **Web3.py** - Ethereum/Polygon blockchain interaction
- **FastAPI** - Modern async web framework
- **SQLite** - Lightweight embedded database
- **Uvicorn** - ASGI server
- **Pydantic** - Data validation

## 📝 License

MIT License - see [LICENSE](LICENSE) for details.

## 🙏 Acknowledgments

- [Polymarket](https://polymarket.com/) - Prediction market platform
- [Gamma API](https://gamma-api.polymarket.com/) - Market metadata API
- [Web3.py](https://web3py.readthedocs.io/) - Ethereum library for Python
- [FastAPI](https://fastapi.tiangolo.com/) - Modern web framework

---

Made with ❤️ for the Polymarket community
