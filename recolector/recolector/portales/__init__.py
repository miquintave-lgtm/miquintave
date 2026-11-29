from .century21 import Century21
from .rentahouse import RentAHouse

PORTALES = {p.nombre: p for p in (RentAHouse(), Century21())}
