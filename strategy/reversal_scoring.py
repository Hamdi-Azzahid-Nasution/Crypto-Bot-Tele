"""Reversal evidence scoring for Crypto Signal Bot strategy v3.0.

This module deliberately does not replace the legacy trend scoring used by
indicator_service.py. It evaluates closed-candle histories and emits one
current, still-valid reversal event per indicator.
"""

from __future__ import annotations

import math
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterable


PRICE_INDICATORS = ("ema", "bollinger")
MOMENTUM_INDICATORS = ("rsi", "macd", "adx")
REQUIRED_FIELDS = (
    "close_price",
    "high_price",
    "low_price",
    "ema_20",
    "ema_50",
    "rsi_14",
    "macd_histogram",
    "bb_upper",
    "bb_middle",
    "bb_lower",
    "adx_14",
    "plus_di",
    "minus_di",
)


def _number(row: dict[str, Any], field: str) -> float:
    value = row.get(field)
    if value is None:
        raise ValueError(f"Nilai {field} tidak tersedia pada histori reversal.")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Nilai {field} bukan angka valid.") from exc
    if not math.isfinite(result):
        raise ValueError(f"Nilai {field} harus finite.")
    return result


def _timestamp(row: dict[str, Any]) -> str | None:
    value = row.get("candle_close_time") or row.get("close_time")
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value) if value is not None else None


def _component(score: int, condition: str, explanation: str, event_index: int | None,
               age: int | None, event_time: str | None) -> dict[str, Any]:
    return {
        "score": score,
        "condition": condition,
        "explanation": explanation,
        "event_index": event_index,
        "age_candles": age,
        "event_time": event_time,
        "flags": [],
    }


