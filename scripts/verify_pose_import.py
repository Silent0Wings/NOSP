# Thin shim: the real script is scripts/ml/verify_pose_import.py (runs it unchanged).
import pathlib, runpy
runpy.run_path(str(pathlib.Path(__file__).resolve().parent / "ml" / "verify_pose_import.py"), run_name="__main__")
