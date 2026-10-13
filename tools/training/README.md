# NOSP Machine Learning Pipeline & Training

## Python Environment & Dependencies
All Python machine learning and training scripts require PyTorch, ONNX, and related dependencies installed in the dedicated virtual environment located at:
`tools/training/.venv/`

The system Python interpreter does not have `torch` installed globally; running bare `pytest` will fail with `ModuleNotFoundError: No module named 'torch'`.

## Running Tests
Run the test suite from the repository root using the virtual environment interpreter:

```powershell
tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/
```

Expected baseline: 121 passed, 3 skipped.