def _latest_valid_event(
    history: list[dict[str, Any]],
    indicator: str,
    active_window: int,
    max_age: int,
) -> dict[str, Any] | None:
    """Return the newest event still active inside the supplied window."""
    n = len(history)
    if n < 2:
        return None

    events: list[tuple[int, int, str, str]] = []

    for i in range(1, n):
        prev = history[i - 1]
        curr = history[i]
        age = n - 1 - i
        if age > max_age or age >= active_window:
            continue

        if indicator == "ema":
            prev_close = _number(prev, "close_price")
            prev_ema = _number(prev, "ema_20")
            curr_close = _number(curr, "close_price")
            curr_ema = _number(curr, "ema_20")
            if prev_close <= prev_ema and curr_close > curr_ema:
                events.append((i, 1, "BULLISH_EMA20_CROSS", "Harga menembus EMA20 dari bawah ke atas."))
            elif prev_close >= prev_ema and curr_close < curr_ema:
                events.append((i, -1, "BEARISH_EMA20_CROSS", "Harga menembus EMA20 dari atas ke bawah."))

        elif indicator == "rsi":
            prev_rsi = _number(prev, "rsi_14")
            curr_rsi = _number(curr, "rsi_14")
            if prev_rsi <= 30.0 and curr_rsi > 30.0:
                events.append((i, 1, "RSI_EXITED_OVERSOLD", f"RSI pulih dari {prev_rsi:.2f} dan menembus level 30 menjadi {curr_rsi:.2f}."))
            elif prev_rsi >= 70.0 and curr_rsi < 70.0:
                events.append((i, -1, "RSI_EXITED_OVERBOUGHT", f"RSI turun dari {prev_rsi:.2f} dan menembus kembali level 70 menjadi {curr_rsi:.2f}."))

        elif indicator == "bollinger":
            prev_low = _number(prev, "low_price")
            prev_lower = _number(prev, "bb_lower")
            curr_close = _number(curr, "close_price")
            curr_lower = _number(curr, "bb_lower")
            prev_high = _number(prev, "high_price")
            prev_upper = _number(prev, "bb_upper")
            curr_upper = _number(curr, "bb_upper")
            bullish_reentry = prev_low <= prev_lower and curr_close > curr_lower
            bearish_reentry = prev_high >= prev_upper and curr_close < curr_upper
            if bullish_reentry and bearish_reentry:
                # Candle ekstrem dapat menyentuh kedua band sekaligus.
                # Jangan memilih arah secara arbitrer; perlakukan sebagai ambigu.
                continue
            if bullish_reentry:
                events.append((i, 1, "BOLLINGER_LOWER_REENTRY", "Harga menyentuh/menembus Lower Band lalu candle berikutnya ditutup kembali di atas Lower Band."))
            elif bearish_reentry:
                events.append((i, -1, "BOLLINGER_UPPER_REENTRY", "Harga menyentuh/menembus Upper Band lalu candle berikutnya ditutup kembali di bawah Upper Band."))

        elif indicator == "adx":
            prev_plus = _number(prev, "plus_di")
            prev_minus = _number(prev, "minus_di")
            curr_plus = _number(curr, "plus_di")
            curr_minus = _number(curr, "minus_di")
            if prev_plus <= prev_minus and curr_plus > curr_minus:
                events.append((i, 1, "DMI_BULLISH_CROSS", "+DI memotong -DI dari bawah ke atas."))
            elif prev_minus <= prev_plus and curr_minus > curr_plus:
                events.append((i, -1, "DMI_BEARISH_CROSS", "-DI memotong +DI dari bawah ke atas."))

    if indicator == "macd" and n >= 3:
        for i in range(2, n):
            age = n - 1 - i
            if age > max_age or age >= active_window:
                continue
            h0 = _number(history[i - 2], "macd_histogram")
            h1 = _number(history[i - 1], "macd_histogram")
            h2 = _number(history[i], "macd_histogram")
            if h0 < 0 and h0 < h1 < h2:
                events.append((i, 1, "MACD_BEARISH_MOMENTUM_WEAKENING", f"MACD Histogram negatif tetapi meningkat ({h0:.4f} → {h1:.4f} → {h2:.4f}); tekanan bearish melemah."))
            elif h0 > 0 and h0 > h1 > h2:
                events.append((i, -1, "MACD_BULLISH_MOMENTUM_WEAKENING", f"MACD Histogram positif tetapi menurun ({h0:.4f} → {h1:.4f} → {h2:.4f}); tekanan bullish melemah."))

    if not events:
        return None

    # Event dengan indeks paling besar adalah event terbaru. Jika dua kondisi
    # muncul pada event candle yang sama, kondisi terakhir dalam urutan di atas
    # dipilih secara deterministik.
    i, score, condition, explanation = max(events, key=lambda item: item[0])
    age = n - 1 - i
    return {
        "score": score,
        "condition": condition,
        "explanation": explanation + (f" Bukti berumur {age} candle." if age else " Bukti muncul pada candle terakhir."),
        "event_index": i,
        "age_candles": age,
        "event_time": _timestamp(history[i]),
        "flags": [],
    }


