"""Distances between points, for comparing places outside the database."""

import math
from collections import defaultdict
from collections.abc import Iterator

Point = tuple[float, float]  # lat, lng

_EARTH_RADIUS_M = 6_371_000
_CELL_DEG = 0.004  # about 440 m north to south and 340 m east to west in Baku
MAX_NEAR_M = 330  # what the neighbouring cells are sure to cover


def distance_m(first: Point, second: Point) -> float:
    lat1, lat2 = math.radians(first[0]), math.radians(second[0])
    lng = math.radians(second[1] - first[1])
    half = math.sin((lat2 - lat1) / 2) ** 2
    half += math.cos(lat1) * math.cos(lat2) * math.sin(lng / 2) ** 2
    return 2 * _EARTH_RADIUS_M * math.asin(math.sqrt(half))


class Grid[Item]:
    """Finds the items near a point without looking at all of them."""

    def __init__(self) -> None:
        self._cells: defaultdict[tuple[int, int], list[tuple[Point, Item]]] = defaultdict(list)

    def add(self, point: Point, item: Item) -> None:
        self._cells[self._cell(point)].append((point, item))

    def near(self, point: Point, radius_m: float) -> Iterator[tuple[float, Item]]:
        """The items within the radius with their distance, in no particular order."""
        row, column = self._cell(point)
        reach = math.ceil(radius_m / MAX_NEAR_M)
        for i in range(row - reach, row + reach + 1):
            for j in range(column - reach, column + reach + 1):
                for other, item in self._cells.get((i, j), ()):
                    distance = distance_m(point, other)
                    if distance <= radius_m:
                        yield distance, item

    @staticmethod
    def _cell(point: Point) -> tuple[int, int]:
        return math.floor(point[0] / _CELL_DEG), math.floor(point[1] / _CELL_DEG)
