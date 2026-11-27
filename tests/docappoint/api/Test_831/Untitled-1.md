tests/
  conftest.py                 # configuración transversal, lo mínimo posible
  docappoint/
    conftest.py               # fixtures propios del producto
    api/
      test_doca_831_*.py
    e2e/
      test_doca_799_*.py
    functional/
  asudir/
    conftest.py
    api/
    e2e/
  impulsa/
    api/
    e2e/
  marla/
    conftest.py
    api/
    e2e/
  martinez_group/
    api/
    e2e/

pages/
  docappoint/                  # Page Objects
support/                       # clientes API, auth y helpers realmente compartidos
testdata/                      # solo datos pequeños y reutilizables