def calculate_reversal_score(
    history: Iterable[dict[str, Any]],
    *,
    active_window: int,
    price_max_age: int | None = None,
    momentum_max_age: int | None = None,
) -> dict[str, Any]:
    """Score the five indicator groups using recent reversal events.

    ``active_window`` counts event candles, including the latest candle.
    For example, active_window=4 allows an event on the latest candle or
    the three immediately preceding candles. Additional older rows are
    retained solely to detect multi-candle MACD sequences.
    """
    rows = list(history)
    if active_window < 1:
        raise ValueError("active_window minimal 1.")
    if len(rows) < 3:
        raise ValueError("Histori minimal 3 candle tertutup diperlukan untuk reversal scoring.")

    for row in rows:
        missing = [field for field in REQUIRED_FIELDS if field not in row or row[field] is None]
        if missing:
            raise ValueError(f"Histori candle tidak lengkap: {missing}")

    if price_max_age is None:
        price_max_age = active_window - 1
    if momentum_max_age is None:
        momentum_max_age = active_window - 1

    event_rules = {
        "ema": price_max_age,
        "rsi": momentum_max_age,
        "macd": momentum_max_age,
        "bollinger": price_max_age,
        "adx": momentum_max_age,
    }

    components: dict[str, dict[str, Any]] = {}
    for name, max_age in event_rules.items():
        event = _latest_valid_event(rows, name, active_window, max_age)
        if event is None:
            explanation = {
                "ema": "Tidak ada persilangan Close terhadap EMA20 yang masih aktif.",
                "rsi": "Tidak ada pemulihan RSI melewati 30 atau penurunan kembali melewati 70 yang masih aktif.",
                "macd": "Tidak ada pelemahan momentum MACD Histogram yang memenuhi pola tiga candle.",
                "bollinger": "Tidak ada pola re-entry dari Upper/Lower Bollinger Bands yang masih aktif.",
                "adx": "Tidak ada persilangan +DI/-DI yang masih aktif.",
            }[name]
            components[name] = _component(0, "NO_RECENT_REVERSAL_EVIDENCE", explanation, None, None, None)
        else:
            components[name] = event

    total_score = sum(item["score"] for item in components.values())
    if not -5 <= total_score <= 5:
        raise RuntimeError("Reversal score berada di luar rentang -5 sampai +5.")

    bullish_count = sum(1 for item in components.values() if item["score"] > 0)
    bearish_count = sum(1 for item in components.values() if item["score"] < 0)
    price_bullish = any(components[name]["score"] > 0 for name in PRICE_INDICATORS)
    price_bearish = any(components[name]["score"] < 0 for name in PRICE_INDICATORS)
    momentum_bullish = any(components[name]["score"] > 0 for name in MOMENTUM_INDICATORS)
    momentum_bearish = any(components[name]["score"] < 0 for name in MOMENTUM_INDICATORS)

    valid_bullish = (
        total_score >= 2
        and price_bullish
        and momentum_bullish
        and bearish_count <= 1
    )
    valid_bearish = (
        total_score <= -2
        and price_bearish
        and momentum_bearish
        and bullish_count <= 1
    )

    if valid_bullish:
        direction = "BULLISH"
        stage_reason = "Bukti bullish reversal memenuhi skor dan kelompok bukti yang diwajibkan."
    elif valid_bearish:
        direction = "BEARISH"
        stage_reason = "Bukti bearish reversal memenuhi skor dan kelompok bukti yang diwajibkan."
    elif total_score > 0:
        direction = "BULLISH_BUT_UNCONFIRMED"
        stage_reason = "Ada bukti bullish, tetapi skor atau kelengkapan kelompok bukti belum memenuhi konfirmasi."
    elif total_score < 0:
        direction = "BEARISH_BUT_UNCONFIRMED"
        stage_reason = "Ada bukti bearish, tetapi skor atau kelengkapan kelompok bukti belum memenuhi konfirmasi."
    else:
        direction = "NEUTRAL"
        stage_reason = "Belum ada bukti reversal yang cukup." 

    return {
        "score": total_score,
        "components": components,
        "bullish_count": bullish_count,
        "bearish_count": bearish_count,
        "opposing_count_for_bullish": bearish_count,
        "opposing_count_for_bearish": bullish_count,
        "has_price_bullish": price_bullish,
        "has_price_bearish": price_bearish,
        "has_momentum_bullish": momentum_bullish,
        "has_momentum_bearish": momentum_bearish,
        "valid_bullish": valid_bullish,
        "valid_bearish": valid_bearish,
        "direction": direction,
        "reason": stage_reason,
        "active_window": active_window,
    }


