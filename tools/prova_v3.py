"""PROVA 3 (3/12/2026): stessa catena della prova 2 ma con meno ragionamento interno (effort basso), per tagliare il costo.
Lettura completa Haiku (effort EFFORT_LETTURA) → bozza Haiku (EFFORT_BOZZA) → verifica Sonnet sui contesti originali (EFFORT_VERIFICA).
Uso: SUFFISSO=_v3 EFFORT_LETTURA=low EFFORT_BOZZA=low EFFORT_VERIFICA=medium python3 tools/prova_v3.py CIG ..."""
import os, sys
sys.path.insert(0, "tools")
os.environ["SOLO_LETTURA"] = "1"
import lettura_api, lettura_api2
lettura_api.main(sys.argv[1:])
lettura_api2.main(sys.argv[1:])
