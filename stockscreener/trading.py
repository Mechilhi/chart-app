"""デモ取引の建玉管理。手数料・金利・証拠金は考慮しない。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Side:
    qty: int = 0
    avg: float = 0.0


@dataclass
class Book:
    long: Side = field(default_factory=Side)
    short: Side = field(default_factory=Side)
    realized: float = 0.0
    log: list[dict] = field(default_factory=list)

    def _set(self, side: Side, name: str, target: int, price: float, date) -> None:
        sign = 1 if name == "買い" else -1  # 買い建は上昇、売り建は下落で利益
        diff = target - side.qty
        if diff == 0:
            return
        if diff > 0:
            side.avg = (side.avg * side.qty + price * diff) / target
            side.qty = target
            pnl = 0.0
            action = f"{name}増"
        else:
            closed = -diff
            pnl = sign * (price - side.avg) * closed
            self.realized += pnl
            side.qty = target
            if target == 0:
                side.avg = 0.0
            action = f"{name}減"
        self.log.append({
            "日付": date.strftime("%Y-%m-%d"), "操作": action, "株数": abs(diff),
            "約定価格": round(price, 1), "確定損益": round(pnl),
        })

    def set_long(self, target: int, price: float, date) -> None:
        self._set(self.long, "買い", target, price, date)

    def set_short(self, target: int, price: float, date) -> None:
        self._set(self.short, "売り", target, price, date)

    def unrealized(self, price: float) -> float:
        return (price - self.long.avg) * self.long.qty + (self.short.avg - price) * self.short.qty

    def total(self, price: float) -> float:
        return self.realized + self.unrealized(price)
