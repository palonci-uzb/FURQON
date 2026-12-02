#!/bin/sh
# Hamma testlar. Eski slash-buyruq testlari uchun FURQON_LEGACY_COMMANDS=1 kerak (ishlab turgan serverda buyruqlar o'chiq).
for t in tools/test_stage*.py; do FURQON_LEGACY_COMMANDS=1 PYTHONPATH=. python3 "$t" 2>&1 | grep -E "Natija|XATO"; done
