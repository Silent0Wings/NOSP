#!/usr/bin/env python3
"""Test ONNX file validation with ONNX Runtime"""

import onnx
import onnxruntime as ort
import numpy as np

def test_onnx_file(filepath):
    print(f"[INFO] Testing ONNX file: {filepath}")
    
    # Load and check with ONNX
    try:
        model = onnx.load(filepath)
        onnx.checker.check_model(model)
        print("[SUCCESS] ONNX model validation passed!")
    except Exception as e:
        print(f"[ERROR] ONNX validation failed: {e}")
        return False
    
    # Test with ONNX Runtime
    try:
        session_options = ort.SessionOptions()
        session = ort.InferenceSession(filepath, session_options)
        print("[SUCCESS] ONNX Runtime session created!")
        
        # Get input/output info
        input_name = session.get_inputs()[0].name
        output_name = session.get_outputs()[0].name
        print(f"[INFO] Input name: {input_name}")
        print(f"[INFO] Output name: {output_name}")
        
        # Test inference
        sample_input = np.random.randn(1, 28).astype(np.float32)
        outputs = session.run([output_name], {input_name: sample_input})
        
        output = outputs[0]
        print(f"[INFO] Output shape: {output.shape}")
        print(f"[INFO] Sample output: {output[0]}")
        
        # Check output shape
        if output.shape == (1, 4):
            print("[SUCCESS] Output shape is correct: [1, 4]")
        else:
            print(f"[ERROR] Output shape mismatch: expected [1, 4], got {output.shape}")
            return False
        
        # Check values are finite
        if np.all(np.isfinite(output)):
            print("[SUCCESS] All output values are finite")
        else:
            print("[ERROR] Some output values are not finite")
            return False
        
        print("[SUCCESS] ONNX Runtime inference test passed!")
        return True
        
    except Exception as e:
        print(f"[ERROR] ONNX Runtime test failed: {e}")
        return False

if __name__ == "__main__":
    import sys
    filepath = "assets/neural/nosp_model2_lut.onnx"
    success = test_onnx_file(filepath)
    sys.exit(0 if success else 1)