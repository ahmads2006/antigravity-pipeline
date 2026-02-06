# 🔧 Arabic_Translation_KCD2-Copy

## 📌 Purpose
This is the core workspace for the **Kingdom Come: Deliverance II** Arabic translation mod. It serves as the staging area where raw English XMLs are transformed into validated, GAME-READY Arabic localization files.

## 📂 Key Files
- **`release.py`**: The one-click release system. Performs final validation and packages the mod into `/release/`.
- **`type_corrector.py`**: Handles Unicode NFKC normalization and Arabic text repairs.
- **`run.py`**: Workspace-level orchestrator for local processing.
- **`scripts/build_mod.py`**: Hard-coded build logic for intermediate artifact assembly.
- **`input/english/`**: Source of truth English XML files.
- **`output/Final/`**: Destination for 100% validated and translated XMLs.
- **`resume_state.json`**: Current progress marker for the translation pipeline.

## 🔄 Interaction
- **Input**: Pulls source data from `input/`.
- **Processing**: Utilizes logic from `type_corrector.py` and potentially interfaces with `hybrid_api` for translation.
- **Output**: Generates release-ready ZIPs in the `release/` folder after passing all gates in `release.py`.

## ▶️ Execution
To start/resume local processing:
```powershell
python run.py
```
To finalize a release (after translation is complete):
```powershell
python release.py
```

## ⚠️ Important Notes
- **Strict Validation**: `release.py` will abort the build if a single key is missing or if XML structure deviates from the English source.
- **Encoding**: All files must be preserved in **UTF-8** encoding to ensure proper Arabic display in the KCD2 engine.
