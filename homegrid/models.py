"""Strutture dati condivise. Tutte le misure sono in centimetri."""

from __future__ import annotations

from dataclasses import asdict, dataclass


WALL_NAMES = ("north", "east", "south", "west")
WINDOW_STRIP = 10  # un mobile più vicino di così al muro copre la finestra (cm)


@dataclass(frozen=True)
class Opening:
    """Porta o finestra. `offset` parte dall'angolo con x (o y) più piccola."""

    kind: str  # "door" oppure "window"
    wall: str  # uno di WALL_NAMES
    offset: float
    width: float
    sill: float  # altezza da terra del bordo inferiore (0 per le porte)
    height: float

    def zone(self, room_width: float, room_depth: float) -> "Rect":
        """Area da tenere libera: tutta l'apertura dell'anta, o la striscia sotto il vetro."""
        size = self.width if self.kind == "door" else WINDOW_STRIP
        if self.wall == "north":
            return Rect(self.offset, 0, self.width, size)
        if self.wall == "south":
            return Rect(self.offset, room_depth - size, self.width, size)
        if self.wall == "west":
            return Rect(0, self.offset, size, self.width)
        return Rect(room_width - size, self.offset, size, self.width)

    def blocks(self, item_height: float) -> bool:
        """Una porta blocca tutto; una finestra solo i mobili più alti del davanzale."""
        return self.kind == "door" or item_height > self.sill


@dataclass(frozen=True)
class Room:
    width: float  # lungo l'asse x
    depth: float  # lungo l'asse y
    type: str
    wall_color: str
    openings: tuple[Opening, ...] = ()

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    category: str
    width: float  # lato posteriore (quello che si appoggia al muro)
    depth: float  # da dietro a davanti
    height: float
    price: float  # euro
    color: str  # "#rrggbb"
    source: str  # "sample" = dati inventati per le prove
    url: str | None = None
    image: str | None = None
    color_estimated: bool = False
    from_model: bool = False  # misure allargate per stare al modello 3D

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    d: float

    def overlaps(self, other: "Rect") -> bool:
        """True se le aree si intersecano. Toccarsi sul bordo non conta."""
        eps = 1e-6
        return (
            self.x < other.x + other.w - eps
            and other.x < self.x + self.w - eps
            and self.y < other.y + other.d - eps
            and other.y < self.y + self.d - eps
        )

    def inside(self, width: float, depth: float) -> bool:
        eps = 1e-6
        return (
            self.x >= -eps
            and self.y >= -eps
            and self.x + self.w <= width + eps
            and self.y + self.d <= depth + eps
        )


@dataclass(frozen=True)
class Placement:
    item: Item
    x: float  # angolo in alto a sinistra dell'ingombro
    y: float
    rotation: int  # 0, 90, 180, 270: a 0 il retro guarda il muro nord (y = 0)
    wall: str | None  # muro a cui è appoggiato, oppure None
    elevation: float = 0  # altezza da terra: diversa da 0 se sta sopra un mobile
    support: int | None = None  # posizione, nell'elenco, del mobile che lo regge

    @property
    def rect(self) -> Rect:
        if self.rotation in (90, 270):
            return Rect(self.x, self.y, self.item.depth, self.item.width)
        return Rect(self.x, self.y, self.item.width, self.item.depth)

    def to_dict(self) -> dict:
        rect = self.rect
        return {
            "item": self.item.to_dict(),
            "x": rect.x,
            "y": rect.y,
            "footprint_width": rect.w,
            "footprint_depth": rect.d,
            "rotation": self.rotation,
            "wall": self.wall,
            "elevation": self.elevation,
            "support": self.support,
        }
