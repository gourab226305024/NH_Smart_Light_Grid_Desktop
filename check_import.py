import traceback, sys, importlib

try:
    importlib.import_module('main')
    print('import OK')
except Exception:
    traceback.print_exc()
    sys.exit(1)
