"""food.py – Food resource entity."""


class Food:
    """A food item on the grid. Consumed by the first Nargle that comes close enough."""

    __slots__ = ("x", "y", "consumed")

    def __init__(self, x: float, y: float) -> None:
        self.x = x
        self.y = y
        self.consumed = False
