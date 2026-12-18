# scripts/ — herramientas operativas (no CI, ejecución manual)

Los que quedan son herramientas ops reales, no demos:

- `sign_models.py` — firma Ed25519 de modelos ONNX para OTA del edge
  (el agente verifica `models_pubkey` antes de adoptar un modelo).
- `reverify_signatures.py` — re-verificación de la cadena de custodia
  de evidencia (integridad Ed25519/hash-chain) ante sospecha o auditoría.
- `seed_geo.py` — carga inicial del catálogo geo (distritos/unidades)
  referenciada por la migración 0025_geo_catalog.

Eliminados en la limpieza de auditoría 2026-12-01 (sin referencias en
CI/compose/tests): sim_juliaca, sim_lima, sim_prod_matrix,
sim_tracking_demo, seed_prod_detection.
