"""Keep the existing Streamlit Community Cloud entry point working."""
from pathlib import Path
import runpy
import sys

project_root = Path(__file__).resolve().parents[1]
# Streamlit can put ui/ on the import path when it launches this wrapper.
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
runpy.run_path(str(project_root / 'app.py'), run_name='__main__')
