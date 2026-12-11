from .century21 import Century21
from .remax import Remax
from .rentahouse import RentAHouse

PORTALES = {p.nombre: p for p in (RentAHouse(), Century21(), Remax())}
