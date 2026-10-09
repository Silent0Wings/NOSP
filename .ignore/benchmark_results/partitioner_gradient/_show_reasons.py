import json
d = json.load(open('.ignore/benchmark_results/partitioner_gradient/_pcasmoke2/bucket_table.json'))
print('slots:', [s['label'] for s in d['slots']])
for e in d['excluded']:
    print(f"  {e['label']:<14} {e['status']:<15} {e['reason'][:92]}")
