#!/usr/bin/env python3
"""Create ONNX file using PyTorch for proper structure"""

import torch
import torch.nn as nn
import numpy as np

def create_simple_model():
    """Create a simple model that matches the Model 2 LUT contract"""
    
    class SimpleModel2LUT(nn.Module):
        def __init__(self):
            super().__init__()
            # Simple linear layer: [batch, 28] -> [batch, 4]
            self.linear = nn.Linear(28, 4)
            
            # Initialize with deterministic weights
            torch.manual_seed(20261003)
            nn.init.normal_(self.linear.weight)
            nn.init.normal_(self.linear.bias)
        
        def forward(self, x):
            # Linear transformation
            x = self.linear(x)
            
            # Apply softmax to first 3 outputs (axis components)
            # Apply sigmoid to last 1 output (offset)
            axis_components = torch.softmax(x[:, :3], dim=1)
            offset_component = torch.sigmoid(x[:, 3:4])
            
            # Concatenate to get [batch, 4]
            return torch.cat([axis_components, offset_component], dim=1)
    
    return SimpleModel2LUT()

def export_to_onnx():
    """Export the model to ONNX format"""
    
    # Create model
    model = create_simple_model()
    model.eval()
    
    # Create dummy input
    dummy_input = torch.randn(1, 28)
    
    # Export to ONNX
    try:
        torch.onnx.export(
            model,
            dummy_input,
            'assets/neural/nosp_model2_lut.onnx',
            input_names=['camera_pose'],
            output_names=['axis_offset'],
            dynamic_axes={
                'camera_pose': {0: 'batch_size'},
                'axis_offset': {0: 'batch_size'}
            },
            opset_version=13,
            do_constant_folding=True,
            verbose=False
        )
        print("[SUCCESS] ONNX export completed!")
        return True
    except Exception as e:
        print(f"[ERROR] ONNX export failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    import os
    os.makedirs('assets/neural', exist_ok=True)
    success = export_to_onnx()
    
    if success:
        # Test the exported model
        print("[INFO] Testing exported ONNX file...")
        import onnx
        model = onnx.load('assets/neural/nosp_model2_lut.onnx')
        onnx.checker.check_model(model)
        print("[SUCCESS] ONNX model validation passed!")
        
        # Test with ONNX Runtime
        import onnxruntime as ort
        session = ort.InferenceSession('assets/neural/nosp_model2_lut.onnx')
        
        input_name = session.get_inputs()[0].name
        output_name = session.get_outputs()[0].name
        
        sample_input = np.random.randn(1, 28).astype(np.float32)
        outputs = session.run([output_name], {input_name: sample_input})
        
        output = outputs[0]
        print(f"[INFO] Output shape: {output.shape}")
        print(f"[INFO] Sample output: {output[0]}")
        
        if output.shape == (1, 4):
            print("[SUCCESS] Output shape is correct!")
        else:
            print(f"[ERROR] Output shape mismatch: {output.shape}")
    
    exit(0 if success else 1)