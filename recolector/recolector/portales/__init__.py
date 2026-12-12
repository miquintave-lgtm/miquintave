from .century21 import Century21
from .mlscaracas import MLSCaracas
from .remax import Remax
from .rentahouse import RentAHouse

PORTALES = {p.nombre: p for p in (RentAHouse(), Century21(), Remax(), MLSCaracas())}
