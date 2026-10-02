#!/usr/bin/env python3
"""Create a simple valid ONNX file for Model 2 LUT testing"""

import numpy as np
import onnx
from onnx import helper, TensorProto

def create_simple_model2_onnx():
    # Create a simple model: input [batch, 28] -> output [batch, 4]
    # We'll use a simple Gemm (matrix multiplication) operation
    
    # Input tensor
    input_tensor = helper.make_tensor_value_info(
        'camera_pose',
        TensorProto.FLOAT,
        [None, 28]  # Dynamic batch, 28 features
    )
    
    # Output tensor
    output_tensor = helper.make_tensor_value_info(
        'axis_offset',
        TensorProto.FLOAT,
        [None, 4]  # Dynamic batch, 4 outputs
    )
    
    # Create weights [28, 4] and biases [4]
    np.random.seed(20261003)
    weights = np.random.randn(28, 4).astype(np.float32)
    biases = np.random.randn(4).astype(np.float32)
    
    # Create the graph
    # Input -> Gemm -> Output
    gemm_node = helper.make_node(
        'Gemm',
        inputs=['camera_pose', 'weights', 'biases'],
        outputs=['axis_offset'],
        name='gemm_node',
        alpha=1.0,
        beta=1.0,
        transB=0  # No transpose
    )
    
    # Create graph
    graph = helper.make_graph(
        [gemm_node],
        'Model2LUT',
        [input_tensor],
        [output_tensor]
    )
    
    # Add initializers
    weights_tensor = helper.make_tensor(
        name='weights',
        data_type=TensorProto.FLOAT,
        dims=[28, 4],
        vals=weights.flatten().tolist()
    )
    graph.initializer.add().CopyFrom(weights_tensor)
    
    biases_tensor = helper.make_tensor(
        name='biases',
        data_type=TensorProto.FLOAT,
        dims=[4],
        vals=biases.tolist()
    )
    graph.initializer.add().CopyFrom(biases_tensor)
    
    # Create model
    model = helper.make_model(graph, producer_name='NOSP_Model2LUT')
    model.opset_import[0].version = 13
    
    # Save
    onnx.save(model, 'assets/neural/nosp_model2_lut.onnx')
    print("[SUCCESS] ONNX file created successfully!")
    
    # Try to validate (optional)
    try:
        onnx.checker.check_model(model)
        print("[SUCCESS] ONNX model validation passed!")
    except Exception as e:
        print(f"[WARNING] Validation warning (file still created): {e}")
    
    return True

if __name__ == "__main__":
    import os
    os.makedirs('assets/neural', exist_ok=True)
    create_simple_model2_onnx()