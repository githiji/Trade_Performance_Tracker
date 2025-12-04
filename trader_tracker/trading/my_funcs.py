from bs4 import BeautifulSoup
from datetime import datetime, timedelta
import os
import re

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


HTML_DATETIME_FORMATS = (
    "%Y.%m.%d %H:%M:%S",
    "%Y.%m.%d %H:%M:%S.%f",
)

HTML_ENCODINGS = (
    "utf-8-sig",
    "utf-16",
    "utf-16-le",
    "utf-16-be",
    "cp1252",
)

to_date = datetime.now()
from_date = to_date - timedelta(days=30)


def _ai_client():
    api_key = os.getenv("API_TOKEN") or os.getenv("OPENAI_API_KEY")
    if not OpenAI or not api_key:
        return None
    return OpenAI(api_key=api_key, base_url="https://models.github.ai/inference")


def _row_texts(row):
    return [" ".join(cell.stripped_strings) for cell in row.find_all(["td", "th"])]


def _decode_html_content(content):
    if isinstance(content, str):
        return content

    last_error = None
    for encoding in HTML_ENCODINGS:
        try:
            return content.decode(encoding)
        except UnicodeDecodeError as e:
            last_error = e

    raise UnicodeDecodeError(
        last_error.encoding,
        last_error.object,
        last_error.start,
        last_error.end,
        f"Could not decode HTML file with supported encodings: {', '.join(HTML_ENCODINGS)}",
    )


def _parse_datetime(value):
    value = value.strip()
    for date_format in HTML_DATETIME_FORMATS:
        try:
            return datetime.strptime(value, date_format)
        except ValueError:
            continue
    raise ValueError(f"Unsupported datetime format: {value}")


def _parse_number(value):
    value = value.strip().replace("\xa0", "").replace(" ", "")
    if value in ("", "-"):
        return 0.0

    value = re.sub(r"[^0-9,.\-]", "", value)
    if "," in value and "." in value:
        value = value.replace(",", "")
    elif "," in value:
        value = value.replace(",", ".")

    return float(value)


def _trade_type(value):
    value = value.strip().upper()
    if value in ("BUY", "SELL"):
        return value
    return None


def _normalize_header(value):
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")


def _header_index(headers, *names):
    normalized = [_normalize_header(header) for header in headers]
    for name in names:
        if name in normalized:
            return normalized.index(name)
    return None


def _parse_mt4_rows(rows):
    parsed_trades = []

    for row in rows:
        cells = _row_texts(row)
        if len(cells) < 14:
            continue

        try:
            direction = _trade_type(cells[2])
            if not direction:
                continue

            ticket = cells[0].strip()
            parsed_trades.append({
                "unique_id": ticket,
                "ticket": ticket,
                "open_time": _parse_datetime(cells[1]),
                "type": direction,
                "lot_size": _parse_number(cells[3]),
                "symbol": cells[4].strip(),
                "entry_price": _parse_number(cells[5]),
                "stop_loss": _parse_number(cells[6]),
                "take_profit": _parse_number(cells[7]),
                "close_time": _parse_datetime(cells[8]),
                "exit_price": _parse_number(cells[9]),
                "profit": _parse_number(cells[13]),
            })
        except Exception as e:
            print(f"[MT4 HTML ERROR] {e}")

    return parsed_trades


def _parse_mt5_position_rows(rows):
    parsed_trades = []

    for row in rows:
        cells = _row_texts(row)
        if len(cells) < 13:
            continue

        try:
            open_time = _parse_datetime(cells[0])
            close_time = _parse_datetime(cells[8])
            direction = _trade_type(cells[3])
            if not direction:
                continue

            position_id = cells[1].strip()
            parsed_trades.append({
                "unique_id": position_id,
                "ticket": position_id,
                "open_time": open_time,
                "type": direction,
                "lot_size": _parse_number(cells[4]),
                "symbol": cells[2].strip(),
                "entry_price": _parse_number(cells[5]),
                "stop_loss": _parse_number(cells[6]) if len(cells) > 6 else 0.0,
                "take_profit": _parse_number(cells[7]) if len(cells) > 7 else 0.0,
                "close_time": close_time,
                "exit_price": _parse_number(cells[9]),
                "profit": _parse_number(cells[-1]),
            })
        except ValueError:
            continue
        except Exception as e:
            print(f"[MT5 POSITION HTML ERROR] {e}")

    return parsed_trades


def _is_mt5_deals_header(cells):
    normalized = {_normalize_header(cell) for cell in cells}
    required = {"time", "deal", "symbol", "type", "direction", "volume", "price", "profit"}
    return required.issubset(normalized)


def _parse_mt5_deal_rows(rows):
    deals = []
    header = None

    for row in rows:
        cells = _row_texts(row)
        if _is_mt5_deals_header(cells):
            header = cells
            continue

        if not header or len(cells) < len(header):
            continue

        try:
            time_idx = _header_index(header, "time")
            deal_idx = _header_index(header, "deal", "ticket")
            symbol_idx = _header_index(header, "symbol")
            type_idx = _header_index(header, "type")
            direction_idx = _header_index(header, "direction", "entry")
            volume_idx = _header_index(header, "volume")
            price_idx = _header_index(header, "price")
            order_idx = _header_index(header, "order")
            profit_idx = _header_index(header, "profit")

            required_indexes = [
                time_idx, deal_idx, symbol_idx, type_idx,
                direction_idx, volume_idx, price_idx, profit_idx,
            ]
            if any(index is None for index in required_indexes):
                continue

            direction = cells[direction_idx].strip().upper().replace("/", "")
            deal_type = _trade_type(cells[type_idx])
            if direction not in ("IN", "OUT", "INOUT") or not deal_type:
                continue

            deals.append({
                "time": _parse_datetime(cells[time_idx]),
                "deal_id": cells[deal_idx].strip(),
                "order_id": cells[order_idx].strip() if order_idx is not None and order_idx < len(cells) else "",
                "symbol": cells[symbol_idx].strip(),
                "type": deal_type,
                "direction": direction,
                "volume": _parse_number(cells[volume_idx]),
                "price": _parse_number(cells[price_idx]),
                "profit": _parse_number(cells[profit_idx]),
            })
        except Exception as e:
            print(f"[MT5 DEAL HTML ERROR] {e}")

    return _aggregate_mt5_html_deals(deals)


