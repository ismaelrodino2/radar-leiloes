from dataclasses import dataclass


@dataclass(frozen=True)
class Link:
    texto: str
    href: str
