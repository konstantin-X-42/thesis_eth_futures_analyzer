import math
from collections import deque
from dataclasses import dataclass

from src.domain.models import AnalysisResult, SyncedPricePoint


@dataclass(frozen=True, slots=True)
class _ReturnSample:
    """Внутренний элемент скользящего окна лог-доходностей."""

    btc_ret: float
    eth_ret: float
    own_ret: float


class RollingBetaAnalyzer:
    """Анализатор собственного движения ETH с расчётом скользящей беты за O(1)."""

    def __init__(self, window_size: int = 3600, alert_threshold: float = 0.01) -> None:
        if window_size < 2:
            raise ValueError("Размер окна должен быть не менее 2 точек")
        if not (0.0 < alert_threshold <= 1.0):
            raise ValueError("Порог алерта должен быть в диапазоне (0.0, 1.0]")

        self._window_size = window_size
        self._alert_threshold = alert_threshold
        self._samples: deque[_ReturnSample] = deque(maxlen=window_size)

        self._prev_eth: float | None = None
        self._prev_btc: float | None = None

        # Бегущие суммы для расчёта ковариации и дисперсии за O(1)
        self._sum_x: float = 0.0  # sum(btc_ret)
        self._sum_y: float = 0.0  # sum(eth_ret)
        self._sum_xx: float = 0.0  # sum(btc_ret^2)
        self._sum_xy: float = 0.0  # sum(btc_ret * eth_ret)
        self._sum_own: float = 0.0  # sum(own_ret)

    def _evict_oldest_if_full(self) -> None:
        """Вычитает вытесняемый элемент из бегущих сумм при заполнении буфера."""
        if len(self._samples) == self._window_size:
            oldest = self._samples[0]
            self._sum_x -= oldest.btc_ret
            self._sum_y -= oldest.eth_ret
            self._sum_xx -= oldest.btc_ret * oldest.btc_ret
            self._sum_xy -= oldest.btc_ret * oldest.eth_ret
            self._sum_own -= oldest.own_ret

    def _compute_beta(self) -> float:
        """Вычисляет коэффициент бета (Cov(ETH, BTC) / Var(BTC)) за O(1)."""
        n = len(self._samples)
        if n < 2:
            return 0.0

        # Защита от потери точности чисел с плавающей точкой (catastrophic cancellation)
        variance_num = self._sum_xx - (self._sum_x * self._sum_x) / n
        if variance_num <= 1e-18:
            return 0.0

        covariance_num = self._sum_xy - (self._sum_x * self._sum_y) / n
        return covariance_num / variance_num

    def process_point(self, point: SyncedPricePoint) -> AnalysisResult | None:
        """Обрабатывает новую синхронизированную точку цен и возвращает метрики."""
        if (
            not math.isfinite(point.eth_price)
            or not math.isfinite(point.btc_price)
            or point.eth_price <= 0.0
            or point.btc_price <= 0.0
        ):
            raise ValueError("Цены должны быть конечными положительными числами")

        if self._prev_eth is None or self._prev_btc is None:
            self._prev_eth = point.eth_price
            self._prev_btc = point.btc_price
            return None

        btc_ret = math.log(point.btc_price / self._prev_btc)
        eth_ret = math.log(point.eth_price / self._prev_eth)
        self._prev_eth = point.eth_price
        self._prev_btc = point.btc_price

        # Текущая бета по накопленному окну (без look-ahead bias)
        beta = self._compute_beta()
        own_ret = eth_ret - beta * btc_ret

        self._evict_oldest_if_full()

        sample = _ReturnSample(btc_ret=btc_ret, eth_ret=eth_ret, own_ret=own_ret)
        self._samples.append(sample)

        self._sum_x += btc_ret
        self._sum_y += eth_ret
        self._sum_xx += btc_ret * btc_ret
        self._sum_xy += btc_ret * eth_ret
        self._sum_own += own_ret

        # Суммарное собственное изменение цены ETH за окно: exp(sum(r_own)) - 1
        own_window_return = math.exp(self._sum_own) - 1.0
        is_alert = (
            len(self._samples) >= min(60, self._window_size)
            and abs(own_window_return) >= self._alert_threshold
        )

        return AnalysisResult(
            timestamp=point.timestamp,
            eth_price=point.eth_price,
            btc_price=point.btc_price,
            beta=beta,
            own_window_return=own_window_return,
            is_alert=is_alert,
        )
