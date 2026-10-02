#!/usr/bin/env python3
"""Minimal script to generate dummy ONNX file for Model 2 LUT"""

import numpy as np
import onnx
from onnx import helper, TensorProto

# Create a simple model that matches the contract
# Input: camera_pose [batch, 28] -> Output: axis_offset [batch, 4]

def create_model2_lut_onnx(output_path):
    # Input tensor
    input_name = "camera_pose"
    input_shape = [None, 28]  # Dynamic batch, 28 features
    
    # Output tensor  
    output_name = "axis_offset"
    output_shape = [None, 4]  # Dynamic batch, 4 outputs
    
    # Create input tensor
    input_tensor = helper.make_tensor_value_info(
        input_name, 
        TensorProto.FLOAT, 
        input_shape
    )
    
    # Create output tensor
    output_tensor = helper.make_tensor_value_info(
        output_name,
        TensorProto.FLOAT,
        output_shape
    )
    
    # Create a simple graph with identity-like operations
    # We'll create a simple dense layer that transforms [batch, 28] -> [batch, 4]
    
    # Input node
    input_node = helper.make_node(
        'Input',
        inputs=[],
        outputs=[input_name],
        name='input_node'
    )
    
    # Create weights for a simple linear transformation [28] -> [4]
    # This is a dummy model, so we'll use random weights
    np.random.seed(20261003)
    weights = np.random.randn(4, 28).astype(np.float32)
    biases = np.random.randn(4).astype(np.float32)
    
    # Add Gemm (matrix multiplication) node
    gemm_node = helper.make_node(
        'Gemm',
        inputs=[input_name, 'weights', 'biases'],
        outputs=['gemm_output'],
        name='gemm_node',
        alpha=1.0,
        beta=1.0,
        transB=1  # Transpose weights
    )
    
    # Add Softmax for first 3 outputs (axis components)
    # We'll split the output and apply softmax to first 3, sigmoid to last 1
    split_node = helper.make_node(
        'Split',
        inputs=['gemm_output'],
        outputs=['axis_components', 'offset_component'],
        name='split_node',
        axis=1,
        split=[3, 1]  # Split into [batch,3] and [batch,1]
    )
    
    # Softmax for axis components
    softmax_node = helper.make_node(
        'Softmax',
        inputs=['axis_components'],
        outputs=['axis_softmax'],
        name='softmax_node',
        axis=1
    )
    
    # Sigmoid for offset component
    sigmoid_node = helper.make_node(
        'Sigmoid',
        inputs=['offset_component'],
        outputs=['offset_sigmoid'],
        name='sigmoid_node'
    )
    
    # Concatenate back to [batch, 4]
    concat_node = helper.make_node(
        'Concat',
        inputs=['axis_softmax', 'offset_sigmoid'],
        outputs=[output_name],
        name='concat_node',
        axis=1
    )
    
    # Create the graph
    graph = helper.make_graph(
        [input_node, gemm_node, split_node, softmax_node, sigmoid_node, concat_node],
        'Model2LUT',
        [input_tensor],
        [output_tensor]
    )
    
    # Add initializers (weights and biases)
    weights_tensor = helper.make_tensor(
        name='weights',
        data_type=TensorProto.FLOAT,
        dims=[28, 4],  # Note: transposed for Gemm with transB=1
        vals=weights.T.flatten().tolist()  # Transpose to [28, 4]
    )
    graph.initializer.add().CopyFrom(weights_tensor)
    
    biases_tensor = helper.make_tensor(
        name='biases',
        data_type=TensorProto.FLOAT,
        dims=[4],
        vals=biases.tolist()
    )
    graph.initializer.add().CopyFrom(biases_tensor)
    
    # Create the model
    model = helper.make_model(graph, producer_name='NOSP_Model2LUT_Exporter')
    
    # Set opset version
    model.opset_import[0].version = 14
    
    # Save the model
    onnx.save(model, str(output_path))
    print(f"[SUCCESS] Dummy ONNX model saved to {output_path}")
    
    # Validate the model
    onnx.checker.check_model(model)
    print(f"[SUCCESS] ONNX model validation passed")
    
    return True

if __name__ == "__main__":
    import sys
    import os
    
    # Create output directory
    output_path = "assets/neural/nosp_model2_lut.onnx"
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    try:
        create_model2_lut_onnx(output_path)
        print(f"[SUCCESS] Generated dummy ONNX file: {output_path}")
        sys.exit(0)
    except Exception as e:
        print(f"[ERROR] Failed to generate ONNX file: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)