def evaluate_trend_context(history: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Determine prior 1h trend and whether it shows exhaustion evidence."""
    rows = list(history)[-3:]
    if len(rows) < 3:
        return {
            "valid": False,
            "prior_trend": "INSUFFICIENT_HISTORY",
            "potential_reversal": None,
            "exhaustion_confirmed": False,
            "evidence": [],
            "reason": "Diperlukan minimal tiga candle 1h tertutup untuk menentukan konteks tren.",
        }

    for row in rows:
        for field in REQUIRED_FIELDS:
            _number(row, field)

    ema_bear = sum(
        1 for row in rows
        if _number(row, "close_price") < _number(row, "ema_20") < _number(row, "ema_50")
    )
    ema_bull = sum(
        1 for row in rows
        if _number(row, "close_price") > _number(row, "ema_20") > _number(row, "ema_50")
    )
    dmi_bear = sum(
        1 for row in rows
        if _number(row, "minus_di") > _number(row, "plus_di") and _number(row, "adx_14") >= 20
    )
    dmi_bull = sum(
        1 for row in rows
        if _number(row, "plus_di") > _number(row, "minus_di") and _number(row, "adx_14") >= 20
    )

    bearish_context = ema_bear >= 2 or dmi_bear >= 2
    bullish_context = ema_bull >= 2 or dmi_bull >= 2

    if bearish_context and bullish_context:
        prior_trend = "CONFLICT"
    elif bearish_context:
        prior_trend = "BEARISH"
    elif bullish_context:
        prior_trend = "BULLISH"
    else:
        prior_trend = "UNDEFINED"

    evidence: list[str] = []
    latest = rows[-1]
    hist = [_number(row, "macd_histogram") for row in rows]
    adx = [_number(row, "adx_14") for row in rows]
    spread_bull = [_number(row, "plus_di") - _number(row, "minus_di") for row in rows]
    spread_bear = [_number(row, "minus_di") - _number(row, "plus_di") for row in rows]

    if prior_trend == "BEARISH":
        if _number(latest, "rsi_14") <= 35:
            evidence.append("RSI 1h berada pada/di bawah 35, menunjukkan kondisi jenuh jual atau tekanan jual yang telah jauh.")
        if _number(latest, "low_price") <= _number(latest, "bb_lower"):
            evidence.append("Low candle 1h menyentuh atau menembus Lower Bollinger Band.")
        if hist[0] < 0 and hist[0] < hist[1] < hist[2]:
            evidence.append("MACD Histogram negatif tetapi membaik selama dua interval.")
        if adx[0] > adx[1] > adx[2]:
            evidence.append("ADX menurun selama dua interval; tren bearish kehilangan kekuatan.")
        if spread_bear[0] > spread_bear[1] > spread_bear[2]:
            evidence.append("Selisih -DI terhadap +DI menyempit selama dua interval.")
        potential_reversal = "BULLISH"
    elif prior_trend == "BULLISH":
        if _number(latest, "rsi_14") >= 65:
            evidence.append("RSI 1h berada pada/di atas 65, menunjukkan kondisi jenuh beli atau tekanan beli yang telah jauh.")
        if _number(latest, "high_price") >= _number(latest, "bb_upper"):
            evidence.append("High candle 1h menyentuh atau menembus Upper Bollinger Band.")
        if hist[0] > 0 and hist[0] > hist[1] > hist[2]:
            evidence.append("MACD Histogram positif tetapi melemah selama dua interval.")
        if adx[0] > adx[1] > adx[2]:
            evidence.append("ADX menurun selama dua interval; tren bullish kehilangan kekuatan.")
        if spread_bull[0] > spread_bull[1] > spread_bull[2]:
            evidence.append("Selisih +DI terhadap -DI menyempit selama dua interval.")
        potential_reversal = "BEARISH"
    else:
        potential_reversal = None

    exhaustion_confirmed = bool(evidence) and potential_reversal is not None
    if prior_trend == "CONFLICT":
        reason = "Kondisi EMA dan DMI memberikan konteks tren yang saling bertentangan."
    elif prior_trend == "UNDEFINED":
        reason = "Tren sebelumnya belum cukup jelas untuk menentukan konteks reversal."
    elif exhaustion_confirmed:
        reason = f"Tren sebelumnya {prior_trend} dan ditemukan {len(evidence)} bukti pelemahan."
    else:
        reason = f"Tren sebelumnya {prior_trend}, tetapi belum ditemukan bukti pelemahan yang memenuhi aturan."

    return {
        "valid": exhaustion_confirmed,
        "prior_trend": prior_trend,
        "potential_reversal": potential_reversal,
        "exhaustion_confirmed": exhaustion_confirmed,
        "ema_bearish_candles": ema_bear,
        "ema_bullish_candles": ema_bull,
        "dmi_bearish_candles": dmi_bear,
        "dmi_bullish_candles": dmi_bull,
        "evidence": evidence,
        "reason": reason,
        "latest_candle_close_time": _timestamp(latest),
    }