def _aggregate_mt5_html_deals(deals):
    open_positions = []
    closed_trades = []

    for deal in deals:
        if deal["direction"] == "IN":
            open_positions.append({
                "unique_id": deal["deal_id"] or deal["order_id"],
                "symbol": deal["symbol"],
                "type": deal["type"],
                "lot_size": deal["volume"],
                "remaining_volume": deal["volume"],
                "entry_price": deal["price"],
                "open_time": deal["time"],
            })
            continue

        remaining_volume = deal["volume"]
        while remaining_volume > 0:
            open_position = next((
                position for position in open_positions
                if position["symbol"] == deal["symbol"]
                and position["type"] != deal["type"]
                and position["remaining_volume"] > 0
            ), None)

            if not open_position:
                break

            closed_volume = min(remaining_volume, open_position["remaining_volume"])
            profit_ratio = closed_volume / deal["volume"] if deal["volume"] else 0
            unique_id = f"{open_position['unique_id']}-{deal['deal_id'] or deal['order_id']}"

            closed_trades.append({
                "unique_id": unique_id,
                "ticket": unique_id,
                "symbol": open_position["symbol"],
                "type": open_position["type"],
                "entry_price": open_position["entry_price"],
                "exit_price": deal["price"],
                "lot_size": closed_volume,
                "profit": deal["profit"] * profit_ratio,
                "open_time": open_position["open_time"],
                "close_time": deal["time"],
            })

            open_position["remaining_volume"] -= closed_volume
            remaining_volume -= closed_volume

        open_positions = [
            position for position in open_positions
            if position["remaining_volume"] > 0
        ]

        if deal["direction"] == "INOUT" and remaining_volume > 0:
            open_positions.append({
                "unique_id": deal["deal_id"] or deal["order_id"],
                "symbol": deal["symbol"],
                "type": deal["type"],
                "lot_size": remaining_volume,
                "remaining_volume": remaining_volume,
                "entry_price": deal["price"],
                "open_time": deal["time"],
            })

    return closed_trades


def readfile(content):
    content = _decode_html_content(content)
    soup = BeautifulSoup(content, "html.parser")
    rows = soup.find_all("tr")

    for parser in (_parse_mt4_rows, _parse_mt5_position_rows, _parse_mt5_deal_rows):
        parsed_trades = parser(rows)
        if parsed_trades:
            return parsed_trades

    return []


def mt5_auto_collect():
    try:
        import MetaTrader5 as mt5
    except ImportError:
        print("MetaTrader5 is not installed in this environment.")
        return []

    if not mt5.initialize():
        print("MT5 failed to initialize:", mt5.last_error())
        return []

    history = mt5.history_deals_get(from_date, to_date)
    if history is None:
        print("No trade history found")
        mt5.shutdown()
        return []

    collected = []

    for deal in history:
        collected.append({
            "ticket": deal.ticket,
            "unique_id": str(deal.ticket),
            "open_time": datetime.fromtimestamp(deal.time),
            "type": "BUY" if deal.type == 0 else "SELL",
            "lot_size": deal.volume,
            "symbol": deal.symbol,
            "entry_price": deal.price,
            "exit_price": deal.price,
            "profit_loss": deal.profit,
        })

    mt5.shutdown()
    return collected


def completion_func(prompt):
    client = _ai_client()
    if not client:
        return "AI feedback unavailable: no API key configured."

    try:
        response = client.chat.completions.create(
            model="deepseek/DeepSeek-V3-0324",
            max_tokens=4096,
            temperature=1,
            messages=[
                {"role": "system", "content": "You analyze trading psychology and journal entries."},
                {"role": "user", "content": prompt},
            ],
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"AI Error: {str(e)}"


def generate_ai_feedback(entry_text, emotion=None, session=None):
    if emotion:
        prompt = f"""
        Analyze the following trading journal entry.
        Focus on the emotional state: {emotion}.
        Entry: {entry_text}
        """
        return completion_func(prompt)

    if session:
        prompt = f"""
        Analyze this trading journal entry in the context of the {session} session.
        Entry: {entry_text}
        """
        return completion_func(prompt)

    lowered = entry_text.lower()

    if "revenge" in lowered:
        prompt = f"""
        The user might be engaging in revenge trading.
        Analyze and give advice.
        Entry: {entry_text}
        """
        return completion_func(prompt)

    if "missed" in lowered:
        prompt = f"""
        The user is expressing frustration about missed trades.
        Provide constructive feedback.
        Entry: {entry_text}
        """
        return completion_func(prompt)

    prompt = f"""
    Analyze the following trading journal entry and provide general psychological feedback.
    Entry: {entry_text}
    """
    return completion_func(prompt)
