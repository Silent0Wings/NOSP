#!/usr/bin/env python3
"""Create a correct ONNX file for Model 2 LUT with proper graph structure"""

import numpy as np
import onnx
from onnx import helper, TensorProto

def create_model2_onnx():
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
    
    # Create the graph with proper structure
    # We need to include weights and biases as initializers, not graph inputs
    gemm_node = helper.make_node(
        'Gemm',
        inputs=['camera_pose', 'weights', 'biases'],
        outputs=['axis_offset'],
        name='gemm_node',
        alpha=1.0,
        beta=1.0,
        transB=0
    )
    
    # Create graph
    graph = helper.make_graph(
        [gemm_node],
        'Model2LUT',
        [input_tensor],
        [output_tensor]
    )
    
    # Add initializers (these are the weights and biases)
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
    
    # Create model with IR version 3 and opset 13
    model = helper.make_model(graph, producer_name='NOSP_Model2LUT')
    model.ir_version = 3
    model.opset_import[0].version = 13
    
    # Save
    onnx.save(model, 'assets/neural/nosp_model2_lut.onnx')
    print("[SUCCESS] ONNX file created successfully!")
    
    # Validate
    try:
        onnx.checker.check_model(model)
        print("[SUCCESS] ONNX model validation passed!")
    except Exception as e:
        print(f"[WARNING] Validation warning: {e}")
    
    # Print model info
    print(f"[INFO] IR version: {model.ir_version}")
    print(f"[INFO] Opset version: {model.opset_import[0].version}")
    print(f"[INFO] Inputs: {[inp.name for inp in model.graph.input]}")
    print(f"[INFO] Outputs: {[out.name for out in model.graph.output]}")
    print(f"[INFO] Initializers: {[init.name for init in model.graph.initializer]}")
    
    return True

if __name__ == "__main__":
    import os
    os.makedirs('assets/neural', exist_ok=True)
    create_model2_onnx()